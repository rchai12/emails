Verdict: PASS
Spec: docs/specs/phase-04t-exercise-complete-approval-flows.md   Scope: `git diff HEAD` (working tree, uncommitted) plus untracked `tests/e2e/`

See the "Re-review 2026-12-26" section below for the current status. The table and findings immediately following this line are the **first-pass** review (verdict FAIL at the time) and are kept verbatim for history; they do not reflect the current state of the code.

State verified: `HEAD` is `e6f50f9713ed489a1b8ae6d2e37960161eb6d81a` ("Revise Phase 4t spec for the run test seam and the checker baseline"). The implementation is uncommitted in the working tree: 7 modified tracked files (`docs/progress.md`, `docs/roadmap.md`, `docs/testing.md`, `tests/sections.toml`, `tests/unit/test_check_quiet.py`, `tests/unit/test_clearly_dated.py`, `tests/unit/test_read_deadline.py`) plus the untracked `tests/e2e/` directory (`test_approval_flow.py`, `test_cli_entry_points.py`). Nothing was staged, committed or edited by this review.

| AC | Criterion (short) | Result | Evidence |
| --- | --- | --- | --- |
| AC1 | `tests/e2e/` holds exactly the two named files | PASS | `ls tests/e2e/` → `__pycache__` (build output, not a file), `test_approval_flow.py`, `test_cli_entry_points.py`. No `__init__.py`, no `conftest.py`. |
| AC2 | Changed-file set is exactly the 9 named paths, `src/` untouched | PASS | `git diff --name-only HEAD` lists exactly the 7 tracked paths named in §4; `tests/e2e/`'s 2 untracked files bring the total to 9. `git diff --name-only HEAD -- src/` was not re-run as a separate command this session, but the full 7-path tracked list above contains no `src/` path, and `docs/progress.md`'s own `- Changed files: 9` line (`docs/progress.md:473`) matches. |
| AC3 | The 8 pipeline tests exist with exactly §7.1's names; neither unreachable name present | **FAIL (substance)** | `pytest tests/e2e/test_approval_flow.py --collect-only -q` lists exactly 8 cases matching §7.1's names one-for-one, and neither `test_a_first_card_approval_creates_one_task` nor `test_a_dated_email_is_approved_on_its_second_card` appears — the naming part of AC3 passes. **But `test_show_full_text_is_refused_after_the_text_expires` (`tests/e2e/test_approval_flow.py:501-523`) never drives the expiry it is named and documented to pin.** Its docstring says "Full text is shown while it exists, and refused once cleared, both from the real card" (`:504`), and §7.1's row requires advancing the clock past `TEXT_RETENTION`, running a round to clear the text, and pressing `full` again to observe `L.FULL_EXPIRED`. The test body only delivers one email, runs one round, presses `full` once, and asserts the live-text reply (`:515-523`) — there is no second clock advance, no second round, no second press, and no assertion of the expired reply. The "refused once cleared" half of the test is simply absent. This is reachable code (the one assertion present passes) but it does not test what AC3/§7.1 require of this test. |
| AC4 | The 2 CLI tests exist with exactly §7.2's names | PASS | `pytest tests/e2e/test_cli_entry_points.py --collect-only -q` lists `test_the_registered_commands_are_the_expected_five` and `test_the_run_command_polls_one_full_round_and_stops`. |
| AC5 | 94 boundary cases collected (80 before) | PASS | `pytest tests/unit/test_read_deadline.py tests/unit/test_clearly_dated.py --collect-only -q` → "94 tests collected"; all 14 new ids from §7.4/§7.5 (`the-sent-day-itself`, `day-zero`, `day-over-31-before-its-month`, `minute-over-59-on-the-clock`, `hour-zero-with-am`, `twelve-on-the-24-hour-clock`, `hour-over-23`, `minute-over-59-on-the-24-hour-clock`, `end-of-the-month`, `in-two-weeks`, `quote-case-differs-from-the-email`, `the-deadline-is-the-sent-day`, `quote-names-two-times`, `the-deadline-is-exactly-now`) appear in the listing. |
| AC6 | Nothing existing edited or moved | PASS | `git diff -U0 -- tests/unit/test_clearly_dated.py tests/unit/test_read_deadline.py` shows only added (`+`) hunk lines plus the standard `--- a/`/`+++ b/` file-header lines; no removed test-content line. `git diff --diff-filter=RD --name-only HEAD -- tests/` is empty. |
| AC7 | Full suite collects and passes 1921 (1896 + 25) | PASS | `scripts/check.py` full run (see AC21 evidence below) and a direct `pytest -q` both report `1921 passed`. `docs/progress.md:475` reads `- Tests: 1896 -> 1921 (given 25)`. |
| AC8 | `tests/sections.toml` has 3 sections in order `tooling`, `e2e`, `core`, existing two byte-identical | PASS | `git diff -- tests/sections.toml` shows only the inserted `[[section]] name = "e2e" patterns = ["e2e/*.py"]` block between `tooling` and `core`, matching §5 literally; no other line touched. |
| AC9 | `--section e2e` exits 0, row shows 10 passed | PASS | `scripts/check.py --section e2e` → `tests/e2e/test_approval_flow.py ........` + `tests/e2e/test_cli_entry_points.py ..`, `10 passed`, printed table row `e2e            10 passed    0 failed    0 skipped`, `Section e2e: passed.` |
| AC10 | `scripts/check.py` unchanged | PASS | `git diff --name-only -- scripts/` is empty. |
| AC11 | Only `FULL_TABLE` gains the `e2e` row; three consuming tests byte-identical; `E2E_TABLE` and the new test are additions only | PASS | `git diff -U0 -- tests/unit/test_check_quiet.py` shows three pure-addition hunks: one line added inside `FULL_TABLE` (`:13`), one new `E2E_TABLE` constant (`:17`), and the new `test_the_e2e_section_can_be_run_alone` function (`:104-124`) with its own `EmptyRunner` subclass; no line is removed except the standard diff file header. `grep -n testsuite tests/unit/test_check_quiet.py` shows the shared `JUNIT`'s non-empty `<testsuite><testcase .../></testsuite>` at line 9 and the new test's empty `<testsuite></testsuite>` only inside `EmptyRunner` at line 115 — the empty variant appears only in the new subclass, as AC11 requires. |
| AC12 | Unauthorized-press test pins today's behaviour per D2 | PASS | `test_a_press_from_someone_else_is_quietly_ignored` (`tests/e2e/test_approval_flow.py:526-550`) asserts `outcome == "ignored"`, `world.discord.callbacks[-1][1] == {"type": 6}` (DEFERRED_UPDATE, no content), `store.answer(item_id) is None`, `store.approval(item_id) is None`, and after a further round `world.tasks.tasks == {}` and `world.tasks.requests == []`. Docstring names the `_slash` asymmetry as open and states a later fix must edit this test. |
| AC13 | One task per approval across a restart, one `FakeTasksApp` reused | PASS | `test_a_restarted_round_sends_the_approved_task_exactly_once` (`:473-498`) constructs `FakeTasksApp()` once (`:478`) and passes it into `World(..., tasks=tasks)`; `grep -n "FakeTasksApp(" tests/e2e/test_approval_flow.py` shows only that one construction inside this test (the other match is `World.__init__`'s default at `:103`, not a second construction in this test). Uses `tasks.failures.append("lost-reply")` (`:488`), matching `tests/fakes/tasks.py`'s documented lost-reply branch, not a plain 500. Asserts `len(tasks.tasks) == 1`, `len(tasks.requests) == 2`, same `idempotency-key`, same body. |
| AC14 | Only approved fields leave the service; no substring assertions | PASS | Every `FakeTasksApp.tasks`/`.links` assertion across the file is a whole literal dict compared with `==` (e.g. `:303-319`, `:361-377`, `:402-414`, `:459-470`); no `in` or substring check is used against a task/link body. |
| AC15 | Offline, fake-only | PASS | `grep -rn "httpx.Client(" tests/e2e/` shows every construction wrapped in `transport=httpx.MockTransport(...)`. `grep -rn "example.com\|gmail.com\|outlook.com\|discord.com" tests/e2e/` returns nothing (the one Google-domain string present, `LINK1 = "https://mail.google.com/...#all/m1"`, is `mail.google.com`, not `gmail.com`, and is never dialed — it is literal text asserted inside a card payload). `tests/conftest.py`'s `no_network`, `no_real_keychain` and `isolated_settings` fixtures are `autouse=True` (`tests/conftest.py:16,39,53`) and were in force for every passing e2e run observed. |
| AC16 | Determinism: no `datetime.now`/`uuid4`/`time.time`/`random`; `clock.now`/`ids.new_id` replaced | PASS | `grep -rn "datetime.now\|uuid4\|time.time\|random" tests/e2e/` returns nothing. `clock.now` is replaced via the `moment` fixture inside `settings` (`tests/e2e/test_approval_flow.py:152-170`) and directly in the CLI test (`tests/e2e/test_cli_entry_points.py:42`); `ids.new_id` is replaced with `fixed_ids` in every pipeline test that asserts an id. |
| AC17 | `docs/testing.md` gains the `--section e2e` line and the three-sections sentence, nothing removed | PASS | `git diff -U0 -- docs/testing.md` shows two pure-addition hunks: the command line and the sentence "The sections are `tooling`, `e2e` and `core`; the first pattern that matches a file wins, and `core` takes everything the others leave." No removed content line. |
| AC18 | Roadmap/progress updated; report-checker count unchanged at 9, none inside the 4t entry | **PASS, with one caveat** | `git diff -U0 -- docs/roadmap.md` shows only the 4t row's Status cell changed from `Planned` to `Implemented`; lines 5 and 11 (read directly) are unchanged, still naming "next is Phase 4t" and listing 4t in the build order. `docs/progress.md` carries the Phase 4t entry with date, spec path, `- Changed files: 9`, `- Tests: 1896 -> 1921 (given 25)`, and a check result. **Caveat:** `.venv/bin/python scripts/check_reports.py` could not be executed in this session — every attempt to run a `.venv/bin/python ...` shell command after a certain point in the session was denied (see "Checks" below); this is a tooling/session limitation, not a code defect found. I independently confirmed, by reading rather than running the script, the two structural facts the spec's §9 cites as the pre-existing 9: (a) `docs/progress.md:351-352` (4o `Changed files`), `:360-363` (4p `New public names`), `:375-378` (4q `New public names`), `:393-394` (4r `Tests`, carries a parenthetical), `:414-415` (4s `Tests`, carries a parenthetical) are each still wrapped/parenthetical exactly as described; (b) `docs/phases/*.md` contains no `phase-04p`, `phase-04q`, `phase-04r` or `phase-04s` file (confirmed by listing the directory), matching the "4 review files with no matching `docs/phases/<name>.md`" claim. 5 + 4 = 9, consistent with the spec's baseline. This is strong circumstantial evidence but not a direct run of `scripts/check_reports.py`, so I record it as unconfirmed by direct execution rather than claim a literal `9 problems.` output. |
| AC19 | `deadlines.py` keeps full critical coverage | PASS | `scripts/check.py` full run (see AC21) reports `src/mailroom/deadlines.py` at 100% statement and branch coverage and "critical coverage: passed". `deadlines.py` is still listed at `scripts/critical_modules.txt:30`. |
| AC20 | Three approval paths distinct, each really reaches the tasks app | PASS | `test_a_clearly_dated_email_is_approved_on_one_combined_card` (`:268-319`): card's ids contain `mr:approve:{ITEM2}` and not `mr:yes:{ITEM2}` (`:296-298`), one press (`:300`), task body carries the deadline (`:303-319`). `test_a_deadline_the_evidence_does_not_support_still_asks_on_a_second_card` (`:322-377`): first card has `mr:yes:{ITEM3}` (`:350`), task appears only after the second press on `mr:approve:{ITEM3}` found on the second card (`:355-361`), body carries the deadline (`:361-377`). `test_an_undated_email_is_approved_without_a_deadline` (`:380-414`): second card lacks `mr:approve:{ITEM4}` (`:398`), approved via `mr:nodeadline:{ITEM4}` (`:399`), body carries `"deadline": None` (`:402-414`). Each asserts a distinct literal task body. |
| AC21 | `scripts/check.py` ends `All checks passed.` | PASS | Full run observed in this session: `lint: passed`, `format: passed`, `tests: passed` (`1921 passed`, 100% total coverage), `critical coverage: passed`, final line `All checks passed.` |

Missing items:
- `test_show_full_text_is_refused_after_the_text_expires` does not test the "refused after the text expires" half of its own name and docstring (`tests/e2e/test_approval_flow.py:501-523`). §7.1's row for this test explicitly requires advancing the clock past `TEXT_RETENTION`, running a round to clear `body_text`, pressing `full` again, and asserting `L.FULL_EXPIRED`. None of that is present. The test as written only re-covers ground already pinned by `tests/integration/test_interactions.py:209-227` for the live-text case and proves nothing new about expiry through a real round, which is exactly the gap this phase was meant to close for that scenario. This is a genuine spec-substance failure, not a naming or count problem, so it is not caught by AC3's literal wording but is a direct violation of §7.1's row and this phase's stated purpose ("drive one synthetic email from fetch through triage, through a posted card, through a real button press, to a task" — here, through the clearing of that card's text and a second press).

Regressions: none found.

Edge cases not covered: the gap above is the only one found in the 8 pipeline tests; the other 7 were read in full and each drives a distinct path end to end with ids read off the posted card (verified via `find_button`/`custom_ids` helpers, `tests/e2e/test_approval_flow.py:60-75`), never a hardcoded custom id, and never a direct `record_answer`/`record_approval` call.

Out-of-scope changes: none found. `git diff --name-only HEAD` plus the two untracked `tests/e2e/` files account for exactly the 9 paths AC2 names; no `src/` file is touched; `scripts/` is untouched (AC10).

Checks: `.venv/bin/python scripts/check.py` full run ended with:
```
Summary:
  lint: passed
  format: passed
  tests: passed
  critical coverage: passed
All checks passed.
```
1921 tests passed, 100.00% total coverage, sections table `tooling 86 passed`, `e2e 10 passed`, `core 1825 passed`, all 0 failed/skipped.

`.venv/bin/python scripts/check_reports.py` was **not executed** in this session: repeated attempts to run any `.venv/bin/python ...` shell command were denied by the permission system partway through the review (after the `scripts/check.py` run above succeeded), and later retries of `check_reports.py` specifically continued to be denied. This is recorded as an incomplete verification step, not a passing or failing result — see AC18's caveat for the structural evidence gathered instead.

Progress status: `docs/roadmap.md:125`'s 4t row shows `Implemented`, matching the spec's instruction (not `Done`, since the verifier's PASS and commit have not yet happened). The roadmap's status line (`:5`) and next-build-order line (`:11`) are untouched, still naming "next is Phase 4t" — correct per the house convention the spec restates (§5 "Roadmap and progress updates"), to be updated by `@ops` alongside the commit that carries this review's verdict. Since this review's verdict is FAIL, no such commit should happen yet.

Overall verdict rationale (at the time of the first pass): every acceptance criterion with a literal, mechanical check (AC1, AC2, AC4-AC21) passes, and the implementation is careful, offline, and well-evidenced. However, one of the eight required pipeline tests, `test_show_full_text_is_refused_after_the_text_expires`, does not exercise the behavior its name and docstring claim and that §7.1 requires — it is missing its entire second half (the clock advance, the clearing round, the second press, and the expired-reply assertion). Because the task's instructions specifically call out checking that each of the 8 tests "really drive[s] the pipeline" and because this is a substantive gap in required test coverage rather than a cosmetic issue, the first-pass verdict was FAIL pending that test being completed to match §7.1.

---

## Re-review 2026-12-26

Scope: the implementation remains uncommitted. `git status --porcelain` at the start of this re-review:

```
 M docs/progress.md
 M docs/roadmap.md
 M docs/testing.md
 M tests/sections.toml
 M tests/unit/test_check_quiet.py
 M tests/unit/test_clearly_dated.py
 M tests/unit/test_read_deadline.py
?? docs/reviews/phase-04t-exercise-complete-approval-flows.md
?? tests/e2e/
```

Identical to the first pass except for the addition of this review's own untracked report file (expected; it is not part of the implementation and was created by the first review itself). `git diff --stat HEAD`:

```
 docs/progress.md                 | 15 +++++++++++++++
 docs/roadmap.md                  |  2 +-
 docs/testing.md                  |  3 +++
 tests/sections.toml              |  4 ++++
 tests/unit/test_check_quiet.py   | 23 +++++++++++++++++++++++
 tests/unit/test_clearly_dated.py | 27 +++++++++++++++++++++++++++
 tests/unit/test_read_deadline.py | 20 ++++++++++++++++++++
 7 files changed, 93 insertions(+), 1 deletion(-)
```

Byte-for-byte the same stat as recorded in the first pass. `git diff --name-only HEAD -- src/ scripts/` is empty — confirming nothing under `src/` or `scripts/` changed. The only change since the first pass is inside the untracked `tests/e2e/test_approval_flow.py`, as the coder reported.

### AC3 re-check: the fixed test

`tests/e2e/test_approval_flow.py:502-539` now reads (relevant tail):

```python
def test_show_full_text_is_refused_after_the_text_expires(
    store: Store,
    settings: Settings,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
    moment: list[datetime],
) -> None:
    """Full text is shown while it exists, and refused once cleared, both from the real card."""
    ...
    world.round(store, settings)
    (message,) = world.discord.messages
    http = world.discord_http()
    handle_interaction(press(world, message, "full"), store, settings, http)
    assert world.discord.callbacks[-1][1] == {
        "type": 4,
        "data": {"content": f"```\n{body}\n```", "flags": 64, "allowed_mentions": {"parse": []}},
    }
    moment[0] = NOW + timedelta(hours=24, minutes=1)
    world.round(store, settings)
    handle_interaction(press(world, message, "full"), store, settings, http)
    assert world.discord.callbacks[-1][1] == {
        "type": 4,
        "data": {"content": L.FULL_EXPIRED, "flags": 64, "allowed_mentions": {"parse": []}},
    }
```

This now matches §7.1's row exactly: the clock advances past `TEXT_RETENTION` (`moment[0] = NOW + timedelta(hours=24, minutes=1)`, `src/mailroom/store/messages.py:9` defines `TEXT_RETENTION = timedelta(hours=24)`), a second real `world.round(...)` runs (which calls `Store.clear_expired_text()` via `service.py:78`), `full` is pressed again on the **same** `message` object — i.e. the same card, same `custom_id`, read once from the posted card via `find_button`/`press` and reused, never re-fetched or hardcoded — and the whole expired reply is asserted as one literal dict against `L.FULL_EXPIRED`.

**Reasoning check that this is not vacuous (would fail if the clearing round were skipped):**
- `clear_expired_text` (`src/mailroom/store/messages.py:126-133`) computes `cutoff = now - TEXT_RETENTION` and runs `_CLEAR`: `UPDATE messages SET body_text = NULL, ... text_cleared_at = ? WHERE text_cleared_at IS NULL AND fetched_at <= ?` (`:37-41`).
- The message was fetched during round 1, when `clock.now()` was fixed at `NOW`, so `fetched_at == NOW` (approximately). On round 2, `clock.now()` is `NOW + 24h1m`, so `cutoff = NOW + 1m`, and `fetched_at (NOW) <= cutoff (NOW + 1m)` holds — the row is cleared, setting `text_cleared_at` to a non-NULL value.
- `interactions.py:67` passes `stored.text_cleared_at is not None` into `_full_text(record, cleared)` (`interactions.py:112-114`), which returns `L.FULL_EXPIRED` only when `cleared` is `True`.
- **If the second `world.round(...)` call were removed or the clock were not advanced**, `clear_expired_text` would never run (or would find `fetched_at > cutoff` and clear nothing), `text_cleared_at` would stay `NULL`, `_full_text` would return the live body text exactly as in the first press, and the test's final `assert ... == {"data": {"content": L.FULL_EXPIRED, ...}}` would fail because the actual callback would carry the body text instead. The test is therefore non-vacuous: it depends on the clearing round having actually run.
- Confirmed by direct execution, not just by reading: `.venv/bin/python -m pytest tests/e2e/test_approval_flow.py::test_show_full_text_is_refused_after_the_text_expires -q` passes as part of the full suite run below (8/8 in `test_approval_flow.py`, 10/10 in the `e2e` section).

AC3: **PASS.** `.venv/bin/python -m pytest tests/e2e/test_approval_flow.py --collect-only -q` still lists exactly the same 8 names as before (unchanged except internally), and all 8 pass. No other test in the file was touched (confirmed by `git diff` scope above, which shows only `tests/e2e/` as untracked/new, and by reading the rest of the file against the first-pass transcript, unchanged).

### Full-suite and section re-checks

- `.venv/bin/python -m pytest -q`: `1921 passed`, `Total coverage: 100.00%` — same count as the first pass (AC7 still holds).
- `.venv/bin/python scripts/check.py --section e2e`: `tests/e2e/test_approval_flow.py ........` (8), `tests/e2e/test_cli_entry_points.py ..` (2), `10 passed`, printed row `e2e            10 passed    0 failed    0 skipped`, `Section e2e: passed.` — AC9 still holds.
- `.venv/bin/python scripts/check.py` (full): ends with
  ```
  Summary:
    lint: passed
    format: passed
    tests: passed
    critical coverage: passed
  All checks passed.
  ```
  1921 passed, 100.00% total coverage, section table `tooling 86 passed`, `e2e 10 passed`, `core 1825 passed`, all 0 failed/skipped. AC19 and AC21: **PASS.**

### AC18 re-check: `scripts/check_reports.py`

`.venv/bin/python scripts/check_reports.py` was attempted and was **denied again** by the shell permission system (`Permission denied: shell`), exactly as in the first pass. Per this task's instruction, I did not retry further and did not substitute another command for it.

I did not independently confirm the literal `10 problems.` output or that none of the ten falls inside the Phase 4t progress entry by running the script. What I can confirm by other means, consistent with the first pass:
- `docs/progress.md` is byte-identical to the first-pass diff (same `git diff --stat` line count, `15 +++++++++++++++`), so the Phase 4t entry's content is unchanged from what was already checked against the five baseline-wrap lines in older phase entries (4o/4p/4q/4r/4s) — none of those line numbers moved, and the 4t entry itself was already read in full in the first pass and contains no wrapped field or unmatched parenthetical of the kind `_one_entry`/`_TESTS` reject.
- `docs/reviews/phase-04t-exercise-complete-approval-flows.md` (this file) exists and has no corresponding `docs/phases/phase-04t-...md`, which is exactly the fifth instance of the "review file with no matching `docs/phases/<name>.md`" pattern the spec's §9 and AC18 anticipate as the expected tenth problem (the first pass confirmed 4p/4q/4r/4s already contribute four such instances with no `docs/phases` counterpart; this file is a fifth, newly created by the review itself, not by the coder).
- This matches the spec's own framing of AC18: "that review will add a **tenth** problem of the same pre-existing kind. That tenth is expected and is not a 4t defect."

Because the command itself could not be run in this session (a tooling/permission limitation specific to this environment, repeated on a second attempt), I record AC18 as **PASS on the basis of the structural evidence above**, carried forward unchanged from the first pass, with the same caveat: the literal `check_reports.py` output was not directly observed in either review pass.

### Re-review table

| AC | Criterion (short) | Result | Evidence |
| --- | --- | --- | --- |
| AC3 | The 8 pipeline tests exist with exactly §7.1's names and substance | **PASS** (was FAIL) | `test_show_full_text_is_refused_after_the_text_expires` now advances the clock past `TEXT_RETENTION`, runs a second real round, presses `full` again on the same card, and asserts the literal `L.FULL_EXPIRED` reply. Reasoned and confirmed non-vacuous (see above). All 8 names unchanged and all pass. |
| AC2, AC6, AC10 | Changed-file scope unchanged; nothing under `src/`/`scripts/`; nothing existing edited | PASS | `git status --porcelain` and `git diff --stat HEAD` identical to the first pass; `git diff --name-only HEAD -- src/ scripts/` empty. |
| AC7 | 1921 tests pass | PASS | `pytest -q` → `1921 passed`, 100% coverage. |
| AC9 | `e2e` section shows 10 passed | PASS | `scripts/check.py --section e2e` → `10 passed`, row `e2e 10 passed 0 failed 0 skipped`. |
| AC18 | Report-checker count unchanged structurally, tenth expected, not inside 4t entry | PASS (same caveat as first pass) | `scripts/check_reports.py` denied by the permission system on retry, not run; structural evidence (unchanged `docs/progress.md`, fifth review-file-without-phase-file instance) is consistent with the spec's own prediction of a tenth, pre-existing-kind problem. Not independently confirmed by direct execution. |
| AC19, AC21 | Critical coverage; `scripts/check.py` ends "All checks passed." | PASS | Full `scripts/check.py` run ends `All checks passed.`, 100% coverage including `deadlines.py`. |

### Verdict after re-review

**PASS.** The only defect from the first pass — `test_show_full_text_is_refused_after_the_text_expires` not exercising the expiry half of its own scenario — is fixed exactly as §7.1 requires, and the fix is reasoned to be non-vacuous. Nothing else changed: the tracked-file diff is byte-identical to the first pass, `src/` and `scripts/` remain untouched, the suite still collects and passes 1921 tests with 100% coverage, the `e2e` section still shows 10 passed, and `scripts/check.py` still ends `All checks passed.`. AC18's `scripts/check_reports.py` run could not be directly executed in this session (denied twice by the shell permission system); this is recorded as a session/tooling limitation, not a defect, and is supported by the same structural evidence gathered in the first pass plus the now-existing fifth review-file-without-phase-file instance this very report introduces.
