"""Whether a Discord interaction may be acted on at all.

This is the owner, channel, shape and registration gate, and it owns the HTTP callback. It holds
no email text and no answer logic.
"""

import urllib.parse

import httpx

from mailroom import __version__
from mailroom import discord_layout as L
from mailroom.config import Settings
from mailroom.discord_post import DiscordUnavailable

KINDS = (2, 3, 5)
UNAVAILABLE = "This interaction is unavailable."
PRESS_ACTIONS = frozenset(action for action, kind in L.ACTIONS.items() if kind == 3)
FORM_ACTIONS = frozenset(action for action, kind in L.ACTIONS.items() if kind == 5)


def routed(kind: int, action: str) -> bool:
    return L.ACTIONS.get(action) == kind


def is_text(value: object) -> bool:
    return type(value) is str and value != ""


def addressable(event: dict[str, object]) -> bool:
    identifier = event.get("id")
    token = event.get("token")
    if type(identifier) is not str or not 1 <= len(identifier) <= 20:
        return False
    if not (identifier.isascii() and identifier.isdigit()) or not is_text(token):
        return False
    try:
        token.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def well_formed(event: dict[str, object], kind: int) -> bool:
    data = event.get("data")
    if type(data) is not dict or not is_text(event.get("channel_id")):
        return False
    holder = event["member"] if "member" in event else event
    if type(holder) is not dict or type(holder.get("user")) is not dict:
        return False
    if not is_text(holder["user"].get("id")):
        return False
    if kind == 2:
        return command_shape(data)
    if type(data.get("custom_id")) is not str:
        return False
    return kind == 3 or form_shape(data)


def command_shape(data: dict[str, object]) -> bool:
    options = data.get("options")
    if type(data.get("name", "")) is not str:
        return False
    if options is None:
        return True
    if type(options) is not list:
        return False
    return all(type(option) is dict and type(option.get("name", "")) is str for option in options)


def form_shape(data: dict[str, object]) -> bool:
    labels = data.get("components")
    if type(labels) is not list:
        return False
    for label in labels:
        field = label.get("component") if type(label) is dict else None
        if type(field) is not dict:
            return False
        if type(field.get("custom_id")) is not str or type(field.get("value")) is not str:
            return False
    return True


def presser(event: dict[str, object]) -> str:
    if "member" in event:
        return event["member"]["user"]["id"]
    return event["user"]["id"]


def from_owner(event: dict[str, object], settings: Settings) -> bool:
    return (
        presser(event) == settings.discord_owner_id
        and event.get("channel_id") == settings.discord_channel_id
    )


def pressed_action(event: dict[str, object]) -> tuple[str, str]:
    parts = str(event["data"]["custom_id"]).split(":")
    if len(parts) == 3 and parts[0] == L.PREFIX:
        return parts[1], parts[2]
    return "", ""


def send_callback(http: httpx.Client, event: dict[str, object], payload: dict[str, object]) -> None:
    try:
        response = http.post(
            f"{L.API_URL}/interactions/{event['id']}/{segment(event['token'])}/callback",
            json=payload,
            headers={"User-Agent": L.USER_AGENT.format(version=__version__)},
        )
    except httpx.TransportError:
        raise DiscordUnavailable("network") from None
    if response.status_code != 204:
        raise DiscordUnavailable(str(response.status_code)) from None


def segment(token: object) -> str:
    return urllib.parse.quote(str(token), safe="")


def private_reply(content: str) -> dict[str, object]:
    return {
        "type": L.CHANNEL_MESSAGE,
        "data": {"content": content, "flags": L.EPHEMERAL, "allowed_mentions": {"parse": []}},
    }
