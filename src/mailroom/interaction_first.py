"""The checkpoint 1 answers (yes, edit, not a task, mute).

Every answer is recorded before the card is updated, so a repeat press finds the stored answer and
is refused by the caller.
"""

import httpx

from mailroom import discord_layout as L
from mailroom import interaction_forms as Q
from mailroom.checkpoint import answered_message, checkpoint2_message
from mailroom.interaction_routing import private_reply, send_callback
from mailroom.record import Record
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
    title = Q.accepted_title(Q.submitted_title(event["data"]))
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
        send_callback(http, event, Q.title_form(item_id, offer_title(record, verdict)))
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
