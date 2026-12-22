"""The shared queued-delivery driver: iteration, counting, and the two httpx helpers."""

from dataclasses import dataclass

import httpx
import pytest

from mailroom.config import get_settings
from mailroom.discord_layout import ALERT_INCOMPLETE
from mailroom.send_loop import Attempt, PostReport, json_id, keep, no_id, open_client, send_queue
from mailroom.store import open_store


@dataclass(frozen=True)
class Item:
    item_id: str


def client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_an_empty_queue_posts_nothing_and_reports_its_seeds() -> None:
    called = []

    def handler(request: httpx.Request) -> httpx.Response:
        called.append(request)
        return httpx.Response(200, json={"id": "x"})

    with client(handler) as http:
        report = send_queue(
            http,
            (),
            lambda item: Attempt("http://127.0.0.1/x", {}, {}),
            (200,),
            json_id,
            lambda item, found: None,
            posted=2,
            skipped=1,
        )
    assert report == PostReport(2, 0, "", 1)
    assert called == []


def test_each_attempt_carries_its_url_payload_and_headers() -> None:
    requests = []
    marked = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"id": f"id-{len(requests)}"})

    items = (Item("a"), Item("b"))

    def attempt(item: Item) -> Attempt:
        return Attempt(
            f"http://127.0.0.1/{item.item_id}",
            {"name": item.item_id},
            {"X-Item": item.item_id},
        )

    def mark(item: Item, found: str) -> None:
        marked.append((item.item_id, found))

    with client(handler) as http:
        report = send_queue(http, items, attempt, (200,), json_id, mark)
    assert report == PostReport(2, 0, "", 0)
    assert [(str(r.url), r.headers["x-item"]) for r in requests] == [
        ("http://127.0.0.1/a", "a"),
        ("http://127.0.0.1/b", "b"),
    ]
    assert marked == [("a", "id-1"), ("b", "id-2")]


def test_a_skipped_item_is_counted_and_never_posted() -> None:
    requests = []
    marked = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"id": "id-1"})

    items = (Item("a"), Item("b"))

    def attempt(item: Item) -> Attempt | None:
        if item.item_id == "a":
            return None
        return Attempt("http://127.0.0.1/b", {}, {})

    def mark(item: Item, found: str) -> None:
        marked.append(item.item_id)

    with client(handler) as http:
        report = send_queue(http, items, attempt, (200,), json_id, mark)
    assert report == PostReport(posted=1, waiting=0, stopped="", skipped=1)
    assert len(requests) == 1
    assert marked == ["b"]


def test_a_transport_error_stops_the_round_and_counts_the_remainder() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 2:
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json={"id": "id-1"})

    items = (Item("a"), Item("b"), Item("c"))

    def attempt(item: Item) -> Attempt:
        return Attempt(f"http://127.0.0.1/{item.item_id}", {}, {})

    with client(handler) as http:
        report = send_queue(http, items, attempt, (200,), json_id, lambda item, found: None)
    assert report == PostReport(1, 2, "network", 0)
    assert len(requests) == 2


@pytest.mark.parametrize(
    ("status", "accepted", "stopped"),
    [(201, (200, 201), ""), (503, (200, 201), "503"), (200, (201,), "200")],
    ids=["accepted-201", "unaccepted-503", "unaccepted-200"],
)
def test_an_unaccepted_status_is_reported_as_its_code(
    status: int, accepted: tuple[int, ...], stopped: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"id": "id-1"})

    with client(handler) as http:
        report = send_queue(
            http,
            (Item("a"),),
            lambda item: Attempt("http://127.0.0.1/a", {}, {}),
            accepted,
            json_id,
            lambda item, found: None,
        )
    if stopped == "":
        assert report == PostReport(1, 0, "", 0)
    else:
        assert report == PostReport(0, 1, stopped, 0)


def test_a_reply_without_a_usable_id_stops_the_round() -> None:
    marked = []

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    with client(handler) as http:
        report = send_queue(
            http,
            (Item("a"),),
            lambda item: Attempt("http://127.0.0.1/a", {}, {}),
            (200,),
            lambda response: None,
            lambda item, found: marked.append(item.item_id),
        )
    assert report == PostReport(0, 1, "response", 0)
    assert marked == []


def test_a_skipped_item_still_counts_inside_the_remainder() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ConnectError("refused")

    items = (Item("a"), Item("b"), Item("c"))

    def attempt(item: Item) -> Attempt | None:
        if item.item_id == "a":
            return None
        return Attempt(f"http://127.0.0.1/{item.item_id}", {}, {})

    with client(handler) as http:
        report = send_queue(http, items, attempt, (200,), json_id, lambda item, found: None)
    assert report == PostReport(0, 2, "network", 1)


def test_json_id_reads_only_a_string_id() -> None:
    assert json_id(httpx.Response(200, json={"id": "x"})) == "x"
    assert json_id(httpx.Response(200, text="not json")) is None
    assert json_id(httpx.Response(200, json={"other": 1})) is None
    assert json_id(httpx.Response(200, json={"id": 7})) is None
    assert json_id(httpx.Response(200, json=["x"])) is None


def test_no_id_accepts_any_reply() -> None:
    assert no_id(httpx.Response(200)) == ""
    marked = []

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    with client(handler) as http:
        report = send_queue(
            http,
            (Item("a"),),
            lambda item: Attempt("http://127.0.0.1/a", {}, {}),
            (200,),
            no_id,
            lambda item, found: marked.append((item.item_id, found)),
        )
    assert report == PostReport(1, 0, "", 0)
    assert marked == [("a", "")]


def test_open_client_ignores_proxies_and_redirects() -> None:
    http = open_client(30.0)
    try:
        assert http.trust_env is False
        assert http.follow_redirects is False
        assert http.timeout == httpx.Timeout(30.0)
    finally:
        http.close()


def test_keep_queues_one_incomplete_notice() -> None:
    with open_store(get_settings()) as store:
        keep(store, "item-1")
        (alert,) = store.pending_alerts()
        assert alert.key == "incomplete:item-1"
        assert alert.text == ALERT_INCOMPLETE.format(item="item-1")
        assert alert.ping is False
