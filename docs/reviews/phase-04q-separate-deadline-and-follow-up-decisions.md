Verdict: PASS
Spec: docs/specs/phase-04q-separate-deadline-and-follow-up-decisions.md   Scope: `git status` (uncommitted working tree on top of HEAD 2af115a) + `git diff` for tracked files, full read of untracked new files

| AC | Criterion (short) | Result | Evidence |
| --- | --- | --- | --- |
| AC1 | `interaction_forms.py` exists, exact function set, no import of `interaction_first`/`interaction_second` | PASS | `src/mailroom/interaction_forms.py:23-159` defines exactly `labelled, title_input, modal, title_form, task_form, deadline_prefill, field_value, submitted_title, accepted_title, today, due_from_field, submitted_task, record_and_update`; imports at `:7-20` contain no `interaction_first`/`interaction_second` |
| AC2 | `interaction_second.py` exists, exact function set, matching signatures | PASS | `src/mailroom/interaction_second.py:18-201` defines exactly `SECOND_ACTIONS, combined, combined_submission, finish_combined, link, second_answer, task_submission, decide`, signatures match §5 verbatim |
| AC3 | `interactions.py` defines only the named 6, grep returns nothing, file <160 lines | PASS | `src/mailroom/interactions.py` is 130 lines total; grep for `_form_reply\|_combined\|_decide\|_task_form\|_task_submission\|_second_answer\|_due_from_field\|_today\|_deadline_prefill\|_link\|_SECOND_ACTIONS` returned no matches |
| AC4 | `_handle` matches §5 body exactly; one `post_by_item`; `from_owner` in both; kind-5 title branch below combined dispatch | PASS | `src/mailroom/interactions.py:44-95` is byte-for-byte the §5 listing; `store.post_by_item` appears once (`:54`); `R.from_owner` appears at `:55` and `:104`; the `kind == 5 and action == L.FORM_ACTION` branch (`:76-77`) sits below `post.card == "combined"` (`:74-75`) |
| AC5 | `interaction_routing.from_owner` exists; `discord_owner_id` appears once in `interactions.py` | PASS | `src/mailroom/interaction_routing.py:90-96` defines `from_owner` exactly as specified; grep for `discord_owner_id` in `interactions.py` returns one hit at `:22` (the configuration check) |
| AC6 | Refusal asymmetry preserved: `_slash` refuses with `NOT_YOURS_TEXT`/"refused", press path refuses with silent `DEFERRED_UPDATE`/"ignored" | PASS | `_slash` at `interactions.py:104-106` unchanged; press gate at `:55-57` unchanged; both still call `R.from_owner` but keep distinct reply styles |
| AC7 | `interaction_first.py` no longer defines the 4 moved functions, keeps the 4 named, drops `is_plain` import | PASS | `git diff src/mailroom/interaction_first.py` shows `accepted_title`, `submitted_title`, `field_value`, `title_form` deleted and `from mailroom.safe_text import is_plain` removed; `proposed`, `offer_title`, `title_submission`, `first_answer` remain at `interaction_first.py:17-86` |
| AC8 | `title_form(item_id, title)` behaviour-preserving; `task_form(item_id, "", None)` still sends `"value": ""` | PASS | `interaction_forms.py:54-56` (`title or None` omits key when empty) and `:59-79` (`title_input(title)` passes through unchanged, always sets `value`); unit test `test_an_empty_task_title_is_still_sent_as_an_empty_value` (`tests/unit/test_interaction_forms.py:62-65`) passed in the run below |
| AC9 | `finish_combined`/`decide` each one `store.record_*` call + `Q.record_and_update`; no `approved_message` left in `interaction_second.py`/`interactions.py` | PASS | `interaction_second.py:71-83` and `:188-201` each have exactly one `store.record_combined`/`store.record_approval` call followed by `Q.record_and_update(...)`; grep for `approved_message` in both files returns no matches |
| AC10 | `combined_submission`/`task_submission` call `Q.submitted_task` once, no `BAD_TITLE_TEXT`/`BAD_DEADLINE_TEXT` literal there; both constants appear exactly once each in `interaction_forms.py` | PASS | `interaction_second.py:55-68` and `:172-185` each call `Q.submitted_task` once with no bad-text literals; grep in `interaction_forms.py` shows `BAD_TITLE_TEXT` at `:131` and `BAD_DEADLINE_TEXT` at `:135`, one each |
| AC11 | `handle_interaction` signature/body/raise unchanged; `gateway.py` untouched | PASS | `interactions.py:19-41` unchanged signature, still raises `DiscordUnavailable("not configured")` at `:23`; `git status` lists no change to `gateway.py` |
| AC12 | 4i incomplete-chain guard precedes every S./F. call; integration test passes unedited | PASS | `interactions.py:58-60` (`incomplete(store, post)`) precedes all `S.`/`F.` calls (`:67` onward); `tests/integration/test_interactions_incomplete.py` passed in the `scripts/check.py` run (see Checks) and `git diff --stat tests/integration/` is empty |
| AC13 | Failed write cannot manufacture a second approval; `if not wrote` precedes `store.approval`/`UPDATE_MESSAGE` | PASS | `interaction_forms.py:150-159`: `if not wrote: ... return "already"` precedes `store.approval` (`:153`) and the `UPDATE_MESSAGE` send (`:154-158`); `tests/unit/test_interaction_forms.py:139-152` (`test_a_failed_write_is_refused_and_updates_no_card`) passed |
| AC14 | Repeated presses record one decision, no second task/link; integration test files all pass unedited; `git diff --stat tests/integration/` empty | PASS | `git diff --stat tests/integration/` produced no output (confirmed twice); the named integration files all passed in the `scripts/check.py` run |
| AC15 | `test_interaction_routes.py` passes with only lines 6/50/56 changed; `L.ACTIONS` unchanged | PASS | `git diff tests/unit/test_interaction_routes.py` shows only the import line and the two call-site lines changed, assertions unchanged; `discord_layout.py` not in `git status` output, so `L.ACTIONS` is untouched; test passed in the run |
| AC16 | Every existing test outside the moved/changed lines passes unedited; no test assertion touched | PASS | `git diff tests/unit/test_interaction_first.py` only deletes three whole test functions (no assertion inside a kept test is altered); `git diff tests/unit/test_interaction_routes.py` only touches the two named lines, assertions byte-identical; full suite of 1881 tests passed |
| AC17 | `critical_modules.txt` lists both new modules; 100% line+branch coverage for both, `interaction_first.py`, `interactions.py` | PASS | `git diff scripts/critical_modules.txt` adds `interaction_forms.py` and `interaction_second.py`; coverage report in the `scripts/check.py` run shows 100% for `interaction_first.py` (47/16), `interaction_forms.py` (79/24), `interaction_second.py` (77/32), `interactions.py` (108/56), all 0 missed |
| AC18 | `docs/testing.md` has new bullets naming Phase 4q, reworded `interaction_first.py` bullet | PASS | `git diff docs/testing.md` adds `interaction_forms.py (...; Phase 4q)` and `interaction_second.py (...; Phase 4q)` bullets, and rewords the `interaction_first.py` bullet to "(the checkpoint 1 answers; Phase 4p, 4q)" |
| AC19 | Roadmap 4q row = `Implemented` (not `Done`); status line (5), next-build-order line (11), 4e-4t bullet (55) untouched | PASS | `git diff docs/roadmap.md` shows only the 4q row's Status cell changed from `Planned` to `Implemented`; no other line in the diff — status line, next-build-order line and the 4e-4t bullet are untouched |
| AC20 | `docs/progress.md` has a new Phase 4q entry, 4p house style, every field present with ≥1 `  - ` line | PASS | `git diff docs/progress.md` adds a "Phase 4q" section with Tests, New public names, Changed files, Deviations (`  - None`), Follow-ups (`  - ...`) — all fields present and populated |
| AC21 | No new dependency | PASS | `pyproject.toml` not listed in `git status`/`git diff`; no `requirements*.txt` in the repo's modified set; no third-party import added in any new/changed file (`interaction_forms.py` imports only stdlib + `httpx` + `mailroom.*`) |
| AC22 | `scripts/check.py` ends with `All checks passed.` | PASS | Ran `.venv/bin/python scripts/check.py`: lint passed, format passed (228 files formatted), 1881 tests passed, critical coverage passed, final line `All checks passed.` |

## Additional targeted checks (per the orchestrator's instructions)

1. **`tests/integration/` untouched**: `git diff --stat tests/integration/` returned no output (empty). Only unit-test edits are to `tests/unit/test_interaction_first.py` and `tests/unit/test_interaction_routes.py`, exactly the two files the spec names. No existing assertion was loosened — the diff on `test_interaction_first.py` only removes three whole test functions (moved verbatim to the new file) and an unused `from dataclasses import replace` import; the diff on `test_interaction_routes.py` only swaps the import and rewrites two call sites to the new signatures, leaving both assertions (`L.ACTIONS.get(...) == 5`) unchanged.

2. **Reshaped `_handle`**: Compared `interactions.py:44-95` line by line against the §5 listing — identical, including the ordering: kind-2 slash dispatch, kind filter, single `post_by_item` + combined gate, `incomplete` guard, `full`/`trust` branches, `link`, `post.card == "combined"` dispatch, then the kind-5 `title` branch (`:76-77`) below the combined dispatch, then the `found is None`/`yes`-`edit`-no-approval tree, then the final `ALREADY_TEXT`/"already" fallback. Matches the parity table in §5 exactly.

3. **Ordering change — `post_by_item` fetched once before the owner check**: `interactions.py:53-57` fetches `post` then tests `not R.from_owner(...) or not R.routed(...) or post is None` in one combined condition, sending the same silent `DEFERRED_UPDATE`/"ignored" regardless of which sub-condition failed. A foreign presser who supplies a valid `item_id` now causes one extra DB read of a post row (keyed by an id the presser already supplied), but no send and no email text leaves the function before the refusal — observably identical to a foreign presser whose read failed for a different reason. This is the exact ordering the spec names at D10 and §5 point 1; it is unobservable to a presser since both branches of the `or` converge on the same reply and return value.

4. **`record_and_update` failed-write guarantee**: `interaction_forms.py:150-159` — `if not wrote: send_callback(...ALREADY_TEXT...); return "already"` runs before `store.approval` (`:153`) is ever called, so a `False` write cannot reach `store.approval` or the card-update send. Confirmed by `test_a_failed_write_is_refused_and_updates_no_card` (`tests/unit/test_interaction_forms.py:139-152`), which uses a `RefusingStore` whose `approval` raises `AssertionError` if called, and the test passed. 4i's incomplete-chain guard at `interactions.py:58-60` runs before `store.get`/`store.triage`/`record`/`verdict` are even computed (`:61-64`), so it precedes every `S.`/`F.` call strictly — no decision, answer or form logic is reachable past an incomplete chain.

5. **No import cycle**: `interaction_forms.py` imports only `datetime`, `zoneinfo`, `httpx`, `mailroom.clock`, `mailroom.discord_layout`, `mailroom.checkpoint.approved_message`, `mailroom.config.Settings`, `mailroom.deadlines.read_deadline`, `mailroom.interaction_routing`, `mailroom.record.Record`, `mailroom.safe_text.is_plain`, `mailroom.store` — nothing from `interaction_first` or `interaction_second` (grep confirmed no match). `interaction_first.py` imports `interaction_forms as Q` (`interaction_first.py:10`). `interaction_second.py` imports `interaction_first as F` and `interaction_forms as Q` (`interaction_second.py:10-11`). `interactions.py` imports `interaction_first as F`, `interaction_routing as R`, `interaction_second as S` (`interactions.py:6-8`). Layering is `forms → nothing`, `first → forms`, `second → forms, first`, `interactions → first, second, forms-via-first/second` — acyclic, matching D8/§5 exactly.

6. **`docs/roadmap.md` scope**: Only the 4q row's Status cell changed (`Planned` → `Implemented`); the status line at line 5, the next-build-order line at line 11, and the Phase 4e-4t bullet at line 55 are confirmed untouched in the diff, per AC19's explicit instruction not to fail on this.

## Scope and safety

- **Out-of-scope changes**: none found. `git status` lists exactly the files the spec's "Files" table names (`docs/progress.md`, `docs/roadmap.md`, `docs/testing.md`, `scripts/critical_modules.txt`, `src/mailroom/interaction_first.py`, `src/mailroom/interaction_routing.py`, `src/mailroom/interactions.py`, `tests/unit/test_interaction_first.py`, `tests/unit/test_interaction_routes.py`, plus the four new untracked files). No edit to `store`, `checkpoint.py`, `discord_post.py`, `commands.py`, `gateway.py`, or `docs/specs/`.
- **No new dependency**: confirmed above.
- **No network/secrets**: `interaction_forms.py` and `interaction_second.py` touch no network beyond the existing `httpx.Client`/`send_callback` seam already used throughout the codebase; no Keychain or environment-variable secret access introduced; grep for `network|secret|keychain` in `interaction_forms.py` found nothing.
- **Read-only mail / no real data**: no mail-provider code touched; all tests use synthetic fixtures (`RECORD`, `VERDICT`, `FakeDiscord`, `fixed_times`).
- **Determinism rules**: `today()` still reads `clock.now()` through the module (`interaction_forms.py:110-112`), not a direct import.
- **Constant error messages**: all ephemeral texts (`L.ALREADY_TEXT`, `L.BAD_TITLE_TEXT`, `L.BAD_DEADLINE_TEXT`) are the existing named constants, no new literal text introduced.

## Progress status

- `docs/roadmap.md`: 4q row correctly shows `Implemented` (not yet `Done`), and per AC19 the status line (still naming 4p), next-build-order line and the 4e-4t bullet are correctly left untouched pending this verifier's PASS — this is spec-compliant, not stale, per the spec's explicit two-stage update instruction (§5 "Roadmap updates"). Since this review is now a PASS, the orchestrator/ops should, in the commit carrying this PASS, update the 4q row to `Done`, the status line to "Done through Phase 4q; next is Phase 4r.", the next-build-order line, the Phase 4e-4t bullet, and the coverage-table row 5 — per the spec's instruction, not this verifier's remit to edit.
- `docs/progress.md`: Phase 4q entry present in house style with all required fields populated (`Tests`, `New public names`, `Changed files`, `Deviations`, `Follow-ups`). Note: the coder's "Follow-ups" entry flags a self-perceived conflict between the spec's two-stage roadmap update and an apparent assignment instruction to "correct them now" — this is informational, not a scope violation, since the coder correctly deferred to the spec's explicit instruction and did not edit lines 5/11/55.

## Missing items
None.

## Regressions
None found. Full suite (1881 tests) passes; coverage 100% on all critical modules including the two new ones.

## Edge cases not covered
None beyond what the spec requires — `submitted_task`'s `tuple | str` idiom is exercised by both the bad-title and bad-deadline paths in both `interaction_forms.py` and via the integration suite's existing combined/second-checkpoint tests.

## Out-of-scope changes
None.

## Checks
```
Summary:
  lint: passed
  format: passed
  tests: passed
  critical coverage: passed
All checks passed.
```
(1881 passed, 100.00% total coverage, 100% on `interaction_first.py`, `interaction_forms.py`, `interaction_second.py`, `interactions.py`.)
