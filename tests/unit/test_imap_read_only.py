"""Phase 5a: the structural and fake proofs that the IMAP seam cannot write to a mailbox."""

import ast
import logging
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import imapclient
import pytest

from mailroom import imap
from tests.fakes import FakeImap

_WRITE_NAMES = [
    "add_flags",
    "remove_flags",
    "set_flags",
    "copy",
    "move",
    "append",
    "delete_messages",
    "expunge",
    "store",
    "create_folder",
    "delete_folder",
    "rename_folder",
    "select_folder",
    "fetch",
    "search",
    "idle",
]


def test_the_seam_exposes_only_read_methods() -> None:
    conn = imap.ImapClientConnection("personal", object())
    public = {
        name for name in dir(conn) if not name.startswith("_") and callable(getattr(conn, name))
    }
    assert public == {
        "examine_inbox",
        "search_since",
        "search_above",
        "peek_headers",
        "peek_raw",
        "close",
    }


@pytest.mark.parametrize("name", _WRITE_NAMES)
def test_no_write_command_exists_on_the_connection(name: str) -> None:
    conn = imap.ImapClientConnection("personal", object())
    assert hasattr(conn, name) is False


def test_the_imapclient_instance_stays_private() -> None:
    stub = object()
    conn = imap.ImapClientConnection("personal", stub)
    assert "_client" in vars(conn)
    for name in dir(conn):
        if name.startswith("_"):
            continue
        assert getattr(conn, name) is not stub


@pytest.mark.parametrize("name", _WRITE_NAMES)
def test_the_fake_refuses_every_write_command(name: str) -> None:
    fake = FakeImap()
    with pytest.raises(AssertionError) as excinfo:
        getattr(fake, name)
    assert str(excinfo.value) == f"mail is read-only: {name}"
    assert fake.commands == []


def test_the_fake_records_every_command_literally() -> None:
    fake = FakeImap(uid_validity=7)
    when = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
    fake.add_message(7, b"Date: x\r\n\r\nbody\r\n", internal_date=when)
    fake.add_message(9, b"Date: y\r\n\r\nbody2\r\n", internal_date=when)
    before_messages = dict(fake.messages)
    before_dates = dict(fake.internal_dates)

    fake.examine_inbox()
    fake.search_since(date(2026, 12, 24))
    fake.search_above(41)
    fake.peek_headers((7, 9), ("DATE", "FROM"))
    fake.peek_raw(7)
    fake.close()

    assert fake.commands == [
        "EXAMINE INBOX",
        "UID SEARCH SINCE 24-Dec-2026",
        "UID SEARCH UID 42:*",
        "UID FETCH 7,9 BODY.PEEK[HEADER.FIELDS (DATE FROM)] INTERNALDATE",
        "UID FETCH 7 BODY.PEEK[]",
        "LOGOUT",
    ]
    assert fake.messages == before_messages
    assert fake.internal_dates == before_dates


class _Client:
    def __init__(self) -> None:
        self._imap = SimpleNamespace(debug=5)
        self.normalise_times = True

    def login(self, user: str, password: str) -> None:
        pass

    def logout(self) -> None:
        pass


class _Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def test_the_imaplib_debug_channel_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _Client()
    monkeypatch.setattr(imapclient, "IMAPClient", lambda *a, **kw: client)
    imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")
    assert client._imap.debug == 0


def test_the_imapclient_imaplib_log_emits_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _Client()
    monkeypatch.setattr(imapclient, "IMAPClient", lambda *a, **kw: client)
    imap.open_connection("personal", "imap.example.test", "someone@example.test", "pw")

    channel = logging.getLogger(imap.LOG_CHANNEL)
    assert channel.propagate is False
    assert any(isinstance(handler, logging.NullHandler) for handler in channel.handlers)

    connection_logger = logging.getLogger("imapclient")
    assert connection_logger.level == logging.NOTSET
    assert connection_logger.propagate is True

    root = logging.getLogger()
    previous_handlers = root.handlers[:]
    previous_level = root.level
    try:
        root.handlers = []
        logging.basicConfig(level=logging.DEBUG)
        collector = _Collector()
        root.addHandler(collector)
        channel.debug("synthetic body text")
        assert collector.records == []
    finally:
        root.handlers = previous_handlers
        root.level = previous_level


class _FetchStub:
    def __init__(self, internal_date: object) -> None:
        self._internal_date = internal_date

    def fetch(self, uids: object, data: object) -> dict:
        uid = uids[0]
        return {
            uid: {
                b"BODY[HEADER.FIELDS (DATE)]": b"Date: x\r\n",
                b"INTERNALDATE": self._internal_date,
            }
        }


@pytest.mark.parametrize(
    "offset_minutes",
    [120, -480, 765, 0],
    ids=["+02:00", "-08:00", "+12:45", "+00:00"],
)
def test_an_internal_date_becomes_the_same_instant_in_utc(offset_minutes: int) -> None:
    aware = datetime(2026, 11, 20, 13, 36, 4, tzinfo=timezone(timedelta(minutes=offset_minutes)))
    conn = imap.ImapClientConnection("personal", _FetchStub(aware))
    result = conn.peek_headers((1,), ("DATE",))
    assert result[0].internal_date == aware.astimezone(UTC)

    naive_conn = imap.ImapClientConnection(
        "personal", _FetchStub(datetime(2026, 11, 20, 13, 36, 4))
    )
    with pytest.raises(imap.ImapError) as excinfo:
        naive_conn.peek_headers((1,), ("DATE",))
    assert str(excinfo.value) == "imap command failed: personal: headers"


def test_the_yahoo_fake_imports_nothing_from_mailroom() -> None:
    path = Path(__file__).resolve().parents[1] / "fakes" / "yahoo.py"
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("mailroom")
        elif isinstance(node, ast.ImportFrom):
            assert node.module is None or not node.module.startswith("mailroom")
