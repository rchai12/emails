"""Phase 5a: the IMAP wrapper against a recorder stub standing in for `imapclient.IMAPClient`."""

import os
import ssl
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime

import imapclient
import pytest
from imapclient.datetime_util import FixedOffset
from imapclient.exceptions import IMAPClientError

from mailroom import imap


@pytest.fixture(autouse=True)
def chatham_time() -> Iterator[None]:
    """Run under a non-UTC, non-whole-hour zone, so a local-time slip cannot hide."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "Pacific/Chatham"
    time.tzset()
    try:
        yield
    finally:
        if before is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = before
        time.tzset()


class _Imap:
    def __init__(self) -> None:
        self.debug = 5


class _Recorder:
    """Stands in for `imapclient.IMAPClient`: records every call, scripted replies, one error."""

    def __init__(self, host: str = "", **kwargs: object) -> None:
        self.host = host
        self.init_kwargs = kwargs
        self.calls: list[tuple[str, tuple, dict]] = []
        self.replies: dict[str, object] = {}
        self.error: Exception | None = None
        self.normalise_times = True
        self.normalise_times_when_login_called: bool | None = None
        self._imap = _Imap()

    def _record(self, name: str, args: tuple, kwargs: dict) -> None:
        self.calls.append((name, args, kwargs))
        if self.error is not None:
            failure, self.error = self.error, None
            raise failure

    def select_folder(self, *args: object, **kwargs: object) -> object:
        self._record("select_folder", args, kwargs)
        return self.replies.get("select_folder", {})

    def search(self, *args: object, **kwargs: object) -> object:
        self._record("search", args, kwargs)
        return self.replies.get("search", [])

    def fetch(self, *args: object, **kwargs: object) -> object:
        self._record("fetch", args, kwargs)
        return self.replies.get("fetch", {})

    def login(self, *args: object, **kwargs: object) -> None:
        self.normalise_times_when_login_called = self.normalise_times
        self._record("login", args, kwargs)

    def logout(self, *args: object, **kwargs: object) -> None:
        self._record("logout", args, kwargs)


def _conn(recorder: _Recorder) -> imap.ImapClientConnection:
    return imap.ImapClientConnection("personal", recorder)


def test_the_connection_is_built_with_tls_and_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(imapclient, "IMAPClient", _Recorder)
    conn = imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")
    recorder = conn._client
    assert recorder.init_kwargs["port"] == 993
    assert recorder.init_kwargs["ssl"] is True
    assert recorder.init_kwargs["timeout"] == 30
    assert recorder.init_kwargs["use_uid"] is True
    context = recorder.init_kwargs["ssl_context"]
    assert context.check_hostname is True
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert recorder.calls == [("login", ("someone@example.test", "pw"), {})]


def test_the_inbox_is_opened_read_only() -> None:
    recorder = _Recorder()
    recorder.replies["select_folder"] = {b"UIDVALIDITY": 12, b"UIDNEXT": 40, b"EXISTS": 3}
    conn = _conn(recorder)
    state = conn.examine_inbox()
    assert state == imap.InboxState(uid_validity=12, uid_next=40, exists=3)
    assert recorder.calls == [("select_folder", ("INBOX",), {"readonly": True})]


def test_an_inbox_reply_missing_a_key_is_refused() -> None:
    recorder = _Recorder()
    recorder.replies["select_folder"] = {b"UIDNEXT": 40, b"EXISTS": 3}
    conn = _conn(recorder)
    with pytest.raises(imap.ImapError) as excinfo:
        conn.examine_inbox()
    assert str(excinfo.value) == "imap command failed: personal: examine"


def test_a_search_since_asks_for_whole_days() -> None:
    recorder = _Recorder()
    recorder.replies["search"] = [9, 3, 5]
    conn = _conn(recorder)
    result = conn.search_since(date(2026, 12, 24))
    assert recorder.calls == [("search", (["SINCE", date(2026, 12, 24)],), {})]
    assert result == (3, 5, 9)


def test_a_search_above_a_uid_ignores_the_wildcard_tail() -> None:
    recorder = _Recorder()
    recorder.replies["search"] = [41]
    conn = _conn(recorder)
    assert conn.search_above(41) == ()
    assert recorder.calls == [("search", (["UID", "42:*"],), {})]
    recorder.replies["search"] = [42, 45]
    assert conn.search_above(41) == (42, 45)


def test_headers_are_peeked_with_the_requested_fields() -> None:
    recorder = _Recorder()
    when = datetime(2026, 1, 1, tzinfo=UTC)
    recorder.replies["fetch"] = {
        7: {b"BODY[HEADER.FIELDS (DATE FROM MESSAGE-ID)]": b"Date: x\r\n", b"INTERNALDATE": when},
        9: {b"BODY[HEADER.FIELDS (DATE FROM MESSAGE-ID)]": b"Date: y\r\n", b"INTERNALDATE": when},
    }
    conn = _conn(recorder)
    result = conn.peek_headers((7, 9), ("DATE", "FROM", "MESSAGE-ID"))
    assert recorder.calls == [
        (
            "fetch",
            ([7, 9], ["BODY.PEEK[HEADER.FIELDS (DATE FROM MESSAGE-ID)]", "INTERNALDATE"]),
            {},
        )
    ]
    assert result == (
        imap.PeekedHeaders(uid=7, headers=b"Date: x\r\n", internal_date=when),
        imap.PeekedHeaders(uid=9, headers=b"Date: y\r\n", internal_date=when),
    )


def test_a_uid_the_reply_skips_is_left_out() -> None:
    recorder = _Recorder()
    when = datetime(2026, 1, 1, tzinfo=UTC)
    recorder.replies["fetch"] = {
        7: {b"BODY[HEADER.FIELDS (DATE)]": b"Date: x\r\n", b"INTERNALDATE": when},
    }
    conn = _conn(recorder)
    result = conn.peek_headers((7, 9), ("DATE",))
    assert result == (imap.PeekedHeaders(uid=7, headers=b"Date: x\r\n", internal_date=when),)


def test_a_header_reply_with_an_unexpected_key_is_refused() -> None:
    recorder = _Recorder()
    when = datetime(2026, 1, 1, tzinfo=UTC)
    recorder.replies["fetch"] = {
        7: {b"BODY[HEADER.FIELDS (OTHER)]": b"Date: x\r\n", b"INTERNALDATE": when},
    }
    conn = _conn(recorder)
    with pytest.raises(imap.ImapError) as excinfo:
        conn.peek_headers((7,), ("DATE",))
    assert str(excinfo.value) == "imap command failed: personal: headers"
    assert excinfo.value.__cause__ is None


def test_the_connection_turns_off_time_normalisation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(imapclient, "IMAPClient", _Recorder)
    conn = imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")
    recorder = conn._client
    assert recorder.normalise_times is False
    assert recorder.normalise_times_when_login_called is False


def test_an_internal_date_without_a_zone_is_refused() -> None:
    recorder = _Recorder()
    recorder.replies["fetch"] = {
        7: {b"BODY[HEADER.FIELDS (DATE)]": b"Date: x\r\n", b"INTERNALDATE": datetime(2026, 1, 1)},
    }
    conn = _conn(recorder)
    with pytest.raises(imap.ImapError) as excinfo:
        conn.peek_headers((7,), ("DATE",))
    assert str(excinfo.value) == "imap command failed: personal: headers"


def test_an_internal_date_with_a_zone_becomes_utc() -> None:
    recorder = _Recorder()
    aware = datetime(2026, 11, 20, 13, 36, 4, tzinfo=FixedOffset(120))
    recorder.replies["fetch"] = {
        7: {b"BODY[HEADER.FIELDS (DATE)]": b"Date: x\r\n", b"INTERNALDATE": aware},
    }
    conn = _conn(recorder)
    result = conn.peek_headers((7,), ("DATE",))
    assert result[0].internal_date == datetime(2026, 11, 20, 11, 36, 4, tzinfo=UTC)


def test_an_invalid_header_field_is_refused_before_any_command() -> None:
    recorder = _Recorder()
    conn = _conn(recorder)
    for fields in (("DATE", "FROM: x\r\nAPPEND"), ("date",), ("X" * 65,)):
        with pytest.raises(ValueError) as excinfo:
            conn.peek_headers((7,), fields)
        assert str(excinfo.value) == "invalid header field"
    assert recorder.calls == []


def test_a_body_is_peeked_and_returned_as_bytes() -> None:
    recorder = _Recorder()
    recorder.replies["fetch"] = {7: {b"BODY[]": b"Subject: x\r\n\r\nbody\r\n"}}
    conn = _conn(recorder)
    result = conn.peek_raw(7)
    assert recorder.calls == [("fetch", ([7], ["BODY.PEEK[]"]), {})]
    assert result == b"Subject: x\r\n\r\nbody\r\n"


def test_a_message_the_server_no_longer_has_gives_none() -> None:
    recorder = _Recorder()
    recorder.replies["fetch"] = {}
    conn = _conn(recorder)
    assert conn.peek_raw(7) is None


@pytest.mark.parametrize(
    "exc",
    [
        IMAPClientError("server said: user@real.example BAD"),
        OSError("connect: 10.0.0.1"),
        ssl.SSLError("cert for mail.real.example"),
    ],
    ids=["imapclienterror", "oserror", "sslerror"],
)
def test_a_failure_names_only_the_account_and_the_command(
    exc: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    for label, call in (
        ("examine", lambda conn: conn.examine_inbox()),
        ("search", lambda conn: conn.search_since(date(2026, 12, 24))),
        ("search", lambda conn: conn.search_above(1)),
        ("headers", lambda conn: conn.peek_headers((7,), ("DATE",))),
        ("raw", lambda conn: conn.peek_raw(7)),
    ):
        recorder = _Recorder()
        recorder.error = exc
        conn = _conn(recorder)
        with pytest.raises(imap.ImapError) as excinfo:
            call(conn)
        assert str(excinfo.value) == f"imap command failed: personal: {label}"
        assert excinfo.value.__cause__ is None
        assert excinfo.value.__suppress_context__ is True
        assert str(exc) not in str(excinfo.value)

    login_recorder = _Recorder()
    login_recorder.login = lambda *a, **kw: (_ for _ in ()).throw(exc)  # type: ignore[method-assign]
    monkeypatch.setattr(imapclient, "IMAPClient", lambda *a, **kw: login_recorder)
    with pytest.raises(imap.ImapAuthError) as auth_excinfo:
        imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")
    assert str(auth_excinfo.value) == "imap sign-in failed: personal"
    assert login_recorder.calls == [("logout", (), {})]

    both_fail_recorder = _Recorder()
    both_fail_recorder.login = lambda *a, **kw: (_ for _ in ()).throw(exc)  # type: ignore[method-assign]
    both_fail_recorder.logout = lambda *a, **kw: (_ for _ in ()).throw(exc)  # type: ignore[method-assign]
    monkeypatch.setattr(imapclient, "IMAPClient", lambda *a, **kw: both_fail_recorder)
    with pytest.raises(imap.ImapAuthError) as both_fail_excinfo:
        imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")
    assert str(both_fail_excinfo.value) == "imap sign-in failed: personal"

    def _raise_construct(*args: object, **kwargs: object) -> None:
        raise exc

    monkeypatch.setattr(imapclient, "IMAPClient", _raise_construct)
    with pytest.raises(imap.ImapError) as construct_excinfo:
        imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")
    assert str(construct_excinfo.value) == "imap connection failed: personal"


def test_closing_twice_is_safe() -> None:
    recorder = _Recorder()
    conn = _conn(recorder)
    conn.close()
    assert recorder.calls == [("logout", (), {})]
    conn.close()
    assert recorder.calls == [("logout", (), {})]

    raising = _Recorder()
    raising.logout = lambda *a, **kw: (_ for _ in ()).throw(OSError("gone"))  # type: ignore[method-assign]
    conn2 = _conn(raising)
    assert conn2.close() is None
