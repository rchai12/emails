import sqlite3

import httpx

from mailroom import discord_layout as L
from mailroom import interaction_first as F
from mailroom import interaction_routing as R
from mailroom import interaction_second as S
from mailroom.commands import handle_command
from mailroom.config import Settings
from mailroom.discord_post import DiscordUnavailable, incomplete
from mailroom.record import Record
from mailroom.safe_text import code_block
from mailroom.store import Store, is_busy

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
    post = store.post_by_item(item_id)
    if not R.from_owner(event, settings) or not R.routed(kind, action) or post is None:
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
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
        return S.link(event, store, http, record, verdict, post, item_id)
    if post.card == "combined":
        return S.combined(event, store, settings, http, record, verdict, item_id, action, kind)
    if kind == 5 and action == L.FORM_ACTION:
        return F.title_submission(event, store, http, record, verdict, item_id)
    found = store.answer(item_id)
    if found is None:
        if kind == 5:
            R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
            return "ignored"
        if action in S.SECOND_ACTIONS or (post.card == "followup" and action == "edit"):
            R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
            return "ignored"
        task_title = ""
        if post.card == "followup" and action in ("notask", "mute"):
            task_title = store.approval(post.follows).title
        return F.first_answer(event, store, http, record, verdict, item_id, action, task_title)
    if found.answer in ("yes", "edit") and store.approval(item_id) is None:
        if kind == 5:
            return S.task_submission(event, store, settings, http, record, verdict, item_id)
        return S.second_answer(event, store, http, record, verdict, item_id, action, found)
    R.send_callback(http, event, R.private_reply(L.ALREADY_TEXT))
    return "already"


def _slash(
    event: dict[str, object], store: Store, settings: Settings, http: httpx.Client
) -> str | None:
    name = event["data"].get("name")
    if name not in _COMMAND_NAMES:
        return None
    if not R.from_owner(event, settings):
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
