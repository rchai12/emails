"""Phase 5c: the pure id, thread and bookmark functions. No connection, no fake, no store."""

from datetime import UTC, datetime

import pytest

from mailroom.record import ID_LIMIT, LINK_LIMIT, Envelope
from mailroom.yahoo import YahooHeaders
from mailroom.yahoo_sync import (
    HASH_PREFIX,
    INBOX_LINK,
    fallback_id,
    message_id,
    read_bookmark,
    thread_id,
    write_bookmark,
)

_WHEN = datetime(2026, 1, 1, tzinfo=UTC)


def headers(
    *,
    message_id: str = "<a1@mail.example.test>",
    references: tuple[str, ...] = (),
    in_reply_to: str = "",
    raw_headers: bytes = b"\r\n",
) -> YahooHeaders:
    return YahooHeaders(
        uid=1,
        message_id=message_id,
        references=references,
        in_reply_to=in_reply_to,
        raw_headers=raw_headers,
        internal_date=_WHEN,
    )


def test_a_message_id_is_used_with_its_angle_brackets_stripped() -> None:
    assert message_id(headers(message_id="<a1@mail.example.test>"), ID_LIMIT) == (
        "a1@mail.example.test"
    )
    assert message_id(headers(message_id="a1@mail.example.test"), ID_LIMIT) == (
        "a1@mail.example.test"
    )


@pytest.mark.parametrize(
    "bad",
    ["", "a 1@mail.example.test", "a\x001@mail.example.test", "a" * 1001],
    ids=["empty", "space", "control-character", "too-long"],
)
def test_an_unusable_message_id_falls_back_to_the_hash(bad: str) -> None:
    found = message_id(headers(message_id=bad, raw_headers=b"Subject: x\r\n\r\n"), ID_LIMIT)
    assert found.startswith(HASH_PREFIX)


def test_the_fallback_hash_is_the_same_for_the_same_headers() -> None:
    first = (
        b"From: a@mail.example.test\r\n"
        b"Date: Thu, 24 Dec 2026 09:00:00 +0000\r\n"
        b"Subject: Hello\r\n\r\n"
    )
    second = (
        b"Date: Thu,\r\n 24 Dec 2026 09:00:00 +0000\r\n"
        b"Subject: Hello\r\n"
        b"From: a@mail.example.test\r\n\r\n"
    )
    assert fallback_id(first) == fallback_id(second)


@pytest.mark.parametrize("field", ["From", "Date", "Subject"], ids=["from", "date", "subject"])
def test_the_fallback_hash_differs_when_a_field_differs(field: str) -> None:
    fields = {
        "From": "a@mail.example.test",
        "Date": "Thu, 24 Dec 2026 09:00:00 +0000",
        "Subject": "Hello",
    }
    base = ("".join(f"{name}: {value}\r\n" for name, value in fields.items()) + "\r\n").encode()
    fields[field] = fields[field] + " changed"
    changed = ("".join(f"{name}: {value}\r\n" for name, value in fields.items()) + "\r\n").encode()
    assert fallback_id(base) != fallback_id(changed)


def test_the_fallback_hash_is_a_usable_id() -> None:
    found = fallback_id(b"\r\n")
    assert len(found) == 71
    assert found.startswith(HASH_PREFIX)
    hex_part = found.removeprefix(HASH_PREFIX)
    assert len(hex_part) == 64
    assert hex_part == hex_part.lower()
    assert all(char in "0123456789abcdef" for char in hex_part)
    assert found.isprintable()
    assert " " not in found


def test_the_thread_is_the_root_of_the_references_chain() -> None:
    root = headers(
        references=(
            "<r1@mail.example.test>",
            "<r2@mail.example.test>",
            "<r3@mail.example.test>",
        )
    )
    assert thread_id(root, "own", ID_LIMIT) == "r1@mail.example.test"


def test_an_unusable_references_entry_is_skipped() -> None:
    root = headers(references=("a 1@mail.example.test", "<r2@mail.example.test>"))
    assert thread_id(root, "own", ID_LIMIT) == "r2@mail.example.test"


def test_in_reply_to_is_used_when_there_are_no_references() -> None:
    root = headers(references=(), in_reply_to="<r0@mail.example.test>")
    assert thread_id(root, "own", ID_LIMIT) == "r0@mail.example.test"


def test_a_message_with_no_chain_threads_on_itself() -> None:
    root = headers(references=(), in_reply_to="")
    assert thread_id(root, "own", ID_LIMIT) == "own"


@pytest.mark.parametrize(
    "bad",
    ["", "nonsense", "12", "12:", ":5", "a:5", "12:x"],
    ids=["empty", "nonsense", "no-colon", "no-last", "no-validity", "bad-validity", "bad-last"],
)
def test_a_bookmark_that_does_not_parse_is_rejected(bad: str) -> None:
    assert read_bookmark(bad) is None


def test_a_bookmark_round_trips() -> None:
    assert read_bookmark(write_bookmark(9, 41)) == (9, 41)
    assert write_bookmark(9, 41) == "9:41"


def test_the_inbox_link_satisfies_the_envelope_rules() -> None:
    assert INBOX_LINK.startswith("https://")
    assert len(INBOX_LINK) <= LINK_LIMIT
    assert INBOX_LINK.isprintable()
    assert " " not in INBOX_LINK
    Envelope(
        provider="yahoo",
        message_id="personal/m1",
        thread_id="personal/m1",
        received_at=_WHEN,
        link=INBOX_LINK,
    )
