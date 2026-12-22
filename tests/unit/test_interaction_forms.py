from datetime import UTC, date, datetime, time

import httpx
import pytest

from mailroom import discord_layout as L
from mailroom import interaction_forms as Q
from mailroom.checkpoint import approved_message
from mailroom.config import get_settings
from mailroom.store import Approval, Due
from tests.fakes import FakeDiscord
from tests.support import fixed_times
from tests.unit.test_interaction_first import RECORD, VERDICT

DUE = Due(date=date(2026, 11, 20), time=time(17, 0))


def test_an_accepted_title_refuses_empty_overlong_and_control_characters() -> None:
    assert Q.accepted_title("") is None
    assert Q.accepted_title("P" * 101) is None
    assert Q.accepted_title("Pay\nnow") is None
    assert Q.accepted_title("P" * L.FORM_TITLE_LIMIT) == "P" * L.FORM_TITLE_LIMIT
    assert Q.accepted_title("Pay the bill") == "Pay the bill"


def test_a_missing_form_field_reads_as_empty() -> None:
    data = {"components": [{"component": {"custom_id": "other", "value": "x"}}]}
    assert Q.field_value(data, "title") == ""
    data = {"components": [{"component": {"custom_id": "title", "value": "  hi  "}}]}
    assert Q.field_value(data, "title") == "hi"


def test_the_title_form_prefills_and_carries_our_custom_id() -> None:
    modal = Q.title_form("item-1", "Pay the bill")
    assert modal["data"]["custom_id"] == f"{L.PREFIX}:{L.FORM_ACTION}:item-1"
    field = modal["data"]["components"][0]["component"]
    assert field["value"] == "Pay the bill"

    subject_fallback = Q.title_form("item-1", RECORD.subject[: L.FORM_TITLE_LIMIT])
    fallback_field = subject_fallback["data"]["components"][0]["component"]
    assert fallback_field["value"] == RECORD.subject[: L.FORM_TITLE_LIMIT]

    no_prefill_modal = Q.title_form("item-1", "")
    no_prefill_field = no_prefill_modal["data"]["components"][0]["component"]
    assert "value" not in no_prefill_field


def test_the_task_form_carries_both_fields_and_our_custom_id() -> None:
    modal = Q.task_form("item-1", "Pay the bill", DUE)
    assert modal["data"]["custom_id"] == f"{L.PREFIX}:{L.TASK_FORM_ACTION}:item-1"
    rows = modal["data"]["components"]
    assert len(rows) == 2
    title_field = rows[0]["component"]
    assert title_field["custom_id"] == L.FORM_INPUT_ID
    assert title_field["max_length"] == L.FORM_TITLE_LIMIT
    deadline_field = rows[1]["component"]
    assert deadline_field["custom_id"] == L.DEADLINE_INPUT_ID
    assert deadline_field["required"] is False
    assert deadline_field["min_length"] == 0


def test_an_empty_task_title_is_still_sent_as_an_empty_value() -> None:
    modal = Q.task_form("item-1", "", None)
    assert modal["data"]["components"][0]["component"]["value"] == ""
    assert "value" not in modal["data"]["components"][1]["component"]


def test_a_deadline_prefills_as_a_date_or_a_date_and_a_twelve_hour_time() -> None:
    assert Q.deadline_prefill(None) is None
    date_only = Due(date=date(2026, 11, 20), time=None)
    assert Q.deadline_prefill(date_only) == "2026-11-20"
    midnight = Due(date=date(2026, 11, 20), time=time(0, 0))
    assert Q.deadline_prefill(midnight) == "2026-11-20 12:00 am"
    noon = Due(date=date(2026, 11, 20), time=time(12, 0))
    assert Q.deadline_prefill(noon) == "2026-11-20 12:00 pm"
    afternoon = Due(date=date(2026, 11, 20), time=time(13, 5))
    assert Q.deadline_prefill(afternoon) == "2026-11-20 1:05 pm"
    morning = Due(date=date(2026, 11, 20), time=time(9, 30))
    assert Q.deadline_prefill(morning) == "2026-11-20 9:30 am"


def test_a_blank_deadline_field_is_no_deadline_and_a_bad_one_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_times(
        monkeypatch,
        "2026-11-10T08:00:00+00:00",
        "2026-11-10T08:00:00+00:00",
        "2026-11-10T08:00:00+00:00",
    )
    monkeypatch.setenv("MAILROOM_TIME_ZONE", "America/New_York")
    settings = get_settings()
    assert Q.due_from_field({"components": []}, settings) is None
    bad_field = {"components": [{"component": {"custom_id": "deadline", "value": "nonsense"}}]}
    assert Q.due_from_field(bad_field, settings) == "bad"
    found = Q.due_from_field(
        {"components": [{"component": {"custom_id": "deadline", "value": "2026-11-20"}}]},
        settings,
    )
    assert found == Due(date=date(2026, 11, 20), time=None)


def test_the_day_is_read_in_the_configured_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_times(monkeypatch, "2026-11-10T03:00:00+00:00", "2026-11-10T03:00:00+00:00")
    monkeypatch.setenv("MAILROOM_TIME_ZONE", "")
    settings = get_settings()
    assert Q.today(settings) == date(2026, 11, 10)

    monkeypatch.setenv("MAILROOM_TIME_ZONE", "America/New_York")
    settings = get_settings()
    assert Q.today(settings) == date(2026, 11, 9)


def test_a_task_submission_is_refused_by_title_then_by_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_times(monkeypatch, "2026-11-10T08:00:00+00:00", "2026-11-10T08:00:00+00:00")
    monkeypatch.setenv("MAILROOM_TIME_ZONE", "America/New_York")
    settings = get_settings()

    discord = FakeDiscord()
    event = discord.submit("mr:task:item-1", "", fields={"deadline": "nonsense"})
    http = httpx.Client(transport=httpx.MockTransport(discord.handler))
    assert Q.submitted_task(event, settings, http) == "bad-title"
    assert discord.callbacks[-1][1]["data"]["content"] == L.BAD_TITLE_TEXT

    discord = FakeDiscord()
    event = discord.submit("mr:task:item-1", "Pay the bill", fields={"deadline": "nonsense"})
    http = httpx.Client(transport=httpx.MockTransport(discord.handler))
    assert Q.submitted_task(event, settings, http) == "bad-deadline"
    assert discord.callbacks[-1][1]["data"]["content"] == L.BAD_DEADLINE_TEXT

    discord = FakeDiscord()
    event = discord.submit("mr:task:item-1", "Pay the bill", fields={"deadline": ""})
    http = httpx.Client(transport=httpx.MockTransport(discord.handler))
    assert Q.submitted_task(event, settings, http) == ("Pay the bill", None)


def test_a_failed_write_is_refused_and_updates_no_card() -> None:
    class RefusingStore:
        def approval(self, item_id: str) -> Approval:
            raise AssertionError("approval should not be read for a failed write")

    discord = FakeDiscord()
    event = discord.press("mr:approve:item-1")
    http = httpx.Client(transport=httpx.MockTransport(discord.handler))
    outcome = Q.record_and_update(
        event, RefusingStore(), http, RECORD, VERDICT, "item-1", False, "approved"
    )
    assert outcome == "already"
    assert len(discord.callbacks) == 1
    assert discord.callbacks[0][1]["data"]["content"] == L.ALREADY_TEXT


def test_a_successful_write_updates_the_card_with_the_given_result() -> None:
    recorded = Approval(
        item_id="item-1",
        outcome="drop",
        title="",
        due=None,
        decided_at=datetime(2026, 11, 10, 8, 0, tzinfo=UTC),
    )

    class WritingStore:
        def approval(self, item_id: str) -> Approval:
            return recorded

    discord = FakeDiscord()
    event = discord.press("mr:drop:item-1")
    http = httpx.Client(transport=httpx.MockTransport(discord.handler))
    outcome = Q.record_and_update(
        event, WritingStore(), http, RECORD, VERDICT, "item-1", True, "dropped"
    )
    assert outcome == "dropped"
    assert len(discord.callbacks) == 1
    body = discord.callbacks[0][1]
    assert body == {
        "type": L.UPDATE_MESSAGE,
        "data": approved_message(RECORD, VERDICT, "item-1", recorded),
    }
