from datetime import UTC, datetime

import pytest

from mailroom import discord_layout as L
from mailroom import interaction_first, interaction_forms
from mailroom import interaction_routing as R
from mailroom.record import Record
from mailroom.store import Verdict

ROWS = (
    L.FIRST_ROW,
    L.SECOND_ROW,
    L.SECOND_BUTTONS,
    L.COMBINED_FIRST_ROW,
    L.COMBINED_SECOND_ROW,
    L.FOLLOWUP_FIRST_ROW,
    L.FOLLOWUP_SECOND_ROW,
)
EXEMPT: tuple[str, ...] = ()  # actions that arrive from somewhere other than a card

RECORD = Record(
    provider="gmail",
    message_id="m1",
    thread_id="t1",
    received_at=datetime(2026, 11, 10, 8, 0, tzinfo=UTC),
    link="https://mail.google.com/mail/?authuser=owner@example.test#all/m1",
    sender="billing@example.test",
    sender_name="Billing Team",
    subject="Your November bill",
    sent_at=None,
    body_text="Pay the bill.",
    list_unsubscribe=False,
    authentication_results=(),
)
VERDICT = Verdict(
    outcome="extracted", trusted=False, verified=True, bulk=False, notify=True, extraction=None
)


def unregistered_press_actions() -> list[str]:
    return [action for row in ROWS for action, _label, _style in row if L.ACTIONS.get(action) != 3]


def test_every_button_action_is_registered() -> None:
    assert unregistered_press_actions() == []


def test_every_form_action_is_registered() -> None:
    title_modal = interaction_forms.title_form(
        "item", interaction_first.offer_title(RECORD, VERDICT)
    )
    title_parts = title_modal["data"]["custom_id"].split(":")
    assert len(title_parts) == 3
    assert title_parts[0] == L.PREFIX
    assert L.ACTIONS.get(title_parts[1]) == 5

    task_modal = interaction_forms.task_form("item", "title", None)
    task_parts = task_modal["data"]["custom_id"].split(":")
    assert len(task_parts) == 3
    assert task_parts[0] == L.PREFIX
    assert L.ACTIONS.get(task_parts[1]) == 5


def test_every_registered_action_is_emitted() -> None:
    press_actions = {action for row in ROWS for action, _label, _style in row}
    form_actions = {L.FORM_ACTION, L.TASK_FORM_ACTION}
    for action, kind in L.ACTIONS.items():
        if action in EXEMPT:
            continue
        if kind == 3:
            assert action in press_actions
        else:
            assert action in form_actions


def test_a_missing_registration_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    missing = {action: kind for action, kind in L.ACTIONS.items() if action != "mute"}
    monkeypatch.setattr(L, "ACTIONS", missing)
    assert "mute" in unregistered_press_actions()


def test_an_action_registered_for_the_other_kind_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrong_kind = {**L.ACTIONS, "mute": 5}
    monkeypatch.setattr(L, "ACTIONS", wrong_kind)
    assert "mute" in unregistered_press_actions()


def test_the_derived_sets_match_the_registration() -> None:
    assert R.PRESS_ACTIONS == frozenset(
        {
            "full",
            "link",
            "yes",
            "edit",
            "notask",
            "mute",
            "trust",
            "approve",
            "change",
            "nodeadline",
            "drop",
        }
    )
    assert R.FORM_ACTIONS == frozenset({"title", "task"})
