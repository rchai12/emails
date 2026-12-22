"""The checkpoint 1 answers (yes, edit, not a task, mute) and the title form and its submission.

Every answer is recorded before the card is updated, so a repeat press finds the stored answer and
is refused by the caller.
"""

import httpx

from mailroom import discord_layout as L
from mailroom.checkpoint import answered_message, checkpoint2_message
from mailroom.interaction_routing import private_reply, send_callback
from mailroom.record import Record
from mailroom.safe_text import is_plain
from mailroom.store import Store, Verdict


def proposed(verdict: Verdict) -> str:
    extraction = verdict.extraction
    if extraction is None or extraction.title == "":
        return ""
    return extraction.title


def offer_title(record: Record, verdict: Verdict) -> str:
    title = proposed(verdict)
    if title != "":
        return title
    return record.subject[: L.FORM_TITLE_LIMIT]


def accepted_title(title: str) -> str | None:
    if title == "" or not is_plain(title, L.FORM_TITLE_LIMIT):
        return None
    return title


def submitted_title(data: dict[str, object]) -> str:
    return field_value(data, L.FORM_INPUT_ID)


def field_value(data: dict[str, object], custom_id: str) -> str:
    for label in data["components"]:
        field = label["component"]
        if field.get("custom_id") == custom_id:
            return field["value"].strip()
    return ""


def title_form(record: Record, verdict: Verdict, item_id: str) -> dict[str, object]:
    prefill = proposed(verdict) or record.subject[: L.FORM_TITLE_LIMIT]
    field: dict[str, object] = {
        "type": 4,
        "custom_id": L.FORM_INPUT_ID,
        "style": 1,
        "min_length": 1,
        "max_length": L.FORM_TITLE_LIMIT,
        "required": True,
    }
    if prefill != "":
        field["value"] = prefill
    return {
        "type": L.MODAL,
        "data": {
            "custom_id": f"{L.PREFIX}:{L.FORM_ACTION}:{item_id}",
            "title": L.FORM_TITLE,
            "components": [{"type": 18, "label": L.FORM_LABEL, "component": field}],
        },
    }


def title_submission(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str:
    if store.answer(item_id) is not None:
        send_callback(http, event, private_reply(L.ALREADY_TEXT))
        return "already"
    title = accepted_title(submitted_title(event["data"]))
    if title is None:
        send_callback(http, event, private_reply(L.BAD_TITLE_TEXT))
        return "bad-title"
    store.record_answer(item_id, "edit", title)
    send_callback(
        http,
        event,
        {
            "type": L.UPDATE_MESSAGE,
            "data": checkpoint2_message(record, verdict, item_id, title),
        },
    )
    return "answered"


def first_answer(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
    task_title: str = "",
) -> str:
    if action == "mute" and record.sender == "":
        send_callback(http, event, private_reply(L.NO_SENDER_TEXT))
        return "no-sender"
    if action == "edit" or (action == "yes" and proposed(verdict) == ""):
        send_callback(http, event, title_form(record, verdict, item_id))
        return "form"
    if action == "yes":
        title = proposed(verdict)
        store.record_answer(item_id, "yes", title)
        reply = checkpoint2_message(record, verdict, item_id, title)
    elif action == "notask":
        store.record_answer(item_id, "notask", "")
        reply = answered_message(record, verdict, item_id, action, "", task_title=task_title)
    else:
        store.set_sender_status(record.sender, "muted")
        store.record_answer(item_id, "mute", "")
        reply = answered_message(record, verdict, item_id, action, "", task_title=task_title)
    send_callback(http, event, {"type": L.UPDATE_MESSAGE, "data": reply})
    return "answered"
