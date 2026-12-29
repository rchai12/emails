"""Phase 5b: the Yahoo client against `FakeImap` and a monkeypatched `imap.open_connection`."""

import re
from datetime import UTC, date, datetime

import pytest
from keyring.errors import KeyringError

from mailroom import imap, keychain, yahoo
from tests.fakes import FakeImap, FakeKeychain


def test_open_yahoo_signs_in_with_the_app_password_from_the_keychain(
    fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_keychain.secrets[("mailroom", "yahoo.personal.address")] = "someone@yahoo.invalid"
    fake_keychain.secrets[("mailroom", "yahoo.personal.app-password")] = "synthetic-app-password"
    calls: list[tuple] = []

    def fake_open_connection(account: str, host: str, user: str, password: str) -> FakeImap:
        calls.append((account, host, user, password))
        return FakeImap()

    monkeypatch.setattr(imap, "open_connection", fake_open_connection)
    yahoo.open_yahoo("personal")
    assert calls == [
        ("personal", "imap.mail.yahoo.com", "someone@yahoo.invalid", "synthetic-app-password")
    ]
    assert fake_keychain.calls == [
        ("mailroom", "yahoo.personal.address"),
        ("mailroom", "yahoo.personal.app-password"),
    ]


@pytest.mark.parametrize("missing", ["address", "app-password"])
def test_a_missing_secret_asks_for_a_sign_in(
    missing: str, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    if missing == "app-password":
        fake_keychain.secrets[("mailroom", "yahoo.personal.address")] = "someone@yahoo.invalid"
    else:
        fake_keychain.secrets[("mailroom", "yahoo.personal.app-password")] = (
            "synthetic-app-password"
        )
    calls: list[tuple] = []
    monkeypatch.setattr(imap, "open_connection", lambda *a, **kw: calls.append(a) or FakeImap())
    with pytest.raises(yahoo.YahooAuthError) as excinfo:
        yahoo.open_yahoo("personal")
    assert str(excinfo.value) == "yahoo sign-in needed: personal"
    assert calls == []
    assert excinfo.value.__cause__ is None


def test_an_unavailable_keychain_is_not_turned_into_a_sign_in(fake_keychain: FakeKeychain) -> None:
    fake_keychain.error = KeyringError("synthetic keychain outage")
    with pytest.raises(keychain.KeychainUnavailable):
        yahoo.open_yahoo("personal")


def test_a_rejected_app_password_asks_for_a_sign_in(
    fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_keychain.secrets[("mailroom", "yahoo.personal.address")] = "someone@yahoo.invalid"
    fake_keychain.secrets[("mailroom", "yahoo.personal.app-password")] = "synthetic-app-password"

    def fail_login(*args: object, **kwargs: object) -> None:
        raise imap.ImapAuthError("imap sign-in failed: personal")

    monkeypatch.setattr(imap, "open_connection", fail_login)
    with pytest.raises(yahoo.YahooAuthError) as excinfo:
        yahoo.open_yahoo("personal")
    assert str(excinfo.value) == "yahoo sign-in needed: personal"
    assert "imap sign-in failed" not in str(excinfo.value)


def test_a_connection_failure_is_reported_as_unavailable(
    fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_keychain.secrets[("mailroom", "yahoo.personal.address")] = "someone@yahoo.invalid"
    fake_keychain.secrets[("mailroom", "yahoo.personal.app-password")] = "synthetic-app-password"

    def fail_connect(*args: object, **kwargs: object) -> None:
        raise imap.ImapError("imap connection failed: personal")

    monkeypatch.setattr(imap, "open_connection", fail_connect)
    with pytest.raises(yahoo.YahooUnavailable) as excinfo:
        yahoo.open_yahoo("personal")
    assert str(excinfo.value) == "yahoo unavailable: personal (connect)"
    assert "imap connection failed" not in str(excinfo.value)


def test_the_app_password_never_appears_anywhere(
    fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    password = "synthetic-app-password"
    fake_keychain.secrets[("mailroom", "yahoo.personal.address")] = "someone@yahoo.invalid"
    fake_keychain.secrets[("mailroom", "yahoo.personal.app-password")] = password
    monkeypatch.setattr(imap, "open_connection", lambda *a, **kw: FakeImap())
    client = yahoo.open_yahoo("personal")
    assert password not in repr(client)
    assert set(client.__dict__) == {"_account", "_connection"}
    assert all(password != value for value in vars(client).values())

    def fail_auth(*args: object, **kwargs: object) -> None:
        raise imap.ImapAuthError("imap sign-in failed: personal")

    monkeypatch.setattr(imap, "open_connection", fail_auth)
    with pytest.raises(yahoo.YahooAuthError) as excinfo:
        yahoo.open_yahoo("personal")
    assert password not in str(excinfo.value)

    def fail_connect(*args: object, **kwargs: object) -> None:
        raise imap.ImapError("imap connection failed: personal")

    monkeypatch.setattr(imap, "open_connection", fail_connect)
    with pytest.raises(yahoo.YahooUnavailable) as excinfo:
        yahoo.open_yahoo("personal")
    assert password not in str(excinfo.value)


@pytest.mark.parametrize("entry", ["open_yahoo", "YahooClient"])
def test_a_bad_account_name_is_refused(entry: str, fake_keychain: FakeKeychain) -> None:
    if entry == "open_yahoo":
        with pytest.raises(ValueError) as excinfo:
            yahoo.open_yahoo("Personal")
        assert fake_keychain.calls == []
    else:
        with pytest.raises(ValueError) as excinfo:
            yahoo.YahooClient("Personal", FakeImap())
    assert str(excinfo.value) == "invalid account name"


def test_the_inbox_is_the_only_folder_the_client_opens() -> None:
    fake = FakeImap(uid_validity=5)
    client = yahoo.YahooClient("personal", fake)
    assert client.account == "personal"
    state = client.inbox()
    assert (state.uid_validity, state.uid_next, state.exists) == (5, 1, 0)
    assert fake.commands == ["EXAMINE INBOX"]


def test_a_first_window_searches_whole_days() -> None:
    fake = FakeImap()
    when = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
    fake.add_message(5, b"Subject: x\r\n\r\nbody\r\n", internal_date=when)
    client = yahoo.YahooClient("personal", fake)
    result = client.search_since(date(2026, 12, 24))
    assert result == (5,)
    assert fake.commands == ["UID SEARCH SINCE 24-Dec-2026"]


def test_a_resume_searches_above_the_last_uid() -> None:
    fake = FakeImap()
    when = datetime(2026, 1, 1, tzinfo=UTC)
    fake.add_message(41, b"Subject: a\r\n\r\nbody\r\n", internal_date=when)
    fake.add_message(42, b"Subject: b\r\n\r\nbody\r\n", internal_date=when)
    client = yahoo.YahooClient("personal", fake)
    result = client.search_above(41)
    assert result == (42,)
    assert fake.commands == ["UID SEARCH UID 42:*"]


def test_headers_are_read_for_the_six_fields() -> None:
    fake = FakeImap()
    when = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
    raw7 = (
        b"Message-ID: <m7@mail.example.test>\r\n"
        b"References: <r1@mail.example.test>\r\n"
        b"In-Reply-To: <r1@mail.example.test>\r\n"
        b"From: Someone <someone@yahoo.invalid>\r\n"
        b"Date: Thu, 24 Dec 2026 09:00:00 +0000\r\n"
        b"Subject: Hello\r\n\r\nBody\r\n"
    )
    raw9 = (
        b"Message-ID: <m9@mail.example.test>\r\n"
        b"References: <r1@mail.example.test> <r2@mail.example.test>\r\n"
        b"In-Reply-To: <r2@mail.example.test>\r\n"
        b"From: Someone <someone@yahoo.invalid>\r\n"
        b"Date: Thu, 24 Dec 2026 09:05:00 +0000\r\n"
        b"Subject: Hello again\r\n\r\nBody\r\n"
    )
    fake.add_message(7, raw7, internal_date=when)
    fake.add_message(9, raw9, internal_date=when)
    client = yahoo.YahooClient("personal", fake)
    result = client.headers((7, 9))
    assert fake.commands == [
        "UID FETCH 7,9 BODY.PEEK[HEADER.FIELDS "
        "(MESSAGE-ID REFERENCES IN-REPLY-TO FROM DATE SUBJECT)] INTERNALDATE"
    ]
    assert [h.uid for h in result] == [7, 9]
    assert result[0].message_id == "<m7@mail.example.test>"
    assert result[1].message_id == "<m9@mail.example.test>"


def test_a_body_is_read_without_marking_it_read() -> None:
    fake = FakeImap()
    when = datetime(2026, 1, 1, tzinfo=UTC)
    raw = b"Subject: x\r\n\r\nbody text\r\n"
    fake.add_message(7, raw, internal_date=when)
    client = yahoo.YahooClient("personal", fake)
    result = client.raw(7)
    assert result == raw
    assert fake.commands == ["UID FETCH 7 BODY.PEEK[]"]


def test_a_message_that_has_gone_reads_as_none() -> None:
    fake = FakeImap()
    client = yahoo.YahooClient("personal", fake)
    assert client.raw(99) is None


@pytest.mark.parametrize(
    "label,call",
    [
        ("inbox", lambda client: client.inbox()),
        ("search", lambda client: client.search_since(date(2026, 12, 24))),
        ("search", lambda client: client.search_above(1)),
        ("raw", lambda client: client.raw(7)),
    ],
    ids=["inbox", "search_since", "search_above", "raw"],
)
def test_a_seam_failure_becomes_a_yahoo_error(label: str, call: object) -> None:
    fake = FakeImap()
    fake.error = imap.ImapError(f"imap command failed: personal: {label}")
    client = yahoo.YahooClient("personal", fake)
    with pytest.raises(yahoo.YahooUnavailable) as excinfo:
        call(client)
    assert str(excinfo.value) == f"yahoo unavailable: personal ({label})"
    assert excinfo.value.__cause__ is None
    assert "imap command failed" not in str(excinfo.value)


class _HeaderKeyErrorStub:
    def peek_headers(self, uids: object, fields: object) -> object:
        raise KeyError(b"BODY[HEADER.FIELDS (OTHER)]")


def test_an_unexpected_header_key_becomes_a_yahoo_error() -> None:
    client = yahoo.YahooClient("personal", _HeaderKeyErrorStub())
    with pytest.raises(yahoo.YahooUnavailable) as excinfo:
        client.headers((7,))
    assert str(excinfo.value) == "yahoo unavailable: personal (headers)"
    assert excinfo.value.__cause__ is None


def test_closing_the_client_closes_the_connection() -> None:
    fake = FakeImap()
    client = yahoo.YahooClient("personal", fake)
    client.close()
    assert fake.commands == ["LOGOUT"]
    assert fake.closed is True
    client.close()


_FIELD = re.compile(r"[A-Z][A-Z0-9-]{0,63}")


def test_the_fields_the_client_asks_for_are_valid_header_names() -> None:
    for name in yahoo.FIELDS:
        assert _FIELD.fullmatch(name)
    assert yahoo.FIELDS == ("MESSAGE-ID", "REFERENCES", "IN-REPLY-TO", "FROM", "DATE", "SUBJECT")
