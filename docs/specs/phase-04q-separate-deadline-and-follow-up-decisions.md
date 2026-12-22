# Phase 4q: Separate deadline and follow-up decisions

Roadmap entry: `docs/roadmap.md:122` — "Extract second-checkpoint, combined-card and follow-up
handlers; share the write-or-already-answered/update-card sequence and repeated title-form
construction. Preserve 4i's incomplete-chain guards." Audit finding 5 (`docs/roadmap.md:144`).
Previous phase: `docs/specs/phase-04p-separate-interaction-dispatch-and-first-answers.md`, done at
commit 7e2eb82 and verified in `docs/reviews/phase-04p-separate-interaction-dispatch-and-first-answers.md`.

## 1. Goal

Phase 4p lifted the gate and the checkpoint 1 answers out of `src/mailroom/interactions.py`, leaving
a 427-line file that still holds every checkpoint 2, combined-card and follow-up handler, two copies
of the task-form validation, two copies of the write-or-already-answered/update-card tail, and two
copies of the title-input payload. This phase moves the remaining answer logic into
`src/mailroom/interaction_second.py` and every form concern into `src/mailroom/interaction_forms.py`,
leaving `interactions.py` as the dispatcher the owner can read in one screen: `handle_interaction`,
`_handle`, `_slash`, `_full_text`, `_trust`. It also dissolves `_form_reply`, the function 4p left
behind, so that one answer-state machine in `_handle` serves both a button press and a form submit
instead of two copies that can drift. Nothing the owner sees on Discord changes: every reply, every
card update and every outcome string is the same, which is what the existing integration tests
check.

## 2. Out of scope

- No change to what Discord shows. Every ephemeral text, card payload and outcome string is byte for
  byte what it is today.
- No new dependency, no new setting, no new CLI command, no new error message, no schema change.
- No change to the refusal asymmetry between `_slash` and a press. 4p's open question
  (`phase-04p…md:580-584`) stays open: the shared condition is extracted, the two refusal styles are
  not reconciled.
- No change to `store`, `checkpoint.py`, `discord_post.py`, `commands.py` or `gateway.py`.
- `_full_text` and `_trust` stay in `interactions.py` (Q6-A). They are per-card actions, not
  checkpoint 2 decisions, and the roadmap row does not name them.
- `_slash` stays in `interactions.py` (Q6-A). Moving it into `interaction_routing.py` is not in this
  row.
- The stale 4p status line at `docs/roadmap.md:5` and the stale bullet at `:55` are being fixed
  separately. This phase touches only the 4q row and, at the verifier's PASS, the status line.

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | How many modules? | Two: `src/mailroom/interaction_second.py` for the combined-card, checkpoint 2 and follow-up handlers, and `src/mailroom/interaction_forms.py` for building, reading and validating forms plus the shared finish. (Q1-B) |
| D2 | What happens to `_form_reply`? | It is dissolved. The kind-5 `title` branch is hoisted into `_handle` **after** the combined-card dispatch, then the one answer-state machine at `_handle:88-100` routes kind 5 to `S.task_submission` and kind 3 to `S.second_answer`. A `kind == 5 and found is None` guard returns `DEFERRED_UPDATE` and `"ignored"` so every current outcome string survives. (Q2-B) |
| D3 | How is the write-or-already/update-card tail shared? | `Q.record_and_update(event, store, http, record, verdict, item_id, wrote, result)`. Each caller performs its own `store.record_*` write and passes the boolean; the helper owns the refusal and the card update. (Q3-A) |
| D4 | How are the owner and channel checks shared? | `R.from_owner(event, settings) -> bool` in `interaction_routing.py`, called from `_slash` and `_handle`. Both refusal styles stay exactly as today. (Q4-A) |
| D5 | Tests | New `tests/unit/test_interaction_forms.py` and `tests/unit/test_interaction_second.py`; both new modules appended to `scripts/critical_modules.txt` and to the Critical modules list in `docs/testing.md`; **no integration test is edited**. (Q5-A) |
| D6 | What stays in `interactions.py`? | `handle_interaction`, `_handle`, `_slash`, `_full_text`, `_trust`, `_COMMAND_NAMES`. (Q6-A) |
| D7 | `_SECOND_ACTIONS` | Moves to `interaction_second.SECOND_ACTIONS`; `_handle` references it there. (Q7-A) |
| D8 | Why do `field_value`, `submitted_title`, `accepted_title` and `title_form` move out of `interaction_first.py`? | Because `interaction_forms.py` must own the shared title-input and modal-envelope builders that `title_form` and `task_form` both need, and `interaction_forms.py` cannot import `interaction_first.py` without a cycle. Reading and validating a submitted form is a form concern, not a checkpoint 1 concern. The layering becomes `forms` → nothing, `first` → `forms`, `second` → `forms` and `first`, `interactions` → `first` and `second`. |
| D9 | `title_form`'s signature | It becomes `title_form(item_id: str, title: str)`, symmetric with `task_form(item_id, title, due)`. Today's prefill expression `proposed(verdict) or record.subject[: L.FORM_TITLE_LIMIT]` (`interaction_first.py:50`) is literally `offer_title(record, verdict)` (`:24-28`), so passing the prefill in is behaviour-preserving. |
| D10 | Carried over from the clarifying round | A kind-5 `title` action on a combined card stays ignored (`interactions.py:155-158`); the double `store.post_by_item(item_id)` call (`:63` and `:67`) collapses to one; 4i's incomplete-chain guard (`:68-70`) is untouched; a failed `store.record_*` write can never produce a card update or a non-`"already"` outcome. |

## 4. Files

### Create

| Path | Change |
| --- | --- |
| `src/mailroom/interaction_forms.py` | New module: module docstring, `labelled`, `title_input`, `modal`, `title_form`, `task_form`, `deadline_prefill`, `field_value`, `submitted_title`, `accepted_title`, `today`, `due_from_field`, `submitted_task`, `record_and_update`. |
| `src/mailroom/interaction_second.py` | New module: module docstring, `SECOND_ACTIONS`, `combined`, `combined_submission`, `finish_combined`, `link`, `second_answer`, `task_submission`, `decide`. |
| `tests/unit/test_interaction_forms.py` | New unit tests covering every line and branch of `interaction_forms.py`, including the three tests moved out of `tests/unit/test_interaction_first.py`. |
| `tests/unit/test_interaction_second.py` | New unit tests for the parts of `interaction_second.py` that are decidable without a store: the `SECOND_ACTIONS` registration contract. |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/interactions.py` | Delete `_SECOND_ACTIONS` (20), `_combined` (141-172), `_combined_submission` (175-192), `_due_from_field` (195-203), `_finish_combined` (206-226), `_form_reply` (229-248), `_link` (251-276), `_second_answer` (279-334), `_task_form` (337-368), `_deadline_prefill` (371-378), `_task_submission` (381-398), `_today` (401-403), `_decide` (406-427). Rewrite `_handle` (49-100) per §5. Replace the owner-and-channel conditions at `:60-61` and `:110-111` with `R.from_owner(event, settings)`. Collapse `store.post_by_item(item_id)` (`:63`, `:67`) to one call. Drop the now-unused imports: `from datetime import date` (2), `from zoneinfo import ZoneInfo` (3), `from mailroom import clock` (7), `answered_message`, `approved_message` and `checkpoint2_message` from `mailroom.checkpoint` (11), `read_deadline` (14), and `Answer`, `Due`, `Post` from `mailroom.store` (18). Add `from mailroom import interaction_second as S`. |
| `src/mailroom/interaction_first.py` | Delete `accepted_title` (31-34), `submitted_title` (37-38), `field_value` (41-46) and `title_form` (49-68). Add `from mailroom import interaction_forms as Q`; drop `from mailroom.safe_text import is_plain` (13). `title_submission:82` becomes `Q.accepted_title(Q.submitted_title(event["data"]))`; `first_answer:112` becomes `send_callback(http, event, Q.title_form(item_id, offer_title(record, verdict)))`. The module docstring (1-5) drops "and the title form and its submission" from the form-building half and keeps the recorded-before-updated sentence. Keeps `proposed`, `offer_title`, `title_submission`, `first_answer`. |
| `tests/unit/test_interaction_first.py` | Move `test_an_accepted_title_refuses_empty_overlong_and_control_characters` (73-78), `test_a_missing_form_field_reads_as_empty` (81-85) and `test_the_title_form_prefills_and_carries_our_custom_id` (88-101) to `tests/unit/test_interaction_forms.py`. Keep `test_a_proposed_title_falls_back_to_the_subject` (64-70) and the fixtures it needs. |
| `tests/unit/test_interaction_routes.py` | Line 6: import `interaction_forms` instead of `interactions`. Line 50: `interaction_forms.title_form("item", interaction_first.offer_title(RECORD, VERDICT))`. Line 56: `interaction_forms.task_form("item", "title", None)`. The two assertions those lines feed are unchanged. |
| `scripts/critical_modules.txt` | Append `interaction_forms.py` and `interaction_second.py` after `interaction_first.py` (41). |
| `docs/testing.md` | After line 60, add an `interaction_forms.py` bullet and an `interaction_second.py` bullet to the Critical modules list, each naming Phase 4q. Reword the `interaction_first.py` bullet (60) to "the checkpoint 1 answers; Phase 4p, 4q". Required by `docs/testing.md:29`. |
| `docs/roadmap.md` | Set the 4q row's Status cell (line 122) from `Planned` to `Implemented`. See §5 "Roadmap updates". |
| `docs/progress.md` | Append the Phase 4q entry in the house style of the 4p entry. |

No integration test file is created, deleted or edited, and no test assertion anywhere is changed —
only the three moved unit tests and the two import lines in `tests/unit/test_interaction_routes.py`.

## 5. Interfaces

### `src/mailroom/interaction_routing.py`

One function is added, placed after `presser` (83-87) because it reads the same field:

```python
def from_owner(event: dict[str, object], settings: Settings) -> bool: ...
```

```python
def from_owner(event: dict[str, object], settings: Settings) -> bool:
    return (
        presser(event) == settings.discord_owner_id
        and event.get("channel_id") == settings.discord_channel_id
    )
```

This is the negation of the two identical conditions at `interactions.py:60-61` and `:110-111`. The
module gains `from mailroom.config import Settings`. Nothing else in the module changes, and neither
refusal style changes: `_slash` still answers a foreign presser with an ephemeral `L.NOT_YOURS_TEXT`
and `"refused"`, and `_handle` still answers one with a silent `L.DEFERRED_UPDATE` and `"ignored"`.

### `src/mailroom/interaction_forms.py`

Module docstring in the leaf-utility style: this module builds the two modals, reads a submitted
one, validates the title and the deadline, and owns the write-or-already-answered/update-card tail
that every recorded decision ends with. It holds no routing and no answer policy. It imports
`discord_layout`, `interaction_routing`, `checkpoint.approved_message`, `deadlines.read_deadline`,
`safe_text.is_plain`, `config.Settings`, `record.Record`, `clock` and `store`, and it imports
nothing from `interaction_first` or `interaction_second`.

```python
def labelled(label: str, component: dict[str, object]) -> dict[str, object]: ...
def title_input(value: str | None) -> dict[str, object]: ...
def modal(
    action: str, item_id: str, heading: str, rows: list[dict[str, object]]
) -> dict[str, object]: ...
def title_form(item_id: str, title: str) -> dict[str, object]: ...
def task_form(item_id: str, title: str, due: Due | None) -> dict[str, object]: ...
def deadline_prefill(due: Due | None) -> str | None: ...
def field_value(data: dict[str, object], custom_id: str) -> str: ...
def submitted_title(data: dict[str, object]) -> str: ...
def accepted_title(title: str) -> str | None: ...
def today(settings: Settings) -> date: ...
def due_from_field(data: dict[str, object], settings: Settings) -> Due | None | str: ...
def submitted_task(
    event: dict[str, object], settings: Settings, http: httpx.Client
) -> tuple[str, Due | None] | str: ...
def record_and_update(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    wrote: bool,
    result: str,
) -> str: ...
```

Rename map (bodies move verbatim unless noted):

| Was | Becomes |
| --- | --- |
| `interaction_first.field_value` (41) | `field_value` |
| `interaction_first.submitted_title` (37) | `submitted_title` |
| `interaction_first.accepted_title` (31) | `accepted_title` |
| `interaction_first.title_form` (49) | `title_form`, re-signed per D9 |
| `interactions._task_form` (337) | `task_form`, rebuilt from `title_input`/`modal` |
| `interactions._deadline_prefill` (371) | `deadline_prefill` |
| `interactions._due_from_field` (195) | `due_from_field` |
| `interactions._today` (401) | `today` |
| `interactions._finish_combined` (206) + `_decide` (406) tails | `record_and_update` |

The three shared payload builders. `title_input` takes `None` for "omit the `value` key" and `""`
for "send an empty `value`", which is exactly the difference between
`interaction_first.title_form:59-60` (omits when the prefill is empty) and `interactions._task_form:345`
(always sets it):

```python
def labelled(label: str, component: dict[str, object]) -> dict[str, object]:
    return {"type": 18, "label": label, "component": component}


def title_input(value: str | None) -> dict[str, object]:
    field: dict[str, object] = {
        "type": 4,
        "custom_id": L.FORM_INPUT_ID,
        "style": 1,
        "min_length": 1,
        "max_length": L.FORM_TITLE_LIMIT,
        "required": True,
    }
    if value is not None:
        field["value"] = value
    return field


def modal(
    action: str, item_id: str, heading: str, rows: list[dict[str, object]]
) -> dict[str, object]:
    return {
        "type": L.MODAL,
        "data": {
            "custom_id": f"{L.PREFIX}:{action}:{item_id}",
            "title": heading,
            "components": rows,
        },
    }
```

The two forms, each one call:

```python
def title_form(item_id: str, title: str) -> dict[str, object]:
    row = labelled(L.FORM_LABEL, title_input(title or None))
    return modal(L.FORM_ACTION, item_id, L.FORM_TITLE, [row])


def task_form(item_id: str, title: str, due: Due | None) -> dict[str, object]:
    deadline_field: dict[str, object] = {
        "type": 4,
        "custom_id": L.DEADLINE_INPUT_ID,
        "style": 1,
        "min_length": 0,
        "max_length": L.DEADLINE_LIMIT,
        "required": False,
    }
    prefill = deadline_prefill(due)
    if prefill is not None:
        deadline_field["value"] = prefill
    return modal(
        L.TASK_FORM_ACTION,
        item_id,
        L.TASK_FORM_TITLE,
        [
            labelled(L.FORM_LABEL, title_input(title)),
            labelled(L.DEADLINE_LABEL, deadline_field),
        ],
    )
```

`title_form` passes `title or None` so an empty prefill omits `value`, as today. `task_form` passes
`title` unchanged so an empty title still sends `"value": ""`, as today. The deadline field is not
factored out: there is only one of it.

`submitted_task` is the shared validation that `_combined_submission:184-191` and
`_task_submission:390-397` each spell out. It sends its own refusal and returns the outcome string,
or returns the accepted pair:

```python
def submitted_task(
    event: dict[str, object], settings: Settings, http: httpx.Client
) -> tuple[str, Due | None] | str:
    title = accepted_title(submitted_title(event["data"]))
    if title is None:
        send_callback(http, event, private_reply(L.BAD_TITLE_TEXT))
        return "bad-title"
    due = due_from_field(event["data"], settings)
    if due == "bad":
        send_callback(http, event, private_reply(L.BAD_DEADLINE_TEXT))
        return "bad-deadline"
    return title, due
```

The `tuple | str` return matches the idiom already in the file it comes from: `due_from_field`
returns `Due | None | str` with the sentinel `"bad"` (`interactions.py:195-203`). Callers branch on
`type(parsed) is str`.

`record_and_update` is the tail shared by `finish_combined` and `decide` (D3). The caller has
already done its own write:

```python
def record_and_update(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    wrote: bool,
    result: str,
) -> str:
    if not wrote:
        send_callback(http, event, private_reply(L.ALREADY_TEXT))
        return "already"
    recorded = store.approval(item_id)
    send_callback(
        http,
        event,
        {"type": L.UPDATE_MESSAGE, "data": approved_message(record, verdict, item_id, recorded)},
    )
    return result
```

`wrote` is read before anything is sent, so a `False` write ends the call with `L.ALREADY_TEXT` and
`"already"` and cannot reach `store.approval` or the card update. That is the guarantee the
acceptance target calls "a failed update cannot manufacture a second approval", and it is the same
ordering as today's `_finish_combined:217-219` and `_decide:418-420`.

`today` keeps reading the clock through the module, per the determinism rule in `AGENTS.md`:

```python
def today(settings: Settings) -> date:
    name = settings.time_zone or "UTC"
    return clock.now().astimezone(ZoneInfo(name)).date()
```

### `src/mailroom/interaction_second.py`

Module docstring: the checkpoint 2 decisions (approve, change the title or deadline, no deadline,
drop), the combined card that asks both questions at once, and the follow-up card's "already
linked". Every decision is written before the card is updated, so a repeat press finds it and is
refused. It imports `discord_layout as L`, `interaction_first as F`, `interaction_forms as Q`,
`send_callback`/`private_reply` from `interaction_routing`, `answered_message` and
`checkpoint2_message` from `checkpoint`, `Settings`, `Record`, and `Answer`, `Due`, `Post`, `Store`,
`Verdict` from `store`.

```python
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
) -> str: ...
def combined_submission(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str: ...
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
) -> str: ...
def link(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    post: Post,
    item_id: str,
) -> str: ...
def second_answer(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
    found: Answer,
) -> str: ...
def task_submission(
    event: dict[str, object],
    store: Store,
    settings: Settings,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str: ...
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
) -> str: ...
```

Rename map:

| Was (`interactions.py`) | Becomes |
| --- | --- |
| `_SECOND_ACTIONS` (20) | `SECOND_ACTIONS` |
| `_combined` (141) | `combined`, with `kind: object` tightened to `kind: int` |
| `_combined_submission` (175) | `combined_submission`, body shortened to `Q.submitted_task` |
| `_finish_combined` (206) | `finish_combined`, tail replaced by `Q.record_and_update` |
| `_link` (251) | `link` |
| `_second_answer` (279) | `second_answer` |
| `_task_submission` (381) | `task_submission`, body shortened to `Q.submitted_task` |
| `_decide` (406) | `decide`, tail replaced by `Q.record_and_update` |

`kind` is narrowed to `int` because `handle_interaction:32` has already proved it is an `int` in
`R.KINDS`; the comparison `kind == 5` at `_combined:155` is unchanged.

The three functions whose bodies change shape:

```python
def finish_combined(...) -> str:
    wrote = store.record_combined(item_id, outcome, title, due)
    return Q.record_and_update(event, store, http, record, verdict, item_id, wrote, "approved")


def decide(...) -> str:
    wrote = store.record_approval(item_id, outcome, title, due)
    return Q.record_and_update(event, store, http, record, verdict, item_id, wrote, result)


def combined_submission(...) -> str:
    parsed = Q.submitted_task(event, settings, http)
    if type(parsed) is str:
        return parsed
    title, due = parsed
    return finish_combined(event, store, http, record, verdict, item_id, "change", title, due)


def task_submission(...) -> str:
    parsed = Q.submitted_task(event, settings, http)
    if type(parsed) is str:
        return parsed
    title, due = parsed
    return decide(event, store, http, record, verdict, item_id, "change", title, due, "approved")
```

Inside `combined`, the two form calls become `Q.task_form(item_id, F.offer_title(record, verdict), verdict.due)`
(`was interactions.py:166`) and inside `second_answer`, `Q.task_form(item_id, found.title, verdict.due)`
(was `:303`). Every branch order, every outcome string and every refusal in `combined`, `link` and
`second_answer` is otherwise byte for byte what it is today, including the combined card's refusal
of a kind-5 action that is not `L.TASK_FORM_ACTION` (D10, was `:155-158`).

### `src/mailroom/interactions.py`

`handle_interaction` keeps its signature and its body exactly:

```python
def handle_interaction(
    event: dict[str, object], store: Store, settings: Settings, http: httpx.Client
) -> str: ...
```

`_handle` keeps its signature and becomes, in full:

```python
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
```

Two structural points, both load-bearing:

1. **`post` is fetched once** (D10). The gate now tests `post is None` on the single fetched value
   instead of calling `store.post_by_item` at `:63` and again at `:67`. The fetch moves above the
   owner check, which is a read of a post row keyed by an id the presser supplied; it reaches no
   email text and sends nothing, so a foreign presser still learns nothing and still gets the same
   silent `DEFERRED_UPDATE` and `"ignored"`.
2. **The kind-5 `title` branch sits below the combined dispatch**, not above it. Above it, a title
   submit on a combined card would reach `F.title_submission`; below it, `S.combined` still refuses
   it (D10). That ordering is what `tests/integration/test_interactions_combined.py:149` pins.

Parity of the dissolved `_form_reply`, branch by branch, for a kind-5 submit on a non-combined card:

| Condition | Old (`_form_reply:239-248`) | New (`_handle`) |
| --- | --- | --- |
| `action == L.FORM_ACTION` | `F.title_submission` | hoisted branch → `F.title_submission` |
| no stored answer | `DEFERRED_UPDATE`, `"ignored"` | `found is None` + `kind == 5` → `DEFERRED_UPDATE`, `"ignored"` |
| answer not `yes`/`edit`, or an approval exists | `L.ALREADY_TEXT`, `"already"` | falls through the `yes`/`edit`-and-no-approval test → `L.ALREADY_TEXT`, `"already"` |
| otherwise | `_task_submission` | `kind == 5` → `S.task_submission` |

No other kind-5 action can reach these lines: `R.routed(kind, action)` admits only the two actions
registered for kind 5 in `L.ACTIONS` (`discord_layout.py:253-267`), `FORM_ACTION` and
`TASK_FORM_ACTION`.

### Errors and configuration

No new setting, no new environment variable, no new constant text, no new schema, no new dependency.
`DiscordUnavailable` is still raised from `R.send_callback` with `"network"` and
`str(response.status_code)`, and from `handle_interaction` with `"not configured"`. Every ephemeral
text — `L.ALREADY_TEXT`, `L.BAD_TITLE_TEXT`, `L.BAD_DEADLINE_TEXT`, `L.INCOMPLETE_TEXT`,
`L.NOT_YOURS_TEXT`, `L.NO_SENDER_TEXT`, `L.BUSY_TEXT`, `R.UNAVAILABLE` — keeps its current constant
and its current trigger. No message gains email text, a model reply, a secret or a library exception
string.

### Roadmap updates

Per the "Keeping progress current" rule in `AGENTS.md` and the level legend at `docs/roadmap.md:7`
(planned → specified → implemented → verified → done). Phase 4p is Done as of 7e2eb82 and its PASS
review; the stale status line is being corrected separately, so the coder edits the 4q row by its
content, not by a line number that may have shifted.

- At the coder's finish: set the 4q row's Status cell (line 122) to `Implemented`. Leave the status
  line (line 5), the next-build-order line (line 11) and the Phase 4e-4t bullet (line 55) alone —
  4q is not done until the verifier's PASS.
- In the commit that carries the verifier's PASS: set the 4q Status cell to `Done`, change line 5 to
  `Done through Phase 4q; next is Phase 4r.` with its phase ranges updated, update the next-build-order
  line and the Phase 4e-4t bullet, and update finding row 5 in the coverage table (lines 143-148) so
  4q is no longer listed as outstanding.

## 6. Data flow

Steps 1 to 5 are unchanged from 4p except where named.

1. **An interaction arrives.** `gateway.py` hands the event to
   `interactions.handle_interaction(event, store, settings, http)`, which refuses an unconfigured
   owner or channel with `DiscordUnavailable("not configured")`, checks the event is a dict, that
   `type` is an int in `R.KINDS`, and that `R.addressable(event)` holds.
2. **Shape.** `R.well_formed(event, kind)` as today: a malformed kind 2 gets an ephemeral
   `R.UNAVAILABLE`, anything else a `DEFERRED_UPDATE`; both return `"ignored"`.
3. **Slash commands.** For kind 2, `_handle` calls `_slash`, which checks the command name, then
   `R.from_owner(event, settings)`, refusing a foreign presser or channel with an ephemeral
   `L.NOT_YOURS_TEXT` and `"refused"`, else delegating to `handle_command`.
4. **The gate.** `R.pressed_action(event)` yields `(action, item_id)`. `_handle` fetches
   `post = store.post_by_item(item_id)` once, then refuses in one block when
   `R.from_owner(event, settings)` is false, `R.routed(kind, action)` is false, or `post is None`.
   Every refusal is a silent `DEFERRED_UPDATE` and `"ignored"`. The owner and channel test is now
   literally the same expression the slash path uses, so the two cannot drift; only the refusal
   style still differs (§2).
5. **Incomplete chain.** `incomplete(store, post)` sends an ephemeral `L.INCOMPLETE_TEXT` and returns
   `"incomplete"` before any answer, decision or form is reached. Untouched (4i).
6. **Show full text and trust.** `_full_text` and `_trust` stay in `interactions.py`, reached only
   after step 4. The body never leaves an ephemeral reply.
7. **The follow-up card's link button.** `S.link` refuses a non-follow-up card with a
   `DEFERRED_UPDATE` and `"ignored"`, refuses a second press with `L.ALREADY_TEXT` and `"already"`,
   then writes `store.record_answer(item_id, "link", "")` **before** sending the
   `answered_message` card update, which is what makes a repeat press find the answer.
8. **The combined card.** `S.combined` refuses any press after an answer exists with
   `L.ALREADY_TEXT`. A kind-5 submit that is not `L.TASK_FORM_ACTION` is ignored; one that is goes
   to `S.combined_submission`. A `yes`, `edit` or `drop` press is ignored (the combined card does
   not carry them). `notask` and `mute` go to `F.first_answer`. `change`, or anything when the model
   proposed no title, opens `Q.task_form(item_id, F.offer_title(record, verdict), verdict.due)` and
   returns `"form"`. `approve` keeps `verdict.due`; `nodeadline` drops it. Both end in
   `S.finish_combined`.
9. **Checkpoint 1 answers.** With no stored answer, a kind-3 press that is not in
   `S.SECOND_ACTIONS` (and is not `edit` on a follow-up card) reaches `F.first_answer`, which still
   records before it updates. `edit`, or `yes` with no proposed title, now replies with
   `Q.title_form(item_id, F.offer_title(record, verdict))` — the same payload as today, built from
   `Q.title_input` and `Q.modal`.
10. **The title form comes back.** Kind 5 with `L.FORM_ACTION` on a non-combined card goes straight
    from `_handle` to `F.title_submission` — no `_form_reply` in between. It refuses a second
    submission with `L.ALREADY_TEXT`, validates with `Q.accepted_title(Q.submitted_title(...))`,
    records the answer, then updates the card.
11. **Checkpoint 2 decisions.** With a stored `yes` or `edit` answer and no approval yet, a kind-3
    press reaches `S.second_answer`: `yes`/`edit` re-renders the checkpoint 2 card (`"again"`),
    `notask`/`mute` are refused with `L.ALREADY_TEXT`, `change` opens
    `Q.task_form(item_id, found.title, verdict.due)` (`"form"`), `approve` with no deadline is
    ignored, and `approve`, `nodeadline` and `drop` each call `S.decide`.
12. **The task form comes back.** With the same stored state, a kind-5 submit reaches
    `S.task_submission`, which calls `Q.submitted_task` — an empty, overlong or control-character
    title gets `L.BAD_TITLE_TEXT` and `"bad-title"`; an unparseable deadline gets
    `L.BAD_DEADLINE_TEXT` and `"bad-deadline"` — then `S.decide` with outcome `"change"`.
13. **Recording a decision.** `S.decide` calls `store.record_approval` and `S.finish_combined` calls
    `store.record_combined`; each passes the boolean to `Q.record_and_update`. A `False` write — a
    concurrent writer got there first — sends `L.ALREADY_TEXT` and returns `"already"` without
    reading the approval or touching the card. A `True` write is followed by `store.approval(item_id)`
    and one `L.UPDATE_MESSAGE` carrying `approved_message`. The write always precedes the send, so a
    retried press records one decision and sends no second task or link.
14. **Rendering.** Every card update is still built by a `checkpoint.py` builder reading the
    `discord_layout` rows that `L.ACTIONS` registers, and both modals are now built by
    `Q.modal`, so every `custom_id` the owner can press or submit still carries an action the gate
    in step 4 accepts. `tests/unit/test_interaction_routes.py` is what keeps the two sides aligned.

## 7. Tests

Synthetic data only: invented senders, subjects, bodies and ids, as in the existing files. No
network: `tests/conftest.py` blocks everything but 127.0.0.1 and Unix sockets.

### New: `tests/unit/test_interaction_forms.py`

Reuses the `RECORD`, `EXTRACTION`, `VERDICT` and `UNREAD_VERDICT` fixtures from
`tests/unit/test_interaction_first.py:10-61`, imported or copied as the moved tests need.

| Test | Checks |
| --- | --- |
| `test_an_accepted_title_refuses_empty_overlong_and_control_characters` | Moved from `test_interaction_first.py:73-78` unchanged except the module alias. |
| `test_a_missing_form_field_reads_as_empty` | Moved from `:81-85` unchanged except the module alias. |
| `test_the_title_form_prefills_and_carries_our_custom_id` | Moved from `:88-101`, re-expressed against `title_form(item_id, title)`: a proposed title prefills, a subject fallback prefills, and an empty title omits the `value` key entirely. |
| `test_the_task_form_carries_both_fields_and_our_custom_id` | `task_form("item-1", "Pay the bill", DUE)` has `custom_id` `f"{L.PREFIX}:{L.TASK_FORM_ACTION}:item-1"`, two labelled rows, the title field at index 0 with `custom_id` `L.FORM_INPUT_ID` and `max_length` `L.FORM_TITLE_LIMIT`, and the deadline field at index 1 with `custom_id` `L.DEADLINE_INPUT_ID`, `required` `False` and `min_length` `0`. |
| `test_an_empty_task_title_is_still_sent_as_an_empty_value` | `task_form("item-1", "", None)["data"]["components"][0]["component"]["value"] == ""` and the deadline field has no `value` key. This is the parity pin for `title_input(None)` versus `title_input("")`. |
| `test_a_deadline_prefills_as_a_date_or_a_date_and_a_twelve_hour_time` | `deadline_prefill(None) is None`; a date-only `Due` gives the ISO date; midnight gives `12:00 am`; noon gives `12:00 pm`; `13:05` gives `1:05 pm`; `09:30` gives `9:30 am`. Covers both branches of `shown = due.time.hour % 12 or 12` and both suffixes. |
| `test_a_blank_deadline_field_is_no_deadline_and_a_bad_one_is_refused` | `due_from_field` returns `None` for an empty field, `"bad"` for unparseable text, and a `Due` for a readable one. Uses `tests/support.fixed_times` so `today` is deterministic. |
| `test_the_day_is_read_in_the_configured_zone` | `today(settings)` with `time_zone=""` falls back to `UTC`, and with a named zone returns that zone's date, driven by `fixed_times`. |
| `test_a_task_submission_is_refused_by_title_then_by_deadline` | `submitted_task` returns `"bad-title"` for an empty title and never looks at the deadline; returns `"bad-deadline"` for a good title with unreadable text; returns the `(title, due)` pair otherwise. Each refusal sends exactly one ephemeral carrying `L.BAD_TITLE_TEXT` or `L.BAD_DEADLINE_TEXT`, asserted through `FakeDiscord.callbacks`. |
| `test_a_failed_write_is_refused_and_updates_no_card` | `record_and_update(..., wrote=False, result="approved")` returns `"already"`, the single callback carries `L.ALREADY_TEXT`, and no `L.UPDATE_MESSAGE` is sent. The store's `approval` is a fake that fails the test if it is called. This is AC13's probe. |
| `test_a_successful_write_updates_the_card_with_the_given_result` | `record_and_update(..., wrote=True, result="dropped")` returns `"dropped"` and sends one `L.UPDATE_MESSAGE` whose data is `approved_message(...)`. |

### New: `tests/unit/test_interaction_second.py`

| Test | Checks |
| --- | --- |
| `test_every_second_action_is_registered_for_a_press` | Every action in `S.SECOND_ACTIONS` is in `L.ACTIONS` with value `3`, and the set is exactly `{"approve", "change", "nodeadline", "drop"}`. Pins D7: the moved constant still names only actions the gate admits as presses. |

The rest of `interaction_second.py` is already driven end to end by the eight existing integration
files, which is how the same code reached full coverage inside `interactions.py`. Coverage is
measured per file, so it follows the code to its new module without a new test.

### Changed: existing tests

| Path | Change |
| --- | --- |
| `tests/unit/test_interaction_first.py` | Three tests move out (see above). The file keeps `test_a_proposed_title_falls_back_to_the_subject` (64-70) and whichever of the fixtures at 10-61 it still needs. No assertion is rewritten. |
| `tests/unit/test_interaction_routes.py` | Lines 6, 50 and 56 only, per §4. The two assertions — that the title modal's action is `L.FORM_ACTION` and the task modal's is `L.TASK_FORM_ACTION`, and that both are registered for kind 5 — are unchanged. |

### Unchanged: the regression net

No file under `tests/integration/` is edited. These are the files that must pass untouched, and they
are the proof of behaviour parity:

`tests/integration/test_interactions.py`, `test_interactions_more.py`, `test_interactions_second.py`,
`test_interactions_second_more.py`, `test_interactions_combined.py`,
`test_interactions_combined_more.py`, `test_interactions_followup.py`,
`test_interactions_incomplete.py`, `test_interactions_busy.py`,
`test_interaction_input_boundaries.py`, `test_gateway_input.py`.

Four of their cases are worth naming because they are exactly the ones a careless rewrite of
`_handle` would break:

- `test_interactions_combined.py:149 test_a_title_form_on_a_combined_card_is_ignored` — the ordering
  in §5, point 2.
- `test_interactions_second.py:252 test_a_task_form_before_yes_or_after_an_answer_changes_nothing` —
  the two `found` branches of the dissolved `_form_reply`.
- `test_interactions_combined_more.py:38 test_a_combined_decision_another_writer_already_stored_is_refused`
  — `record_and_update` with `wrote=False`.
- `test_interactions_incomplete.py:113 test_a_combined_card_whose_message_row_is_gone_approves_nothing`
  — the 4i guard at step 5.

### Formatting note

`ruff format` wraps the long signatures in the new modules; write them as `ruff format` would, so
`.venv/bin/python -m ruff format --check .` passes on the first run.

## 8. Acceptance criteria

1. **AC1** — `src/mailroom/interaction_forms.py` exists and defines exactly `labelled`,
   `title_input`, `modal`, `title_form`, `task_form`, `deadline_prefill`, `field_value`,
   `submitted_title`, `accepted_title`, `today`, `due_from_field`, `submitted_task` and
   `record_and_update`, with the signatures in §5. It imports nothing from `mailroom.interaction_first`
   or `mailroom.interaction_second`.
2. **AC2** — `src/mailroom/interaction_second.py` exists and defines exactly `SECOND_ACTIONS`,
   `combined`, `combined_submission`, `finish_combined`, `link`, `second_answer`, `task_submission`
   and `decide`, with the signatures in §5.
3. **AC3** — `src/mailroom/interactions.py` defines exactly `handle_interaction`, `_handle`,
   `_slash`, `_full_text`, `_trust` and `_COMMAND_NAMES`. `grep -n "_form_reply\|_combined\|_decide\|_task_form\|_task_submission\|_second_answer\|_due_from_field\|_today\|_deadline_prefill\|_link\|_SECOND_ACTIONS" src/mailroom/interactions.py`
   returns nothing. The file is under 160 lines.
4. **AC4** — `_handle` is byte for byte the body in §5: `store.post_by_item` appears exactly once in
   the file, `R.from_owner(event, settings)` appears in both `_handle` and `_slash`, and the
   `kind == 5 and action == L.FORM_ACTION` branch appears **below** the `post.card == "combined"`
   branch.
5. **AC5** — `interaction_routing.from_owner(event, settings) -> bool` exists, and
   `grep -c "discord_owner_id" src/mailroom/interactions.py` returns `1` (the
   `handle_interaction` configuration check at line 27 only).
6. **AC6** — `_slash` still answers a foreign presser or channel with an ephemeral
   `L.NOT_YOURS_TEXT` and `"refused"`, and the press path still answers the same situation with a
   silent `L.DEFERRED_UPDATE` and `"ignored"`. 4p's open question is recorded, not resolved.
7. **AC7** — `src/mailroom/interaction_first.py` no longer defines `accepted_title`,
   `submitted_title`, `field_value` or `title_form`, keeps `proposed`, `offer_title`,
   `title_submission` and `first_answer`, and no longer imports `safe_text.is_plain`.
8. **AC8** — `interaction_forms.title_form(item_id, title)` returns the same payload today's
   `interaction_first.title_form(record, verdict, item_id)` returns for the same prefill, including
   omitting the `value` key when the prefill is empty, and
   `interaction_forms.task_form(item_id, "", None)` still sends `"value": ""` for the title field.
9. **AC9** — `finish_combined` and `decide` each contain exactly one `store.record_*` call and end
   in `Q.record_and_update(...)`. No `approved_message` call remains in
   `src/mailroom/interaction_second.py` or `src/mailroom/interactions.py`.
10. **AC10** — `combined_submission` and `task_submission` each call `Q.submitted_task` once and
    contain no `L.BAD_TITLE_TEXT` or `L.BAD_DEADLINE_TEXT` literal; both constants appear in
    `src/mailroom/interaction_forms.py` exactly once each.
11. **AC11** — `handle_interaction` still has the signature in §5, still returns `str`, and still
    raises `DiscordUnavailable("not configured")` for an empty owner or channel id. `gateway.py` is
    unchanged.
12. **AC12** — The 4i incomplete-chain guard runs before any answer, decision or form: in `_handle`
    the `incomplete(store, post)` block precedes every `S.` and `F.` call, and
    `tests/integration/test_interactions_incomplete.py` passes unedited.
13. **AC13** — A failed write cannot manufacture a second approval:
    `tests/unit/test_interaction_forms.py::test_a_failed_write_is_refused_and_updates_no_card`
    passes, and in `record_and_update` the `if not wrote` return precedes every `store.approval` and
    every `L.UPDATE_MESSAGE`.
14. **AC14** — Repeated presses still record one decision and send no second task or link:
    `tests/integration/test_interactions_second.py`, `test_interactions_second_more.py`,
    `test_interactions_combined.py`, `test_interactions_combined_more.py` and
    `test_interactions_followup.py` all pass with no edit, and `git diff --stat tests/integration/`
    is empty.
15. **AC15** — Persisted custom ids still work: `tests/unit/test_interaction_routes.py` passes with
    only lines 6, 50 and 56 changed, and `L.ACTIONS` (`discord_layout.py:253-267`) is unchanged, so
    a button or modal posted before this change is still routed.
16. **AC16** — Every existing test outside the three moved cases and the two changed import lines
    passes without being edited; `git diff` touches no test assertion.
17. **AC17** — `scripts/critical_modules.txt` lists `interaction_forms.py` and
    `interaction_second.py`, and the critical-coverage section of `scripts/check.py` reports 100%
    line and branch coverage for both, for `interaction_first.py` and for `interactions.py`.
18. **AC18** — `docs/testing.md` has an `interaction_forms.py` bullet and an `interaction_second.py`
    bullet in the Critical modules list, each naming Phase 4q, and the `interaction_first.py` bullet
    now says "the checkpoint 1 answers".
19. **AC19** — `docs/roadmap.md`'s 4q row Status cell reads `Implemented` at the coder's finish (not
    `Done`), and the status line at line 5, the next-build-order line at line 11 and the Phase 4e-4t
    bullet at line 55 are untouched until the verifier's PASS commit, per §5 "Roadmap updates".
20. **AC20** — `docs/progress.md` has a new Phase 4q entry in the 4p house style: title and date,
    tests, new public names, changed files, deviations, follow-ups — every field present, each list
    with at least one `  - ` line.
21. **AC21** — No new dependency: `pyproject.toml` and `requirements*.txt` are unchanged, and no new
    `import` of a third-party package appears in the diff.
22. **AC22** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **The module split touches `interaction_first.py`, which 4p just created.** Four of its functions
  move to `interaction_forms.py` (D8). This is unavoidable: the shared title-input and modal-envelope
  builders cannot live in a module that `interaction_first.py` imports *and* that imports
  `interaction_first.py`. The cost is three moved unit tests and two import lines in
  `tests/unit/test_interaction_routes.py`. If the owner would rather keep `interaction_first.py`
  frozen, the fallback is to leave `title_form` duplicated and drop `title_input`/`modal` from the
  scope — but then the roadmap row's "repeated title-form construction" is not delivered and 4q
  would have to be re-specified.
- **`title_form` changes signature.** `title_form(item_id, title)` replaces
  `title_form(record, verdict, item_id)`. Argument order is deliberately different, not just
  reordered, so a stale call site is a `TypeError` rather than a silently wrong card. The only call
  sites are `interaction_first.first_answer:112` and `tests/unit/test_interaction_routes.py:50`.
- **`submitted_task` returns `tuple[str, Due | None] | str`.** A caller that forgets the
  `type(parsed) is str` check would unpack a string into `title, due` and raise. Both call sites are
  in §5 verbatim. The idiom is the one `due_from_field` already uses, so it is not new to the
  reader, but it is the least pleasant interface in this phase. An alternative — raising a small
  exception — was not taken because this codebase does not use exceptions for owner input.
- **`_handle` is now 45 lines with eleven branches.** It is longer than any function 4p left behind.
  Splitting it further would reintroduce the two-module kind-5 path that this phase removes. Phase
  4r or 4t may want a table-driven dispatch; that is not this row.
- **`post` is fetched before the owner check.** §5 argues this leaks nothing — no send, no email
  text, same outcome. The verifier should confirm there is no observable difference for a foreign
  presser, since this is the one ordering change in the gate.
- **Open, deferred again:** the `_slash`-versus-press refusal asymmetry (4p §9, D4 and §2). The
  condition is now shared; the refusal style is not. Reconciling it changes what Discord shows and
  would break existing tests, so it needs its own phase and the owner's decision about which way it
  should go.
- **Open:** whether `_full_text` and `_trust` belong in `interactions.py` at all. Q6-A keeps them.
  Phase 4t's end-to-end work may be a better moment to decide.
