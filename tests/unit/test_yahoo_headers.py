"""Phase 5b: `read_headers` as a pure function. No connection, no fake, no clock."""

import dataclasses
from datetime import UTC, datetime

import pytest

from mailroom import imap, yahoo

_WHEN = datetime(2026, 1, 1, tzinfo=UTC)


def test_the_ids_are_read_from_the_header_block() -> None:
    raw = (
        b"Message-ID: <a1@mail.example.test>\r\n"
        b"References: <a-1@mail.example.test> <a0@mail.example.test>\r\n"
        b"In-Reply-To: <a0@mail.example.test>\r\n"
        b"\r\n"
    )
    peeked = imap.PeekedHeaders(uid=1, headers=raw, internal_date=_WHEN)
    result = yahoo.read_headers(peeked)
    assert result.message_id == "<a1@mail.example.test>"
    assert result.in_reply_to == "<a0@mail.example.test>"
    assert result.references == ("<a-1@mail.example.test>", "<a0@mail.example.test>")


def test_a_folded_header_is_collapsed_to_one_line() -> None:
    folded = (
        b"References: <a-2@mail.example.test>\r\n"
        b"\t<a-1@mail.example.test>\r\n"
        b" <a0@mail.example.test>\r\n"
        b"Message-ID: <a1@mail.example\r\n"
        b" .test>\r\n"
        b"\r\n"
    )
    unfolded = (
        b"References: <a-2@mail.example.test> <a-1@mail.example.test> <a0@mail.example.test>\r\n"
        b"\r\n"
    )
    folded_result = yahoo.read_headers(
        imap.PeekedHeaders(uid=2, headers=folded, internal_date=_WHEN)
    )
    unfolded_result = yahoo.read_headers(
        imap.PeekedHeaders(uid=2, headers=unfolded, internal_date=_WHEN)
    )
    assert folded_result.references == unfolded_result.references
    assert "\r" not in folded_result.message_id
    assert "\n" not in folded_result.message_id
    assert "  " not in folded_result.message_id


@pytest.mark.parametrize(
    "raw_references,expected",
    [
        (b"", ()),
        (b"<a1@mail.example.test>", ("<a1@mail.example.test>",)),
        (
            b"<a1@mail.example.test> <a2@mail.example.test> <a3@mail.example.test>",
            ("<a1@mail.example.test>", "<a2@mail.example.test>", "<a3@mail.example.test>"),
        ),
        (
            b"<a1@mail.example.test>\r\n <a2@mail.example.test>\r\n <a3@mail.example.test>",
            ("<a1@mail.example.test>", "<a2@mail.example.test>", "<a3@mail.example.test>"),
        ),
    ],
    ids=["none", "one", "three", "folded-three"],
)
def test_references_are_split_into_ids(raw_references: bytes, expected: tuple[str, ...]) -> None:
    headers = (b"References: " + raw_references + b"\r\n\r\n") if raw_references else b"\r\n"
    peeked = imap.PeekedHeaders(uid=3, headers=headers, internal_date=_WHEN)
    result = yahoo.read_headers(peeked)
    assert result.references == expected


@pytest.mark.parametrize("missing", ["Message-ID", "In-Reply-To", "References"])
def test_a_missing_header_reads_as_empty(missing: str) -> None:
    fields = {
        "Message-ID": b"Message-ID: <a1@mail.example.test>\r\n",
        "In-Reply-To": b"In-Reply-To: <a0@mail.example.test>\r\n",
        "References": b"References: <a0@mail.example.test>\r\n",
    }
    del fields[missing]
    headers = b"".join(fields.values()) + b"\r\n"
    peeked = imap.PeekedHeaders(uid=4, headers=headers, internal_date=_WHEN)
    result = yahoo.read_headers(peeked)
    if missing == "References":
        assert result.references == ()
    elif missing == "Message-ID":
        assert result.message_id == ""
    else:
        assert result.in_reply_to == ""


def test_a_block_that_is_not_headers_at_all_reads_as_empty() -> None:
    garbage = b"\xff\xfe not a header block at all\r\n\r\n"
    peeked = imap.PeekedHeaders(uid=5, headers=garbage, internal_date=_WHEN)
    result = yahoo.read_headers(peeked)
    assert result.message_id == ""
    assert result.in_reply_to == ""
    assert result.references == ()
    assert result.raw_headers == garbage


def test_nothing_is_decoded_or_cleaned() -> None:
    headers = (
        b"Subject: =?UTF-8?B?SGVsbG8=?=\r\n"
        b"From: Person Name <someone@yahoo.invalid>\r\n"
        b"Message-ID: <a1@mail.example.test>\r\n"
        b"\r\n"
    )
    peeked = imap.PeekedHeaders(uid=6, headers=headers, internal_date=_WHEN)
    result = yahoo.read_headers(peeked)
    assert result.raw_headers == headers
    names = {field.name for field in dataclasses.fields(result)}
    assert "subject" not in names
    assert "sender" not in names
    assert "sent_at" not in names


def test_the_raw_block_is_carried_unchanged() -> None:
    headers = b"Message-ID: <a1@mail.example.test>\r\n\r\n"
    peeked = imap.PeekedHeaders(uid=7, headers=headers, internal_date=_WHEN)
    result = yahoo.read_headers(peeked)
    assert result.raw_headers is peeked.headers


def test_the_uid_and_internal_date_are_carried_unchanged() -> None:
    when = datetime(2026, 11, 20, 13, 36, 4, tzinfo=UTC)
    peeked = imap.PeekedHeaders(uid=42, headers=b"\r\n", internal_date=when)
    result = yahoo.read_headers(peeked)
    assert result.uid == 42
    assert result.internal_date == when
    assert result.internal_date.utcoffset().total_seconds() == 0
