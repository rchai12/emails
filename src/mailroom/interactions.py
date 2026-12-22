import sqlite3
from datetime import date
from zoneinfo import ZoneInfo

import httpx

from mailroom import clock
from mailroom import discord_layout as L
from mailroom import interaction_first as F
from mailroom import interaction_routing as R
from mailroom.checkpoint import answered_message, approved_message, checkpoint2_message
from mailroom.commands import handle_command
from mailroom.config import Settings
from mailroom.deadlines import read_deadline
from mailroom.discord_post import DiscordUnavailable, incomplete
from mailroom.record import Record
from mailroom.safe_text import code_block
from mailroom.store import Answer, Due, Post, Store, Verdict, is_busy

_SECOND_ACTIONS = frozenset({"approve", "change", "nodeadline", "drop"})
_COMMAND_NAMES = tuple(command["name"] for command in L.COMMANDS)


def handle_interaction(
    event: dict[str, object], store: Store, settings: Settings, http: httpx.Client
) -> str:
    if settings.discord_owner_id == "" or settings.discord_channel_id == "":
        raise DiscordUnavailable("not configured") from None
    if type(event) is not dict:
        return "ignored"
    kind = event.get("type")
    if type(kind) is not int or kind not in R.KINDS or not R.addressable(event):
        return "ignored"
    if not R.well_formed(event, kind):
        if kind == 2:
            R.send_callback(http, event, R.private_reply(R.UNAVAILABLE))
        else:
            R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    try:
        return _handle(event, kind, store, settings, http)
    except sqlite3.OperationalError as error:
        if not is_busy(error):
            raise
    R.send_callback(http, event, R.private_reply(L.BUSY_TEXT))
    return "busy"


def _handle(
    event: dict[str, object], kind: int, store: Store, settings: Settings, http: httpx.Client
) -> str:
    if kind == 2:
        answered = _slash(event, store, settings, http)
        if answered is not None:
            return answered
    if kind not in (3, 5):
        return "ignored"
    action, item_id = R.pressed_action(event)
    if (
        R.presser(event) != settings.discord_owner_id
        or event.get("channel_id") != settings.discord_channel_id
        or not R.routed(kind, action)
        or store.post_by_item(item_id) is None
    ):
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    post = store.post_by_item(item_id)
    if incomplete(store, post):
        R.send_callback(http, event, R.private_reply(L.INCOMPLETE_TEXT))
        return "incomplete"
    stored = store.get(post.provider, post.message_id)
    triaged = store.triage(post.provider, post.message_id)
    record = stored.record
    verdict = triaged.verdict
    if kind == 3 and action == "full":
        R.send_callback(
            http, event, R.private_reply(_full_text(record, stored.text_cleared_at is not None))
        )
        return "full"
    if kind == 3 and action == "trust":
        return _trust(event, store, http, record)
    if action == "link":
        return _link(event, store, http, record, verdict, post, item_id)
    if post.card == "combined":
        return _combined(event, store, settings, http, record, verdict, item_id, action, kind)
    if kind == 5:
        return _form_reply(event, store, settings, http, record, verdict, item_id, action)
    found = store.answer(item_id)
    if found is None:
        if action in _SECOND_ACTIONS or (post.card == "followup" and action == "edit"):
            R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
            return "ignored"
        task_title = ""
        if post.card == "followup" and action in ("notask", "mute"):
            task_title = store.approval(post.follows).title
        return F.first_answer(event, store, http, record, verdict, item_id, action, task_title)
    if found.answer in ("yes", "edit") and store.approval(item_id) is None:
        return _second_answer(event, store, http, record, verdict, item_id, action, found)
    R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
    return "already"


def _slash(
    event: dict[str, object], store: Store, settings: Settings, http: httpx.Client
) -> str | None:
    name = event["data"].get("name")
    if name not in _COMMAND_NAMES:
        return None
    if (
        R.presser(event) != settings.discord_owner_id
        or event.get("channel_id") != settings.discord_channel_id
    ):
        R.send_callback(http, event, R.private_reply(L.NOT_YOURS_TEXT))
        return "refused"
    outcome, text = handle_command(event, store)
    R.send_callback(http, event, R.private_reply(text))
    return outcome


def _full_text(record: Record, cleared: bool) -> str:
    if cleared:
        return L.FULL_EXPIRED
    if record.body_text == "":
        return L.FULL_EMPTY
    shown = code_block(record.body_text[: L.FULL_LIMIT])
    if len(record.body_text) > L.FULL_LIMIT:
        return shown + "\n" + L.FULL_CUT_NOTE
    return shown


def _trust(event: dict[str, object], store: Store, http: httpx.Client, record: Record) -> str:
    if record.sender == "":
        R.send_callback(http, event, R.private_reply(L.NO_SENDER_TEXT))
        return "no-sender"
    store.set_sender_status(record.sender, "trusted")
    reply = R.private_reply(L.TRUSTED_REPLY + "\n" + code_block(record.sender))
    R.send_callback(http, event, reply)
    return "trusted"


def _combined(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
    kind: object,
) -> str:
    if store.answer(item_id) is not None:
        R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
        return "already"
    if kind == 5:
        if action != L.TASK_FORM_ACTION:
            R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
            return "ignored"
        return _combined_submission(event, store, settings, http, record, verdict, item_id)
    if action in ("yes", "edit", "drop"):
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if action in ("notask", "mute"):
        return F.first_answer(event, store, http, record, verdict, item_id, action)
    if action == "change" or F.proposed(verdict) == "":
        task_form = _task_form(item_id, F.offer_title(record, verdict), verdict.due)
        R.send_callback(http, event, task_form)
        return "form"
    due = verdict.due if action == "approve" else None
    return _finish_combined(
        event, store, http, record, verdict, item_id, action, F.proposed(verdict), due
    )


def _combined_submission(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str:
    title = F.accepted_title(F.submitted_title(event["data"]))
    if title is None:
        R.send_callback(http, event, R.private_reply(L.BAD_TITLE_TEXT))
        return "bad-title"
    due = _due_from_field(event["data"], settings)
    if due == "bad":
        R.send_callback(http, event, R.private_reply(L.BAD_DEADLINE_TEXT))
        return "bad-deadline"
    return _finish_combined(event, store, http, record, verdict, item_id, "change", title, due)


def _due_from_field(data: dict[str, object], settings: Settings) -> Due | None | str:
    text = F.field_value(data, L.DEADLINE_INPUT_ID)
    if text == "":
        return None
    found = read_deadline(text, _today(settings))
    if found is None:
        return "bad"
    due_date, due_time = found
    return Due(date=due_date, time=due_time)


def _finish_combined(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    outcome: str,
    title: str,
    due: Due | None,
) -> str:
    if not store.record_combined(item_id, outcome, title, due):
        R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
        return "already"
    recorded = store.approval(item_id)
    R.send_callback(
        http,
        event,
        {"type": L.UPDATE_MESSAGE, "data": approved_message(record, verdict, item_id, recorded)},
    )
    return "approved"


def _form_reply(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
) -> str:
    if action == L.FORM_ACTION:
        return F.title_submission(event, store, http, record, verdict, item_id)
    found = store.answer(item_id)
    if found is None:
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if found.answer not in ("yes", "edit") or store.approval(item_id) is not None:
        R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
        return "already"
    return _task_submission(event, store, settings, http, record, verdict, item_id)


def _link(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    post: Post,
    item_id: str,
) -> str:
    if post.card != "followup":
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if store.answer(item_id) is not None:
        R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
        return "already"
    store.record_answer(item_id, "link", "")
    task_title = store.approval(post.follows).title
    R.send_callback(
        http,
        event,
        {
            "type": L.UPDATE_MESSAGE,
            "data": answered_message(record, verdict, item_id, "link", "", task_title=task_title),
        },
    )
    return "answered"


def _second_answer(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
    found: Answer,
) -> str:
    if action in ("yes", "edit"):
        R.send_callback(
            http,
            event,
            {
                "type": L.UPDATE_MESSAGE,
                "data": checkpoint2_message(record, verdict, item_id, found.title),
            },
        )
        return "again"
    if action in ("notask", "mute"):
        R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
        return "already"
    if action == "change":
        R.send_callback(http, event, _task_form(item_id, found.title, verdict.due))
        return "form"
    if action == "approve" and verdict.due is None:
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if action == "approve":
        return _decide(
            event,
            store,
            http,
            record,
            verdict,
            item_id,
            "approve",
            found.title,
            verdict.due,
            "approved",
        )
    if action == "nodeadline":
        return _decide(
            event,
            store,
            http,
            record,
            verdict,
            item_id,
            "nodeadline",
            found.title,
            None,
            "approved",
        )
    return _decide(event, store, http, record, verdict, item_id, "drop", "", None, "dropped")


def _task_form(item_id: str, title: str, due: Due | None) -> dict[str, object]:
    title_input: dict[str, object] = {
        "type": 4,
        "custom_id": L.FORM_INPUT_ID,
        "style": 1,
        "min_length": 1,
        "max_length": L.FORM_TITLE_LIMIT,
        "required": True,
        "value": title,
    }
    deadline_input: dict[str, object] = {
        "type": 4,
        "custom_id": L.DEADLINE_INPUT_ID,
        "style": 1,
        "min_length": 0,
        "max_length": L.DEADLINE_LIMIT,
        "required": False,
    }
    prefill = _deadline_prefill(due)
    if prefill is not None:
        deadline_input["value"] = prefill
    return {
        "type": L.MODAL,
        "data": {
            "custom_id": f"{L.PREFIX}:{L.TASK_FORM_ACTION}:{item_id}",
            "title": L.TASK_FORM_TITLE,
            "components": [
                {"type": 18, "label": L.FORM_LABEL, "component": title_input},
                {"type": 18, "label": L.DEADLINE_LABEL, "component": deadline_input},
            ],
        },
    }


def _deadline_prefill(due: Due | None) -> str | None:
    if due is None:
        return None
    if due.time is None:
        return due.date.isoformat()
    shown = due.time.hour % 12 or 12
    suffix = "am" if due.time.hour < 12 else "pm"
    return f"{due.date.isoformat()} {shown}:{due.time.minute:02d} {suffix}"


def _task_submission(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str:
    title = F.accepted_title(F.submitted_title(event["data"]))
    if title is None:
        R.send_callback(http, event, R.private_reply(L.BAD_TITLE_TEXT))
        return "bad-title"
    due = _due_from_field(event["data"], settings)
    if due == "bad":
        R.send_callback(http, event, R.private_reply(L.BAD_DEADLINE_TEXT))
        return "bad-deadline"
    return _decide(event, store, http, record, verdict, item_id, "change", title, due, "approved")


def _today(settings: Settings) -> date:
    name = settings.time_zone or "UTC"
    return clock.now().astimezone(ZoneInfo(name)).date()


def _decide(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    outcome: str,
    title: str,
    due: Due | None,
    result: str,
) -> str:
    if not store.record_approval(item_id, outcome, title, due):
        R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
        return "already"
    recorded = store.approval(item_id)
    R.send_callback(
        http,
        event,
        {"type": L.UPDATE_MESSAGE, "data": approved_message(record, verdict, item_id, recorded)},
    )
    return result
