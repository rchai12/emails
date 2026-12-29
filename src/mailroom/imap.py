"""A read-only IMAP session: EXAMINE the inbox, search by UID, peek without marking mail read.

`open_connection` also turns off two IMAPClient defaults that are unsafe here: time normalisation,
which would convert each INTERNALDATE to this machine's local zone and drop the original offset, and
imaplib's debug channel, which hands every response line -- whole message bodies -- to the logging
system. See `docs/specs/phase-05a-read-only-imap-seam.md` §5.
"""

import logging
import re
import ssl
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Protocol

import imapclient
from imapclient.exceptions import IMAPClientError

PORT = 993
TIMEOUT = 30
INBOX = "INBOX"
LOG_CHANNEL = "imapclient.imaplib"

SIGN_IN_FAILED = "imap sign-in failed"
CONNECTION_FAILED = "imap connection failed"
COMMAND_FAILED = "imap command failed"
FIELD_MESSAGE = "invalid header field"

_FIELD = re.compile(r"[A-Z][A-Z0-9-]{0,63}")
_FAILURES = (IMAPClientError, OSError, ssl.SSLError)


class ImapError(Exception):
    pass


class ImapAuthError(ImapError):
    pass


@dataclass(frozen=True)
class InboxState:
    uid_validity: int
    uid_next: int
    exists: int


@dataclass(frozen=True)
class PeekedHeaders:
    uid: int
    headers: bytes
    internal_date: datetime


class ImapConnection(Protocol):
    def examine_inbox(self) -> InboxState: ...
    def search_since(self, day: date) -> tuple[int, ...]: ...
    def search_above(self, uid: int) -> tuple[int, ...]: ...
    def peek_headers(
        self, uids: Sequence[int], fields: Sequence[str]
    ) -> tuple[PeekedHeaders, ...]: ...
    def peek_raw(self, uid: int) -> bytes | None: ...
    def close(self) -> None: ...


def _item(fields: Sequence[str]) -> str:
    for field in fields:
        if not _FIELD.fullmatch(field):
            raise ValueError(FIELD_MESSAGE)
    return f"BODY.PEEK[HEADER.FIELDS ({' '.join(fields)})]"


def _to_utc(found: datetime, account: str) -> datetime:
    if found.tzinfo is None:
        raise ImapError(f"{COMMAND_FAILED}: {account}: headers") from None
    return found.astimezone(UTC)


class ImapClientConnection:
    def __init__(self, account: str, client: Any) -> None:
        self._account = account
        self._client = client
        self._closed = False

    def examine_inbox(self) -> InboxState:
        try:
            reply = self._client.select_folder(INBOX, readonly=True)
            return InboxState(
                uid_validity=int(reply[b"UIDVALIDITY"]),
                uid_next=int(reply[b"UIDNEXT"]),
                exists=int(reply[b"EXISTS"]),
            )
        except (*_FAILURES, KeyError):
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: examine") from None

    def search_since(self, day: date) -> tuple[int, ...]:
        try:
            reply = self._client.search(["SINCE", day])
        except _FAILURES:
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: search") from None
        return tuple(sorted(int(uid) for uid in reply))

    def search_above(self, uid: int) -> tuple[int, ...]:
        try:
            reply = self._client.search(["UID", f"{uid + 1}:*"])
        except _FAILURES:
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: search") from None
        return tuple(sorted(found for found in (int(uid_str) for uid_str in reply) if found > uid))

    def peek_headers(self, uids: Sequence[int], fields: Sequence[str]) -> tuple[PeekedHeaders, ...]:
        item = _item(fields)
        headers_key = f"BODY[HEADER.FIELDS ({' '.join(fields)})]".encode()
        try:
            reply = self._client.fetch(list(uids), [item, "INTERNALDATE"])
        except _FAILURES:
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: headers") from None
        try:
            return tuple(
                PeekedHeaders(
                    uid=uid,
                    headers=reply[uid][headers_key],
                    internal_date=_to_utc(reply[uid][b"INTERNALDATE"], self._account),
                )
                for uid in uids
                if uid in reply
            )
        except KeyError:
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: headers") from None

    def peek_raw(self, uid: int) -> bytes | None:
        try:
            reply = self._client.fetch([uid], ["BODY.PEEK[]"])
        except _FAILURES:
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: raw") from None
        if uid not in reply:
            return None
        return reply[uid][b"BODY[]"]

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._client.logout()
        except _FAILURES:
            pass


def _quiet(client: Any) -> None:
    client._imap.debug = 0
    channel = logging.getLogger(LOG_CHANNEL)
    channel.propagate = False
    if not channel.handlers:
        channel.addHandler(logging.NullHandler())


def open_connection(
    account: str, host: str, user: str, password: str, *, port: int = PORT, timeout: int = TIMEOUT
) -> ImapClientConnection:
    try:
        client = imapclient.IMAPClient(
            host,
            port=port,
            ssl=True,
            ssl_context=ssl.create_default_context(),
            timeout=timeout,
            use_uid=True,
        )
    except _FAILURES:
        raise ImapError(f"{CONNECTION_FAILED}: {account}") from None
    client.normalise_times = False
    _quiet(client)
    try:
        client.login(user, password)
    except _FAILURES:
        try:
            client.logout()
        except _FAILURES:
            pass
        raise ImapAuthError(f"{SIGN_IN_FAILED}: {account}") from None
    return ImapClientConnection(account, client)
