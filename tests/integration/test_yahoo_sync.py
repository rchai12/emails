"""Yahoo sync: ids from Message-ID, threads from References, a UIDVALIDITY-and-last-UID bookmark."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest

from mailroom import clock
from mailroom.config import get_settings
from mailroom.imap import ImapError
from mailroom.store import Store, SyncState, open_store
from mailroom.yahoo import YahooClient, YahooUnavailable
from mailroom.yahoo_sync import HASH_PREFIX, INBOX_LINK, _Yahoo, sync_yahoo, write_bookmark
from tests.fakes import FakeImap

NOW = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)

STEP_METHOD = {
    "inbox": "examine_inbox",
    "search": "search_since",
    "headers": "peek_headers",
    "raw": "peek_raw",
}


def raw(
    n: int,
    *,
    message_id: str | None = "auto",
    references: str = "",
    in_reply_to: str = "",
    subject: str | None = "auto",
    sender: str | None = "auto",
    date: str | None = "Thu, 12 Nov 2026 07:59:00 +0000",
) -> bytes:
    if message_id == "auto":
        message_id = f"<m{n}@mail.example.test>"
    lines = []
    if message_id:
        lines.append(f"Message-ID: {message_id}\r\n")
    if references:
        lines.append(f"References: {references}\r\n")
    if in_reply_to:
        lines.append(f"In-Reply-To: {in_reply_to}\r\n")
    if sender == "auto":
        sender = f"Sender {n} <sender{n}@example.test>"
    if sender:
        lines.append(f"From: {sender}\r\n")
    if subject == "auto":
        subject = f"Note {n}"
    if subject:
        lines.append(f"Subject: {subject}\r\n")
    if date:
        lines.append(f"Date: {date}\r\n")
    lines.append(f"\r\nBody {n}.\r\n")
    return "".join(lines).encode()


def deliver(fake: FakeImap, uid: int, n: int, *, when: datetime, **kw: object) -> None:
    fake.add_message(uid, raw(n, **kw), internal_date=when)


def bookmarked(store: Store, bookmark: str, synced_at: datetime = NOW) -> None:
    store.save_sync_state("yahoo", "personal", SyncState(bookmark=bookmark, synced_at=synced_at))


@pytest.fixture
def moment(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    now = [NOW]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    return now


@pytest.fixture
def fake() -> FakeImap:
    return FakeImap()


@pytest.fixture
def store(moment: list[datetime]) -> Iterator[Store]:
    with open_store(get_settings()) as opened:
        yield opened


def client_for(fake: FakeImap) -> YahooClient:
    return YahooClient("personal", fake)


def sync(fake: FakeImap, store: Store):
    return sync_yahoo(client_for(fake), store)


def test_a_first_round_reads_three_days_and_keeps_the_bookmark(
    fake: FakeImap, store: Store
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 11, 8, 0, tzinfo=UTC))
    deliver(fake, 2, 2, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    deliver(fake, 3, 3, when=datetime(2026, 11, 12, 20, 0, tzinfo=UTC))
    result = sync(fake, store)
    assert result.kind == "first"
    assert result.stored == (
        "personal/m1@mail.example.test",
        "personal/m2@mail.example.test",
        "personal/m3@mail.example.test",
    )
    assert store.sync_state("yahoo", "personal") == SyncState(
        bookmark=write_bookmark(1, 3), synced_at=NOW
    )


def test_the_first_window_is_widened_by_a_day_and_filtered_on_the_internal_date(
    fake: FakeImap, store: Store
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 9, 23, 0, tzinfo=UTC))
    deliver(fake, 2, 2, when=datetime(2026, 11, 11, 8, 0, tzinfo=UTC))
    result = sync(fake, store)
    assert fake.commands[1] == "UID SEARCH SINCE 09-Nov-2026"
    assert result.stored == ("personal/m2@mail.example.test",)


def test_a_later_round_resumes_above_the_last_uid(fake: FakeImap, store: Store) -> None:
    bookmarked(store, write_bookmark(1, 3))
    deliver(fake, 4, 4, when=NOW)
    result = sync(fake, store)
    assert "UID SEARCH UID 4:*" in fake.commands
    assert result.kind == "uid"
    assert result.stored == ("personal/m4@mail.example.test",)


def test_a_round_with_nothing_new_keeps_the_last_uid(fake: FakeImap, store: Store) -> None:
    bookmarked(store, write_bookmark(1, 3))
    result = sync(fake, store)
    assert result.stored == ()
    assert store.sync_state("yahoo", "personal").bookmark == write_bookmark(1, 3)


def test_a_round_with_no_new_uids_asks_for_no_headers(fake: FakeImap, store: Store) -> None:
    bookmarked(store, write_bookmark(1, 3))
    sync(fake, store)
    assert fake.commands == ["EXAMINE INBOX", "UID SEARCH UID 4:*"]


def test_an_empty_mailbox_bookmarks_the_uid_before_the_next_one(
    fake: FakeImap, store: Store
) -> None:
    result = sync(fake, store)
    assert result.stored == ()
    assert store.sync_state("yahoo", "personal").bookmark == write_bookmark(1, 0)


def test_a_uidvalidity_change_catches_up_and_creates_no_duplicates(
    fake: FakeImap, store: Store
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    deliver(fake, 2, 2, when=datetime(2026, 11, 12, 9, 0, tzinfo=UTC))
    deliver(fake, 3, 3, when=datetime(2026, 11, 12, 10, 0, tzinfo=UTC))
    sync(fake, store)
    before = store.sync_state("yahoo", "personal")
    fake.set_uid_validity(9)
    del fake.messages[1]
    del fake.messages[2]
    del fake.messages[3]
    del fake.internal_dates[1]
    del fake.internal_dates[2]
    del fake.internal_dates[3]
    deliver(fake, 11, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    deliver(fake, 12, 2, when=datetime(2026, 11, 12, 9, 0, tzinfo=UTC))
    deliver(fake, 13, 3, when=datetime(2026, 11, 12, 10, 0, tzinfo=UTC))
    result = sync(fake, store)
    assert result.kind == "catch_up"
    assert result.stored == ()
    assert result.offline_since == before.synced_at
    for n in (1, 2, 3):
        assert store.get("yahoo", f"personal/m{n}@mail.example.test") is not None
    assert store.sync_state("yahoo", "personal").bookmark == write_bookmark(9, 13)


def test_a_bookmark_that_does_not_parse_catches_up(fake: FakeImap, store: Store) -> None:
    bookmarked(store, "nonsense")
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    result = sync(fake, store)
    assert result.kind == "catch_up"
    assert store.sync_state("yahoo", "personal").bookmark == write_bookmark(1, 1)


def test_a_message_without_a_message_id_is_stored_once_across_rounds(
    fake: FakeImap, store: Store
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC), message_id=None)
    result = sync(fake, store)
    assert len(result.stored) == 1
    found = result.stored[0]
    assert found.startswith("personal/" + HASH_PREFIX)
    fake.set_uid_validity(2)
    deliver(fake, 2, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC), message_id=None)
    second = sync(fake, store)
    assert second.stored == ()


def test_two_messages_with_the_same_message_id_are_stored_once(
    fake: FakeImap, store: Store
) -> None:
    deliver(
        fake,
        1,
        1,
        when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC),
        message_id="<dup@mail.example.test>",
    )
    deliver(
        fake,
        2,
        2,
        when=datetime(2026, 11, 12, 9, 0, tzinfo=UTC),
        message_id="<dup@mail.example.test>",
    )
    result = sync(fake, store)
    assert result.stored == ("personal/dup@mail.example.test",)
    body_fetches = [c for c in fake.commands if "BODY.PEEK[]" in c]
    assert body_fetches == ["UID FETCH 1 BODY.PEEK[]"]


def test_a_stored_message_is_not_fetched_again(fake: FakeImap, store: Store) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 13, 8, 30, tzinfo=UTC))
    sync(fake, store)
    fake.set_uid_validity(2)
    fake.commands.clear()
    result = sync(fake, store)
    assert result.kind == "catch_up"
    assert result.stored == ()
    assert not any("BODY.PEEK[]" in c for c in fake.commands)


def test_a_repeat_round_stores_nothing_twice(fake: FakeImap, store: Store) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    sync(fake, store)
    before = store.sync_state("yahoo", "personal")
    result = sync(fake, store)
    assert result.stored == ()
    assert store.sync_state("yahoo", "personal") == before


def test_a_message_that_goes_between_the_search_and_the_fetch_is_skipped(fake: FakeImap) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    adapter = _Yahoo(client_for(fake))
    adapter.begin()
    page = adapter.start(datetime(2026, 11, 10, 0, 0, tzinfo=UTC))
    found = page.ids[0]
    del fake.messages[1]
    assert adapter.fetch(found) is None


def test_an_id_the_round_did_not_see_is_not_fetched(fake: FakeImap) -> None:
    adapter = _Yahoo(client_for(fake))
    adapter.begin()
    before = list(fake.commands)
    assert adapter.fetch("personal-never-seen") is None
    assert fake.commands == before


def test_the_record_keeps_the_internal_date_and_the_inbox_link(
    fake: FakeImap, store: Store
) -> None:
    when = datetime(2026, 11, 12, 8, 0, tzinfo=UTC)
    deliver(fake, 1, 1, when=when, date="Wed, 11 Nov 2026 07:59:00 +0000")
    sync(fake, store)
    record = store.get("yahoo", "personal/m1@mail.example.test").record
    assert record.received_at == when
    assert record.link == INBOX_LINK == "https://mail.yahoo.com/"
    assert record.sent_at == datetime(2026, 11, 11, 7, 59, tzinfo=UTC)
    assert record.sender == "sender1@example.test"
    assert record.subject == "Note 1"


def test_the_thread_links_a_reply_to_its_root(fake: FakeImap, store: Store) -> None:
    deliver(
        fake,
        1,
        1,
        when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC),
        message_id="<root@mail.example.test>",
    )
    deliver(
        fake,
        2,
        2,
        when=datetime(2026, 11, 12, 9, 0, tzinfo=UTC),
        references="<root@mail.example.test>",
    )
    sync(fake, store)
    root = store.get("yahoo", "personal/root@mail.example.test").record
    reply = store.get("yahoo", "personal/m2@mail.example.test").record
    assert root.thread_id == reply.thread_id == "personal/root@mail.example.test"


def test_nothing_is_dropped_by_the_envelope(fake: FakeImap, store: Store) -> None:
    deliver(
        fake,
        1,
        1,
        when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC),
        message_id=None,
        subject=None,
        sender=None,
        date=None,
    )
    result = sync(fake, store)
    assert len(result.stored) == 1


def test_an_interrupted_round_keeps_the_bookmark_and_what_it_stored(
    fake: FakeImap, store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    deliver(fake, 2, 2, when=datetime(2026, 11, 12, 9, 0, tzinfo=UTC))
    original = fake.peek_raw
    calls = {"n": 0}

    def fail_second(uid: int) -> bytes | None:
        calls["n"] += 1
        if calls["n"] == 2:
            raise ImapError("synthetic failure")
        return original(uid)

    monkeypatch.setattr(fake, "peek_raw", fail_second)
    with pytest.raises(YahooUnavailable):
        sync(fake, store)
    assert store.sync_state("yahoo", "personal") is None
    assert store.get("yahoo", "personal/m1@mail.example.test") is not None
    assert store.get("yahoo", "personal/m2@mail.example.test") is None


@pytest.mark.parametrize("step", ["inbox", "search", "headers", "raw"])
def test_a_failure_in_each_step_keeps_the_bookmark(
    fake: FakeImap, store: Store, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))

    def fail(*args: object, **kwargs: object) -> None:
        raise ImapError(f"imap command failed: personal: {step}")

    monkeypatch.setattr(fake, STEP_METHOD[step], fail)
    with pytest.raises(YahooUnavailable) as excinfo:
        sync(fake, store)
    assert str(excinfo.value) == f"yahoo unavailable: personal ({step})"
    assert store.sync_state("yahoo", "personal") is None


def test_only_read_commands_reach_the_mailbox(fake: FakeImap, store: Store) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    sync(fake, store)
    deliver(fake, 2, 2, when=datetime(2026, 11, 12, 9, 0, tzinfo=UTC))
    sync(fake, store)
    fake.set_uid_validity(2)
    deliver(fake, 3, 3, when=datetime(2026, 11, 12, 10, 0, tzinfo=UTC))
    sync(fake, store)
    for command in fake.commands:
        assert command.startswith(("EXAMINE", "UID SEARCH", "UID FETCH", "LOGOUT"))
        if command.startswith("UID FETCH"):
            assert "BODY.PEEK[" in command


def test_the_adapter_names_yahoo_and_the_uid_resume_kind(fake: FakeImap, store: Store) -> None:
    assert _Yahoo.provider == "yahoo"
    assert _Yahoo.resumed == "uid"
    client = client_for(fake)
    assert _Yahoo(client).account == "personal"
    result = sync_yahoo(client, store)
    assert result.account == "personal"


@pytest.mark.parametrize(
    ("offline", "gap"),
    [(timedelta(hours=2), False), (timedelta(days=20), True)],
    ids=["short-outage", "20-day-outage"],
)
def test_the_catch_up_window_overlaps_an_hour_and_stops_at_fourteen_days(
    fake: FakeImap, store: Store, moment: list[datetime], offline: timedelta, gap: bool
) -> None:
    deliver(fake, 1, 1, when=datetime(2026, 11, 12, 8, 0, tzinfo=UTC))
    sync(fake, store)
    fake.set_uid_validity(2)
    later = NOW + offline
    moment[0] = later
    result = sync(fake, store)
    after = max(NOW - timedelta(hours=1), later - timedelta(days=14))
    widened = (after - timedelta(days=1)).date()
    search_cmds = [c for c in fake.commands if c.startswith("UID SEARCH SINCE")]
    assert search_cmds[-1] == f"UID SEARCH SINCE {widened.strftime('%d-%b-%Y')}"
    assert result.gap == gap
