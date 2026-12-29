"""Yahoo's sync round: ids from Message-ID, threads from References, a UIDVALIDITY bookmark."""

import email
import hashlib
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Literal

from mailroom import mail_sync
from mailroom.mail_sync import Fetched, Page, SyncResult
from mailroom.record import ID_LIMIT
from mailroom.store import Store
from mailroom.yahoo import YahooClient, YahooHeaders

INBOX_LINK = "https://mail.yahoo.com/"
HASH_PREFIX = "sha256-"
SEARCH_SLACK = timedelta(days=1)


def _one(parsed: email.message.Message, name: str) -> str:
    return " ".join(str(parsed.get(name, "")).split())


def _usable(value: str, limit: int) -> bool:
    return 0 < len(value) <= limit and value.isprintable() and " " not in value


def _bare(value: str) -> str:
    inner = value[1:-1].strip() if value.startswith("<") and value.endswith(">") else value
    return inner


def fallback_id(raw_headers: bytes) -> str:
    parsed = email.message_from_bytes(raw_headers)
    material = "\n".join((_one(parsed, "From"), _one(parsed, "Date"), _one(parsed, "Subject")))
    return HASH_PREFIX + hashlib.sha256(material.encode()).hexdigest()


def message_id(headers: YahooHeaders, limit: int) -> str:
    found = _bare(headers.message_id)
    if _usable(found, limit):
        return found
    return fallback_id(headers.raw_headers)


def thread_id(headers: YahooHeaders, own: str, limit: int) -> str:
    for candidate in (*headers.references, headers.in_reply_to):
        bare = _bare(candidate)
        if _usable(bare, limit):
            return bare
    return own


def read_bookmark(bookmark: str) -> tuple[int, int] | None:
    validity, sep, last = bookmark.partition(":")
    if not sep or not validity.isdigit() or not last.isdigit():
        return None
    return (int(validity), int(last))


def write_bookmark(uid_validity: int, last_uid: int) -> str:
    return f"{uid_validity}:{last_uid}"


class _Yahoo:
    provider = "yahoo"
    resumed: Literal["history", "delta", "uid"] = "uid"

    def __init__(self, client: YahooClient) -> None:
        self._client = client
        self.account = client.account
        self._limit = ID_LIMIT - len(client.account) - 1
        self._validity = 0
        self._uid_next = 1
        self._uids: dict[str, int] = {}
        self._dates: dict[str, datetime] = {}
        self._threads: dict[str, str] = {}

    def begin(self) -> None:
        state = self._client.inbox()
        self._validity = state.uid_validity
        self._uid_next = state.uid_next
        self._uids = {}
        self._dates = {}
        self._threads = {}

    def start(self, after: datetime) -> Page:
        uids = self._client.search_since((after - SEARCH_SLACK).date())
        return self._page(uids, after, self._uid_next - 1)

    def resume(self, bookmark: str) -> Page | None:
        found = read_bookmark(bookmark)
        if found is None or found[0] != self._validity:
            return None
        return self._page(self._client.search_above(found[1]), None, found[1])

    def _page(self, uids: Sequence[int], after: datetime | None, floor: int) -> Page:
        ids: list[str] = []
        if uids:
            for headers in self._client.headers(uids):
                if after is not None and headers.internal_date < after:
                    continue
                found = message_id(headers, self._limit)
                if found in self._uids:
                    continue
                self._uids[found] = headers.uid
                self._dates[found] = headers.internal_date
                self._threads[found] = thread_id(headers, found, self._limit)
                ids.append(found)
        return Page(tuple(ids), write_bookmark(self._validity, max(uids) if uids else floor))

    def fetch(self, message_id: str) -> Fetched | None:
        uid = self._uids.get(message_id)
        if uid is None:
            return None
        raw = self._client.raw(uid)
        if raw is None:
            return None
        return Fetched(raw, self._threads[message_id], self._dates[message_id], INBOX_LINK)


def sync_yahoo(client: YahooClient, store: Store) -> SyncResult:
    return mail_sync.run_round(_Yahoo(client), store)
