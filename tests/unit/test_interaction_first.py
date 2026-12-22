from dataclasses import replace
from datetime import UTC, datetime

from mailroom import discord_layout as L
from mailroom import interaction_first as F
from mailroom.extractor import Extraction
from mailroom.record import Record
from mailroom.store import Verdict

RECORD = Record(
    provider="gmail",
    message_id="m1",
    thread_id="t1",
    received_at=datetime(2026, 11, 10, 8, 0, tzinfo=UTC),
    link="https://mail.google.com/mail/?authuser=owner@example.test#all/m1",
    sender="billing@example.test",
    sender_name="Billing Team",
    subject="Your November bill is " + "very " * 20 + "long",
    sent_at=None,
    body_text="Pay the bill.",
    list_unsubscribe=False,
    authentication_results=(),
)
EXTRACTION = Extraction(
    summary="Billing says a bill is due.",
    actionable=True,
    urgent=False,
    title="Pay the bill",
    deadline=None,
    suspicious=False,
    suspicion_reason="",
    confidence="high",
)
VERDICT = Verdict(
    outcome="extracted",
    trusted=False,
    verified=True,
    bulk=False,
    notify=True,
    extraction=EXTRACTION,
)
UNREAD_VERDICT = Verdict(
    outcome="rejected", trusted=False, verified=True, bulk=False, notify=True, reason="timeout"
)
EMPTY_TITLE_VERDICT = Verdict(
    outcome="extracted",
    trusted=False,
    verified=True,
    bulk=False,
    notify=True,
    extraction=Extraction(
        summary="x",
        actionable=True,
        urgent=False,
        title="",
        deadline=None,
        suspicious=False,
        suspicion_reason="",
        confidence="high",
    ),
)


def test_a_proposed_title_falls_back_to_the_subject() -> None:
    assert F.proposed(UNREAD_VERDICT) == ""
    assert F.proposed(EMPTY_TITLE_VERDICT) == ""
    assert F.proposed(VERDICT) == "Pay the bill"
    assert F.offer_title(RECORD, VERDICT) == "Pay the bill"
    assert F.offer_title(RECORD, UNREAD_VERDICT) == RECORD.subject[: L.FORM_TITLE_LIMIT]
    assert len(F.offer_title(RECORD, UNREAD_VERDICT)) == L.FORM_TITLE_LIMIT


def test_an_accepted_title_refuses_empty_overlong_and_control_characters() -> None:
    assert F.accepted_title("") is None
    assert F.accepted_title("P" * 101) is None
    assert F.accepted_title("Pay\nnow") is None
    assert F.accepted_title("P" * L.FORM_TITLE_LIMIT) == "P" * L.FORM_TITLE_LIMIT
    assert F.accepted_title("Pay the bill") == "Pay the bill"


def test_a_missing_form_field_reads_as_empty() -> None:
    data = {"components": [{"component": {"custom_id": "other", "value": "x"}}]}
    assert F.field_value(data, "title") == ""
    data = {"components": [{"component": {"custom_id": "title", "value": "  hi  "}}]}
    assert F.field_value(data, "title") == "hi"


def test_the_title_form_prefills_and_carries_our_custom_id() -> None:
    modal = F.title_form(RECORD, VERDICT, "item-1")
    assert modal["data"]["custom_id"] == f"{L.PREFIX}:{L.FORM_ACTION}:item-1"
    field = modal["data"]["components"][0]["component"]
    assert field["value"] == "Pay the bill"

    empty_modal = F.title_form(RECORD, UNREAD_VERDICT, "item-1")
    empty_field = empty_modal["data"]["components"][0]["component"]
    assert empty_field["value"] == RECORD.subject[: L.FORM_TITLE_LIMIT]

    no_subject_record = replace(RECORD, subject="")
    no_prefill_modal = F.title_form(no_subject_record, UNREAD_VERDICT, "item-1")
    no_prefill_field = no_prefill_modal["data"]["components"][0]["component"]
    assert "value" not in no_prefill_field
