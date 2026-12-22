import re

import httpx

from mailroom import send_loop
from mailroom.config import Settings
from mailroom.store import Approval, Link, Store, Task

_TASK_ID = re.compile(r"\A[A-Za-z0-9_-]{1,100}\Z")
TIMEOUT_SECONDS = 30.0
ACCEPTED = (200, 201)


class TasksUnavailable(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(f"tasks app unavailable ({detail})")


def task_key(provider: str, message_id: str) -> str:
    return f"{provider}:{message_id}"


def task_payload(task: Task, approval: Approval, link: str, time_zone: str) -> dict[str, object]:
    due = approval.due
    if due is None:
        deadline: dict[str, object] | None = None
    else:
        deadline = {
            "date": due.date.isoformat(),
            "time": None if due.time is None else due.time.strftime("%H:%M"),
            "time_zone": time_zone,
        }
    return {
        "source": "email",
        "title": approval.title,
        "deadline": deadline,
        "provider": task.provider,
        "message_id": task.message_id,
        "link": link,
    }


def is_task_id(task_id: str) -> bool:
    return _TASK_ID.fullmatch(task_id) is not None


def link_payload(link: Link, email_link: str) -> dict[str, object]:
    return {
        "source": "email",
        "provider": link.provider,
        "message_id": link.message_id,
        "link": email_link,
    }


def open_tasks_http() -> httpx.Client:
    return send_loop.open_client(TIMEOUT_SECONDS)


def send_tasks(store: Store, settings: Settings, http: httpx.Client) -> send_loop.PostReport:
    if settings.tasks_url == "":
        raise TasksUnavailable("not configured") from None
    store.queue_approved()

    def attempt(task: Task) -> send_loop.Attempt | None:
        approval = store.approval(task.item_id)
        stored = store.get(task.provider, task.message_id)
        if approval is None or stored is None:
            send_loop.keep(store, task.item_id)
            return None
        return send_loop.Attempt(
            f"{settings.tasks_url}/tasks",
            task_payload(task, approval, stored.record.link, settings.time_zone),
            {"Idempotency-Key": task_key(task.provider, task.message_id)},
        )

    report = send_loop.send_queue(
        http,
        store.pending_tasks(),
        attempt,
        ACCEPTED,
        _task_id,
        lambda task, task_id: store.mark_task_sent(task.item_id, task_id),
    )
    if report.stopped != "":
        return report
    return _send_links(store, settings, http, report.posted, report.skipped)


def _task_id(response: httpx.Response) -> str | None:
    found = send_loop.json_id(response)
    if found is None or not is_task_id(found):
        return None
    return found


def _send_links(
    store: Store, settings: Settings, http: httpx.Client, posted: int, skipped: int
) -> send_loop.PostReport:
    store.queue_linked()

    def attempt(link: Link) -> send_loop.Attempt | None:
        stored = store.get(link.provider, link.message_id)
        if stored is None:
            send_loop.keep(store, link.item_id)
            return None
        return send_loop.Attempt(
            f"{settings.tasks_url}/tasks/{link.task_id}/links",
            link_payload(link, stored.record.link),
            {"Idempotency-Key": task_key(link.provider, link.message_id)},
        )

    return send_loop.send_queue(
        http,
        store.pending_links(),
        attempt,
        ACCEPTED,
        send_loop.no_id,
        lambda link, _found: store.mark_link_sent(link.item_id),
        posted=posted,
        skipped=skipped,
    )
