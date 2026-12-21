# Phase 4p: Separate interaction dispatch and first answers

Roadmap entry: `docs/roadmap.md:121`. Covers finding 5 (large dispatcher and silently missing
routes). Previous phase: 4o, share safe text and card primitives
(`docs/specs/phase-04o-share-safe-text-and-card-primitives.md`).

## 1. Goal

`src/mailroom/interactions.py` is 649 lines holding every Discord interaction concern at once: the
five ordered guards in `handle_interaction` (`:41-63`), eleven more ordered branches in `_handle`
(`:66-117`), the HTTP callback plumbing, the first-checkpoint answer handlers, the second-checkpoint
handlers, the combined-card handlers and the forms. This phase splits the two concerns the roadmap
names — request routing and first-checkpoint answers — into two new modules, leaving
`handle_interaction` as the facade with its guard order and return strings untouched.

It also closes the silent half of the finding: nothing today checks that every `custom_id` a card
emits has a route. The action names live as three hand-maintained frozensets in `interactions.py`
(`:19-35`) while the buttons that emit them live in `discord_layout.py` rows, so an action could be
added to a row and silently fall through to `"ignored"`, or linger in a frozenset with no button.
One `ACTIONS` registration beside the rows becomes the single source, the frozensets derive from
it, and a contract test fails if the two sides ever disagree.

Nothing the owner sees changes. Every payload sent to Discord and every string returned by
`handle_interaction` stays identical; the existing integration tests are the regression net.

## 2. Out of scope

- Any behaviour change. No new refusals, no new error messages, no changed payloads, no changed
  return strings (D5).
- The second-checkpoint handlers (`_second_answer` `:495`, `_task_form` `:553`, `_task_submission`
  `:597`, `_decide` `:622`, `_deadline_prefill` `:587`, `_today` `:617`) and the combined-card
  handlers (`_combined` `:320`, `_combined_submission` `:360`, `_due_from_field` `:380`,
  `_finish_combined` `:391`). They stay in `interactions.py`; Phase 4q covers them.
- `_form_reply` (`:414`). It is a router, not a first-checkpoint handler, and it calls both
  `_submission` (moving) and `_task_submission` (staying), so moving it would create an import
  cycle. It stays with the sequencer (D3).
- `_slash` (`:178`), `_trust` (`:243`), `_link` (`:436`) and `_full_text` (`:232`). They are not
  first-checkpoint answers and they stay.
- The `_slash` channel-check asymmetry: `_slash:184-186` checks owner **and** channel, while
  `_handle:76-78` checks owner and channel for presses — but `_slash` refuses with
  `L.NOT_YOURS_TEXT` and returns `"refused"` where the press path silently defers. That difference
  is preserved exactly and recorded as an open question in §9 (D5).
- `src/mailroom/checkpoint.py`. The registration lands in `discord_layout.py`, which `checkpoint`
  already imports as `L`, so no card builder changes. No runtime raise in `checkpoint._button`
  (`checkpoint.py:43`) (D4).
- `_SECOND_ACTIONS` (`:34`). It is answer-state logic ("which actions belong to checkpoint 2"), not
  id registration, and stays hand-written in `interactions.py`.
- New dependencies, config fields, CLI commands, schemas, or error messages. None.
- A `Literal` return type for `handle_interaction`. It keeps `-> str`.
- `docs/architecture.md`. Its module inventory is not updated here, same as 4o left it (§9).

## 3. Decisions

Recorded from the owner's answers to the clarifying questions.

1. **D1 — Two new modules.** `src/mailroom/interaction_routing.py` takes the guards plus the
   registration check; `src/mailroom/interaction_first.py` takes the first-checkpoint handlers.
   `interactions.py` keeps the facade and the sequencer.
2. **D2 — One registration in `discord_layout.py`.** A single `ACTIONS: dict[str, int]` mapping an
   action name to the interaction kind that may carry it (3 for a button press, 5 for a form
   submit), placed beside `PREFIX` and the row constants. `PRESS_ACTIONS` and `FORM_ACTIONS` derive
   from it; the hand-maintained `_PRESS_ACTIONS` and `_FORM_ACTIONS` frozensets are deleted.
3. **D3 — Registration is data; the chain stays.** The ordered `if` chain in `_handle:94-117`
   remains the sequencer. `ACTIONS` only feeds the validity guard. No action-to-callable dispatch
   table: the chain's order encodes precedence (`full`/`trust`/`link`, then the combined card, then
   answer state) that a table cannot express without behaviour risk.
4. **D4 — The contract test is the enforcement point.** It asserts both directions — every emitted
   id is registered, and every registered action is emitted — with an explicit exemption tuple for
   actions that could arrive from somewhere other than a card. The tuple is **empty today**: all
   eleven press actions appear in at least one row (see §5, `ACTIONS` table). No runtime raise.
5. **D5 — Strict pure refactor.** Identical payloads and identical return strings. Existing tests
   are the regression net and none may be loosened. The `_slash` asymmetry is recorded, not fixed.
6. **D6 — Explicit expired-press cases.** A well-formed id whose `store.post_by_item` is `None`
   gets its own test asserting `DEFERRED_UPDATE` and `"ignored"`, alongside the existing
   foreign-owner and unknown-action cases.
7. **D7 — Moved names become public.** Any name crossing a module boundary is public, per AC2 of
   Phase 4o ("no module imports a private name from another module"). The rename map is in §5.
8. **D8 — Both new modules are critical.** Added to `scripts/critical_modules.txt` and the Critical
   modules list in `docs/testing.md`, per the rule at `docs/testing.md:29`. `interactions.py` is
   already critical (`scripts/critical_modules.txt:25`), so coverage may not drop by moving code out
   of it.

## 4. Files

### Create

| Path | Change |
| --- | --- |
| `src/mailroom/interaction_routing.py` | New module: module docstring, `KINDS`, `UNAVAILABLE`, `PRESS_ACTIONS`, `FORM_ACTIONS`, `routed`, `is_text`, `addressable`, `well_formed`, `command_shape`, `form_shape`, `presser`, `pressed_action`, `send_callback`, `segment`, `private_reply`. |
| `src/mailroom/interaction_first.py` | New module: module docstring, `proposed`, `offer_title`, `accepted_title`, `submitted_title`, `field_value`, `title_form`, `title_submission`, `first_answer`. |
| `tests/unit/test_interaction_routes.py` | New contract test: the registration matches every emitted button and form id, in both directions. |
| `tests/unit/test_interaction_routing.py` | New unit tests covering every line and branch of `interaction_routing.py`. |
| `tests/unit/test_interaction_first.py` | New unit tests covering every line and branch of `interaction_first.py` not already reached through the facade. |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/discord_layout.py` | Add `ACTIONS` after `FOLLOWUP_SECOND_ROW` (it must follow `FORM_ACTION:70` and `TASK_FORM_ACTION:213`, both of which it references). Extend the module docstring (lines 1-8) to say that `ACTIONS` is the registration every emitted `custom_id` is checked against. |
| `src/mailroom/interactions.py` | Delete `_PRESS_ACTIONS` (19-33), `_FORM_ACTIONS` (35), `_KINDS` (37), `_UNAVAILABLE` (38), `_text` (120-121), `_addressable` (124-135), `_well_formed` (138-151), `_command_shape` (154-162), `_form_shape` (165-175), `_presser` (195-198), `_button` (201-205), `_send` (208-218), `_segment` (221-222), `_private` (225-229), `_proposed` (252-256), `_form` (259-278), `_submission` (281-305), `_submitted_title` (308-309), `_field` (312-317), `_offer_title` (353-357), `_first_answer` (464-492), `_accepted_title` (646-649). Import the replacements and rename every call site. Replace the two action-membership conditions at `:80-81` with one `routed(kind, action)` call. Keep `handle_interaction`, `_handle`, `_slash`, `_full_text`, `_trust`, `_link`, `_form_reply`, the combined handlers, the second-checkpoint handlers, `_SECOND_ACTIONS` and `_COMMAND_NAMES`. Drop the now-unused `urllib.parse` (line 2) and `is_plain` (line 16) imports. |
| `scripts/critical_modules.txt` | Append `interaction_routing.py` and `interaction_first.py`. |
| `docs/testing.md` | Add an `interaction_routing.py` bullet and an `interaction_first.py` bullet to the Critical modules list (lines 27-57), naming Phase 4p. Required by `docs/testing.md:29`. |
| `docs/roadmap.md` | Set the 4p row's Status cell (line 121) from `Planned` to `Implemented`. See §5 "Roadmap updates" for the status line (line 5), the Phase 4e-4t bullet (line 55) and finding row 5 (lines 143-148). |
| `docs/progress.md` | Append the Phase 4p entry in the house style of the 4o entry (`docs/progress.md:348-356`). |

No test file is deleted and no existing test assertion is changed.

## 5. Interfaces

### `src/mailroom/discord_layout.py`

Placed immediately after `FOLLOWUP_SECOND_ROW` (so that `FORM_ACTION` and `TASK_FORM_ACTION` are
already defined above it), with a comment naming it as the registration:

```python
# Phase 4p: the registration. Every custom_id a card or form emits carries one of these actions,
# and the value is the interaction kind that may carry it: 3 a button press, 5 a form submit.
ACTIONS: dict[str, int] = {
    "full": 3,
    "yes": 3,
    "edit": 3,
    "notask": 3,
    "mute": 3,
    "trust": 3,
    "approve": 3,
    "change": 3,
    "nodeadline": 3,
    "drop": 3,
    "link": 3,
    FORM_ACTION: 5,
    TASK_FORM_ACTION: 5,
}
```

The eleven press actions are exactly today's `_PRESS_ACTIONS` (`interactions.py:19-33`) and the two
form actions are exactly today's `_FORM_ACTIONS` (`:35`). Every press action is emitted by at least
one row, which is what makes the reverse contract check pass with an empty exemption tuple:

| Action | Emitted by |
| --- | --- |
| `full` | `FIRST_ROW:19`, `SECOND_BUTTONS:192`, `COMBINED_FIRST_ROW:223`, `FOLLOWUP_FIRST_ROW:239` |
| `yes` | `FIRST_ROW:20`, `FOLLOWUP_FIRST_ROW` |
| `edit` | `FIRST_ROW:21` |
| `notask` | `FIRST_ROW:22`, `COMBINED_FIRST_ROW`, `FOLLOWUP_FIRST_ROW` |
| `mute` | `SECOND_ROW:25`, `COMBINED_SECOND_ROW:230`, `FOLLOWUP_SECOND_ROW:245` |
| `trust` | `SECOND_ROW:26`, `COMBINED_SECOND_ROW`, `FOLLOWUP_SECOND_ROW` |
| `approve`, `change`, `nodeadline` | `SECOND_BUTTONS:192`, `COMBINED_FIRST_ROW:223` |
| `drop` | `SECOND_BUTTONS:192` |
| `link` | `FOLLOWUP_FIRST_ROW:239` |
| `title` (`FORM_ACTION`) | the modal built by `interaction_first.title_form` |
| `task` (`TASK_FORM_ACTION`) | the modal built by `interactions._task_form` |

### `src/mailroom/interaction_routing.py`

Module docstring in the leaf-utility style: this module decides whether an interaction may be acted
on at all — it is the owner, channel, shape and registration gate — and it owns the HTTP callback.
It holds no email text and no answer logic.

```python
KINDS = (2, 3, 5)
UNAVAILABLE = "This interaction is unavailable."
PRESS_ACTIONS = frozenset(action for action, kind in L.ACTIONS.items() if kind == 3)
FORM_ACTIONS = frozenset(action for action, kind in L.ACTIONS.items() if kind == 5)


def routed(kind: int, action: str) -> bool: ...
def is_text(value: object) -> bool: ...
def addressable(event: dict[str, object]) -> bool: ...
def well_formed(event: dict[str, object], kind: int) -> bool: ...
def command_shape(data: dict[str, object]) -> bool: ...
def form_shape(data: dict[str, object]) -> bool: ...
def presser(event: dict[str, object]) -> str: ...
def pressed_action(event: dict[str, object]) -> tuple[str, str]: ...
def send_callback(
    http: httpx.Client, event: dict[str, object], payload: dict[str, object]
) -> None: ...
def segment(token: object) -> str: ...
def private_reply(content: str) -> dict[str, object]: ...
```

Rename map (bodies move verbatim; only the name and the internal call names change):

| Was (`interactions.py`) | Becomes |
| --- | --- |
| `_KINDS` (37) | `KINDS` |
| `_UNAVAILABLE` (38) | `UNAVAILABLE` |
| `_text` (120) | `is_text` |
| `_addressable` (124) | `addressable` |
| `_well_formed` (138) | `well_formed` |
| `_command_shape` (154) | `command_shape` |
| `_form_shape` (165) | `form_shape` |
| `_presser` (195) | `presser` |
| `_button` (201) | `pressed_action` |
| `_send` (208) | `send_callback` |
| `_segment` (221) | `segment` |
| `_private` (225) | `private_reply` |

`_button` is renamed to `pressed_action` because `checkpoint.py:43` already has a different
`_button(action, label, style, item_id)`; two names that differ only by module invite a wrong
import.

`routed` is the only new function. It replaces the two conditions at `interactions.py:80-81`:

```python
def routed(kind: int, action: str) -> bool:
    return L.ACTIONS.get(action) == kind
```

This is behaviour-identical to today. An empty action is unregistered, so `.get("")` is `None` and
`routed` is `False`, matching the `action == ""` arm at `:79`. A form action on a press (`title`
with kind 3) maps to 5, so it is not routed, matching `action not in _PRESS_ACTIONS` at `:80`. A
press action on a form submit (`yes` with kind 5) maps to 3, so it is not routed, matching
`action not in _FORM_ACTIONS` at `:81`.

Imports: `httpx`, `urllib.parse`, `from mailroom import __version__`,
`from mailroom import discord_layout as L`, `from mailroom.discord_post import DiscordUnavailable`.
It must not import `mailroom.interactions`, `mailroom.interaction_first`, `mailroom.checkpoint` or
`mailroom.store`.

### `src/mailroom/interaction_first.py`

Module docstring: the checkpoint 1 answers — yes, edit, not a task, mute — and the title form and
its submission. It states that every answer is recorded before the card is updated, so a repeat
press finds the stored answer and is refused by the caller.

```python
def proposed(verdict: Verdict) -> str: ...
def offer_title(record: Record, verdict: Verdict) -> str: ...
def accepted_title(title: str) -> str | None: ...
def submitted_title(data: dict[str, object]) -> str: ...
def field_value(data: dict[str, object], custom_id: str) -> str: ...
def title_form(record: Record, verdict: Verdict, item_id: str) -> dict[str, object]: ...
def title_submission(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
) -> str: ...
def first_answer(
    event: dict[str, object],
    store: Store,
    http: httpx.Client,
    record: Record,
    verdict: Verdict,
    item_id: str,
    action: str,
    task_title: str = "",
) -> str: ...
```

Rename map (bodies move verbatim):

| Was (`interactions.py`) | Becomes |
| --- | --- |
| `_proposed` (252-256) | `proposed` |
| `_form` (259-278) | `title_form` |
| `_submission` (281-305) | `title_submission` |
| `_submitted_title` (308-309) | `submitted_title` |
| `_field` (312-317) | `field_value` |
| `_offer_title` (353-357) | `offer_title` |
| `_first_answer` (464-492) | `first_answer` |
| `_accepted_title` (646-649) | `accepted_title` |

`accepted_title`, `field_value`, `submitted_title`, `proposed` and `offer_title` move here even
though the combined and second-checkpoint handlers also call them, because they are title and form
primitives first used by the checkpoint 1 path. `interactions.py` imports them back; the dependency
runs one way only.

`title_form` keeps building its `custom_id` as `f"{L.PREFIX}:{L.FORM_ACTION}:{item_id}"`
(was `:274`), unchanged.

Imports: `httpx`, `from mailroom import discord_layout as L`,
`from mailroom.checkpoint import answered_message, checkpoint2_message`,
`from mailroom.interaction_routing import private_reply, send_callback`,
`from mailroom.record import Record`, `from mailroom.safe_text import is_plain`,
`from mailroom.store import Store, Verdict` (the same split between `mailroom.record` and
`mailroom.store` that `interactions.py:15,17` uses today).
It must not import `mailroom.interactions`.

### `src/mailroom/interactions.py`

The facade keeps its exact signature and guard order:

```python
def handle_interaction(
    event: dict[str, object], store: Store, settings: Settings, http: httpx.Client
) -> str: ...
```

Its body changes only by name: `_addressable` → `R.addressable`, `_well_formed` → `R.well_formed`,
`_send` → `R.send_callback`, `_private` → `R.private_reply`, `_UNAVAILABLE` → `R.UNAVAILABLE`,
`_KINDS` → `R.KINDS`. The five guards, their order, their payloads and the returns
`"ignored"` / `"busy"` are untouched, as is the `sqlite3.OperationalError` / `is_busy` arm
(`:59-63`).

In `_handle`, the guard block at `:76-85` becomes:

```python
    action, item_id = R.pressed_action(event)
    if (
        R.presser(event) != settings.discord_owner_id
        or event.get("channel_id") != settings.discord_channel_id
        or not R.routed(kind, action)
        or store.post_by_item(item_id) is None
    ):
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
        return "ignored"
```

Three conditions collapse to one (`action == ""` and the two membership tests). Evaluation order
is preserved: owner, then channel, then registration, then the stored post. Everything from `:86`
to `:117` keeps its current order and wording, with `_first_answer` → `F.first_answer` at `:113`.

Import style: the two new modules are imported as modules with short aliases, because tests stub
`send_callback` through the module attribute:

```python
from mailroom import interaction_first as F
from mailroom import interaction_routing as R
```

`interaction_first.py` imports `private_reply` and `send_callback` by name from
`interaction_routing` (they are pure plumbing, nothing to stub there).

### Errors and configuration

No new error messages, no changed error messages, no new configuration fields, no new CLI commands,
no new schemas, no new dependencies. `DiscordUnavailable` keeps being raised from
`send_callback` with the same constant arguments (`"network"`, `str(response.status_code)`) and
from `handle_interaction` with `"not configured"`. No message gains email text, a model reply or a
library exception string.

### Roadmap updates

Per the "Keeping progress current" rule in `AGENTS.md` and the level legend at `docs/roadmap.md:7`
(planned → specified → implemented → verified → done):

- At the coder's finish: set the 4p row's Status cell (line 121) to `Implemented`. Leave the status
  line (line 5) and the bullet (line 55) alone — 4p is not done until the verifier's PASS.
- In the commit that carries the verifier's PASS: set line 121 to `Done`, change line 5 to
  `Done through Phase 4p; next is Phase 4q.` with its phase ranges updated, update the Phase 4e-4t
  bullet at line 55, and update finding row 5 in the coverage table (lines 143-148) so 4p is no
  longer listed as outstanding.

## 6. Data flow

1. **An interaction arrives.** `gateway.py` hands the event to
   `interactions.handle_interaction(event, store, settings, http)`. The facade refuses an
   unconfigured owner or channel with `DiscordUnavailable("not configured")`, then checks the event
   is a dict, then that `type` is an int in `R.KINDS` and `R.addressable(event)` holds (a numeric
   id of 1 to 20 ASCII digits and a UTF-8 encodable token).
2. **Shape.** `R.well_formed(event, kind)` checks `data` is a dict, `channel_id` is non-empty text
   and the presser's user id is non-empty text, then branches to `R.command_shape` for kind 2 or
   requires a string `custom_id` for kinds 3 and 5, adding `R.form_shape` for kind 5. A malformed
   kind 2 gets an ephemeral `R.UNAVAILABLE`; anything else gets `DEFERRED_UPDATE`. Both return
   `"ignored"`.
3. **Slash commands.** For kind 2, `_handle` calls `_slash`, which checks the command name, then
   owner and channel, refusing with `L.NOT_YOURS_TEXT` and `"refused"`, else delegating to
   `handle_command`.
4. **The registration gate.** `R.pressed_action(event)` splits the `custom_id` on `:` and returns
   `(action, item_id)` only when there are exactly three parts and the first is `L.PREFIX`;
   otherwise `("", "")`. `_handle` then refuses in one block when the presser is not the owner, the
   channel is not the owner's channel, `R.routed(kind, action)` is false — the action is absent from
   `L.ACTIONS` or registered for the other kind — or `store.post_by_item(item_id)` is `None` (an
   unknown or expired id). Every refusal is a silent `DEFERRED_UPDATE` and `"ignored"`.
5. **Incomplete chain.** `incomplete(store, post)` sends an ephemeral `L.INCOMPLETE_TEXT` and
   returns `"incomplete"`.
6. **Show full text.** Still inside `interactions.py`, reached only after the owner and channel
   checks: `_full_text(record, cleared)` truncates to `L.FULL_LIMIT`, wraps with
   `safe_text.code_block`, and goes out through `R.private_reply`, which sets `L.EPHEMERAL` and
   `allowed_mentions={"parse": []}`. The body never reaches the channel.
7. **First answers.** With no stored answer and an action that is not a checkpoint 2 action,
   `_handle` calls `F.first_answer`. `mute` with no sender refuses with `L.NO_SENDER_TEXT`;
   `edit`, or `yes` with no proposed title, replies with `F.title_form`; otherwise the answer is
   written with `store.record_answer(item_id, ...)` **before** the card update is sent, so a repeat
   press finds it and is refused at `:114-117` with `L.ALREADY_TEXT`. That ordering is what keeps
   first answers retry-safe and it is preserved exactly.
8. **The title form comes back.** Kind 5 with `L.FORM_ACTION` reaches `_form_reply`, which calls
   `F.title_submission`. It refuses a second submission with `L.ALREADY_TEXT`, validates with
   `F.accepted_title(F.submitted_title(event["data"]))` — empty, overlong or control-character
   titles get `L.BAD_TITLE_TEXT` and `"bad-title"` — records the answer, then updates the card.
9. **Rendering.** Every card update is built by a `checkpoint.py` builder, which reads the same
   `discord_layout` rows that `ACTIONS` registers, so each button it emits carries an action the
   gate in step 4 will accept. The contract test is what keeps those two sides from drifting.

## 7. Tests

All data is synthetic: invented senders, subjects, bodies, item ids, tokens and Discord
snowflakes. No network, no real accounts; `tests/conftest.py` blocks both.

### New: `tests/unit/test_interaction_routes.py`

The contract test. It imports `discord_layout as L`, `interaction_routing as R` and
`interaction_first`, and defines the row inventory it walks:

```python
ROWS = (
    L.FIRST_ROW,
    L.SECOND_ROW,
    L.SECOND_BUTTONS,
    L.COMBINED_FIRST_ROW,
    L.COMBINED_SECOND_ROW,
    L.FOLLOWUP_FIRST_ROW,
    L.FOLLOWUP_SECOND_ROW,
)
EXEMPT: tuple[str, ...] = ()  # actions that arrive from somewhere other than a card
```

- `test_every_button_action_is_registered` — for every `(action, label, style)` in every row,
  `L.ACTIONS.get(action) == 3`.
- `test_every_form_action_is_registered` — the two modal ids are parsed the way the gate parses
  them and both register as kind 5: the id from `interaction_first.title_form` and the id from
  `interactions._task_form`, each split on `:` and checked for `L.PREFIX` and a kind of 5.
- `test_every_registered_action_is_emitted` — the reverse direction: every key of `L.ACTIONS` that
  is not in `EXEMPT` appears either in a row or as one of the two form actions. Locks D4 and proves
  no route is dead.
- `test_a_missing_registration_is_caught` — with `L.ACTIONS` monkeypatched to drop one action that
  a row emits, the helper the first test uses reports that action as unregistered. This is the
  roadmap's "a missing registration fails a contract test".
- `test_an_action_registered_for_the_other_kind_is_caught` — `L.ACTIONS` monkeypatched so a row
  action maps to 5; the forward check reports it.
- `test_the_derived_sets_match_the_registration` — `R.PRESS_ACTIONS` equals the literal frozenset
  of the eleven press actions and `R.FORM_ACTIONS` equals `frozenset({"title", "task"})`, written
  out as literals. This is the parity lock against today's `_PRESS_ACTIONS` and `_FORM_ACTIONS`.

### New: `tests/unit/test_interaction_routing.py`

Every line and branch of `interaction_routing.py` (D8), on synthetic event dicts:

- `test_only_a_registered_action_for_its_kind_is_routed` — `routed(3, "yes")` is `True`;
  `routed(5, "yes")`, `routed(3, "title")`, `routed(3, "")`, `routed(3, "unknown")` are `False`.
- `test_empty_and_non_string_values_are_not_text` — `is_text("")`, `is_text(None)`, `is_text(5)`
  are `False`; `is_text("a")` is `True`.
- `test_an_event_without_a_numeric_id_is_not_addressable` — a non-string id, a 21-character id, an
  empty id, a non-ASCII digit id, and a missing token are each refused; a plain synthetic event
  passes.
- `test_a_token_that_cannot_be_encoded_is_not_addressable` — a lone surrogate token is refused.
- `test_a_malformed_event_is_not_well_formed` — parametrized over: `data` not a dict, empty
  `channel_id`, a non-dict `member`, a `member` with no `user` dict, an empty user id, a missing
  `custom_id` for kind 3.
- `test_a_command_shape_accepts_no_options_and_refuses_bad_ones` — options absent, options not a
  list, a non-dict option, a non-string option name.
- `test_a_form_shape_needs_a_component_with_a_custom_id_and_value` — components not a list, a
  non-dict label, a missing component dict, a non-string `custom_id`, a non-string `value`.
- `test_the_presser_is_read_from_member_or_user` — both shapes.
- `test_a_custom_id_that_is_not_ours_gives_no_action` — a two-part id, a four-part id, and a wrong
  prefix each give `("", "")`; `mr:yes:item-1` gives `("yes", "item-1")`.
- `test_a_token_is_percent_encoded` — `segment` escapes `/` and `:`.
- `test_a_private_reply_is_ephemeral_and_silences_mentions` — `private_reply("hi")` has
  `L.EPHEMERAL` and `allowed_mentions={"parse": []}`.
- `test_a_transport_error_and_a_bad_status_are_unavailable` — `send_callback` raises
  `DiscordUnavailable` on `httpx.TransportError` and on a non-204 status, with no response body in
  the message; a 204 returns `None`.

### New: `tests/unit/test_interaction_first.py`

Covering the branches of `interaction_first.py` that the facade tests do not already reach (D8):

- `test_a_proposed_title_falls_back_to_the_subject` — `proposed` with no extraction, with an empty
  title, and with a title; `offer_title` falling back to a subject truncated to
  `L.FORM_TITLE_LIMIT`.
- `test_an_accepted_title_refuses_empty_overlong_and_control_characters` — the behaviour kept from
  `_accepted_title`, including a title at exactly `L.FORM_TITLE_LIMIT`.
- `test_a_missing_form_field_reads_as_empty` — `field_value` returns `""` when no component
  matches, and strips whitespace when one does.
- `test_the_title_form_prefills_and_carries_our_custom_id` — the modal's `custom_id` is
  `mr:title:<item id>` and the field prefill is omitted when the prefill is empty.

### Changed: existing tests

None are edited, except that `tests/integration/test_interactions.py` **gains** the expired case
required by D6. These files already assert the refusal behaviour and the rendered payloads and must
keep passing unchanged — they are the regression net for the split:

- `tests/integration/test_interactions.py:129`
  `test_a_press_from_anyone_else_or_elsewhere_changes_nothing` (foreign owner, foreign channel)
- `tests/integration/test_interactions.py:144` `test_a_button_id_that_is_not_ours_changes_nothing`
  (unknown action)
- `tests/integration/test_interactions.py:152` `test_without_an_owner_or_channel_nothing_is_sent`
- `tests/integration/test_interactions.py:170` `test_show_full_text_is_a_private_code_block`
- `tests/integration/test_interactions.py:197` `test_expired_text_points_to_the_link`
- `tests/integration/test_interactions_combined.py:184`,
  `test_interactions_second.py:263`, `test_interactions_followup.py:139` (foreign-owner presses)
- `tests/integration/test_interactions_incomplete.py:125`,
  `test_interactions_more.py:80`, `test_interaction_input_boundaries.py:39` `test_bad_ids_never_send`
- `tests/integration/test_interactions_busy.py:161`
- `tests/integration/test_gateway_input.py:311` `test_unaddressable_or_unknown_kind_is_ignored`,
  `:315` `test_malformed_member_cannot_fall_back_to_owner`

New case in `tests/integration/test_interactions.py` (D6):

- `test_a_press_for_an_unknown_or_expired_item_is_ignored` — a well-formed owner press in the owner's
  channel carrying `mr:yes:<item id with no stored post>` sends exactly one callback, that callback
  is `{"type": L.DEFERRED_UPDATE}` with no `data`, `handle_interaction` returns `"ignored"`, and no
  answer is recorded. Written failing-first against the current tree is not required (this is a
  refactor, not a bug fix), but it must pass before and after the split.

No new fixtures, no golden files, no snapshot files. `FakeDiscord` (`tests/fakes.py:388`) and the
`isolated_settings` / `fake_keychain` fixtures (`tests/conftest.py:46,54`) are reused as-is.

## 8. Acceptance criteria

1. **AC1** — `src/mailroom/interaction_routing.py` exists and defines exactly `KINDS`,
   `UNAVAILABLE`, `PRESS_ACTIONS`, `FORM_ACTIONS`, `routed`, `is_text`, `addressable`,
   `well_formed`, `command_shape`, `form_shape`, `presser`, `pressed_action`, `send_callback`,
   `segment` and `private_reply` with the signatures in §5. It imports nothing from
   `mailroom.interactions`, `mailroom.interaction_first`, `mailroom.checkpoint` or `mailroom.store`.
2. **AC2** — `src/mailroom/interaction_first.py` exists and defines exactly `proposed`,
   `offer_title`, `accepted_title`, `submitted_title`, `field_value`, `title_form`,
   `title_submission` and `first_answer` with the signatures in §5. It does not import
   `mailroom.interactions`.
3. **AC3** — No module imports a private name from another module: `grep -rn "import _\|import .*,
   _" src/mailroom/` finds nothing, and every name listed in the two §5 rename maps is gone from
   `src/mailroom/interactions.py` (no definition and no call).
4. **AC4** — `discord_layout.ACTIONS` exists with exactly the thirteen entries in §5, keyed by
   `FORM_ACTION` and `TASK_FORM_ACTION` for the two kind-5 rows rather than by string literals, and
   the module docstring names it as the registration.
5. **AC5** — `_PRESS_ACTIONS`, `_FORM_ACTIONS`, `_KINDS` and `_UNAVAILABLE` no longer appear in
   `src/mailroom/interactions.py`, and `R.PRESS_ACTIONS` / `R.FORM_ACTIONS` are derived from
   `L.ACTIONS` rather than written out. `_SECOND_ACTIONS` is still defined in `interactions.py`.
6. **AC6** — `_handle`'s guard block matches §5: one `R.routed(kind, action)` call in place of the
   `action == ""` arm and the two membership arms, with the owner, channel and `post_by_item`
   conditions in their current order, still sending `{"type": L.DEFERRED_UPDATE}` and returning
   `"ignored"`.
7. **AC7** — `handle_interaction` still has the signature in §5, still returns `str`, and its five
   guards keep their current order and payloads: `DiscordUnavailable("not configured")`, the
   non-dict check, the kind/`addressable` check, the `well_formed` check with the kind-2 ephemeral
   `UNAVAILABLE` and the deferred update otherwise, and the busy arm returning `"busy"`.
8. **AC8** — `src/mailroom/checkpoint.py` is unchanged by this diff, and `checkpoint._button`
   raises nothing new (D4).
9. **AC9** — `_form_reply`, `_slash`, `_trust`, `_link`, `_full_text`, `_second_answer`,
   `_task_form`, `_task_submission`, `_decide`, `_deadline_prefill`, `_today`, `_combined`,
   `_combined_submission`, `_due_from_field` and `_finish_combined` are all still defined in
   `src/mailroom/interactions.py` (§2).
10. **AC10** — `tests/unit/test_interaction_routes.py` exists with the six cases in §7, including
    `test_every_registered_action_is_emitted` and `test_a_missing_registration_is_caught`, and the
    exemption tuple is present and empty.
11. **AC11** — `tests/integration/test_interactions.py` has a new
    `test_a_press_for_an_unknown_or_expired_item_is_ignored` asserting one `DEFERRED_UPDATE`
    callback, a `"ignored"` return and no recorded answer (D6).
12. **AC12** — `scripts/critical_modules.txt` contains `interaction_routing.py` and
    `interaction_first.py` lines, and `docs/testing.md`'s Critical modules list has a matching
    bullet for each naming Phase 4p, per `docs/testing.md:29`. Both modules reach 100% line and
    branch coverage, and `interactions.py` stays at 100%.
13. **AC13** — Every existing test listed in §7 passes without being edited; no existing assertion
    is loosened, skipped or deleted, and no existing test file is removed. The test count rises only
    by the new unit files and the one new integration case.
14. **AC14** — No behaviour change is visible in the diff: no new or changed string constant in
    `discord_layout.py` other than `ACTIONS` and the docstring, no new error message anywhere, and
    no change to any value returned by `handle_interaction`.
15. **AC15** — No new dependency, config field, CLI command or schema appears in the diff;
    `pyproject.toml` is unchanged.
16. **AC16** — `docs/roadmap.md` line 121's Status cell reads `Implemented` at the coder's finish
    (not `Done`), and the status line at line 5 is untouched until the verifier's PASS commit, per
    §5 "Roadmap updates".
17. **AC17** — `docs/progress.md` has a new Phase 4p entry in the 4o house style: title and date,
    tests, new public names, changed files, deviations, follow-ups — every field present, each list
    with at least one `  - ` line.
18. **AC18** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **Byte-identical output is the whole safety argument**, as in 4o. The split is only safe because
  the integration tests compare full callback payloads. If the coder finds any path whose payload or
  return string changes, that is a spec gap: stop and report rather than adjusting a test.
- **`routed` collapses three conditions into one.** The equivalence argument is in §5 and rests on
  `ACTIONS` being a total map from action to the single kind that may carry it. If a future action
  ever needs to be valid for both kinds 3 and 5, the `dict[str, int]` shape has to become a set of
  pairs. Nothing needs that today.
- **The exemption tuple is empty.** That is a finding, not an oversight: all eleven press actions
  are emitted by at least one row (§5 table), so the reverse check is live. Any future action that
  genuinely arrives from elsewhere must be added to `EXEMPT` with a comment, not silently dropped
  from the check.
- **`_form_reply` stays behind** (D3, §2), so the kind-5 path still crosses two modules:
  `interactions._form_reply` → `F.title_submission` for the title form and
  `interactions._task_submission` for the task form. Phase 4q should revisit this once the
  second-checkpoint handlers move.
- **Open question — the `_slash` channel check.** `_slash:184-186` refuses a foreign owner or
  channel with a visible `L.NOT_YOURS_TEXT` and `"refused"`, while a press in the same situation is
  silently deferred and returns `"ignored"`. Both are defensible (a slash command is typed, so
  feedback helps; a press may be a stale card). This phase preserves both exactly. Worth a decision
  in a later phase about whether the two paths should agree.
- **Open question — `docs/architecture.md`.** Its module inventory gains no entry for
  `interaction_routing.py` or `interaction_first.py` here, matching how 4o left `safe_text.py`. If
  the verifier expects it, it is a two-line follow-up.
- **Coverage shifts, not drops.** Branches currently counted against `interactions.py` move to the
  new modules. `scripts/check.py` enforces 100% on all three, so a branch that was only reached
  through an integration test must still be reached — the new unit files exist to close any gap the
  move exposes.
