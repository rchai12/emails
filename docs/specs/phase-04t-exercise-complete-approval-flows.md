# Phase 4t: Exercise complete approval flows

Spec for the `docs/roadmap.md:125` row "4t: Exercise complete approval flows". Written after the
owner answered seven clarifying questions; every answer is recorded in §3.

Audit findings addressed: 9 (missing e2e layer); 5 (deadline-policy concentration).

This phase changes **tests, test tooling configuration and documentation only**. No file under
`src/mailroom/` is touched. No behaviour changes, and no dependency, setting, schema, error message,
custom id or CLI command is added or edited.

**`AGENTS.md` applies in full to everything this phase adds.** The e2e layer touches more outside
systems than any existing layer, so the rules are restated where they bite, in §5 and §7:

- Rule 1, no real mail, accounts or services: every seam in §5's table is replaced by a fake. The
  e2e tests never open a real Gmail, Graph, Discord, Ollama, tasks-app or Keychain connection.
- Rule 2, synthetic data only: every sender, subject, body, address, account name, token, id and
  deadline quote in `tests/e2e/` is invented. Nothing is copied from a mailbox, from
  `MAILROOM_DATA_DIR`, or from the Keychain.
- Rule 3, read-only mail: the fakes expose no send, move, label, flag, delete or mark-read path, and
  no e2e test asks for one.
- Rule 4, email text stays on this machine: the only text an e2e test prints is its own synthetic
  fixture, in an assertion, never in a log or an error message.
- Rule 7, no network: `tests/conftest.py`'s `no_network` fixture is autouse and stays in force. Every
  HTTP client in `tests/e2e/` is an `httpx.Client` over an `httpx.MockTransport`.
- The determinism rules: time comes only from a replaced `clock.now`, ids only from a replaced
  `ids.new_id` (`tests/support.py:22-31`).

## 1. Goal

`tests/e2e/` does not exist. `docs/testing.md:11` has promised the layer since the testing strategy
was written — "Commands through Typer's `CliRunner`; an email from fetch to Discord prompt to
approved task, with every outside system faked" — and the audit's finding 9 names its absence. The
consequence is concrete: **no test anywhere drives one synthetic email from fetch through triage,
through a posted card, through a real button press, to a task in the tasks app.** The closest
existing tests stop short in the same place. `tests/integration/test_service_tasks.py:51` runs a real
round and then writes `store.record_answer` and `store.record_approval` directly, bypassing the
press. `tests/integration/test_service_links.py:53` does the same for a follow-up. The interaction
tests (`tests/integration/test_interactions*.py`, `test_gateway_input.py`) press real buttons but
against a hand-seeded store, with no fetch and no triage. `tests/integration/test_incomplete_chains.py`
seeds approvals with `store.queue_approved()`. So the join between what a card *emits* and what the
approval path *consumes* is covered only by the contract test on custom ids
(`tests/unit/test_interaction_routes.py:11-107`), never by running it.

This phase adds that layer. Two new files under `tests/e2e/` drive the real entry points —
`service.run_round`, the `run` command through `typer.testing.CliRunner`, and
`interactions.handle_interaction` with real interaction payloads — with a fake at every outside seam,
and assert on what reaches `FakeTasksApp` and `FakeDiscord` rather than on what the store was told.
Each e2e test reads the button ids **out of the card the pipeline just posted** instead of
hardcoding them, so a card that emits an id nothing routes fails here as well as in the contract
test.

The second half of the row protects the deadline policy. `clearly_dated`
(`src/mailroom/deadlines.py:217-235`) decides whether the owner is asked for a deadline at all: when
it returns `True`, triage treats the model's deadline as given and the second checkpoint is skipped
(`src/mailroom/triage.py:108`). A wrong `True` therefore silently removes an approval step. Its
boundary branches are the ones a future card or date change is most likely to move, and several are
unpinned today: `_resolve`'s same-day rollover (`:103`), `_day`'s lower bound (`:95`), `_hours`'
minute and hour-zero rejections (`:145`), `_times`' 24-hour-clock rejections (`:162`), and `_holds`'
case sensitivity (`:204-206`). Fourteen cases are appended to the two existing parametrized tests, in
their existing style. The parser stays one module: nothing in `src/mailroom/deadlines.py` moves.

Finally, the layer is given its own section in `tests/sections.toml`, so `scripts/check.py --section
e2e` works and a full run reports the layer separately.

## 2. Out of scope

- **Any change under `src/mailroom/`.** Not one line (Q1-A).
- **The `_slash`-versus-press refusal asymmetry.** `_slash` refuses a non-owner with `NOT_YOURS_TEXT`
  (`src/mailroom/interactions.py:104-106`, text at `src/mailroom/discord_layout.py:134`); the button
  and form path folds "not the owner", "no such route" and "no such post" into one test and answers a
  silent `DEFERRED_UPDATE` (`interactions.py:55-57`). This phase **pins today's behaviour** and does
  not change it (Q2-A). See §3 D2 and §9.
- **The table-driven `_handle` dispatch** (4q §9, `docs/specs/phase-04q-separate-deadline-and-follow-up-decisions.md:767-769`).
- **Discord card retry-safety.** No nonce, no `Idempotency-Key` on a card post (4r §9).
- **The partial `waiting` count and the `no_id` hole** in `src/mailroom/send_loop.py` (4r §9).
- **Removing the `tests/fakes/` facade** and rewriting its 62 importers (4s §9).
- **The `docs/architecture.md` module inventory** (4o/4p/4r/4s §9).
- **The `docs/testing.md` critical-modules mismatch** (`docs/testing.md:41,43` list `mail_sync.py`
  and `oauth.py`; `scripts/critical_modules.txt` does not).
- **Moving or editing any existing test.** No file moves, no existing test function or parametrize id
  is edited, with the one flagged exception in D5 (Q4-A).
- **Splitting `src/mailroom/deadlines.py`.** The row says to leave the pure deadline parser together.
- **Evaluation against the real local model.** `docs/testing.md:12` keeps that by hand, never in
  `scripts/check.py`.
- **The roadmap status line, build order and phase bullets** (`docs/roadmap.md:5`, `:11`, `:55`,
  `:58`). See §5 "Roadmap and progress updates".

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | Does 4t touch `src/`? | No. Tests, test tooling and documentation only. The dispatch refactor, the card nonce, the partial `waiting` count and the `no_id` hole stay parked and are named open in §9. (Q1-A) |
| D2 | What does the unauthorized-press test assert? | Today's behaviour: a non-owner button press returns the deferred-update outcome, changes no stored state and sends no task. The asymmetry with `_slash` is recorded as open in §9, together with the explicit note that a later fix **must edit** `test_a_press_from_someone_else_is_quietly_ignored`, because this phase makes it a regression lock. (Q2-A) |
| D3 | How does the pipeline run? | Through the real entry points: `service.run_round` and the `run` command through `typer.testing.CliRunner`, with fakes at the Gmail, Discord REST, gateway, model, tasks-app and Keychain seams and replaced `clock.now`/`ids.new_id`; then real interaction payloads into `interactions.handle_interaction`. Nothing already covered by `tests/integration/test_service*.py` is repeated; §1 and §7 state what is new. (Q3-A) |
| D4 | Add or move? | Add only. New files under `tests/e2e/`; new boundary cases appended to the existing parametrize lists in `tests/unit/test_clearly_dated.py` and `tests/unit/test_read_deadline.py`. No existing case is edited or moved. (Q4-A) |
| D5 | Does `tests/e2e/` get its own section? | Yes, an explicit `[[section]] name = "e2e"` before the `core` catch-all. This is **beyond the roadmap row** and owner-approved. It forces one edit to an existing assertion's data: `FULL_TABLE` in `tests/unit/test_check_quiet.py:10-14` is built from the real `tests/sections.toml`, so it must gain the new row. That edit is flagged in §4 and AC11; everything else about that file is an addition. (Q5-B) |
| D6 | The 4s AC5 wording gap | Already closed. `docs/specs/phase-04s-organize-fakes-and-behavior-tests.md` carries a `Revision 2026-12-23` note and a restated AC5; 4s stays `Done` and nothing was re-run. (Q6-A) Nothing in this phase depends on it. |
| D7 | Everything else parked? | Yes, each named open in §9: the `tests/fakes/` facade, the `docs/architecture.md` inventory, the Discord card nonce, the partial `waiting` count, the `no_id` hole, 4s's three unverified duplicate test-name pairs, and the `docs/testing.md`/`critical_modules.txt` mismatch. (Q7-A) |
| D8 | Where does the e2e harness live? | File-local in `tests/e2e/test_approval_flow.py`, following the `World` precedent at `tests/integration/test_service.py:47`. It is **not** added to `tests/support.py` and gets no shared module, so `docs/testing.md:25`'s "shared helpers live in `tests/support.py`" is not stretched and no second e2e file imports from the first. `tests/e2e/test_cli_entry_points.py` builds the two fakes it needs inline. |
| D9 | Does `scripts/check.py` change? | No. `LAYERS` already includes `"e2e"` (`scripts/check.py:22`), `_section_names()` reads the TOML (`:215-216`) so `--section e2e` becomes valid automatically, and `section_files` already globs `tests/e2e/test_*.py` (`:110-119`). `pyproject.toml`'s `testpaths = ["tests"]` is recursive and `--import-mode=importlib` means no `__init__.py` is needed. |

## 4. Files

### Create

| Path | Contents |
| --- | --- |
| `tests/e2e/test_approval_flow.py` | The fake-only pipeline. Module-level synthetic constants, the file-local `World` harness (D8), the `settings` and `store` fixtures, and the seven tests in §7.1. |
| `tests/e2e/test_cli_entry_points.py` | The CLI surface through `tests/support.runner`: the command-inventory contract and the `run` command driven into one real round. Two tests, §7.2. |

No `__init__.py` and no `conftest.py` under `tests/e2e/` (D9). No shared helper module (D8).

### Modify — tests

| Path | Change |
| --- | --- |
| `tests/unit/test_clearly_dated.py` | Append four ids to the parametrize list of `test_only_an_email_meeting_every_condition_is_clearly_dated` (`:142`), after the existing 21. Nothing else changes: not `ZONE`, `NOW`, `RECORD`, `DEADLINE`, `EXTRACTION`, `with_deadline` (`:41-42`), `test_the_constants` (`:45`), or any existing id. |
| `tests/unit/test_read_deadline.py` | Append one id to `test_a_quote_naming_one_deadline_is_read` (`:80`, after the existing 31) and nine to `test_a_quote_that_names_no_single_readable_deadline_gives_none` (`:137`, after the existing 22). `SENT`, `NOV_20`, `test_dates_at_the_ends_of_the_calendar_never_raise` (`:158`) and every existing id are untouched. |

### Modify — test tooling (beyond the roadmap row, owner-approved; D5)

| Path | Change |
| --- | --- |
| `tests/sections.toml` | Insert a third `[[section]]` between the `tooling` table (`:5-7`) and the `core` table (`:9-11`), per §5. Neither existing table changes; the header comment (`:1-3`) stays accurate, since first-match-wins and `core` is still the catch-all. |
| `tests/unit/test_check_quiet.py` | **One edit to existing data:** `FULL_TABLE` (`:10-14`) gains the `e2e` row between the `tooling` and `core` rows, per §5. **Additions only otherwise:** a new `E2E_TABLE` constant beside `CORE_TABLE` (`:15`), and one new test, `test_the_e2e_section_can_be_run_alone` (§7.3). The three assertions that consume `FULL_TABLE` — `test_a_quiet_run_prints_the_tables_and_the_summary` (`:48-63`), `test_quiet_sections_first_and_alone_log_each_run` (`:84-99`) and `test_without_quiet_the_output_is_as_before` (`:102-110`) — keep their text byte-for-byte; only the constant they read changes. `JUNIT` (`:9`), `CORE_TABLE` (`:15`) and `Runner` (`:18-30`) are untouched. |

**Not modified, and checked:** `scripts/check.py` (D9), `scripts/accept.py` (`:49-56` copies the
`Sections:` header and every following two-space-indented line, so a third row needs no change),
`scripts/progress.py` (`:56` writes the `Tests:` line and knows no section name),
`src/mailroom/reports.py` (`_TESTS` at `:34` validates the line's format only; it never compares a
count to a section tally), `scripts/check_reports.py`, `pyproject.toml`,
`tests/unit/test_reports*.py` and `tests/unit/test_agent_tools.py` (their `--first tooling` strings
are fixture text asserted against the spec's own wording, not against the section table).
`.claude/skills/phase-architect/phase_tools.py` defaults `--sections "core"`; it belongs to the
superseded phase workflow and is left alone.

### Modify — documentation

| Path | Change |
| --- | --- |
| `docs/testing.md` | In the commands block (`:72-74`), add the `--section e2e` line per §5. One sentence after `:78` naming the three sections and the first-match rule. The layer table (`:11`) already describes `tests/e2e/` correctly and does not change; neither does rule 10 (`:25`) — see D8. |
| `docs/progress.md` | Append the Phase 4t entry per §5. |
| `docs/roadmap.md` | The 4t row's Status cell (`:125`) becomes `Implemented`. **Nothing else.** |

## 5. Interfaces

Nothing public changes. This section pins the literal text the phase writes.

### `tests/sections.toml`

Inserted between the existing two tables, keeping one blank line on each side:

```toml
[[section]]
name = "e2e"
patterns = ["e2e/*.py"]
```

Paths are matched with `fnmatch` relative to `tests/`, so `e2e/*.py` catches every file in the layer
and nothing else. Placing it before `core` matters: `core`'s `["*"]` would otherwise swallow it.
`scripts/check.py:68-72`'s `section_of` tries sections in file order and takes the first match.

### The new table row

`scripts/check.py:101-103` builds each row as

```python
f"  {name:<11}{found.passed:>6} passed{found.failed:>5} failed" f"{found.skipped:>5} skipped"
```

so the `e2e` row with three zeroes is `"  e2e"`, then **13 spaces**, then
`"0 passed    0 failed    0 skipped"` — four spaces before each of the second and third zeroes. The
13 is `11 - len("e2e")` from the name field plus the five leading spaces of `{0:>6}`. In
`tests/unit/test_check_quiet.py` the constants become:

```python
FULL_TABLE = (
    "Sections:\n"
    "  tooling         0 passed    0 failed    0 skipped\n"
    "  e2e             0 passed    0 failed    0 skipped\n"
    "  core            1 passed    0 failed    0 skipped\n"
)
CORE_TABLE = "Sections:\n  core            1 passed    0 failed    0 skipped\n"
E2E_TABLE = "Sections:\n  e2e             0 passed    0 failed    0 skipped\n"
```

The row order is the TOML's order, because `tally` (`scripts/check.py:80-94`) seeds one counter per
section as it reads them and `section_lines` emits them in that order. The counts are zero because
that file's `JUNIT` fixture (`:9`) contains one case in `tests.unit.test_a`, which `section_of`
assigns to `core`. **If the coder's observed row differs by one space from the literal above, the
literal above is wrong and the format string wins** — report it, do not pad the format string.

### `docs/testing.md` commands block

Added to the existing list at `:72-74`, in the same style:

```
.venv/bin/python scripts/check.py --section e2e
```

and after `:78`: a sentence of the form "The sections are `tooling`, `e2e` and `core`; the first
pattern that matches a file wins, and `core` takes everything the others leave."

### Seams the e2e layer replaces

Every one is already injectable; this phase adds no seam.

| Outside system | Seam | Fake |
| --- | --- | --- |
| Gmail | `run_round`'s `mail_clients` argument (`src/mailroom/service.py:69-77`); `run_service`'s `open_gmail` keyword (`:103-115`) | `FakeGmail` behind `httpx.MockTransport(fake.handler)`, wrapped in `GmailClient(account, client)` |
| Local model | `run_round`'s `model_http`; `run_service`'s `open_model_http` | `FakeOllama` behind `httpx.MockTransport` |
| Discord REST | `run_round`'s `discord_http`; `run_service`'s `open_discord_http`; `handle_interaction`'s `http` | `FakeDiscord` behind `httpx.MockTransport` |
| Discord Gateway | `run_service`'s `gateway` keyword | A no-op callable; the e2e presses go straight to `handle_interaction` |
| Tasks app | `run_round`'s `tasks_http`; `run_service`'s `open_tasks_http` | `FakeTasksApp` behind `httpx.MockTransport` |
| Keychain | the `fake_keychain` fixture (`tests/conftest.py:46-50`) | `FakeKeychain`, seeded with synthetic secrets |
| Time | `monkeypatch.setattr(clock, "now", ...)` or `tests/support.py:22`'s `fixed_times` | a fixed moment |
| Ids | `tests/support.py:28`'s `fixed_ids` | fixed hex values |
| Store | `open_store(settings)` against the isolated `MAILROOM_DATA_DIR` from `isolated_settings` (`tests/conftest.py:54`) | real SQLite in `tmp_path` |

### The interaction payload

Built by `FakeDiscord.press(custom_id, *, user_id=None, channel_id=None, message_id=...)`
(`tests/fakes/discord_rest.py:65`) and `FakeDiscord.submit(custom_id, value, *, user_id=None,
fields=None)` (`:76`), which produce the shape `handle_interaction` requires: `id`, `token`,
`channel_id`, `data`, and the presser at `member.user.id` (`src/mailroom/interaction_routing.py:84-87`).
An e2e test never hand-writes the dict and never hardcodes a `custom_id`: it takes the ids out of the
card the pipeline posted (`FakeDiscord.messages`), whose components carry `mr:<action>:<item_id>`
(`src/mailroom/discord_layout.py:17,251-267`; built at `checkpoint.py:43-49`).

Non-owner presses use `user_id=` with a synthetic id that is not `FakeDiscord.owner_id`
(`"444444444444444444"`, `tests/fakes/discord_rest.py`). The expected outcome is the deferred-update
path (`DEFERRED_UPDATE = 6`, `discord_layout.py:56-60`), asserted through
`FakeDiscord.callbacks`, together with the `"ignored"` return of `handle_interaction`.

### Roadmap and progress updates

The coder sets **only** the 4t row's Status cell (`docs/roadmap.md:125`) to `Implemented` and appends
the `docs/progress.md` entry. The stale status line (`:5`), the next-build-order line (`:11`), the
"4e to 4t" bullet (`:55`, still reading "4e through 4r are done") and the Phase 5 Yahoo bullet (`:58`)
are **left untouched**, and `@ops` updates them in the commit that carries the verifier's PASS —
exactly as 4q, 4r and 4s each specified and recorded (`docs/progress.md:386-390`, `:409-411`,
`:470-473`). The coder does not flag this as a conflict; it is the house convention and this sentence
is its authority.

The progress entry's test line is `- Tests: 1896 -> 1919 (given 23)`, the format
`src/mailroom/reports.py:34` requires. 1896 is 4s's verified total
(`docs/reviews/phase-04r-unify-queued-task-link-delivery.md`, carried by 4s). If the observed total
is not 1919, the coder reports the actual number and which case is missing rather than adjusting the
line to match — see AC7.

## 6. Data flow

What one e2e pipeline test does, naming the functions:

1. **Isolate.** `tests/conftest.py`'s autouse fixtures run: `no_network` blocks every non-loopback
   connection, `no_real_keychain` makes a real Keychain read fail, `isolated_settings` clears every
   `MAILROOM_*` variable and points `MAILROOM_DATA_DIR` at `tmp_path`. The test takes
   `fake_keychain`.
2. **Fix the seams.** `monkeypatch.setattr(clock, "now", lambda: NOW)` and
   `support.fixed_ids(monkeypatch, ...)`.
3. **Build the world.** `World(fake_keychain, ("owner@example.test",))` creates one `FakeGmail` per
   account, a `FakeOllama`, a `FakeDiscord` and a `FakeTasksApp`, and seeds `fake_keychain.secrets`
   with the synthetic `gmail.<account>.client-id`, `client-secret`, `refresh-token` and
   `discord.bot-token` values.
4. **Deliver mail.** `World.deliver(number)` calls `FakeGmail.add_message` with a synthetic RFC 822
   message and an `internal_ms` an hour before `NOW`.
5. **Round one.** `World.round(store, settings)` calls `service.run_round`, which clears expired text
   (`Store.clear_expired_text`), syncs each account (`mail_sync` through `GmailClient`), triages each
   untriaged row (`triage.decide`, which calls the extractor against `FakeOllama` and
   `deadlines.clearly_dated`), sends queued tasks and links (`send_loop.send_queue` through
   `tasks_app`), posts pending cards (`discord_post.post_pending`) and posts alerts
   (`alerts.post_alerts`).
6. **Read the card.** The test takes the posted message out of `FakeDiscord.messages` and pulls the
   `custom_id` of the button it means to press out of that message's components. It asserts the
   card's literal shape — title, button labels, ids — from the posted payload.
7. **Press.** `FakeDiscord.press(custom_id, user_id=...)` builds the interaction event;
   `interactions.handle_interaction(event, store, settings, http)` routes it through
   `interaction_routing`'s owner/channel/shape/registration gate to `interaction_first.first_answer`,
   `interaction_second.second_answer`, `interaction_second.link` or `interaction_forms.title_submission`,
   which records the answer and the approval and queues the work.
8. **Round two.** A second `World.round(...)` reaches `send_loop.send_queue`, which POSTs to the
   tasks app with `Idempotency-Key: tasks_app.task_key(provider, message_id)`
   (`src/mailroom/tasks_app.py:19,110`) and marks the send.
9. **Assert outward.** The test asserts on `FakeTasksApp.tasks` and `FakeTasksApp.links` — the bodies
   that actually left the service — and on `FakeDiscord.callbacks`. Store reads are used only to
   confirm a *negative* (nothing was recorded).

The CLI test replaces steps 5 and 8 with `support.run("run")`, having monkeypatched
`service.run_service`'s openers onto the world's fakes and passed a `stop` event the fake clock trips
after one round.

## 7. Tests

Synthetic data only, offline, deterministic. Expected values are literal whole lines, rows and
bodies (`docs/testing.md:24`).

### 7.1 `tests/e2e/test_approval_flow.py` — 7 tests

| Test | What it pins, and what is new |
| --- | --- |
| `test_an_email_reaches_a_card_and_a_rejection_leaves_no_task` | Fetch → triage → first card posted with its literal title and four buttons. Pressing the card's own "no task" id records the rejection; the next round POSTs nothing, so `FakeTasksApp.tasks == {}` and `FakeTasksApp.requests == []`. **New:** the first end-to-end rejection; nothing today presses a card that triage produced. |
| `test_a_first_card_approval_creates_one_task` | Approval path one: an undated actionable email, press the card's "yes" id, next round POSTs one task. Asserts the whole task body and its `Idempotency-Key`. **New:** `test_service_tasks.py:51` reaches the same POST by writing `record_answer`/`record_approval` directly; this is the first time the press produces it. |
| `test_a_dated_email_is_approved_on_its_second_card` | Approval path two: an email whose model deadline is clearly dated, through whichever card the pipeline posts for it, then the "approve" id, then one task carrying the deadline. **New:** the second checkpoint has never been reached from a real triage decision. The coder reads which card is posted from `FakeDiscord.messages`; if it is not the card this row's wording implies, that is a spec gap — stop and report it (`AGENTS.md`, scope discipline), do not re-aim the test. |
| `test_a_follow_up_links_to_the_existing_task` | A second synthetic email in the same thread after a task exists produces a follow-up card; pressing its "link" id queues the link, and the next round POSTs it so `FakeTasksApp.links` holds exactly one entry against the existing task id, with no second task. **New:** `test_service_links.py:53` reaches this through a direct store write. |
| `test_a_restarted_round_sends_the_approved_task_exactly_once` | Restart and retry: the tasks app fails the first POST (`FakeTasksApp.failures`), the round reports the item as waiting, and a second round — a fresh `open_store` against the same database, standing in for a restart — POSTs again with the same `Idempotency-Key` and leaves exactly one task. **New:** retry-safety has never been exercised across a reopened store from a real approval. |
| `test_show_full_text_is_refused_after_the_text_expires` | Pressing the card's "full" id inside the window returns the ephemeral text; after advancing the clock past `TEXT_RETENTION` (`src/mailroom/store/messages.py:9`) a round calls `Store.clear_expired_text` and the same press returns the expired notice (`discord_layout.py:80`). Asserts the reply is ephemeral. **New:** `tests/integration/test_interactions.py:209-227` pins the refusal on a seeded store; this drives the expiry through a real round. |
| `test_a_press_from_someone_else_is_quietly_ignored` | **D2's regression lock.** A press with a `user_id` that is not the owner on a card the pipeline really posted: `handle_interaction` returns `"ignored"`, the callback recorded in `FakeDiscord.callbacks` is the deferred update with no message body, no answer or approval row exists, and the next round POSTs no task. The docstring states that this pins today's behaviour, that the refusal asymmetry with `_slash` is open (§9), and that **a later fix to that asymmetry must edit this test.** |

The file-local `World` (D8) mirrors `tests/integration/test_service.py:47-95`: `client(account)`,
`model_http()`, `discord_http()`, `tasks_http()`, `round(store, settings)` and a `health` property.
It is written for this file, not imported from there — `tests/integration/test_service.py` is not
touched.

### 7.2 `tests/e2e/test_cli_entry_points.py` — 2 tests

| Test | What it pins, and what is new |
| --- | --- |
| `test_the_registered_commands_are_the_expected_five` | Through `tests/support.py:14`'s `runner`: the set of command names `cli.app` registers equals the literal `{"version", "gmail-login", "outlook-login", "discord-commands", "run"}`. **New:** nothing pins the CLI inventory. 4p pinned every custom id this way; a sixth command should have to be noticed. |
| `test_the_run_command_polls_one_full_round_and_stops` | `support.run("run")` with `service.run_service`'s openers monkeypatched onto inline `FakeGmail`/`FakeOllama`/`FakeDiscord`/`FakeTasksApp` instances, a no-op `gateway`, and a stop that trips after one round: the exit code is 0, one card reached `FakeDiscord.messages`, and every opened client is closed. **New:** `tests/unit/test_cli_run.py:11,30,39` stubs `run_service` entirely, so the `run` command has never driven a real round. |

### 7.3 `tests/unit/test_check_quiet.py` — 1 added test

`test_the_e2e_section_can_be_run_alone`: `--section e2e --quiet` prints `E2E_TABLE` and the summary,
mirroring the existing `--section core` case at `:99`. Added, not edited.

### 7.4 `tests/unit/test_read_deadline.py` — 10 appended parametrize ids

Appended to `test_a_quote_naming_one_deadline_is_read` (`:80`):

| id | Quote | Expected |
| --- | --- | --- |
| `the-sent-day-itself` | the sent day's own month and day | `SENT`, not a year later — pins `_resolve`'s `(month, day) < (sent.month, sent.day)` at `:103` as strict |

Appended to `test_a_quote_that_names_no_single_readable_deadline_gives_none` (`:137`), each expecting
`None`:

| id | Quote | Branch it pins |
| --- | --- | --- |
| `day-zero` | a month with day 0 | `_day`'s lower bound, `:95` |
| `day-over-31-before-its-month` | day 32 written before the month name | `_day` on the day-month path, `:95` |
| `minute-over-59-on-the-clock` | a 12-hour time with minute 60 | `_CLOCK`'s minute bound, `:145` |
| `hour-zero-with-am` | hour 0 with `am` | `_CLOCK`'s hour range, `:145` |
| `twelve-on-the-24-hour-clock` | a bare `12:30` | `_HOUR` accepts only 0 or 13-23, `:162` |
| `hour-over-23` | a bare `24:00` | `_HOUR`'s upper bound, `:162` |
| `minute-over-59-on-the-24-hour-clock` | a bare `17:60` | `_HOUR`'s minute bound, `:162` |
| `end-of-the-month` | the phrase, with no date | vague evidence stays unreadable |
| `in-two-weeks` | the phrase, with no date | vague evidence stays unreadable |

### 7.5 `tests/unit/test_clearly_dated.py` — 4 appended parametrize ids

Appended to `test_only_an_email_meeting_every_condition_is_clearly_dated` (`:142`), each built with
`with_deadline(**changes)`:

| id | Case | Expected |
| --- | --- | --- |
| `quote-case-differs-from-the-email` | the quote matches the body only after a case change | `False` — `_holds` is case-sensitive (`:204-206`), so the checkpoint is **not** skipped |
| `the-deadline-is-the-sent-day` | the deadline falls on the sent day with a time still ahead of `NOW` | `True` — the lower bound of `sent_day <= deadline.date` (`:233`) at its exact edge |
| `quote-names-two-times` | the quote names two distinct times | `False` — `_read`'s ambiguity rejection (`:178`) reaches `clearly_dated`'s `:231-232` |
| `the-deadline-is-exactly-now` | the deadline's moment equals `NOW` | `False` — `deadline_passed`'s `<=` (`:214`) at its exact edge, so an expiring deadline still asks |

### 7.6 Count

7 + 2 + 1 + 10 + 4 = **23 new collected tests**. The suite goes 1896 → **1919**.

## 8. Acceptance criteria

Every command is run from the repository root with `.venv/bin/python`.

1. **AC1** — `tests/e2e/` holds exactly two files:
   `ls tests/e2e/` prints `test_approval_flow.py` and `test_cli_entry_points.py` and nothing else. No
   `__init__.py`, no `conftest.py`, no helper module (D8).
2. **AC2** — No production code changed: `git diff --name-only HEAD -- src/` is empty, and
   `git diff --name-only HEAD` lists only `tests/e2e/test_approval_flow.py`,
   `tests/e2e/test_cli_entry_points.py`, `tests/unit/test_clearly_dated.py`,
   `tests/unit/test_read_deadline.py`, `tests/unit/test_check_quiet.py`, `tests/sections.toml`,
   `docs/testing.md`, `docs/progress.md`, `docs/roadmap.md` and this spec.
3. **AC3** — The seven pipeline tests exist with exactly §7.1's names:
   `.venv/bin/python -m pytest tests/e2e/test_approval_flow.py --collect-only -q` lists seven cases
   and their names match §7.1 one for one.
4. **AC4** — The two CLI tests exist with exactly §7.2's names, by the same command against
   `tests/e2e/test_cli_entry_points.py`, which lists two cases.
5. **AC5** — The fourteen boundary cases exist with exactly §7.4's and §7.5's ids:
   `.venv/bin/python -m pytest tests/unit/test_read_deadline.py tests/unit/test_clearly_dated.py --collect-only -q`
   collects **94** cases, 80 before the phase. That is `tests/unit/test_read_deadline.py` 58 → 68
   (31 + 1 ids, 22 + 9 ids, and 5 unchanged) and `tests/unit/test_clearly_dated.py` 22 → 26
   (`test_the_constants` plus 21 + 4 ids). Every new id in §7.4 and §7.5 appears in the listing.
6. **AC6** — Nothing existing was edited or moved (D4):
   `git diff -U0 -- tests/unit/test_clearly_dated.py tests/unit/test_read_deadline.py | grep "^-"`
   returns only the file headers — no removed line of test content — and
   `git diff --diff-filter=RD --name-only HEAD -- tests/` is empty.
7. **AC7** — The census: a full `.venv/bin/python -m pytest` collects and passes **1919** tests, 1896
   before the phase, 23 given. The `docs/progress.md` entry reads
   `- Tests: 1896 -> 1919 (given 23)`. If the observed total differs, the coder reports the actual
   number and names the missing or extra case instead of editing the line to agree.
8. **AC8** — `tests/sections.toml` has three sections in the order `tooling`, `e2e`, `core`, with the
   `e2e` table exactly as §5 gives it, and the two existing tables byte-identical:
   `git diff -U0 -- tests/sections.toml | grep "^-"` returns only the file header.
9. **AC9** — The new section works end to end:
   `.venv/bin/python scripts/check.py --section e2e` exits 0, and its printed table contains a row
   whose name is `e2e` and whose passed count is 9.
10. **AC10** — `scripts/check.py` is unchanged: `git diff -- scripts/` is empty (D9).
11. **AC11** — In `tests/unit/test_check_quiet.py`, the only removed line is the old `core` row's
    position inside `FULL_TABLE`: `git diff -U0 -- tests/unit/test_check_quiet.py | grep "^-"` shows
    no line other than `FULL_TABLE`'s, and the three test functions that consume it
    (`test_a_quiet_run_prints_the_tables_and_the_summary`,
    `test_quiet_sections_first_and_alone_log_each_run`,
    `test_without_quiet_the_output_is_as_before`) are byte-identical to `HEAD`. `E2E_TABLE` and
    `test_the_e2e_section_can_be_run_alone` are additions.
12. **AC12** — The unauthorized press pins today's behaviour (D2):
    `test_a_press_from_someone_else_is_quietly_ignored` asserts `handle_interaction` returns
    `"ignored"`, that the recorded callback type is `DEFERRED_UPDATE` (6) with no message content,
    that no answer or approval row exists for the item, and that the following round POSTs nothing to
    the tasks app. Its docstring names the asymmetry as open and says a later fix must edit the test.
13. **AC13** — One task per approval, across a restart: in
    `test_a_restarted_round_sends_the_approved_task_exactly_once`, `len(FakeTasksApp.tasks) == 1`
    after both rounds, both POSTs carry the same `Idempotency-Key`, and the asserted task body is a
    literal.
14. **AC14** — Only approved fields leave the service: in every e2e test the asserted
    `FakeTasksApp.tasks` body is a whole literal dict, and no test asserts a substring.
15. **AC15** — The layer is offline and fake-only (`AGENTS.md` rules 1, 2, 7):
    `grep -rn "httpx.Client(" tests/e2e/` shows every client constructed with
    `transport=httpx.MockTransport(...)`; `grep -rn "example.com\|gmail.com\|outlook.com\|discord.com"
    tests/e2e/` returns nothing; every address, account and secret is a `.test` or invented value; and
    the tests pass with `tests/conftest.py`'s `no_network` and `no_real_keychain` fixtures in force.
16. **AC16** — Determinism: `grep -rn "datetime.now\|uuid4\|time.time\|random" tests/e2e/` returns
    nothing, and each e2e test replaces `clock.now` and, where ids are asserted, `ids.new_id`.
17. **AC17** — `docs/testing.md` gains the `--section e2e` command and the sentence naming the three
    sections; `git diff -U0 -- docs/testing.md | grep "^-"` shows no removed content line.
18. **AC18** — Roadmap and progress: `docs/roadmap.md:125`'s Status cell is `Implemented`; lines 5,
    11, 55 and 58 are byte-identical to `HEAD` (`git diff -U0 -- docs/roadmap.md` shows one changed
    row); `docs/progress.md` has the 4t entry with date, spec path, files changed, the AC7 test line
    and a check result; and `.venv/bin/python scripts/check_reports.py` prints `Reports OK.`.
19. **AC19** — `src/mailroom/deadlines.py` keeps full coverage: it is still listed at
    `scripts/critical_modules.txt:30` and the critical-coverage step of `scripts/check.py` reports no
    missing line or branch for it.
20. **AC20** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **`test_a_dated_email_is_approved_on_its_second_card` is the one test whose shape the spec cannot
  fully fix.** Which card a clearly-dated actionable email produces — the second card or the combined
  card — follows from `triage.decide` and `discord_post`'s projection, which this spec read only at
  the level of `clearly_dated`'s contract. The coder reads the posted card from
  `FakeDiscord.messages` and asserts its literal shape. If the card is not the one §7.1 implies, that
  is a gap in this spec: stop and report it rather than re-aiming the test.
- **`test_a_press_from_someone_else_is_quietly_ignored` is a deliberate regression lock.** It freezes
  behaviour the owner has not yet decided on, so the phase that fixes the asymmetry **must edit it**.
  That is the one sanctioned future edit to a test this phase adds.
- **The `FULL_TABLE` edit is the only existing assertion data this phase changes** (D5, AC11). It is
  unavoidable: the constant is a literal copy of what `scripts/check.py` prints from the real
  `tests/sections.toml`, so a third section must appear in it. The risk is a one-space mismatch; §5
  gives the format string so the coder can derive the row rather than copy it.
- **1919 is a prediction.** It is 1896 plus the 23 cases §7.6 enumerates. A parametrize id that turns
  out to be a duplicate of an existing one, or a case the coder finds already covered, changes it.
  AC7 requires the coder to report the real number and name the difference.
- **Open, deferred again:** the `_slash`-versus-press refusal asymmetry (4p §9, 4q §9, 4r §9, 4s §9),
  which still needs the owner's decision, and a table-driven `_handle` dispatch (4q §9). Both are
  interaction source code; this row touches no `src/` file.
- **Open, still carried from 4r §9:** Discord card posting is not retry-safe at the transport (a card
  nonce would have to fit Discord's 25-character limit); the owner-visible `waiting` count is partial
  by design; `no_id` is a deliberate hole in the link loop. All three are
  `src/mailroom/send_loop.py` concerns. The e2e layer now *observes* the first one — a lost reply to
  a card post would still produce a second card — but does not fix it.
- **Open:** `docs/architecture.md` still names no module in `src/mailroom/`, so `safe_text.py`,
  `interaction_*.py` and `send_loop.py` remain absent from it (4o/4p/4r/4s §9). Four phases have now
  deferred it; it deserves its own small row.
- **Open:** the `tests/fakes/` re-exporting facade and its 62 importers (4s §9). Zero files import a
  fakes submodule directly, so the facade is doing its job; removing it would rewrite 62 files for no
  behaviour change.
- **Open:** 4s's three duplicate test-function-name pairs were never independently re-verified
  beyond the census match (`docs/reviews/phase-04s-organize-fakes-and-behavior-tests.md:33`).
- **Open:** `docs/testing.md:41,43` list `mail_sync.py` and `oauth.py` as critical modules but
  `scripts/critical_modules.txt` does not, so `scripts/check.py` does not enforce them. Pre-existing
  and outside this row.
- **Noted, not this phase's:** `.opencode/agents/verifier.md` was reported as a modified working-tree
  file outside the 4s spec (`docs/reviews/phase-04s-organize-fakes-and-behavior-tests.md:35`). If it
  is still uncommitted, `@ops` should resolve it before this phase's commit.
