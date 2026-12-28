"""Phase 5a: the literal wire bytes a real `IMAPClient` session sends, over a loopback socket."""

import os
import socket
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime

import imapclient
import pytest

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


class _Server:
    """A minimal IMAP server on 127.0.0.1: one connection, enough replies for one session."""

    _HEADERS = b"Date: Fri, 20 Nov 2026 13:36:04 +0200\r\nFrom: sender@example.test\r\n\r\n"
    _BODY = b"Subject: synthetic\r\n\r\nsynthetic body\r\n"

    def __init__(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen(1)
        self.port = self._socket.getsockname()[1]
        self.lines: list[str] = []
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def join(self) -> None:
        self._thread.join(timeout=5)
        self._socket.close()

    def _run(self) -> None:
        conn, _ = self._socket.accept()
        try:
            conn.sendall(b"* OK synthetic IMAP ready\r\n")
            buf = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                buf += chunk
                while b"\r\n" in buf:
                    line, buf = buf.split(b"\r\n", 1)
                    text = line.decode("ascii", errors="replace")
                    self.lines.append(text)
                    if self._handle(conn, text):
                        return
        finally:
            conn.close()

    def _handle(self, conn: socket.socket, line: str) -> bool:
        tag, _, rest = line.partition(" ")
        upper = rest.upper()
        if "CAPABILITY" in upper:
            conn.sendall(b"* CAPABILITY IMAP4rev1\r\n")
            conn.sendall(f"{tag} OK CAPABILITY completed\r\n".encode())
        elif "LOGIN" in upper:
            conn.sendall(f"{tag} OK LOGIN completed\r\n".encode())
        elif "EXAMINE" in upper or "SELECT" in upper:
            conn.sendall(b"* 3 EXISTS\r\n* OK [UIDVALIDITY 42] ok\r\n* OK [UIDNEXT 99] ok\r\n")
            conn.sendall(f"{tag} OK [READ-ONLY] EXAMINE completed\r\n".encode())
        elif "SEARCH" in upper:
            conn.sendall(b"* SEARCH 1\r\n" + f"{tag} OK SEARCH completed\r\n".encode())
        elif "HEADER.FIELDS" in upper:
            tail = b' INTERNALDATE "20-Nov-2026 13:36:04 +0200")\r\n'
            conn.sendall(
                b"* 1 FETCH (UID 1 BODY[HEADER.FIELDS (DATE FROM)] {%d}\r\n%s"
                % (len(self._HEADERS), self._HEADERS)
                + tail
            )
            conn.sendall(f"{tag} OK FETCH completed\r\n".encode())
        elif "FETCH" in upper:
            conn.sendall(b"* 1 FETCH (UID 1 BODY[] {%d}\r\n%s)\r\n" % (len(self._BODY), self._BODY))
            conn.sendall(f"{tag} OK FETCH completed\r\n".encode())
        elif "LOGOUT" in upper:
            conn.sendall(b"* BYE logging out\r\n" + f"{tag} OK LOGOUT completed\r\n".encode())
            return True
        else:
            conn.sendall(f"{tag} OK done\r\n".encode())
        return False


def test_examine_and_peek_are_what_reach_the_server() -> None:
    server = _Server()
    server.start()
    client = imapclient.IMAPClient(
        "127.0.0.1", port=server.port, ssl=False, use_uid=True, timeout=5
    )
    client.normalise_times = False
    imap._quiet(client)
    conn = imap.ImapClientConnection("personal", client)
    try:
        client.login("someone@example.test", "pw")
        conn.examine_inbox()
        conn.search_above(0)
        headers = conn.peek_headers((1,), ("DATE", "FROM"))
        conn.peek_raw(1)
    finally:
        conn.close()
        server.join()

    lines = server.lines
    # imapclient quotes the folder name, so the wire form is `EXAMINE "INBOX"`, not `EXAMINE INBOX`.
    assert any("EXAMINE" in line and '"INBOX"' in line for line in lines)
    assert any("BODY.PEEK[HEADER.FIELDS (DATE FROM)]" in line for line in lines)
    assert any("BODY.PEEK[]" in line for line in lines)
    assert not any("SELECT " in line for line in lines)
    for forbidden in (" STORE", " COPY", " MOVE", "EXPUNGE", "APPEND"):
        assert not any(forbidden in line for line in lines)
    transcript = "\n".join(lines)
    assert "BODY[" not in transcript.replace("BODY.PEEK[", "")

    assert headers == (
        imap.PeekedHeaders(
            uid=1,
            headers=b"Date: Fri, 20 Nov 2026 13:36:04 +0200\r\nFrom: sender@example.test\r\n\r\n",
            internal_date=datetime(2026, 11, 20, 11, 36, 4, tzinfo=UTC),
        ),
    )
