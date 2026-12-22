"""The checkpoint 2 decisions (approve, change the title or deadline, no deadline, drop), the
combined card that asks both questions at once, and the follow-up card's "already linked".

Every decision is written before the card is updated, so a repeat press finds it and is refused.
"""

import httpx

from mailroom import discord_layout as L
from mailroom import interaction_first as F
from mailroom import interaction_forms as Q
from mailroom.checkpoint import answered_message, checkpoint2_message
from mailroom.config import Settings
from mailroom.interaction_routing import private_reply, send_callback
from mailroom.record import Record
from mailroom.store import Answer, Due, Post, Store, Verdict

SECOND_ACTIONS = frozenset({"approve", "change", "nodeadline", "drop"})


def combined(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
    kind: int,
) -> str:
    if store.answer(item_id) is not None:
        send_callback(http, event, private_reply(L.ALREADY_TEXT))
        return "already"
    if kind == 5:
        if action != L.TASK_FORM_ACTION:
            send_callback(http, event, {"type": L.DEFERRED_UPDATE})
            return "ignored"
        return combined_submission(event, store, settings, http, record, verdict, item_id)
    if action in ("yes", "edit", "drop"):
        send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if action in ("notask", "mute"):
        return F.first_answer(event, store, http, record, verdict, item_id, action)
    if action == "change" or F.proposed(verdict) == "":
        task_form = Q.task_form(item_id, F.offer_title(record, verdict), verdict.due)
        send_callback(http, event, task_form)
        return "form"
    due = verdict.due if action == "approve" else None
    return finish_combined(
        event, store, http, record, verdict, item_id, action, F.proposed(verdict), due
    )


def combined_submission(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str:
    parsed = Q.submitted_task(event, settings, http)
    if type(parsed) is str:
        return parsed
    title, due = parsed
    return finish_combined(event, store, http, record, verdict, item_id, "change", title, due)


def finish_combined(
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
    wrote = store.record_combined(item_id, outcome, title, due)
    return Q.record_and_update(event, store, http, record, verdict, item_id, wrote, "approved")


def link(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    post: Post,
    item_id: str,
) -> str:
    if post.card != "followup":
        send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if store.answer(item_id) is not None:
        send_callback(http, event, private_reply(L.ALREADY_TEXT))
        return "already"
    store.record_answer(item_id, "link", "")
    task_title = store.approval(post.follows).title
    send_callback(
        http,
        event,
        {
            "type": L.UPDATE_MESSAGE,
            "data": answered_message(record, verdict, item_id, "link", "", task_title=task_title),
        },
    )
    return "answered"


def second_answer(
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
        send_callback(
            http,
            event,
            {
                "type": L.UPDATE_MESSAGE,
                "data": checkpoint2_message(record, verdict, item_id, found.title),
            },
        )
        return "again"
    if action in ("notask", "mute"):
        send_callback(http, event, private_reply(L.ALREADY_TEXT))
        return "already"
    if action == "change":
        send_callback(http, event, Q.task_form(item_id, found.title, verdict.due))
        return "form"
    if action == "approve" and verdict.due is None:
        send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
    if action == "approve":
        return decide(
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
        return decide(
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
    return decide(event, store, http, record, verdict, item_id, "drop", "", None, "dropped")


def task_submission(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str:
    parsed = Q.submitted_task(event, settings, http)
    if type(parsed) is str:
        return parsed
    title, due = parsed
    return decide(event, store, http, record, verdict, item_id, "change", title, due, "approved")


def decide(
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
    wrote = store.record_approval(item_id, outcome, title, due)
    return Q.record_and_update(event, store, http, record, verdict, item_id, wrote, result)
