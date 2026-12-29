"""The Yahoo mailbox over the read-only IMAP seam: the app password, the inbox, headers and
bodies."""

import email
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from mailroom import imap, keychain
from mailroom.record import ACCOUNT_PATTERN

HOST = "imap.mail.yahoo.com"
FIELDS: tuple[str, ...] = ("MESSAGE-ID", "REFERENCES", "IN-REPLY-TO", "FROM", "DATE", "SUBJECT")

ACCOUNT_MESSAGE = "invalid account name"
SIGN_IN_NEEDED = "yahoo sign-in needed"
UNAVAILABLE = "yahoo unavailable"

_ACCOUNT = re.compile(ACCOUNT_PATTERN)


class YahooError(Exception):
    pass


class YahooAuthError(YahooError):
    def __init__(self, account: str) -> None:
        super().__init__(f"{SIGN_IN_NEEDED}: {account}")


class YahooUnavailable(YahooError):
    def __init__(self, account: str, detail: str) -> None:
        super().__init__(f"{UNAVAILABLE}: {account} ({detail})")


@dataclass(frozen=True)
class YahooHeaders:
    uid: int
    message_id: str
    references: tuple[str, ...]
    in_reply_to: str
    raw_headers: bytes
    internal_date: datetime


def _one(parsed: email.message.Message, name: str) -> str:
    return " ".join(str(parsed.get(name, "")).split())


def read_headers(peeked: imap.PeekedHeaders) -> YahooHeaders:
    parsed = email.message_from_bytes(peeked.headers)
    return YahooHeaders(
        uid=peeked.uid,
        message_id=_one(parsed, "Message-ID"),
        references=tuple(_one(parsed, "References").split()),
        in_reply_to=_one(parsed, "In-Reply-To"),
        raw_headers=peeked.headers,
        internal_date=peeked.internal_date,
    )


def _check(account: str) -> None:
    if _ACCOUNT.fullmatch(account) is None:
        raise ValueError(ACCOUNT_MESSAGE)


class YahooClient:
    def __init__(self, account: str, connection: imap.ImapConnection) -> None:
        _check(account)
        self._account = account
        self._connection = connection

    @property
    def account(self) -> str:
        return self._account

    def inbox(self) -> imap.InboxState:
        try:
            return self._connection.examine_inbox()
        except imap.ImapError:
            raise YahooUnavailable(self._account, "inbox") from None

    def search_since(self, day: date) -> tuple[int, ...]:
        try:
            return self._connection.search_since(day)
        except imap.ImapError:
            raise YahooUnavailable(self._account, "search") from None

    def search_above(self, uid: int) -> tuple[int, ...]:
        try:
            return self._connection.search_above(uid)
        except imap.ImapError:
            raise YahooUnavailable(self._account, "search") from None

    def headers(self, uids: Sequence[int]) -> tuple[YahooHeaders, ...]:
        try:
            reply = self._connection.peek_headers(uids, FIELDS)
        except (imap.ImapError, KeyError):
            raise YahooUnavailable(self._account, "headers") from None
        return tuple(read_headers(peeked) for peeked in reply)

    def raw(self, uid: int) -> bytes | None:
        try:
            return self._connection.peek_raw(uid)
        except imap.ImapError:
            raise YahooUnavailable(self._account, "raw") from None

    def close(self) -> None:
        self._connection.close()


def open_yahoo(account: str) -> YahooClient:
    _check(account)
    try:
        address = keychain.get_secret(f"yahoo.{account}.address")
        password = keychain.get_secret(f"yahoo.{account}.app-password")
    except keychain.SecretMissing:
        raise YahooAuthError(account) from None
    try:
        connection = imap.open_connection(account, HOST, address, password)
    except imap.ImapAuthError:
        raise YahooAuthError(account) from None
    except imap.ImapError:
        raise YahooUnavailable(account, "connect") from None
    return YahooClient(account, connection)
