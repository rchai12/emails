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
