"""An in-memory IMAP mailbox. Read-only; every other attribute fails. No mailroom import."""

import email
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime


@dataclass(frozen=True)
class FakeInboxState:
    uid_validity: int
    uid_next: int
    exists: int


@dataclass(frozen=True)
class FakeHeaders:
    uid: int
    headers: bytes
    internal_date: datetime


def _header_bytes(raw: bytes, fields: Sequence[str]) -> bytes:
    parsed = email.message_from_bytes(raw)
    lines = [f"{field}: {parsed.get(field)}\r\n".encode() for field in fields if parsed.get(field)]
    lines.append(b"\r\n")
    return b"".join(lines)


class FakeImap:
    def __init__(self, *, uid_validity: int = 1) -> None:
        self.uid_validity = uid_validity
        self.messages: dict[int, bytes] = {}
        self.internal_dates: dict[int, datetime] = {}
        self.commands: list[str] = []
        self.closed = False
        self.error: Exception | None = None

    def _maybe_fail(self) -> None:
        if self.error is not None:
            raise self.error

    def add_message(self, uid: int, raw: bytes, *, internal_date: datetime) -> None:
        if internal_date.tzinfo is None:
            raise AssertionError("internal_date needs a zone")
        self.messages[uid] = raw
        self.internal_dates[uid] = internal_date

    def set_uid_validity(self, value: int) -> None:
        self.uid_validity = value

    def examine_inbox(self) -> FakeInboxState:
        self._maybe_fail()
        self.commands.append("EXAMINE INBOX")
        return FakeInboxState(
            uid_validity=self.uid_validity,
            uid_next=(max(self.messages) + 1) if self.messages else 1,
            exists=len(self.messages),
        )

    def search_since(self, day: date) -> tuple[int, ...]:
        self._maybe_fail()
        self.commands.append(f"UID SEARCH SINCE {day.strftime('%d-%b-%Y')}")
        return tuple(sorted(uid for uid, when in self.internal_dates.items() if when.date() >= day))

    def search_above(self, uid: int) -> tuple[int, ...]:
        self._maybe_fail()
        self.commands.append(f"UID SEARCH UID {uid + 1}:*")
        return tuple(sorted(found for found in self.messages if found > uid))

    def peek_headers(self, uids: Sequence[int], fields: Sequence[str]) -> tuple[FakeHeaders, ...]:
        self._maybe_fail()
        item = f"BODY.PEEK[HEADER.FIELDS ({' '.join(fields)})]"
        assert ".PEEK[" in item
        self.commands.append(f"UID FETCH {','.join(str(uid) for uid in uids)} {item} INTERNALDATE")
        results = []
        for uid in uids:
            if uid not in self.messages:
                continue
            headers = _header_bytes(self.messages[uid], fields)
            results.append(
                FakeHeaders(
                    uid=uid, headers=headers, internal_date=self.internal_dates[uid].astimezone(UTC)
                )
            )
        return tuple(results)

    def peek_raw(self, uid: int) -> bytes | None:
        self._maybe_fail()
        item = "BODY.PEEK[]"
        assert ".PEEK[" in item
        self.commands.append(f"UID FETCH {uid} {item}")
        return self.messages.get(uid)

    def close(self) -> None:
        self._maybe_fail()
        self.commands.append("LOGOUT")
        self.closed = True

    def __getattr__(self, name: str) -> object:
        if name.startswith("_"):
            raise AttributeError(name)
        raise AssertionError(f"mail is read-only: {name}")
