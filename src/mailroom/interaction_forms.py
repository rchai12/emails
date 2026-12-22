"""Building the two modals, reading a submitted one, validating the title and the deadline, and
the write-or-already-answered/update-card tail that every recorded decision ends with.

It holds no routing and no answer policy.
"""

from datetime import date
from zoneinfo import ZoneInfo

import httpx

from mailroom import clock
from mailroom import discord_layout as L
from mailroom.checkpoint import approved_message
from mailroom.config import Settings
from mailroom.deadlines import read_deadline
from mailroom.interaction_routing import private_reply, send_callback
from mailroom.record import Record
from mailroom.safe_text import is_plain
from mailroom.store import Due, Store, Verdict


def labelled(label: str, component: dict[str, object]) -> dict[str, object]:
    return {"type": 18, "label": label, "component": component}


def title_input(value: str | None) -> dict[str, object]:
    field: dict[str, object] = {
        "type": 4,
        "custom_id": L.FORM_INPUT_ID,
        "style": 1,
        "min_length": 1,
        "max_length": L.FORM_TITLE_LIMIT,
        "required": True,
    }
    if value is not None:
        field["value"] = value
    return field


def modal(
    action: str, item_id: str, heading: str, rows: list[dict[str, object]]
) -> dict[str, object]:
    return {
        "type": L.MODAL,
        "data": {
            "custom_id": f"{L.PREFIX}:{action}:{item_id}",
            "title": heading,
            "components": rows,
        },
    }


def title_form(item_id: str, title: str) -> dict[str, object]:
    row = labelled(L.FORM_LABEL, title_input(title or None))
    return modal(L.FORM_ACTION, item_id, L.FORM_TITLE, [row])


def task_form(item_id: str, title: str, due: Due | None) -> dict[str, object]:
    deadline_field: dict[str, object] = {
        "type": 4,
        "custom_id": L.DEADLINE_INPUT_ID,
        "style": 1,
        "min_length": 0,
        "max_length": L.DEADLINE_LIMIT,
        "required": False,
    }
    prefill = deadline_prefill(due)
    if prefill is not None:
        deadline_field["value"] = prefill
    return modal(
        L.TASK_FORM_ACTION,
        item_id,
        L.TASK_FORM_TITLE,
        [
            labelled(L.FORM_LABEL, title_input(title)),
            labelled(L.DEADLINE_LABEL, deadline_field),
        ],
    )


def deadline_prefill(due: Due | None) -> str | None:
    if due is None:
        return None
    if due.time is None:
        return due.date.isoformat()
    shown = due.time.hour % 12 or 12
    suffix = "am" if due.time.hour < 12 else "pm"
    return f"{due.date.isoformat()} {shown}:{due.time.minute:02d} {suffix}"


def field_value(data: dict[str, object], custom_id: str) -> str:
    for label in data["components"]:
        field = label["component"]
        if field.get("custom_id") == custom_id:
            return field["value"].strip()
    return ""


def submitted_title(data: dict[str, object]) -> str:
    return field_value(data, L.FORM_INPUT_ID)


def accepted_title(title: str) -> str | None:
    if title == "" or not is_plain(title, L.FORM_TITLE_LIMIT):
        return None
    return title


def today(settings: Settings) -> date:
    name = settings.time_zone or "UTC"
    return clock.now().astimezone(ZoneInfo(name)).date()


def due_from_field(data: dict[str, object], settings: Settings) -> Due | None | str:
    text = field_value(data, L.DEADLINE_INPUT_ID)
    if text == "":
        return None
    found = read_deadline(text, today(settings))
    if found is None:
        return "bad"
    due_date, due_time = found
    return Due(date=due_date, time=due_time)


def submitted_task(
    event: dict[str, object], settings: Settings, http: httpx.Client
) -> tuple[str, Due | None] | str:
    title = accepted_title(submitted_title(event["data"]))
    if title is None:
        send_callback(http, event, private_reply(L.BAD_TITLE_TEXT))
        return "bad-title"
    due = due_from_field(event["data"], settings)
    if due == "bad":
        send_callback(http, event, private_reply(L.BAD_DEADLINE_TEXT))
        return "bad-deadline"
    return title, due


def record_and_update(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    wrote: bool,
    result: str,
) -> str:
    if not wrote:
        send_callback(http, event, private_reply(L.ALREADY_TEXT))
        return "already"
    recorded = store.approval(item_id)
    send_callback(
        http,
        event,
        {"type": L.UPDATE_MESSAGE, "data": approved_message(record, verdict, item_id, recorded)},
    )
    return result
