# Phase 4t: Exercise complete approval flows

Spec for the `docs/roadmap.md:125` row "4t: Exercise complete approval flows". Written after the
owner answered seven clarifying questions, then revised on 2026-12-26 after five more; every answer
is recorded in §3 as D1 to D13.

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

## Revision 2026-12-26

Written after the coder started the spec and stopped on the risk §9's first bullet named, and after
the owner answered five further questions. No file was changed before the stop. The phase's purpose
and scope are unchanged; **three of the seven approval-flow scenarios were wrong about the card
state machine**, two of them unreachable, and the test census was miscounted.

1. **A clearly-dated email never reaches a second card.** `_wanted` (`src/mailroom/discord_post.py:96-105`)
   returns `"combined"` whenever `verdict.dated and verdict.extraction is not None and due is not
   None and not deadline_passed(...)`, and `clearly_dated` (`src/mailroom/deadlines.py:235`) already
   ends with `return not deadline_passed(...)`. `queue_notified` creates one `posts` row per message
   and `choose_card` fixes the kind once, `WHERE card IS NULL` (`src/mailroom/store/posts.py:152`),
   so one message gets exactly one card. The old `test_a_dated_email_is_approved_on_its_second_card`
   described an unreachable state. It becomes
   `test_a_clearly_dated_email_is_approved_on_one_combined_card` (Q1-B).
2. **`yes` on a first card creates nothing.** It records the answer and edits the *same* Discord
   message in place to checkpoint 2 (`src/mailroom/interaction_first.py:74-85`, `UPDATE_MESSAGE`);
   a task needs a second press. The old `test_a_first_card_approval_creates_one_task` was therefore
   also unreachable. It becomes `test_a_deadline_the_evidence_does_not_support_still_asks_on_a_second_card`,
   which is the e2e half of this row's own date-evidence clause (Q1-B).
3. **The second card has two shapes**, because `due` is set from the extraction's deadline at
   `src/mailroom/triage.py:102-107` independently of `dated`, and `approve` is rendered only when
   `verdict.due is not None` (`src/mailroom/checkpoint.py:206`). A third test,
   `test_an_undated_email_is_approved_without_a_deadline`, covers the `nodeadline`-only shape (Q1-B).
   §7.1 now holds **eight** tests.
4. **No handler queues anything.** `queue_approved` and `queue_linked` run only inside
   `tasks_app.send_tasks` (`src/mailroom/tasks_app.py:63,100`). Handlers write `answers` and
   `approvals` rows; the next round's send step queues and POSTs. §6 step 7 said otherwise.
5. **The census was miscounted.** §7.6 read `7 + 2 + 1 + 10 + 4 = 23`; that sum is 24. With the
   eighth approval test it is **25**, and the suite goes 1896 → **1921**. The owner's instruction
   named 24 and 1920, inherited from the original slip; the corrected arithmetic is used throughout
   and is flagged in §9.
6. **Four smaller corrections**, all from re-reading the code: the first card is two action rows plus
   a conditional third, not "four buttons"; the follow-up mechanism is `approved_in_thread` plus the
   `incomplete` hold-back, and `link` writes `record_answer(item_id, "link", "")`; the restart test
   must reuse one `FakeTasksApp` because its dedupe map is in memory; and `run_round` sends tasks and
   links **before** it posts cards.

Sections 1, 3, 5, 6, 7, 8 and 9 carry these changes. Section 2 and §4's file list are unchanged —
the same files are touched, with the same two new test modules.

## Revision 2026-12-26 (second)

Written after the coder implemented most of this spec and stopped on a gap in D13, and after the
owner answered four more questions. **The coder's uncommitted work stands**: the eight pipeline
tests in `tests/e2e/test_approval_flow.py`, the inventory test in
`tests/e2e/test_cli_entry_points.py`, all fourteen deadline parametrize ids, the `e2e` section in
`tests/sections.toml`, the `FULL_TABLE`/`E2E_TABLE` change and the local empty-suite runner in
`tests/unit/test_check_quiet.py`, and the `docs/testing.md` additions. All of it matches this spec
and none of it is to be redone.

**What remains for the resumed coder, and nothing else:**

1. Write `test_the_run_command_polls_one_full_round_and_stops` as the rewritten D13 and §7.2 now
   describe.
2. Change the `docs/progress.md` entry's test line to `- Tests: 1896 -> 1921 (given 25)` and its
   changed-files line to `- Changed files: 9` (see AC2).
3. The `e2e` section row then shows **10** passed, not 9 (AC9).
4. Set the 4t row's Status cell in `docs/roadmap.md:125` to `Implemented`, and nothing else on that
   line's neighbours.
5. Satisfy the rewritten AC18, which no longer asks for `Reports OK.`

The four corrections this revision makes:

1. **D13 was wrong, and the coder was right to stop.** `run_service`'s openers are keyword-only
   parameters whose defaults are bound at `def` time (`src/mailroom/service.py:108-113`), and
   `cli.run` passes none of them (`src/mailroom/cli.py:122`), so reassigning `gmail.open_gmail` as a
   module attribute cannot affect a real `run` invocation; the test would have reached the real
   services and the Keychain, which `tests/conftest.py` turns into hard failures. D13 and §7.2 now
   use the two seams that *are* late-bound, both confirmed by reading the code: `cli.py:10` imports
   the module and `cli.py:122` resolves `service.run_service` at call time, and `run_service` calls
   `run_round` as a bare module global (`service.py:158-160`). (Q1-A)
2. **AC18 asked for something unreachable, and that was this spec's error, not the coder's.**
   `scripts/check_reports.py` reports nine pre-existing problems at `HEAD`. AC18 now pins that count
   instead of `Reports OK.`, and §9 names the nine. (Q2-A)
3. **The local empty-suite runner in `test_the_e2e_section_can_be_run_alone` is required**, not a
   shortcut, and is now specified in §7.3 and AC11. (Q3-A)
4. **`- Changed files: 9`** is stated outright in AC2, so the coder's earlier 7 and this spec's file
   list cannot disagree again. (Q4)

§9's worry about capturing the stop event from a frame is **withdrawn**: the wrapper receives
`stop=` in its own keyword arguments. The counts are unchanged from Revision 2026-12-26: N = 25, the
suite 1896 → 1921, the `e2e` section 10.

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
(`src/mailroom/deadlines.py:217-235`) decides how many times the owner is asked. Triage stores its
result as `verdict.dated` (`src/mailroom/triage.py:108`), and `_wanted`
(`src/mailroom/discord_post.py:96-105`) turns that into the **combined** card, which takes the title
and the deadline in one press, instead of the first card followed by a second. A wrong `True`
therefore silently collapses two approval steps into one: the owner is never asked to confirm a
deadline the evidence does not support. A wrong `False` only costs a press. The asymmetry is why the
boundary branches are worth pinning, and why §7.1 exercises both shapes end to end. Its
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
| D10 | Which approval scenarios does §7.1 cover? | Three, one per reachable approval shape: the combined card approved in one press; the second card **with** `approve`, reached because the deadline's evidence does not hold up; and the second card **without** `approve`, approved by `nodeadline`. Eight tests in §7.1, 25 new cases, 1896 → 1921. (Q1-B, Revision 2026-12-26) |
| D11 | How literal are the card assertions? | `test_an_email_reaches_a_card_and_a_rejection_leaves_no_task` asserts the first card's **whole posted payload** literally. Every other test asserts only the custom ids and labels of the buttons it presses, because `tests/unit/test_checkpoint*.py` already pins each embed's shape and four full fixtures would fail together on any card tweak. (Q2-A) |
| D12 | Does the follow-up test take a shortcut? | No. It runs the whole chain — email 1 approved and its task sent, email 2 in the same thread, the follow-up card, the `link` press, the link POSTed — with no direct store write. That is four rounds. It is the only test that proves `approved_in_thread` and the `incomplete` hold-back work from real state. (Q3-A) |
| D13 | How does the `run` command get fakes, and how does it stop? | **Two monkeypatches, both on late-bound names, and no `src/` change** (Revision 2026-12-26 (second), Q1-A). First, `service.run_service` is replaced by a wrapper that forwards everything it was given to the real `run_service` and adds the fake openers; `cli.py:10` imports the module and `cli.py:122` resolves the attribute at call time, which `tests/unit/test_cli_run.py:23,34,41` already relies on. Second, `service.run_round` is replaced by a wrapper that calls the real `run_round` and then sets the stop event — `run_service` calls `run_round` as a bare module global (`service.py:158-160`), so the replacement takes effect inside the real `run_service`. The stop event needs no frame capture: the first wrapper receives it as `stop=` in its own keyword arguments. No signals, because delivery on a worker thread is not deterministic; `Event.wait` at `service.py:167` returns at once when the event is already set, so nothing sleeps. **What this does not prove:** that the defaults at `service.py:108-113` are the production openers. `tests/unit/test_cli_run.py:18-27` already covers that at the argument level, and §7.2 says so. |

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

### The card state machine the tests drive

Re-read and confirmed for this revision. One message gets exactly one `posts` row
(`store/posts.py` `queue_notified`) and one card kind, fixed once by `choose_card`
(`store/posts.py:152`, `WHERE card IS NULL`). **Every later step edits that same Discord message in
place** with `UPDATE_MESSAGE` (type 7); no handler posts a card. `post_pending` is the only path that
posts one (`src/mailroom/discord_post.py:58-93`).

| Card | Chosen when | Buttons | Approving press |
| --- | --- | --- | --- |
| First | `approved_in_thread` is `None` and `_wanted` gives `"first"` (`discord_post.py:68-72,96-105`) | Row 1 `full, yes, edit, notask`; row 2 `mute, trust`; row 3 the open-email link when it is ≤512 characters (`checkpoint.py:103`, `discord_layout.py:19-28`) | None. `yes` records the answer and edits the message to the second card (`interaction_first.py:74-85`) |
| Second | Never posted. It is the first card after `yes` or a title submission (`interaction_first.py:51-54,77-85`) | `full, approve, change, nodeadline, drop`, with `approve` rendered **only when `verdict.due is not None`** (`checkpoint.py:203-207`) | `approve` → `record_approval("approve", title, due)`; `nodeadline` → `record_approval("nodeadline", title, None)` (`interaction_second.py:143-168`) |
| Combined | `verdict.dated` and `extraction`/`due` present and the deadline not yet passed (`discord_post.py:98-104`) | `full, approve, change, nodeadline, notask`; `mute, trust` (`discord_layout.py:224-234`) | `approve` → `record_combined("approve", title, verdict.due)` in **one** press, when a proposed title exists (`interaction_second.py:45-52,82`) |
| Follow-up | `approved_in_thread(provider, thread_id)` returns a non-`drop` approval (`store/approvals.py:77-93`), and `incomplete` holds the card back until `approval(follows)` exists (`discord_post.py:50-55`) | `full, link, yes, notask`; `mute, trust` | `link` → `record_answer(item_id, "link", "")` (`interaction_second.py:101`) |

Two consequences the tests depend on. **`verdict.due` is independent of `verdict.dated`**: triage sets
`due` from the extraction's deadline whenever one exists (`triage.py:102-107`) and only then computes
`dated`, so an email whose deadline evidence fails `clearly_dated` still reaches a second card that
carries `approve`. And **`approve` on a second card with `due is None` is ignored** — a deferred
update and `"ignored"` (`interaction_second.py:140-142`) — which is why the undated path must press
`nodeadline`.

`_handle` reaches the second-card handlers only when an answer exists and no approval does:
`found.answer in ("yes", "edit") and store.approval(item_id) is None`
(`src/mailroom/interactions.py:90-93`). A combined card short-circuits to `S.combined` at `:74`, and
`link` is routed at `:72` before either.

### Nothing is queued by a press

`queue_approved()` and `queue_linked()` are called only inside `tasks_app.send_tasks`
(`src/mailroom/tasks_app.py:63,100`). A press writes an `answers` or `approvals` row and nothing
else. `run_round` then sends **before** it posts: clear expired text (`service.py:78`), sync
(`:79-80`), triage (`:81-92`), send tasks and links (`:93-96`), post cards (`:97-99`), post alerts
(`:100`). So an approval recorded between two rounds reaches the tasks app in the **next** round, not
the one after. A link additionally needs its target task already sent, because `_send_links` POSTs to
`/tasks/{link.task_id}/links` (`tasks_app.py:108`), and links are skipped entirely in a round whose
task loop stopped (`tasks_app.py:85-86`).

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

The progress entry's test line is `- Tests: 1896 -> 1921 (given 25)`, the format
`src/mailroom/reports.py:34` requires. 1896 is 4s's verified total
(`docs/reviews/phase-04r-unify-queued-task-link-delivery.md`, carried by 4s). If the observed total
is not 1921, the coder reports the actual number and which case is missing rather than adjusting the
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
5. **Round one.** `World.round(store, settings)` calls `service.run_round`, which in this order
   clears expired text (`Store.clear_expired_text`, `service.py:78`), syncs each account (`mail_sync`
   through `GmailClient`, `:79-80`), triages each untriaged row (`triage.triage_message`, which calls
   the extractor against `FakeOllama` and then `deadlines.clearly_dated`, `:81-92`), **sends** queued
   tasks and links (`tasks_app.send_tasks` → `send_loop.send_queue`, `:93-96`), **then** posts
   pending cards (`discord_post.post_pending`, `:97-99`) and alerts (`:100`). Sending before posting
   is why an approval recorded between rounds lands in the very next round.
6. **Read the card.** The test takes the posted message out of `FakeDiscord.messages`. Which card it
   is was decided by `discord_post.body` → `store.approved_in_thread` → `_wanted` → `store.choose_card`
   (§5's table). The test pulls the `custom_id` of the button it means to press out of that message's
   components, and asserts the card's shape to the depth D11 sets.
7. **Press.** `FakeDiscord.press(custom_id, user_id=...)` builds the interaction event;
   `interactions.handle_interaction(event, store, settings, http)` routes it through
   `interaction_routing`'s owner/channel/shape/registration gate and `interactions._handle`'s card
   dispatch (`interactions.py:72-93`) to `interaction_first.first_answer`,
   `interaction_second.combined`, `interaction_second.second_answer`, `interaction_second.link` or a
   form submission. The handler writes an `answers` row (`record_answer`), an `approvals` row
   (`record_approval`), or both (`record_combined`), and then edits the same Discord message in place
   with `UPDATE_MESSAGE`. **It queues nothing:** `queue_approved()` and `queue_linked()` run only
   inside `tasks_app.send_tasks` (`tasks_app.py:63,100`).
8. **Round two.** A second `World.round(...)` reaches `tasks_app.send_tasks`, which calls
   `store.queue_approved()`, reads `store.pending_tasks()` and POSTs `task_payload` to
   `{tasks_url}/tasks` with `Idempotency-Key: tasks_app.task_key(provider, message_id)`
   (`tasks_app.py:19,74`), accepting 200 or 201 and marking the send through
   `store.mark_task_sent`. `_send_links` then does the same for `store.pending_links()` against
   `/tasks/{task_id}/links` (`:100-119`).
9. **Assert outward.** The test asserts on `FakeTasksApp.tasks` and `FakeTasksApp.links` — the bodies
   that actually left the service — and on `FakeDiscord.callbacks`. Store reads are used only to
   confirm a *negative* (nothing was recorded).

The CLI test replaces steps 5 and 8 with `support.run("run")`, having monkeypatched
`service.run_service`'s openers onto its fakes and `service.run_round` with the wrapper D13
describes, which calls the real `run_round` and then sets the stop event it captured.

## 7. Tests

Synthetic data only, offline, deterministic. Expected values are literal whole lines, rows and
bodies (`docs/testing.md:24`).

### 7.1 `tests/e2e/test_approval_flow.py` — 8 tests

Every scenario below was re-read against the code for Revision 2026-12-26 and confirmed reachable.
The "Seam and route" column names what each one actually exercises.

| Test | Seam and route | What it pins, and what is new |
| --- | --- | --- |
| `test_an_email_reaches_a_card_and_a_rejection_leaves_no_task` | `run_round` → `post_pending` (card `"first"`); `handle_interaction` → `_handle:89` → `interaction_first.first_answer` with `action="notask"` | Fetch → triage → the first card. **This is the one test that asserts the whole posted payload literally** (D11): the embed and **two action rows** — `full, yes, edit, notask` then `mute, trust` — plus the third row holding the open-email link when it is ≤512 characters (`checkpoint.py:103`). Pressing the card's own `notask` id records `record_answer(item_id, "notask", "")` and edits the message to `answered_message`; the next round POSTs nothing, so `FakeTasksApp.tasks == {}` and `FakeTasksApp.requests == []`. **New:** the first end-to-end rejection; nothing today presses a card that triage produced. |
| `test_a_clearly_dated_email_is_approved_on_one_combined_card` | `_wanted` → `"combined"` (`discord_post.py:98-104`); `_handle:74` → `interaction_second.combined` → `finish_combined` → `record_combined` | **Approval path one, one press.** The model returns an actionable, high-confidence, non-suspicious extraction with a non-empty title and an explicit deadline whose quote appears verbatim in the synthetic body, dated inside `WINDOW` and still ahead of `NOW`, so `clearly_dated` is `True`. The posted card is the combined one; pressing its `approve` id writes the `answers` and `approvals` rows in a single press, and the next round POSTs one task carrying the deadline. Asserts the whole task body and its `Idempotency-Key`. A proposed title is required, or `combined` opens the task modal instead (`interaction_second.py:45-48`). **New:** the combined card has never been approved from a real triage decision. |
| `test_a_deadline_the_evidence_does_not_support_still_asks_on_a_second_card` | `_wanted` → `"first"`; `first_answer` `action="yes"` → in-place `checkpoint2_message`; `_handle:90-93` → `second_answer:143-155` → `decide` → `record_approval` | **Approval path two, two presses — and the e2e half of this row's date-evidence clause.** The extraction carries an explicit deadline whose quote does **not** appear in the body, so `_holds` fails and `clearly_dated` is `False`, while `due` is still set from the deadline (`triage.py:102-107`). The first card is posted; `yes` records the answer and edits that same message to the second card, which **does** carry `approve` because `verdict.due is not None` (`checkpoint.py:206`); `approve` writes the approval, and the next round POSTs one task with the deadline. The checkpoint was not skipped. **New:** no test has reached the second card from a real triage decision. |
| `test_an_undated_email_is_approved_without_a_deadline` | as above, but `verdict.due is None`; `second_answer:156-168` → `decide` with `due=None` | **Approval path two, the other second-card shape.** The extraction has no deadline, so `due is None` and the second card renders **no** `approve` button (`checkpoint.py:203-207`). The test asserts `approve`'s id is absent from the card, presses `nodeadline`, and the next round POSTs one task whose body carries no deadline. **New:** this button set and this task body have never been produced end to end. The test also pins that `approve` pressed on such a card would be ignored only as an aside in the docstring — it does not press it, because the id is not there. |
| `test_a_follow_up_links_to_the_existing_task` | `approved_in_thread` → card `"followup"`; `incomplete:55` hold-back; `_handle:72` → `interaction_second.link`; `_send_links` | **The full chain, no shortcut (D12), four rounds.** Email 1 is approved and its task sent, so an `approvals` row with `outcome != "drop"` exists on that thread. Email 2 arrives with the same `thread_id` (`FakeGmail.add_message(..., thread_id=...)`), and the next round posts a follow-up card with `follows` set to the first approval's item id. Pressing `link` writes `record_answer(item_id, "link", "")` — **it does not queue** — and the following round's `_send_links` calls `queue_linked()` and POSTs to `/tasks/{task_id}/links` (`tasks_app.py:100-111`), so `FakeTasksApp.links` holds exactly one entry against the existing task id and `FakeTasksApp.tasks` still holds one task. **New:** `test_service_links.py:53` reaches this through a direct store write. |
| `test_a_restarted_round_sends_the_approved_task_exactly_once` | `send_loop.send_queue`'s `httpx.TransportError` branch (`send_loop.py:66-75`); `task_key` | **Retry safety.** With `FakeTasksApp.failures == ["lost-reply"]` the fake **stores** the task and then raises (`tests/fakes/tasks.py:45-46,57-58`), the truest form of a lost reply: `send_queue` returns with `stopped == "network"` and never calls `mark`, so `task_id` stays NULL and `pending_tasks()` returns the row again. A second round — through a fresh `open_store(settings)` against the same SQLite file, standing in for a restart — POSTs the same payload with the same `Idempotency-Key`, the fake answers 200 with the same id, and `mark_task_sent` runs. Asserts `len(FakeTasksApp.tasks) == 1` and two requests. **The test must reuse ONE `FakeTasksApp` instance across both rounds**: its dedupe map is in memory (`tests/fakes/tasks.py:37-40`), so a second instance would prove nothing. **New:** retry safety has never been exercised across a reopened store from a real approval. |
| `test_show_full_text_is_refused_after_the_text_expires` | `_handle:65-69` → `_full_text`; `Store.clear_expired_text` at `service.py:78` | Pressing the card's `full` id inside the window returns the synthetic body as an ephemeral private reply. Advancing the clock past `TEXT_RETENTION` (24 hours, `src/mailroom/store/messages.py:9`) and running a round nulls `body_text` and stamps `text_cleared_at` (`messages.py:37-41`); the same press now returns `L.FULL_EXPIRED` (`discord_layout.py:80`), still ephemeral. The card stays pressable because `_CLEAR` touches neither `posts` nor `answers`, and `incomplete` still passes because the `triage` row survives with `extraction` nulled. **New:** `tests/integration/test_interactions.py:209-227` pins the refusal on a seeded store; this drives the expiry through a real round. |
| `test_a_press_from_someone_else_is_quietly_ignored` | `_handle:55-57`, the folded `from_owner`/`routed`/`post is None` test | **D2's regression lock.** A press with a `user_id` that is not `FakeDiscord.owner_id`, on a card the pipeline really posted: `handle_interaction` returns `"ignored"`, the callback recorded in `FakeDiscord.callbacks` is `DEFERRED_UPDATE` with no message body, no `answers` or `approvals` row exists for the item, and the next round POSTs no task. The docstring states that this pins today's behaviour, that the refusal asymmetry with `_slash` is open (§9), and that **a later fix to that asymmetry must edit this test.** |

The file-local `World` (D8) mirrors `tests/integration/test_service.py:47-95`: `client(account)`,
`model_http()`, `discord_http()`, `tasks_http()`, `round(store, settings)` and a `health` property.
It is written for this file, not imported from there — `tests/integration/test_service.py` is not
touched. `World` must also accept a reused `FakeTasksApp` so the restart test can hold one instance
across two stores.

The settings fixture sets `MAILROOM_TASKS_URL` to a synthetic `http://127.0.0.1:<port>` value:
`send_tasks` raises `TasksUnavailable("not configured")` on an empty `tasks_url`
(`tasks_app.py:61-62`), so every pipeline test needs it set.

### 7.2 `tests/e2e/test_cli_entry_points.py` — 2 tests

| Test | What it pins, and what is new |
| --- | --- |
| `test_the_registered_commands_are_the_expected_five` | Through `tests/support.py:14`'s `runner`: the set of command names `cli.app` registers equals the literal `{"version", "gmail-login", "outlook-login", "discord-commands", "run"}`. **New:** nothing pins the CLI inventory. 4p pinned every custom id this way; a sixth command should have to be noticed. |
| `test_the_run_command_polls_one_full_round_and_stops` | Rewritten by Revision 2026-12-26 (second). `support.run("run")` with the two monkeypatches D13 gives. **Wrapper one** replaces `service.run_service`; it is called by `cli.py:122` with `(settings, say=..., stop=...)`, keeps the `stop` it was handed, and calls the real `service.run_service(settings, say=say, stop=stop, ...)` adding **exactly these keywords, whose names are taken from `service.py:108-113`**: `open_gmail`, `open_outlook`, `open_model_http`, `open_discord_http`, `open_tasks_http` and `gateway`. The first returns `GmailClient(account, httpx.Client(transport=httpx.MockTransport(fake.handler)))`; `open_outlook` is supplied too even though the settings name no Outlook account, so a stray account can never reach the real opener (`service.py:129-133`); the three HTTP openers return `httpx.Client` over `httpx.MockTransport` on `FakeOllama`, `FakeDiscord` and `FakeTasksApp`; `gateway` is a no-op callable, so the listener thread does nothing. `restart_wait` is left at its default. **Wrapper two** replaces `service.run_round`; it calls the real `service.run_round` with the arguments it was given and then sets wrapper one's `stop`, so the loop leaves at `service.py:147` after exactly one round. Asserts: the exit code is 0, exactly one card reached `FakeDiscord.messages`, `FakeTasksApp.requests == []`, and the clients are closed by `run_service`'s own `finally` (`service.py:168-171`). **New:** `tests/unit/test_cli_run.py:11,30,39` replaces `run_service` wholesale, so the `run` command has never driven a real round. **Known limit, stated in the test's docstring:** it does not prove that `service.py:108-113`'s defaults are the production openers — `tests/unit/test_cli_run.py:18-27` covers that at the argument level. |

### 7.3 `tests/unit/test_check_quiet.py` — 1 added test

`test_the_e2e_section_can_be_run_alone`: `--section e2e --quiet` prints `E2E_TABLE`, then
`Section e2e: passed.` and the log line, mirroring the existing `--section core` case at `:99`.
Added, not edited.

**It defines its own `Runner` subclass whose JUnit report is an empty `<testsuite></testsuite>`**,
and the reason belongs in its docstring. The shared `JUNIT` fixture (`:9`) holds one case in
`tests.unit.test_a`. With `--section e2e`, `_print_table` filters the section list down to `e2e`
alone (`scripts/check.py:209-211`), which removes the `core` catch-all, and `section_of` then raises
`ValueError(f"no section for {path}")` on that case (`:68-72`). The existing `--section core` case
works only because `core` matches everything. An empty suite is therefore the only fixture that can
produce a one-row table, and it yields exactly `E2E_TABLE`. The shared `Runner`, `JUNIT`,
`FULL_TABLE` and `CORE_TABLE` are not reshaped. (Revision 2026-12-26 (second), Q3-A)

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

| Source | New collected cases |
| --- | --- |
| `tests/e2e/test_approval_flow.py` (§7.1) | 8 |
| `tests/e2e/test_cli_entry_points.py` (§7.2) | 2 |
| `tests/unit/test_check_quiet.py` (§7.3) | 1 |
| `tests/unit/test_read_deadline.py` (§7.4) | 10 |
| `tests/unit/test_clearly_dated.py` (§7.5) | 4 |
| **Total** | **25** |

8 + 2 + 1 + 10 + 4 = **25 new collected tests**. The suite goes 1896 → **1921**.

This supersedes the original spec's "23", which was an arithmetic slip: the same five terms with
seven approval tests sum to 24, not 23. See §9.

## 8. Acceptance criteria

Every command is run from the repository root with `.venv/bin/python`.

1. **AC1** — `tests/e2e/` holds exactly two files:
   `ls tests/e2e/` prints `test_approval_flow.py` and `test_cli_entry_points.py` and nothing else. No
   `__init__.py`, no `conftest.py`, no helper module (D8).
2. **AC2** — No production code changed: `git diff --name-only HEAD -- src/` is empty, and
   `git diff --name-only HEAD` lists only these **nine** paths, plus this spec, which `@spec` owns
   and the coder does not touch:
   `tests/e2e/test_approval_flow.py`, `tests/e2e/test_cli_entry_points.py`,
   `tests/unit/test_clearly_dated.py`, `tests/unit/test_read_deadline.py`,
   `tests/unit/test_check_quiet.py`, `tests/sections.toml`, `docs/testing.md`, `docs/progress.md`,
   `docs/roadmap.md`. The `docs/progress.md` entry's count line is therefore
   `- Changed files: 9`, counting those nine and not the spec. `tests/e2e/__pycache__/` is build
   output and stays untracked; it is not a changed file.
3. **AC3** — The eight pipeline tests exist with exactly §7.1's names:
   `.venv/bin/python -m pytest tests/e2e/test_approval_flow.py --collect-only -q` lists **eight**
   cases and their names match §7.1 one for one. In particular it lists
   `test_a_clearly_dated_email_is_approved_on_one_combined_card`,
   `test_a_deadline_the_evidence_does_not_support_still_asks_on_a_second_card` and
   `test_an_undated_email_is_approved_without_a_deadline`, and lists **neither**
   `test_a_first_card_approval_creates_one_task` nor
   `test_a_dated_email_is_approved_on_its_second_card`, the two scenarios Revision 2026-12-26 found
   unreachable.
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
7. **AC7** — The census: a full `.venv/bin/python -m pytest` collects and passes **1921** tests, 1896
   before the phase, **25** given, itemized in §7.6. The `docs/progress.md` entry reads
   `- Tests: 1896 -> 1921 (given 25)`. If the observed total differs, the coder reports the actual
   number and names the missing or extra case instead of editing the line to agree.
8. **AC8** — `tests/sections.toml` has three sections in the order `tooling`, `e2e`, `core`, with the
   `e2e` table exactly as §5 gives it, and the two existing tables byte-identical:
   `git diff -U0 -- tests/sections.toml | grep "^-"` returns only the file header.
9. **AC9** — The new section works end to end:
   `.venv/bin/python scripts/check.py --section e2e` exits 0, and its printed table contains a row
   whose name is `e2e` and whose passed count is **10** (8 from §7.1 plus 2 from §7.2).
10. **AC10** — `scripts/check.py` is unchanged: `git diff -- scripts/` is empty (D9).
11. **AC11** — In `tests/unit/test_check_quiet.py`, the only removed line is the old `core` row's
    position inside `FULL_TABLE`: `git diff -U0 -- tests/unit/test_check_quiet.py | grep "^-"` shows
    no line other than `FULL_TABLE`'s, and the three test functions that consume it
    (`test_a_quiet_run_prints_the_tables_and_the_summary`,
    `test_quiet_sections_first_and_alone_log_each_run`,
    `test_without_quiet_the_output_is_as_before`) are byte-identical to `HEAD`. `E2E_TABLE` and
    `test_the_e2e_section_can_be_run_alone` are additions, and the shared `Runner`, `JUNIT` and
    `CORE_TABLE` are untouched. The new test defines its own empty-suite `Runner` subclass per §7.3,
    whose docstring gives the `section_of` reason; `grep -n "testsuite" tests/unit/test_check_quiet.py`
    shows the empty `<testsuite></testsuite>` only inside that subclass.
12. **AC12** — The unauthorized press pins today's behaviour (D2):
    `test_a_press_from_someone_else_is_quietly_ignored` asserts `handle_interaction` returns
    `"ignored"`, that the recorded callback type is `DEFERRED_UPDATE` (6) with no message content,
    that no answer or approval row exists for the item, and that the following round POSTs nothing to
    the tasks app. Its docstring names the asymmetry as open and says a later fix must edit the test.
13. **AC13** — One task per approval, across a restart: in
    `test_a_restarted_round_sends_the_approved_task_exactly_once`, `len(FakeTasksApp.tasks) == 1` and
    `len(FakeTasksApp.requests) == 2` after both rounds, both POSTs carry the same
    `Idempotency-Key`, and the asserted task body is a literal. The test holds **one**
    `FakeTasksApp` across both rounds — `grep -n "FakeTasksApp(" tests/e2e/test_approval_flow.py`
    shows no second construction inside that test — and reaches the retry through
    `failures == ["lost-reply"]`, not a plain 500.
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
    row); and `docs/progress.md` has the 4t entry with date, spec path, `- Changed files: 9`, the
    AC7 test line and a check result.

    **The report checker's bar is "unchanged", not "clean"** (Revision 2026-12-26 (second), Q2-A).
    `.venv/bin/python scripts/check_reports.py` prints `9 problems.` and exits 1 — exactly as it does
    at `HEAD`, before this phase — and **none of the nine reported lines falls inside the Phase 4t
    entry**. The original wording demanded `Reports OK.`, which no phase since the workflow moved to
    `docs/specs/` can produce; §9 names the nine. Run this **before** the verifier writes
    `docs/reviews/phase-04t-exercise-complete-approval-flows.md`: `_check_reviews` requires a
    matching `docs/phases/<name>.md` for every review file (`src/mailroom/reports.py:217-221`), so
    that review will add a **tenth** problem of the same pre-existing kind. That tenth is expected
    and is not a 4t defect; the verifier records the count it observes and says which of the two
    states it ran in. Do not pass `--phase`: it looks the spec up under `docs/phases/` only
    (`reports.py:207-212`) and would add two more problems for the same reason.
19. **AC19** — `src/mailroom/deadlines.py` keeps full coverage: it is still listed at
    `scripts/critical_modules.txt:30` and the critical-coverage step of `scripts/check.py` reports no
    missing line or branch for it.
20. **AC20** — The three approval paths are distinct and each really reaches the tasks app
    (Revision 2026-12-26, D10). In `test_a_clearly_dated_email_is_approved_on_one_combined_card` the
    posted card's components contain `mr:approve:<item_id>` and **not** `mr:yes:<item_id>`, exactly
    one press precedes the task, and the asserted task body carries the deadline. In
    `test_a_deadline_the_evidence_does_not_support_still_asks_on_a_second_card` the posted card
    contains `mr:yes:<item_id>`, the task appears only after the **second** press, and its body
    carries the deadline. In `test_an_undated_email_is_approved_without_a_deadline` the card reached
    after `yes` contains `mr:nodeadline:<item_id>` and **not** `mr:approve:<item_id>`, and the
    asserted task body carries no deadline. Each of the three asserts a different literal body.
21. **AC21** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **Resolved, and the reason it happened.** The original spec guessed at the card state machine from
  `clearly_dated`'s contract alone and named the guess as its first risk. The coder stopped on it, as
  §9 asked. Revision 2026-12-26 replaced the guess with §5's state table, read out of
  `discord_post.py`, `checkpoint.py`, `interactions.py`, `interaction_first.py`, `interaction_second.py`
  and `tasks_app.py`, and all eight §7.1 scenarios were re-checked against it. **The remaining risk
  is that this re-read missed something too.** Two places where that is most likely: the exact field
  list of the posted first-card payload, which only `tests/unit/test_checkpoint*.py` pins today; and
  whether `store.queue_approved()` admits an approval whose answer row was written by
  `record_combined` on the same press. Both fail loudly and early. The standing instruction holds:
  if a scenario does not behave as §5's table says, that is a spec gap — stop and report it, do not
  re-aim the test.
- **Withdrawn.** The earlier worry about capturing the `run` command's stop event from a frame is
  gone: wrapper one receives `stop=` in its own keyword arguments (D13, §7.2). Both seams the test
  uses were confirmed late-bound by reading `cli.py:10,122` and `service.py:158-160`. The residual
  limit is narrow and stated in the test's docstring — the production defaults at
  `service.py:108-113` are not exercised by it.
- **Open, pre-existing, and the reason AC18 changed:** `scripts/check_reports.py` reports **nine**
  problems at `HEAD` and this spec originally demanded `Reports OK.`, which was an error on `@spec`'s
  part. Five are progress entries whose fields wrap across lines, which `_one_entry`'s full-line
  grammar rejects (`src/mailroom/reports.py:285`): Phase 4o's `Changed files`
  (`docs/progress.md:351-352`), Phase 4p's and Phase 4q's `New public names` (`:360-363`,
  `:375-378`), and Phase 4r's and Phase 4s's `Tests` lines, which carry a parenthetical the `_TESTS`
  regex at `reports.py:34` cannot match (`:393-394`, `:414-415`). The other four are the 4p, 4q, 4r
  and 4s review files, which have no `docs/phases/<name>.md` because specs now live in `docs/specs/`
  (`reports.py:217-221`). Adding the 4t entry does not change the count — it appends, so the earlier
  line numbers hold, and the entry itself parses. Fixing the nine means rewriting five finished
  phases' entries and re-homing four review files; that is its own row, and it belongs beside the
  `docs/architecture.md` inventory rather than inside a test-layer phase.
- **`test_a_press_from_someone_else_is_quietly_ignored` is a deliberate regression lock.** It freezes
  behaviour the owner has not yet decided on, so the phase that fixes the asymmetry **must edit it**.
  That is the one sanctioned future edit to a test this phase adds.
- **The `FULL_TABLE` edit is the only existing assertion data this phase changes** (D5, AC11). It is
  unavoidable: the constant is a literal copy of what `scripts/check.py` prints from the real
  `tests/sections.toml`, so a third section must appear in it. The risk is a one-space mismatch; §5
  gives the format string so the coder can derive the row rather than copy it.
- **1921 is a prediction, and the previous one was arithmetically wrong.** It is 1896 plus the 25
  cases §7.6 itemizes. The original spec said 23 where its own five terms summed to 24, and the
  owner's instruction for this revision carried that slip forward as 24 and 1920; the corrected
  figures are 25 and 1921, and §7.6 now shows the itemization as a table so the sum can be checked
  rather than trusted. A parametrize id that turns out to duplicate an existing one, or a case the
  coder finds already covered, changes it again. AC7 requires the coder to report the real number and
  name the difference instead of editing the line to agree.
- **The combined card ignores `drop`.** `interaction_second.combined` answers `drop` with a deferred
  update and writes nothing (`interaction_second.py:40-42`), while `drop` on a second card writes an
  approval (`:169`). The combined card does not emit a `drop` button, so the branch is defensive and
  no e2e test presses it — but the asymmetry is worth a look in the phase that takes up the
  `_slash`-versus-press question. Noticed while re-reading for Revision 2026-12-26; not this row's
  work.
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
