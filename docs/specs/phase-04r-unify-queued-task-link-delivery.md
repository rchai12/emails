# Phase 4r: Unify queued task/link delivery

Roadmap entry: `docs/roadmap.md:123` — "Share the task and follow-up send loop and factor common
queue-reporting mechanics with Discord where their semantics actually agree. Keep destination-specific
success codes, payloads, keyed sends and mark callbacks explicit." Audit finding 7
(`docs/codebase-audit.md:96-101`, the send-loop paragraph at `:99`; coverage row at
`docs/roadmap.md:146`). Previous phase:
`docs/specs/phase-04q-separate-deadline-and-follow-up-decisions.md`, implemented at commit 6e6c550,
verified in `docs/reviews/phase-04q-separate-deadline-and-follow-up-decisions.md`, marked Done at
1331a5d.

## 1. Goal

Three queued-delivery loops post to an external service today, and all three are the same twenty
lines: `discord_post.send_messages` (`discord_post.py:33-62`), `tasks_app.send_tasks`
(`tasks_app.py:58-88`) and `tasks_app._send_links` (`tasks_app.py:101-128`). Each enumerates its
pending tuple, posts, returns `PostReport(posted, len(pending) - index, "network", skipped)` on a
transport error, returns the status code as `stopped` when the reply is not accepted, returns
`"response"` when the reply carries no usable id, marks the item and counts it. The copies already
disagree in small ways — the link loop forgot the response-id check, the tasks loops thread `skipped`
by hand while `post_pending` patches it in afterwards with `dataclasses.replace` — and a fourth
destination would copy the block again. This phase moves the loop body, the `PostReport` it produces,
the `response.json()["id"]` extraction and the hardened `httpx.Client` constructor into one new
module, `src/mailroom/send_loop.py`, and leaves every destination-specific decision — which status
codes count as success, what the payload is, which key makes the send retry-safe, which store method
marks the item — in `discord_post.py` and `tasks_app.py` as an argument the reader can see. Nothing
the owner observes changes: the same requests go out in the same order with the same headers, the
same counts come back, and the existing integration tests are the proof.

## 2. Out of scope

- No change to any request, payload, header, status rule or count. Byte for byte the same traffic,
  field for field the same `PostReport`.
- No new dependency, no new setting, no new CLI command, no new error message, no schema change.
- **Discord idempotency stays as it is** (Q5-A). `send_messages` still sends no `Idempotency-Key`
  and no `nonce`; a lost reply to a card post can still produce a second message, exactly as today.
  The roadmap row requires the existing Discord retry behaviour to stay pinned, so this is recorded
  in §9, not fixed.
- No change to `post_pending`'s incomplete pre-filter (`discord_post.py:104-112`). Its `keep` calls
  all happen before the first send; the two tasks loops keep their interleaved skips. See D4.
- No change to `store`, `checkpoint.py`, `alerts.py` beyond its one import and one annotation, or
  `service.py` beyond its one import and two annotations.
- `outlook.py:254`, `gmail.py:265` and `extractor.py:236` build the same hardened `httpx.Client` and
  are **not** touched (Q1-A). They are provider and model clients, not queued delivery.
- No table-driven `_handle` dispatch and no reconciliation of the `_slash`-versus-press refusal
  asymmetry (Q7-A). Both are interaction code; 4q's §9 raised them and 4r re-records them.
- `docs/architecture.md` has no module inventory to update (it names no module in `src/mailroom/`),
  so there is nothing to add there.

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | Where does the shared code live? | One new module, `src/mailroom/send_loop.py`, holding `PostReport`, `Attempt`, `open_client`, `json_id`, `no_id`, `keep` and `send_queue`. It imports `httpx`, `mailroom.discord_layout` and `mailroom.store` and nothing else from `mailroom`, so it sits below `discord_post.py`, `tasks_app.py` and `alerts.py`. (Q1-A) |
| D2 | How generic is the driver? | One driver for all three loops. The caller passes a per-item `attempt` builder, the tuple of accepted status codes, the id extractor and the mark callback; the driver owns only iteration, the transport-error branch, the status branch, the id branch and the counting. Token fetch, URL, payload and `Idempotency-Key` stay in the caller. (Q2-A) |
| D3 | How does an item get skipped? | `attempt(item)` returns `None`. The caller has already called `send_loop.keep(store, item_id)`; the driver only adds 1 to `skipped` and moves on. This is exactly what `send_tasks:68-71` and `_send_links:109-112` do today. (Q2-A plus Q2-C) |
| D4 | Does `post_pending` use the skip path? | No. It keeps its pre-filter loop (`discord_post.py:104-112`) and its `replace(..., skipped=kept)`. Folding its `incomplete` check into `attempt` would move every `keep` alert behind the first send, so a round that stopped early would stop queueing `incomplete:` notices for later items — an observable change in `tests/integration/test_post_incomplete.py`. "Where their semantics actually agree" does not reach this one. |
| D5 | What does a destination with no reply id pass? | `send_loop.no_id`, which returns `""` for any reply. The link loop needs no id (`mark_link_sent` takes only the item id) and accepts any 200/201 today; a named helper keeps the driver branchless instead of making `identify` optional. |
| D6 | Where do `PostReport` and `keep` live, and who imports them? | Both move to `send_loop.py` with **no compatibility re-export** from `discord_post` (Q3-A). Every importer is updated: 4 modules under `src/` and 10 test files, import lines only. `discord_post.py` and `tasks_app.py` reach them as `send_loop.PostReport` through `from mailroom import send_loop`, so no module re-exports a name it does not own. |
| D7 | What happens to `TIMEOUT_SECONDS`? | `discord_post.TIMEOUT_SECONDS` stays at 30.0 and is now passed to `send_loop.open_client`. `tasks_app` gains `TIMEOUT_SECONDS = 30.0`, replacing the literal at `tasks_app.py:55`, which matches how `gmail.py:16`, `outlook.py:16` and `extractor.py:28` each name their own timeout. |
| D8 | `waiting` when the task loop stops | Unchanged (Q4-A): `waiting` is the remainder of the loop that stopped. When the task loop stops, `_send_links` is not reached, `store.queue_linked()` does not run, and a follow-up answered against an already-sent task is neither counted nor queued. §6 step 7 states it; a new test in `tests/integration/test_send_links.py` pins it. |
| D9 | Tests | Two new integration tests — one for D8, one for "only finally approved fields leave the service" (Q8-A) — plus a new `tests/integration/test_send_loop.py` for the driver itself. `send_loop.py` is appended to `scripts/critical_modules.txt` and to the Critical modules list in `docs/testing.md` (Q6-A). No existing test assertion changes. |
| D10 | Carried over from the clarifying round | The accepted-status tuples stay destination-specific: `(200, 201)` for the tasks app, `(200,)` for Discord. `_task_id` keeps its `is_task_id` path check on top of the shared extractor. `TasksUnavailable("not configured")` and `DiscordUnavailable("not configured")` keep their text, their place and their redundant `from None`. The `bool` returns of `mark_task_sent`, `mark_link_sent` and `mark_posted` stay ignored, as today. |

## 4. Files

### Create

| Path | Change |
| --- | --- |
| `src/mailroom/send_loop.py` | New module: module docstring, `PostReport`, `Attempt`, `open_client`, `json_id`, `no_id`, `keep`, `send_queue`. |
| `tests/integration/test_send_loop.py` | New tests for `send_queue`, `json_id`, `no_id` and `open_client` against `httpx.MockTransport` and a throwaway item type, covering every line and branch of the new module. |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/discord_post.py` | Delete `PostReport` (21-26), `keep` (73-74) and `_message_id` (127-134). Line 6 becomes `from mailroom import __version__, clock, keychain, send_loop`. Rewrite `open_discord_http` (29-30) and the body of `send_messages` (33-62) per §5; its annotation becomes `-> send_loop.PostReport` and its empty-pending early return becomes `send_loop.PostReport(posted=0, waiting=0, stopped="")`. `post_pending`'s annotation becomes `-> send_loop.PostReport`; its body keeps `replace(send_messages(...), skipped=kept)` and its `keep` call becomes `send_loop.keep`. Drop the now-unused `Sequence`/`Callable` imports only if they are unused (`Sequence` and `Callable` are still used by `send_messages`'s signature, so line 1 stays). `TIMEOUT_SECONDS`, `DiscordUnavailable`, `incomplete`, `_wanted` are untouched. |
| `src/mailroom/tasks_app.py` | Delete the `from mailroom.discord_post import PostReport, keep` import (6). Add `from mailroom import send_loop` above `from mailroom.config import Settings`. Add `TIMEOUT_SECONDS = 30.0` and `ACCEPTED = (200, 201)` beside `_TASK_ID` (9). Rewrite `open_tasks_http` (54-55), `send_tasks` (58-88), `_task_id` (91-98) and `_send_links` (101-128) per §5. `task_key`, `task_payload`, `is_task_id`, `link_payload` and `TasksUnavailable` are untouched. `import httpx` stays (the `http: httpx.Client` parameters). |
| `src/mailroom/alerts.py` | Line 7 becomes `from mailroom import clock, send_loop`; line 10 becomes `from mailroom.discord_post import DiscordUnavailable, send_messages`; `post_alerts`'s annotation (54) becomes `-> send_loop.PostReport`. The `body` builder, the `nonce`, `enforce_nonce` and the `mark_alert_posted` lambda (59-79) are untouched. |
| `src/mailroom/service.py` | Add `send_loop,` to the `from mailroom import (...)` block (11-22), between `providers` and `tasks_app`. Line 25 becomes `from mailroom.discord_post import DiscordUnavailable`. The two `PostReport` annotations in `_status` (307) and `_tasks` (320) become `send_loop.PostReport`. No call site and no status text changes. |
| `tests/integration/test_send_tasks.py` | Line 13 becomes `from mailroom.send_loop import PostReport`, re-sorted after `from mailroom.config import ...`. Add one test (§7). No existing assertion changes. |
| `tests/integration/test_send_links.py` | Line 13 becomes `from mailroom.send_loop import PostReport`. Add `C = "c" * 32` beside `A, B` (21) and `THIRD` beside `FOLLOW` (22), and one test (§7). No existing assertion changes. |
| `tests/integration/test_send_messages.py` | Line 6 becomes two imports: `from mailroom.discord_post import send_messages` and `from mailroom.send_loop import PostReport`, in isort order. |
| `tests/integration/test_discord_post.py` | Lines 11-15 become `from mailroom.discord_post import DiscordUnavailable, post_pending` plus `from mailroom.send_loop import PostReport` after `from mailroom.record import Record` (17). |
| `tests/integration/test_discord_post_more.py` | Line 8 becomes `from mailroom.discord_post import open_discord_http` plus `from mailroom.send_loop import PostReport`. |
| `tests/integration/test_post_combined.py` | Line 13 becomes `from mailroom.discord_post import post_pending` plus `from mailroom.send_loop import PostReport`. |
| `tests/integration/test_alert_post.py` | Line 9 becomes `from mailroom.discord_post import DiscordUnavailable` plus `from mailroom.send_loop import PostReport`. |
| `tests/integration/test_alerts_more.py` | Line 12 becomes `from mailroom.discord_post import DiscordUnavailable` plus `from mailroom.send_loop import PostReport`. |
| `scripts/critical_modules.txt` | Append `send_loop.py` after `interaction_second.py` (43). |
| `docs/testing.md` | Add a `send_loop.py` bullet to the Critical modules list after the `interaction_second.py` bullet (63-64), naming Phase 4r. Required by `docs/testing.md:29`. |
| `docs/roadmap.md` | Set the 4r row's Status cell (line 123) from `Planned` to `Implemented`. See §5 "Roadmap updates". |
| `docs/progress.md` | Append the Phase 4r entry in the house style of the 4q entry. |

The complete set of importers is the grep for `from mailroom.discord_post import ...PostReport|keep`:
`src/mailroom/tasks_app.py:6`, `src/mailroom/service.py:25`, `src/mailroom/alerts.py:10`,
`tests/integration/test_alerts_more.py:12`, `test_send_tasks.py:13`, `test_send_messages.py:6`,
`test_discord_post.py:11`, `test_alert_post.py:9`, `test_send_links.py:13`,
`test_post_combined.py:13`, `test_discord_post_more.py:8`. Nothing else in the repository names
`PostReport` or `keep` in an import. In every test file the new import is placed in isort order:
`mailroom.send_loop` sorts after `mailroom.record` and before `mailroom.store`.

## 5. Interfaces

### `src/mailroom/send_loop.py` (new)

```python
"""One queued-delivery loop: post each pending item, stop at the first failure, report the counts."""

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
```

Notes the coder must not drift from:

- `waiting` is `len(pending) - index`, not a count of unattempted items. A skipped item earlier in
  the tuple is therefore still inside the remainder, exactly as in all three loops today
  (`discord_post.py:54`, `tasks_app.py:80`, `:121`).
- `posted` and `skipped` are keyword-only seeds so `_send_links` can continue the running totals
  that `send_tasks` started. Nothing else passes them.
- `keep` is byte for byte `discord_post.keep` (`discord_post.py:73-74`), key and text included, so
  the `incomplete:<item>` alert key stays the same for an item queued before this change.
- `no_id`'s unused parameter is fine: `ruff` runs with `select = ["E", "F", "I", "B", "UP"]`
  (`pyproject.toml:37`), which has no unused-argument rule.

### `src/mailroom/discord_post.py`

```python
def open_discord_http() -> httpx.Client:
    return send_loop.open_client(TIMEOUT_SECONDS)


def send_messages[T](
    settings: Settings,
    http: httpx.Client,
    pending: Sequence[T],
    body: Callable[[T], dict[str, object]],
    mark: Callable[[T, str], object],
) -> send_loop.PostReport:
    if not pending:
        return send_loop.PostReport(posted=0, waiting=0, stopped="")
    token = keychain.get_secret(L.TOKEN_NAME)
    url = f"{L.API_URL}/channels/{settings.discord_channel_id}/messages"
    headers = {
        "Authorization": f"Bot {token}",
        "User-Agent": L.USER_AGENT.format(version=__version__),
    }
    return send_loop.send_queue(
        http,
        pending,
        lambda item: send_loop.Attempt(url, body(item), headers),
        (200,),
        send_loop.json_id,
        mark,
    )
```

The signature, the `if not pending` early return **before** `keychain.get_secret`, and the one
accepted status code are all unchanged. `post_pending` keeps its body exactly as it is apart from
the annotation and `send_loop.keep(store, post.item_id)` at line 108.

### `src/mailroom/tasks_app.py`

```python
TIMEOUT_SECONDS = 30.0
ACCEPTED = (200, 201)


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
```

Parity points, branch by branch:

| Condition | Old | New |
| --- | --- | --- |
| Unconfigured url | `TasksUnavailable("not configured")` before any read (`:59-60`) | unchanged, still before `queue_approved` |
| Missing approval or stored record | `keep` + `skipped += 1` + `continue` (`:68-71`) | `attempt` returns `None` after `keep`; driver counts |
| Transport error on a task | `PostReport(posted, len(pending) - index, "network", skipped)` (`:79-80`) | same expression inside `send_queue` |
| Status not 200/201 | `str(response.status_code)` (`:81-82`) | `accepted=ACCEPTED` → same string |
| Task reply id missing, not text, empty or over 100 characters, or not path-safe | `_task_id` → `"response"` (`:83-85`, `:91-98`) | `_task_id` over `json_id` → same `"response"` |
| Task sent | `mark_task_sent(item_id, task_id)`, `posted += 1` (`:86-87`) | the `mark` lambda, driver counts |
| Task loop finished | falls through to `_send_links(..., posted, skipped)` (`:88`) | `report.stopped == ""` → same call with the same two seeds |
| Task loop stopped | the `return` inside the loop skips `_send_links` entirely | `report.stopped != ""` → `return report` |
| Missing stored record for a link | `keep` + `skipped += 1` (`:109-112`) | `attempt` returns `None` |
| Link reply | no id check at all (`:122-126`) | `send_loop.no_id` → never `"response"` |
| Link sent | `mark_link_sent(item_id)`, `linked += 1` (`:126-127`) | the `mark` lambda ignoring the empty id; `posted` seed carries the task total |

`is_task_id("")` is already `False` (`_TASK_ID` requires 1 to 100 characters), so folding the empty
string into the `not is_task_id(found)` test keeps `{"id": ""}` answering `"response"`, which
`tests/integration/test_send_tasks.py:102` pins.

### Errors and configuration

No new setting, no new environment variable, no new constant text, no new schema, no new dependency.
`TasksUnavailable("tasks app unavailable (not configured)")` and
`DiscordUnavailable("discord unavailable (not configured)")` keep their text and their trigger. No
message gains email text, a model reply, a secret or a library exception string: `send_queue` reports
a failure as `"network"`, a bare status code or `"response"` and never touches
`response.text`, the exception or the payload.

### Roadmap updates

Per the "Keeping progress current" rule in `AGENTS.md` and the level legend at `docs/roadmap.md:7`
(planned → specified → implemented → verified → done). The coder edits the 4r row by its content, not
by a line number that may have shifted.

- At the coder's finish: set the 4r row's Status cell (line 123) to `Implemented`. Leave the status
  line (line 5), the next-build-order line (line 11) and the Phase 4e-4t bullet (near line 55)
  alone — 4r is not done until the verifier's PASS.
- In the commit that carries the verifier's PASS: set the 4r Status cell to `Done`, change line 5 to
  `Done through Phase 4r; next is Phase 4s.` with its phase ranges updated, update the
  next-build-order line and the Phase 4e-4t bullet, and update finding row 7 in the coverage table
  (line 146) so 4r is no longer listed as outstanding.

## 6. Data flow

1. **A round starts.** `service.run_round` (`service.py:68`) calls `_status(health, …,
   lambda: tasks_app.send_tasks(store, settings, http))` (`:94`), then `discord_post.post_pending`
   (`:97`), then `alerts.post_alerts` (`:99`). Order, status text and the `health` bookkeeping are
   unchanged.
2. **Tasks are queued.** `send_tasks` refuses an empty `settings.tasks_url` with
   `TasksUnavailable("not configured")`, then `store.queue_approved()`
   (`store/tasks.py:49`) inserts a row for every approval that is not a drop.
3. **Each task is resolved.** `send_queue` walks `store.pending_tasks()`
   (`store/tasks.py:68`, ordered by `queued_at, item_id`) and calls `attempt`, which reads
   `store.approval(task.item_id)` and `store.get(task.provider, task.message_id)`. A missing
   approval or a cleared message row queues one `incomplete:<item>` alert through `send_loop.keep`
   and returns `None`, so the driver counts it in `skipped` and the row stays queued — 4i's guard,
   unmoved.
4. **The attempt is posted.** `attempt` returns `Attempt(f"{tasks_url}/tasks", task_payload(task,
   approval, stored.record.link, settings.time_zone), {"Idempotency-Key": task_key(provider,
   message_id)})`. Because the payload is built from `store.approval(...)` at send time, only the
   title and deadline the owner finally approved leave the service; a checkpoint 1 answer's title
   never does.
5. **The reply decides.** A `TransportError` ends the round with `"network"`; a status outside
   `(200, 201)` ends it with that code as text; a reply whose `id` is absent, not text, empty, over
   100 characters or not path-safe ends it with `"response"`. In every case `waiting` is
   `len(pending_tasks) - index` and the row keeps `task_id IS NULL`, so the next round retries it
   under the same `Idempotency-Key` and the tasks app creates one task.
6. **A sent task is marked.** `store.mark_task_sent(item_id, task_id)` (`store/tasks.py:79`) stamps
   `task_id` and `sent_at` from `clock.now()`, and the driver adds 1 to `posted`.
7. **Links follow, or do not.** If the task loop stopped, `send_tasks` returns its report and
   `_send_links` never runs: `store.queue_linked()` is not called, so a follow-up answered against an
   already-sent task is neither queued nor counted in `waiting`. `waiting` means "the rest of the
   loop that stopped", and `tests/integration/test_send_links.py` pins it both ways (D8). If the task
   loop finished, `_send_links` runs with `posted` and `skipped` seeded from the task report.
8. **Each link is resolved and posted.** `store.queue_linked()` (`store/tasks.py:103`) inserts a row
   for every `link` answer whose post has a `follows`; `store.pending_links()` (`:123`) returns only
   those whose target task already has a `task_id`. `attempt` reads the stored record, keeps and
   skips a cleared one, and otherwise posts `link_payload` to
   `{tasks_url}/tasks/{link.task_id}/links` under the same `Idempotency-Key` shape. Any accepted
   status marks the link sent through `store.mark_link_sent(item_id)` (`:135`); `send_loop.no_id`
   means a link reply is never inspected.
9. **Discord cards.** `post_pending` still refuses an unconfigured channel, calls
   `store.queue_notified()`, then pre-filters `store.pending_posts()`: an incomplete chain gets
   `send_loop.keep` and raises `kept`, before any send. The filtered tuple goes to `send_messages`,
   which returns early when it is empty — so an empty round still reads no token — then fetches the
   bot token, builds the URL and headers once, and hands `send_queue` a `(200,)` accepted tuple,
   `send_loop.json_id` and a `mark` closing over `store.mark_posted`. `post_pending` patches
   `skipped=kept` in with `dataclasses.replace`, as today.
10. **Alerts.** `post_alerts` is unchanged: the same `body` with `nonce` and `enforce_nonce`, the
    same `mark_alert_posted` lambda, now through the shared driver underneath `send_messages`.
11. **Owner ping.** `service._busy_round` still calls `discord_post.send_messages` directly
    (`service.py:207`) with its own `body` and its `pinged` mark. Nothing in that call changes.
12. **Counts are read.** `_status` (`service.py:307`) and `_tasks` (`:320`) read the same four
    `PostReport` fields from the same module-level type, now imported as `send_loop.PostReport`. The
    status lines the owner sees are byte for byte the same.

## 7. Tests

Synthetic data only: invented senders, subjects, bodies, links and ids, as in the existing files. No
network: `tests/conftest.py` blocks everything but 127.0.0.1 and Unix sockets, and every test here
drives `httpx.MockTransport`.

### New: `tests/integration/test_send_loop.py`

The driver takes an `httpx.Client` and no store, but it belongs beside the loops it serves, so it
goes in the integration layer with `tests/integration/test_send_messages.py`, which tests
`send_messages` the same way. Each test builds `httpx.Client(transport=httpx.MockTransport(handler))`
over a local handler and a throwaway frozen dataclass `Item(item_id: str)`.

| Test | Checks |
| --- | --- |
| `test_an_empty_queue_posts_nothing_and_reports_its_seeds` | `send_queue(http, (), …, posted=2, skipped=1)` returns `PostReport(2, 0, "", 1)` and the handler is never called. |
| `test_each_attempt_carries_its_url_payload_and_headers` | Two items, both accepted: the handler sees two requests with the urls, JSON bodies and headers the `attempt` builder returned, in order, and `mark` was called once per item with the extracted id. |
| `test_a_skipped_item_is_counted_and_never_posted` | `attempt` returns `None` for the first of two items: one request only, `PostReport(posted=1, waiting=0, stopped="", skipped=1)`, and `mark` was never called for the skipped item. |
| `test_a_transport_error_stops_the_round_and_counts_the_remainder` | Three items, the second raising `httpx.ConnectError`: `PostReport(1, 2, "network", 0)` and no third request. |
| `test_an_unaccepted_status_is_reported_as_its_code` | `accepted=(200, 201)`: a 201 is accepted, a 503 gives `stopped="503"` and a 200 given `accepted=(201,)` gives `stopped="200"`. Pins that the tuple, not a range, decides. |
| `test_a_reply_without_a_usable_id_stops_the_round` | `identify` returning `None` gives `stopped="response"`, `posted` unchanged and `mark` never called. |
| `test_a_skipped_item_still_counts_inside_the_remainder` | A skip before a failure: `waiting` is `len(pending) - index`, so the skipped item is inside the remainder. The parity pin for §5. |
| `test_json_id_reads_only_a_string_id` | `json_id` returns the id for `{"id": "x"}`; `None` for a non-JSON body, `{"other": 1}`, `{"id": 7}` and a JSON list. |
| `test_no_id_accepts_any_reply` | `no_id(httpx.Response(200))` is `""`, so `send_queue` marks on any accepted status. |
| `test_open_client_ignores_proxies_and_redirects` | `open_client(30.0)` has `trust_env` and `follow_redirects` `False` and `timeout == httpx.Timeout(30.0)`; the client is closed in a `finally`. |
| `test_keep_queues_one_incomplete_notice` | `keep(store, "item-1")` queues an alert with key `incomplete:item-1` and the `L.ALERT_INCOMPLETE` text, unpinged. Uses a real store opened on a temporary data dir, as the existing incomplete tests do. |

### New: `tests/integration/test_send_tasks.py::test_only_the_approved_title_and_deadline_are_sent`

Q8's pin. Uses the file's existing `store`, `settings` fixtures, `send` helper and `BODY`/`DUE`
constants:

```python
def test_only_the_approved_title_and_deadline_are_sent(store: Store, settings: Settings) -> None:
    fake = FakeTasksApp()
    item = store.post("gmail", "m1").item_id
    store.record_answer(item, "yes", "Draft title from the email")
    store.record_approval(item, "approve", "Pay the bill", DUE)
    assert send(store, settings, fake) == PostReport(posted=1, waiting=0, stopped="")
    (request,) = fake.requests
    assert json.loads(request.content) == BODY
```

`BODY` carries `"title": "Pay the bill"` and `DUE`'s deadline, so the assertion fails if the payload
ever reads the checkpoint 1 answer instead of the approval.

### New: `tests/integration/test_send_links.py::test_a_stopped_task_round_leaves_a_sendable_link_unqueued`

D8's pin. The file gains `C = "c" * 32` and `THIRD = replace(RECORD, message_id="m3",
link="https://mail.google.com/mail/#all/m3")`. The test builds its own store so it can fix three ids,
in the shape of `test_a_follow_up_days_after_the_task_is_still_linked` (132-149):

1. `fixed_ids(monkeypatch, A, B, C)`; add `RECORD`, triage, `queue_notified()` → `A`; approve `A`
   with `record_answer(A, "yes", "Pay the bill")` and
   `record_approval(A, "nodeadline", "Pay the bill", None)`.
2. `follow_up(store)` → `B`, the follow-up card on `A`; `store.record_answer(B, "link", "")`.
3. Add `THIRD`, triage, `queue_notified()` → `C`; approve `C` the same way with a different title.
4. `fake.failures.extend([None, httpx.Response(503)])`. The first round asserts
   `PostReport(posted=1, waiting=1, stopped="503")`, `len(fake.requests) == 2`, `store.link(B) is
   None` — no link row was even queued — and `fake.links == {}`.
5. The second round asserts `PostReport(posted=2, waiting=0, stopped="")` and
   `list(fake.links) == ["gmail:m2"]`: the retried task and the waiting link both land, one link in
   the tasks app.

Both tasks are inserted by one `queue_approved` statement and so share a `queued_at`; `pending_tasks`
orders by `queued_at, item_id`, and `A < C`, so `m1` is always attempted before `m3`.

### Changed: existing tests

Import lines only, in the ten files listed in §4. No assertion, fixture, parametrisation or test name
changes anywhere.

### Unchanged: the regression net

These files must pass untouched apart from their import line, and they are the proof of parity:

- `tests/integration/test_send_tasks.py` — keyed single send, the seven-way failure
  parametrisation (503, 409, network, not-json, id-not-text, id-empty, id-too-long), the lost reply
  resent under the same key, a failure stopping the round with the rest queued, a dropped or
  undecided item never sent, and the client's `trust_env`/`follow_redirects`.
- `tests/integration/test_send_links.py` — a follow-up sent once, a link waiting while its task
  cannot be sent, the four-way failure parametrisation resent under its key, a task id that cannot
  name a path, and a follow-up days later.
- `tests/integration/test_send_incomplete.py` — the `skipped` counts and a failed send after a kept
  task, which is the one file that exercises the driver's skip branch next to its stop branches.
- `tests/integration/test_discord_post.py` and `test_discord_post_more.py` — each email posted once,
  a failed send stopping the round and retried next time, a failure after one post keeping the
  first, a lost reply never making a second message, nothing-to-post reading no token, a missing
  token sending nothing, and the `response`/401 paths. These are the pinned Discord retry
  behaviour the roadmap row names.
- `tests/integration/test_send_messages.py` — the driver's contract as `send_messages` exposes it:
  nothing to send reads no token, order and the mark id, a failure stopping the round, a missing
  token.
- `tests/integration/test_post_incomplete.py`, `test_post_followup.py`, `test_post_combined.py` —
  the pre-filter and card paths through `post_pending`.
- `tests/integration/test_alert_post.py` and `test_alerts_more.py` — a failed alert never doubled,
  and the `network`/`response` reports.
- `tests/integration/test_service_*.py` — the status lines built from `PostReport`.

### Formatting note

`ruff format` wraps the new signatures and the `send_queue` call sites; write them as `ruff format`
would, at `line-length = 100` (`pyproject.toml:32`), so
`.venv/bin/python -m ruff format --check .` passes on the first run.

## 8. Acceptance criteria

1. **AC1** — `src/mailroom/send_loop.py` exists and defines exactly `PostReport`, `Attempt`,
   `open_client`, `json_id`, `no_id`, `keep` and `send_queue`, with the signatures in §5. Its only
   imports are `collections.abc`, `dataclasses`, `httpx`, `mailroom.discord_layout` and
   `mailroom.store`; it imports nothing from `discord_post`, `tasks_app`, `alerts`, `service` or
   `checkpoint`.
2. **AC2** — `src/mailroom/discord_post.py` no longer defines `PostReport`, `keep` or `_message_id`:
   `grep -n "class PostReport\|^def keep\|_message_id" src/mailroom/discord_post.py` returns nothing.
   It still defines `TIMEOUT_SECONDS`, `DiscordUnavailable`, `open_discord_http`, `send_messages`,
   `incomplete`, `post_pending` and `_wanted`.
3. **AC3** — No module outside `send_loop.py` posts to a queue by hand:
   `grep -n "http.post\|httpx.TransportError" src/mailroom/discord_post.py src/mailroom/tasks_app.py`
   returns nothing, and `send_queue` is called exactly once in `send_messages`, once in `send_tasks`
   and once in `_send_links`.
4. **AC4** — `send_messages` keeps the signature in §5, returns `send_loop.PostReport(posted=0,
   waiting=0, stopped="")` before `keychain.get_secret` when `pending` is empty, and builds the token,
   URL and headers exactly once per call. `tests/integration/test_send_messages.py`'s
   nothing-to-send-reads-no-token case passes unedited.
5. **AC5** — Success codes stay destination-specific: `tasks_app.ACCEPTED == (200, 201)` is the tuple
   passed by both tasks loops, and `send_messages` passes `(200,)`. No accepted-status tuple appears
   in `send_loop.py`.
6. **AC6** — Keyed sends are unchanged: both `attempt` builders in `tasks_app.py` set
   `{"Idempotency-Key": task_key(provider, message_id)}` and nothing else; `send_messages` sets no
   `Idempotency-Key`; `alerts.post_alerts` still sets `nonce` and `enforce_nonce: True`.
   `tests/integration/test_send_tasks.py::test_an_approved_task_is_sent_once_under_its_key`,
   `::test_a_lost_reply_is_resent_under_the_same_key_after_the_text_is_cleared`,
   `tests/integration/test_send_links.py::test_a_failed_link_stays_queued_and_is_resent_under_its_key`
   and `tests/integration/test_alert_post.py`'s never-doubled case all pass unedited.
7. **AC7** — Mark callbacks stay at the caller: `mark_task_sent`, `mark_link_sent`, `mark_posted` and
   `mark_alert_posted` each appear exactly once in the diff's `src/`, in `tasks_app.py`,
   `tasks_app.py`, `discord_post.py` and `alerts.py` respectively, and none of them is named in
   `send_loop.py`.
8. **AC8** — Discord retry behaviour is pinned, not changed:
   `tests/integration/test_discord_post.py` and `test_discord_post_more.py` pass with only their
   import lines changed, and `send_messages` adds no nonce, no idempotency key and no retry.
9. **AC9** — A retry after a send-or-mark interruption still creates one external task and one
   external link: the four-way link failure parametrisation and the seven-way task failure
   parametrisation pass unedited, and `FakeTasksApp.tasks`/`.links` hold one entry per key in each.
10. **AC10** — `waiting` semantics are those in D8 and §6 step 7:
    `tests/integration/test_send_links.py::test_a_stopped_task_round_leaves_a_sendable_link_unqueued`
    passes, `store.queue_linked()` appears only inside `_send_links`, and `send_tasks` calls
    `_send_links` only when `report.stopped == ""`.
11. **AC11** — Only finally approved fields leave the service:
    `tests/integration/test_send_tasks.py::test_only_the_approved_title_and_deadline_are_sent`
    passes, and `task_payload` is called with `store.approval(task.item_id)` read inside `attempt`,
    so the payload is built per attempt rather than ahead of the round.
12. **AC12** — The three stopping reports come from one place: `grep -c '"network"'
    src/mailroom/send_loop.py` is `1`, and `grep -rn '"network"\|"response"'
    src/mailroom/discord_post.py src/mailroom/tasks_app.py` returns nothing.
13. **AC13** — No compatibility re-export: `grep -rn "from mailroom.discord_post import" src tests |
    grep -E "PostReport|\bkeep\b"` returns nothing, and `PostReport` and `keep` are defined only in
    `src/mailroom/send_loop.py`.
14. **AC14** — Exactly the files in §4 change: two created, sixteen modified. `git diff
    tests/integration/` shows, outside the three new tests and the two new module-level constants in
    `test_send_links.py`, only import lines — no assertion, fixture or test name is edited.
15. **AC15** — `scripts/critical_modules.txt` lists `send_loop.py`, and the critical-coverage section
    of `scripts/check.py` reports 100% line and branch coverage for `send_loop.py`,
    `discord_post.py`, `tasks_app.py`, `alerts.py` and `service.py`.
16. **AC16** — `docs/testing.md` has a `send_loop.py` bullet in the Critical modules list naming
    Phase 4r, as `docs/testing.md:29` requires.
17. **AC17** — `docs/roadmap.md`'s 4r row Status cell reads `Implemented` at the coder's finish (not
    `Done`), and the status line at line 5, the next-build-order line at line 11 and the Phase 4e-4t
    bullet are untouched until the verifier's PASS commit, per §5 "Roadmap updates".
18. **AC18** — `docs/progress.md` has a new Phase 4r entry in the 4q house style: title and date,
    tests, new public names (`send_loop`: `PostReport`, `Attempt`, `open_client`, `json_id`, `no_id`,
    `keep`, `send_queue`; `tasks_app`: `TIMEOUT_SECONDS`, `ACCEPTED`), changed files, deviations,
    follow-ups — every field present, each list with at least one `  - ` line.
19. **AC19** — No new dependency, setting, error message or schema: `pyproject.toml` and
    `requirements*.txt` are unchanged, no new third-party `import` appears in the diff,
    `src/mailroom/config.py` and `src/mailroom/schema.py` are untouched, and the `tasks app
    unavailable (not configured)` and `discord unavailable (not configured)` texts are unchanged.
20. **AC20** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **`discord_post.PostReport` still resolves as an attribute.** `discord_post` imports the module
  (`from mailroom import send_loop`) rather than the name, so nothing re-exports `PostReport`; but
  `alerts`, `service` and the tests must be checked by AC13, because a missed import line would keep
  working through `mailroom.discord_post.PostReport` only if someone wrote it as an attribute. Nobody
  does today, and nobody should start.
- **The driver's generic parameters are the price of removing the copies.** `send_queue` takes six
  arguments and two keyword seeds. A caller that passes the wrong accepted tuple or the wrong
  extractor is a type-correct bug; §5's parity table and AC5, AC6 and AC12 exist to catch it. A
  narrower driver (one per destination) would not remove the duplication the row names.
- **`no_id` is a hole by design.** A link reply is never inspected, exactly as today. If the tasks app
  ever starts returning a link id worth recording, the link loop needs its own extractor and
  `mark_link_sent` needs a second column; neither is in this row.
- **Discord posting is still not retry-safe at the transport.** `send_messages` sends no
  `Idempotency-Key` and no `nonce`, so a lost reply to a card post can produce a second message
  (`alerts.py:69-70` shows the fix that alerts already use). Out of scope by Q5-A; the roadmap row
  requires the current behaviour to stay pinned. **Open** for a later phase, which must decide
  whether a card nonce can be derived from `item_id` within Discord's 25-character limit.
- **The owner-visible `waiting` count is still partial by design** (D8). When the task round stops,
  a follow-up that could have been sent is neither queued nor counted. §6 step 7 and AC10 make it a
  stated rule rather than an accident, but it remains a thing the owner may want changed later; doing
  so would change the counts two existing tests assert.
- **Open, deferred again:** the `_slash`-versus-press refusal asymmetry (4p §9, 4q §9 and D-Q7 here)
  and a table-driven `_handle` dispatch (4q §9, `phase-04q…md:767-769`). Both are interaction code,
  not queued delivery; Phase 4t is the better moment, and the asymmetry still needs the owner's
  decision about which way it should go.
- **Open:** `docs/architecture.md` names no module in `src/mailroom/`, so `safe_text.py` (4o §9),
  `interaction_*.py` (4p §9) and now `send_loop.py` are all absent from it. Whether that document
  should carry a module inventory at all is a documentation decision, not this row's.
- **Coverage of `send_loop.py` depends on tests in three files.** The skip branch is driven by
  `tests/integration/test_send_incomplete.py` and the new `test_send_loop.py`; the `"response"`
  branch by the task and Discord tests. If `scripts/check.py` reports a missed branch, the fix is a
  case in `tests/integration/test_send_loop.py`, not a change to the driver.
