"""One queued-delivery loop: post each pending item, stop at the first failure, report counts."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import httpx

from mailroom import discord_layout as L
from mailroom.store import Store


@dataclass(frozen=True)
class PostReport:
    posted: int
    waiting: int
    stopped: str
    skipped: int = 0


@dataclass(frozen=True)
class Attempt:
    url: str
    payload: dict[str, object]
    headers: dict[str, str]


def open_client(timeout_seconds: float) -> httpx.Client:
    return httpx.Client(timeout=timeout_seconds, trust_env=False, follow_redirects=False)


def json_id(response: httpx.Response) -> str | None:
    try:
        found = response.json()["id"]
    except (ValueError, TypeError, KeyError):
        return None
    if isinstance(found, str):
        return found
    return None


def no_id(response: httpx.Response) -> str:
    """For a destination whose reply carries no id this round needs."""
    return ""


def keep(store: Store, item_id: str) -> None:
    store.queue_alert(f"incomplete:{item_id}", L.ALERT_INCOMPLETE.format(item=item_id), False)


def send_queue[T](
    http: httpx.Client,
    pending: Sequence[T],
    attempt: Callable[[T], Attempt | None],
    accepted: tuple[int, ...],
    identify: Callable[[httpx.Response], str | None],
    mark: Callable[[T, str], object],
    *,
    posted: int = 0,
    skipped: int = 0,
) -> PostReport:
    for index, item in enumerate(pending):
        made = attempt(item)
        if made is None:
            skipped += 1
            continue
        try:
            response = http.post(made.url, json=made.payload, headers=made.headers)
        except httpx.TransportError:
            return PostReport(posted, len(pending) - index, "network", skipped)
        if response.status_code not in accepted:
            return PostReport(posted, len(pending) - index, str(response.status_code), skipped)
        found = identify(response)
        if found is None:
            return PostReport(posted, len(pending) - index, "response", skipped)
        mark(item, found)
        posted += 1
    return PostReport(posted, 0, "", skipped)
