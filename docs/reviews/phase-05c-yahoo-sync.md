# Verifier report: Phase 5c Yahoo sync

Verdict: PASS
Spec: docs/specs/phase-05c-yahoo-sync.md   Scope: `git diff HEAD` (working tree staged by the coder; HEAD = f01a6ad)

## Checklist

| AC | Criterion (short) | Result | Evidence |
| --- | --- | --- | --- |
| AC1 | Module defines exactly §5's names and three constants | PASS | `src/mailroom/yahoo_sync.py:1-123` — `fallback_id`, `message_id`, `thread_id`, `read_bookmark`, `write_bookmark`, `_one`, `_usable`, `_bare`, `_Yahoo`, `sync_yahoo` all defined in-module; `INBOX_LINK`/`HASH_PREFIX`/`SEARCH_SLACK` at `:15-17`. No extra module-level def. |
| AC2 | Shared edit is exactly two lines | PASS | `git diff HEAD -- src/mailroom/mail_sync.py` shows only the two `Literal` lines changed (`:20`, `:43`); grep of `"uid"` in `mail_sync.py` → 2 matches (`mail_sync.py:20,43`); grep of `yahoo` in `mail_sync.py` → no matches. |
| AC3 | Adapter registered as 5e expects | PASS | `_Yahoo.provider = "yahoo"` and `_Yahoo.resumed: Literal[...] = "uid"` at `yahoo_sync.py:66-67`; `sync_yahoo(client: YahooClient, store: Store) -> SyncResult` at `yahoo_sync.py:122-123`. |
| AC4 | Id survives a UIDVALIDITY change | PASS | `test_a_uidvalidity_change_catches_up_and_creates_no_duplicates` (`test_yahoo_sync.py:151-175`) asserts all three rows still present and the bookmark moves to `write_bookmark(9, 13)`; `test_a_message_without_a_message_id_is_stored_once_across_rounds` (`:186-197`) covers the fallback-id case across a validity change. Both pass under `scripts/check.py`. |
| AC5 | Maps and prefetch branch | PASS | `grep -n "_uids\|_dates\|_threads"` shows all three initialised in `__init__` (`:75-77`), cleared in `begin` (`:83-85`), written together in `_page` (`:106-108`), read only in `fetch` (`:113,119`); empty-uids branch at `:99` (`if uids:`) skips the header fetch entirely. `test_a_round_with_no_new_uids_asks_for_no_headers` and `test_two_messages_with_the_same_message_id_are_stored_once` pass. |
| AC6 | Fallback hashes From/Date/Subject deterministically | PASS (wording defect noted) | `grep -n "sha256"` returns **2** lines (`HASH_PREFIX = "sha256-"` at `:16` and the `hashlib.sha256(...)` call at `:36`), not the 1 the spec's prose predicts, because the constant's literal text also contains the substring `sha256`. This is a spec wording defect, not a code defect — the substantive guarantee (one `hashlib.sha256` call over exactly `From`, `Date`, `Subject`) holds and is proved by the three named tests, all passing. Reported by the coder at `docs/progress.md:522`. |
| AC7 | No body text read/logged/echoed; no own `raise` | PASS | `grep -nE "logging|logger|print\(|clean_line|clean_text|decode_header"` → no matches; `grep -n "raise"` → no matches; every failure is `YahooClient`'s own `YahooUnavailable`, passed through untouched. |
| AC8 | Only the client is used (imports) | PASS | `grep -nE "^from mailroom|^import mailroom|from mailroom import"` lists exactly `mail_sync`, `record` (`ID_LIMIT`), `store` (`Store`), `yahoo` (`YahooClient`, `YahooHeaders`) — `yahoo_sync.py:9-13`; `grep -nE "gmail|outlook|graph"` → no matches. |
| AC9 | Read-only all the way down | PASS | `test_only_read_commands_reach_the_mailbox` passes (`test_yahoo_sync.py:349-360`); `grep -oE "_client\.[a-z_]+" \| sort -u` prints exactly `_client.headers`, `_client.inbox`, `_client.raw`, `_client.search_above`, `_client.search_since` — five of six client methods, `close` absent as expected. |
| AC10 | Bookmark in existing column, no migration | PASS | `read_bookmark`/`write_bookmark` at `yahoo_sync.py:54-62`; `test_a_later_round_resumes_above_the_last_uid`, `test_a_round_with_nothing_new_keeps_the_last_uid`, `test_an_empty_mailbox_bookmarks_the_uid_before_the_next_one`, `test_a_bookmark_that_does_not_parse_catches_up`, `test_a_bookmark_round_trips`, `test_a_bookmark_that_does_not_parse_is_rejected` all pass; `git diff --name-only HEAD` lists no `schema.py` or `store/` path. |
| AC11 | Nothing silently dropped | PASS | `thread_id` returns `own` on an empty chain (`yahoo_sync.py:46-51`), so `Envelope`'s `thread_id` refusal (`mail_sync.py:100-108`) is unreachable; `test_nothing_is_dropped_by_the_envelope` (a message missing every optional header) and `test_the_thread_links_a_reply_to_its_root` pass; `test_the_inbox_link_satisfies_the_envelope_rules` proves the link side too. |
| AC12 | Windows: 3d/1h/14d owned by mail_sync, SEARCH_SLACK is the only new window constant | PASS | `grep -nE "days=|hours=|weeks="` → one line, `SEARCH_SLACK = timedelta(days=1)` (`:17`); `mail_sync.py:12-14` still owns `FIRST_RUN`/`CATCH_UP_LIMIT`/`CATCH_UP_OVERLAP`, untouched by this diff. `test_the_first_window_is_widened_by_a_day_and_filtered_on_the_internal_date` and `test_the_catch_up_window_overlaps_an_hour_and_stops_at_fourteen_days` (2 cases) pass. |
| AC13 | Fake untouched | PASS | `git diff --name-only HEAD -- tests/fakes/` is empty (not in the changed-file list at all). |
| AC14 | Named tests exist with stated case counts | PASS | Manual count from the two full test files: `test_yahoo_sync.py` has 22 functions (20 unparametrized + `test_a_failure_in_each_step_keeps_the_bookmark` ×4 + `test_the_catch_up_window_overlaps_an_hour_and_stops_at_fourteen_days` ×2 = 26 cases); `test_yahoo_ids.py` has 12 functions (9 unparametrized + `test_an_unusable_message_id_falls_back_to_the_hash` ×4 + `test_the_fallback_hash_differs_when_a_field_differs` ×3 + `test_a_bookmark_that_does_not_parse_is_rejected` ×7 = 23 cases). Every function name in §7.1/§7.2 is present with no extra function. `pytest --collect-only -q` on the two files reports "49 tests collected". |
| AC15 | Census: 2017 → 2066, given 49 | PASS | `scripts/check.py` run: "2066 passed in 13.28s", 100% coverage; `docs/progress.md:517` reads `- Tests: 2017 -> 2066 (given 49)`, matching §7.3's itemised breakdown exactly. |
| AC16 | Critical module registered and fully covered | PASS | `scripts/critical_modules.txt:47` has `yahoo_sync.py`; `docs/testing.md:72-74` has the bullet; `scripts/check.py`'s coverage table shows `yahoo_sync.py 93 0 22 0 100%`, and `yahoo.py`/`imap.py` also show 0 missing lines/branches; `grep -rn "pragma" src/mailroom/yahoo_sync.py` → no matches. |
| AC17 | Report checker unchanged, not clean | PASS | Ran `.venv/bin/python scripts/check_reports.py` in the post-implementation working tree: **12 problems.**, none inside the Phase 5c entry (`docs/progress.md:516-525`) — all 12 lines are pre-existing (`docs/progress.md:351,361,376,393,414` and six stale-spec-path review files predating this phase). This matches the coder's own before/after count of 12/12 (`docs/progress.md:525`). The spec's prose predicted 11 (5b's finish count); the actual 12 reflects the verifier's own 5b review file landing after 5b's commit — exactly the growth pattern §8/AC17 itself calls "expected and not a 5c defect." Not a 5c regression. |
| AC18 | No existing test changed | PASS | `git diff --name-only HEAD` under `tests/` lists only `tests/integration/test_yahoo_sync.py` and `tests/unit/test_yahoo_ids.py` (both newly added, `A` in `git status --porcelain`); no renames or deletions. |
| AC19 | Changed-file set is exactly the 8 named paths | PASS | `git diff --name-only HEAD` → `docs/progress.md`, `docs/roadmap.md`, `docs/testing.md`, `scripts/critical_modules.txt`, `src/mailroom/mail_sync.py`, `src/mailroom/yahoo_sync.py`, `tests/integration/test_yahoo_sync.py`, `tests/unit/test_yahoo_ids.py` — exactly these 8, nothing else (and `docs/specs/` is untouched by this diff, confirmed separately). `pyproject.toml` not in the list. |
| AC20 | Roadmap/progress correctly scoped | PASS | `git diff -U0 HEAD -- docs/roadmap.md` shows exactly one changed line, the `5c` bullet's `Planned.` → `Implemented.`; the status line (`docs/roadmap.md:5`) still reads "Done through Phase 5b; next is Phase 5c" — correct for an unverified, uncommitted phase. `docs/progress.md` diff is a clean append of the Phase 5c entry after the 5b entry, nothing else touched. |
| AC21 | `scripts/check.py` ends `All checks passed.` | PASS | Full run output ends: "lint: passed / format: passed / tests: passed / critical coverage: passed / All checks passed." |

## Findings (spec wording defects, not code defects)

1. **AC6's grep count.** `grep -n "sha256" src/mailroom/yahoo_sync.py` prints 2 lines, not the 1 the spec's prose implies, because `HASH_PREFIX = "sha256-"` itself contains the substring. This is the same defect class the 5b spec's Revision 2026-12-29 note already documents for a different grep (a bare substring pattern catching an unintended second match). The substantive guarantee — exactly one `hashlib.sha256(...)` call, hashing exactly `From`, `Date`, `Subject` — is intact and independently proven by three passing tests. No code change is needed; a future spec revision could tighten the pattern (e.g. `grep -n "hashlib.sha256"`).
2. **AC17's predicted count of 11 vs. the observed 12.** Not a defect: the spec's own text anticipates exactly this ("The verifier's own review file will add one more of the same pre-existing kind"). 5b finished at 11; the 5b verifier's review file then landed, pushing the baseline to 12 before 5c's coder ever touched anything. 5c's own before/after count (12/12) is unchanged, satisfying AC17's actual bar.

## Deviation judged: per-step failure tests use monkeypatch, not `fake.error`

`test_a_failure_in_each_step_keeps_the_bookmark` (`test_yahoo_sync.py:333-346`) monkeypatches the one `FakeImap` method matching each parametrized step (`examine_inbox`, `search_since`, `peek_headers`, `peek_raw`) to raise `ImapError`, instead of setting `fake.error` as §7.1's prose names.

This is judged correct and non-vacuous: `FakeImap._maybe_fail` (`tests/fakes/yahoo.py:39-41`) is called unconditionally at the top of every one of the fake's six methods and raises as soon as `error` is not `None`. Setting `fake.error` before a round begins would therefore fail at the very first call (`begin`/`inbox`) for every parametrized step, never reaching `search`, `headers`, or `raw` — the literal instruction is not implementable against the fake as built. The monkeypatch substitute genuinely isolates the failure to one named call: the other three steps proceed normally (each still records its own real `commands` entry), the failing step raises `ImapError`, `YahooClient` (`yahoo.py:78-107`) catches it and re-raises `YahooUnavailable` with that step's own detail text, and the test asserts both the exact message (`f"yahoo unavailable: personal ({step})"`) and `store.sync_state("yahoo", "personal") is None` (the bookmark was never saved, since `run_round` only saves after the whole loop, `mail_sync.py:80-82`). None of the four cases is vacuous — each genuinely drives execution up to and including the named step before failing, and `tests/fakes/yahoo.py` is untouched, satisfying AC13. The deviation is disclosed in `docs/progress.md:523`.

## Missing items
None found.

## Regressions
None found. `test_mail_sync.py`'s `Scripted` double (D14) was not touched; `tests/fakes/yahoo.py` was not touched; no existing test file appears in the diff.

## Edge cases not covered
None beyond what AC14/§7 require; the spec's own list is fully matched 1:1.

## Out-of-scope changes
None. The changed-file set is exactly AC19's 8 paths; `pyproject.toml`, `docs/specs/`, `src/mailroom/yahoo.py`, `src/mailroom/imap.py`, `src/mailroom/mime.py`, `src/mailroom/record.py`, `src/mailroom/store/`, `src/mailroom/schema.py`, `src/mailroom/config.py`, `providers.py`, `service.py`, `cli.py`, `tests/fakes/`, `tests/conftest.py`, and `tests/sections.toml` are all untouched.

## Checks

```
Required test coverage of 90.0% reached. Total coverage: 100.00%
============================ 2066 passed in 13.28s =============================
Sections:
  tooling        86 passed    0 failed    0 skipped
  e2e            10 passed    0 failed    0 skipped
  core         1970 passed    0 failed    0 skipped
== critical coverage

Summary:
  lint: passed
  format: passed
  tests: passed
  critical coverage: passed
All checks passed.
```

`scripts/check_reports.py` (run post-implementation, not pre-implementation — that was the coder's responsibility): `12 problems.`, exit code 1, none inside the Phase 5c entry.

## Progress status

`docs/roadmap.md:5` still reads "Done through Phase 5b; next is Phase 5c," and the `5c` bullet (`:62`) reads `Implemented.` (not yet `Done.`) — correct for this point in the workflow, since this phase has not yet received a PASS-and-commit. Per `AGENTS.md`'s "Keeping progress current" rule, the PASS commit (not the coder, and not this report alone) is what should move `5c` to `Done.` and advance the status line to "Done through Phase 5c; next is Phase 5d/5e/6" as appropriate. No stale status line found — the file correctly reflects "implemented, not yet done."
