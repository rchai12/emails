Verdict: PASS
Spec: docs/specs/phase-04s-organize-fakes-and-behavior-tests.md (revision 2026-12-22)   Scope: uncommitted working tree / index changes on top of HEAD ec5b649 (`git status`, `git diff`, `git diff --staged`)

State at review time: HEAD is `ec5b649`; the implementation is uncommitted (staged + a small unstaged tail on `docs/progress.md` that completes the same entry). AC3 and AC14 were run against `HEAD:tests/fakes.py` and `HEAD:<old-path>` before any commit, per the spec's instruction.

| AC | Criterion (short) | Result | Evidence |
|---|---|---|---|
| AC1 | `tests/fakes.py` gone, package of exactly 8 files | PASS | `tests/fakes/` lists `__init__.py`, `keychain.py`, `gmail.py`, `graph.py`, `model.py`, `discord_rest.py`, `discord_gateway.py`, `tasks.py` (plus a gitignored `__pycache__/` build artifact, not a tracked file) |
| AC2 | Each fake in exactly the module §4 names | PASS | `grep -rn "^class Fake" tests/fakes/` → 8 lines: `keychain.py:7 FakeKeychain`, `gmail.py:9 FakeGmail`, `model.py:8 FakeOllama`, `discord_rest.py:8 FakeDiscord`, `discord_gateway.py:10 FakeGateway` / `:80 FakeGatewayConnection`, `tasks.py:9 FakeTasksApp`, `graph.py:10 FakeGraph` |
| AC3 | Class bodies moved verbatim (content equality vs HEAD) | PASS | Ran the spec's exact zsh block. `git show HEAD:tests/fakes.py \| grep -n "^class "` order is `FakeKeychain, FakeGmail, FakeOllama, FakeDiscord, FakeGateway, FakeGatewayConnection, FakeTasksApp, FakeGraph` — matches the `for` list order exactly (keychain, gmail, model, discord_rest, discord_gateway, tasks, graph). `diff -B fakes-before.txt fakes-after.txt` printed nothing |
| AC4 | `__init__.py` is exactly §5's content | PASS | `tests/fakes/__init__.py:1-20` — 82-char docstring, 7 alphabetical `from tests.fakes.<module> import` lines, `__all__` with 8 names, no alias/`# noqa`, no class/function defined |
| AC5 | No importer rewritten for the fakes split | PASS (see note) | `git diff --staged -- tests/conftest.py` empty. `git diff --staged -U0 -- tests/unit tests/integration \| grep "from tests.fakes import"` shows changes only inside (a) the 4 deleted fold-source files' own full-file deletion diff (`test_commands_more.py`, `test_discord_post_more.py`, `test_gmail_sync_more.py`, `test_outlook_sync_more.py`) and (b) one legitimate fold-merge in `test_commands.py` (gained `FakeKeychain`, confirmed used at `test_commands.py:36,225,228` by the folded-in cases). No renamed file's import line changed. **Note:** the literal sub-check "`grep -rn "from tests.fakes import" tests/ \| wc -l` is unchanged from before the phase" does not hold (HEAD: 68, now: 64); the drop is exactly the 4 fold-source files above, whose own import line is legitimately absorbed into the destination's existing line per §6 step 4 / D5 ("merge the import blocks, dedupe"). This is a wording gap in AC5 (it anticipates only rename-driven duplication, not fold-driven dedup), not an importer rewrite — flagged below for `@spec`, not treated as a coder failure |
| AC6 | Fakes import nothing from `mailroom`; no fakes-module cross-import | PASS | `grep -rn "mailroom" tests/fakes/` only matches docstrings/string literals, never an `import` line. `grep -rn "^from tests" tests/fakes/` returns only `__init__.py`'s 7 lines; `^import tests` returns nothing |
| AC7 | Per-module imports match §5's table; no F401 | PASS | Read each module's header (`keychain.py:1-5`, `gmail.py:1-6`, `graph.py:1-7`, `model.py:1-5`, `discord_rest.py:1-5`, `discord_gateway.py:1-7`, `tasks.py:1-6`) — all match §5 exactly. `.venv/bin/python -m ruff check tests/` → `All checks passed!` |
| AC8 | No `_more` file left anywhere | PASS | `glob tests/**/*_more.py` → no files found |
| AC9 | All 15 folds landed, old paths gone | PASS | Covered directly by AC14's per-fold content-equality run (every fold's cases appear verbatim as the destination's tail) plus `git ls-files` via `git status` showing all 15 `_more` sources as `D` with no counterpart add |
| AC10 | 13 renames land correctly; only docstring changed; 3 collision destinations byte-identical to HEAD | PASS | `git diff --staged --name-status -M` lists all 13 as `R096`-`R099`. Full-diff review of all 13 shows each hunk is only the module docstring line(s); `grep -E "^[+-](\s*assert \|\s*def test_\|\s*@pytest.mark.parametrize)"` on that diff returns nothing. `git diff HEAD -- tests/integration/test_alerts.py tests/unit/test_reports_phase.py tests/integration/test_token_clients.py` is empty (0 lines) |
| AC11 | No case lost/duplicated/renamed (name census) | PASS | HEAD census (`git show HEAD:<file> \| grep -ho "^def test_..." \| sort \| uniq -c`) = 920 lines; working-tree census (same command, excluding `__pycache__`) = 920 lines; `diff` of the two is empty |
| AC12 | Collected total unchanged (1896) | PASS | `.venv/bin/python scripts/check.py` → `1896 passed in 13.54s`, 0 failed/skipped/errored |
| AC13 | Sectioning unchanged | PASS | `git diff -- tests/sections.toml` empty (both staged and working tree); `tests/sections.toml`'s `tooling` pattern `unit/test_reports*.py` matches `test_reports_parsing.py` and `test_reports_phase.py` (and `test_reports_phase_matching.py`); `scripts/check.py` prints `tooling 85 passed`, `core 1811 passed` (85+1811=1896) |
| AC14 | No assertion dropped/weakened (per-fold content equality + assert-count cross-check) | PASS | Built the 15 `old new` fold pairs from §4's fold table and ran the spec's exact zsh loop: every iteration printed only its `== <old>` heading, no diff output. Assert cross-check: HEAD's `tests/unit`+`tests/integration` contain 2313 lines matching `assert`; the current working tree contains 512 (unit) + 1801 (integration) = 2313. Equal |
| AC15 | Nothing under `src/`/`scripts/`/`pyproject.toml` changed | PASS | `git diff --staged --name-only src/ scripts/ pyproject.toml` empty; `git diff -- src/ scripts/ pyproject.toml` (unstaged) also empty |
| AC16 | Tests stay offline/synthetic | PASS | `tests/conftest.py` diff empty (AC5). Scanned added lines in the `tests/` diff for URLs/hosts/ports; every hit (Discord/Google/Microsoft API constants, `127.0.0.1:8765`, `http://[::1]`, etc.) is pre-existing content moved verbatim — confirmed present in `HEAD`'s `tests/` tree already (18 occurrences of a sample of those strings at HEAD) |
| AC17 | `docs/testing.md` rules 3/4/10 wording | PASS | `docs/testing.md:18` (rule 3) names `tests/fakes/keychain.py`; `:19` (rule 4) names "the `tests/fakes/` package ... one module per outside system and one per mail provider"; `:25` (rule 10) names `tests/support.py` and the `tests/fakes/` package and forbids `_more`. `grep -n "tests/fakes.py" docs/testing.md` → no matches. `scripts/critical_modules.txt` diff empty |
| AC18 | Roadmap 4s row `Implemented`, lines 5/11/58 untouched | PASS | `docs/roadmap.md:124` reads `Implemented`. Line 5 still reads "Done through Phase 4r; next is Phase 4s" (unchanged), line 11's build order unchanged, line 58 unchanged (already names 4s per spec's note) |
| AC19 | `docs/progress.md` Phase 4s entry, 4r house style, 28-line inventory | PASS | `docs/progress.md:413-473` — title+date, `- Tests:`, `- New public names:`, `- Changed files:` (28 `old -> new` lines, 15 folds + 13 renames, matching §4 line by line), `- Deviations:` (names the 3 collision renames and the AC3/AC14 revision), `- Follow-ups:` (roadmap staging), each with `  - ` sub-bullets |
| AC20 | `scripts/check.py` ends "All checks passed." | PASS | Full run: lint passed, format passed, tests passed (1896 passed), critical coverage passed (100% on all `src/mailroom/*` critical modules), final line `All checks passed.` |

Missing items: none found against the spec's 20 criteria.

Regressions: none observed; `scripts/check.py` is fully green and the pre/post test-name census and assert-count cross-checks are identical.

Edge cases not covered: none beyond the spec's own scope; the three duplicate test-function-name pairs noted in §6 ("a message the store did not add...", "a direct message uses the user id...", "new http ignores proxy settings...") were not independently re-verified beyond the overall census match, since the whole-tree census equality already proves each still appears exactly twice.

Out-of-scope changes: `.opencode/agents/verifier.md` is modified in the working tree (adds `diff`/`awk`/`tail`/`head`/`wc`/`sort`/`uniq`/`cat`/`ls`/`zsh -c` to the verifier's shell allowlist and a "Shell use" section). This is **not** part of the Phase 4s spec and not part of the coder's diff for this phase — it is the verifier-agent tooling change that enabled this very review session's shell permissions. It does not affect the phase-4s file set described in §4 and is called out here only for completeness, not counted against the implementation.

Spec gap found: AC5's final sentence ("`grep -rn "from tests.fakes import" tests/ \| wc -l` is unchanged from before the phase") is inconsistent with §6 step 4 / D5, which explicitly requires deduping merged import blocks during a fold. Any fold whose source file had its own `from tests.fakes import ...` line and whose destination already imported fakes will legitimately drop one import line (here: exactly 4, from 68 to 64). The implementation's behavior is correct and sanctioned elsewhere in the same spec; this is a wording defect in AC5 that should go back to `@spec` for a precise successor sentence (e.g., scoped to the 13 renames only, as the rest of AC5's sentence already is), not a coder defect.

Checks: `.venv/bin/python scripts/check.py` final lines:
```
Summary:
  lint: passed
  format: passed
  tests: passed
  critical coverage: passed
All checks passed.
```

## Progress status

`docs/roadmap.md:124` correctly shows the 4s row at `Implemented` (not yet `Done`), and the status line (`:5`), next-build-order line (`:11`) and the Phase 5 Yahoo bullet (`:58`) are untouched, exactly as AC18/D9 require at this stage — the row should move to `Done` and `:5` should read "Done through Phase 4s; next is Phase 4t" only in the commit that records this PASS, which is `@ops`'/the orchestrator's next step, not mine. `docs/progress.md` has the Phase 4s entry in place (AC19). Nothing here is stale.
