# Phase 4s: Organize fakes and behavior tests

Spec for the `docs/roadmap.md:124` row "4s: Organize fakes and behavior tests". Written after the
owner answered seven clarifying questions; every answer is recorded in §3.

Audit finding addressed: 9 (fake monolith and test discoverability).

This phase changes **tests and documentation only**. No file under `src/mailroom/` is touched, no
behaviour changes, no dependency, setting, schema, error message or CLI command is added or edited.

## Revision 2026-12-22

Written after the coder implemented the spec and stopped on two gaps, and after the owner answered
five further questions. Nothing about the phase's purpose or scope changed; two acceptance criteria
were unprovable as written and three of the eighteen folds were impossible as written.

1. **AC3 could not pass, through no fault of the implementation.** `git diff -M10%` pairs one
   deletion with at most one addition, so eight new modules can never all show as renames of one
   deleted file, and copy similarity is measured against the 1348-line source, which puts the 32-line
   `keychain.py` and the 44-line `model.py` under any sane threshold. AC3 is now a content-equality
   check against `HEAD` (Q1-A).
2. **AC14 was the spec's weakest check**, verified by reading a diff. It is now a per-fold
   content-equality check of the same kind (Q2-A), and §9's spot-check caveat is withdrawn because a
   command now does the work.
3. **Three folds hit identifier collisions** that D5 does not permit: `now`, `store` and `NOW` for
   alerts, `ENTRY` for reports-phase, `token_http` and `gmail` for token clients. Those three become
   renames instead (Q3-A, names in Q4-A), so D5 holds absolutely — no identifier inside any moved
   test changes anywhere in this phase. The inventory is now **15 folds and 13 renames**, still 28
   rows, with D3 amended to say when a collision forces a rename (Q5-A).

Sections 1, 3, 4, 5, 6, 7, 8 and 9 carry these changes. Sections 2 and the rest of §5 are unchanged.
At the time of this revision the coder had completed the fakes split, 15 folds, 10 renames and the
documentation updates in the working tree, uncommitted; the three colliding `_more` files and their
destinations were untouched. The remaining work is the three renames, the two new checks and the
`docs/progress.md` inventory.

## Revision 2026-12-23

Written after the phase was verified and committed, while Phase 4t was being specified. The phase
stays **Done**; nothing was re-run and no file under `tests/` changed. One acceptance criterion was
worded in a way the spec's own rules make unsatisfiable, and the record is corrected here so a later
reader does not re-derive the discrepancy.

1. **AC5's last sentence was wrong.** It demanded that
   `grep -rn "from tests.fakes import" tests/ | wc -l` be "unchanged from before the phase", but §6
   step 4 and D5 require a fold to merge the moved file's import line into the destination's, which
   removes one line per fold source that imports from the facade. The verifier observed 68 → 64 and
   correctly classed it as a defect in the criterion, not in the implementation
   (`docs/reviews/phase-04s-organize-fakes-and-behavior-tests.md:12,37`). AC5 in §8 now states the
   expected count and the only permitted reason for a removal: the four fold-source files whose own
   import line merges into the destination's. The intent — that no importer is rewritten — is
   unchanged, and the other two checks in AC5 are unchanged.

Only §8's AC5 carries this revision. Every other section is as Revision 2026-12-22 left it.

## 1. Goal

`tests/fakes.py` is a 1348-line monolith holding every fake for every outside system: the Keychain,
two mail providers, the local model, Discord's REST API, Discord's Gateway and the tasks app. A
phase that touches one of them reads or edits a file that is mostly about the others, and Phase 5
would have to grow it again for Yahoo. Twenty-eight test files are still named `test_<module>_more.py`,
a name that says only "the rest of it": some hold a single case that belongs in its sibling file,
others hold a coherent behaviour that deserves a name.

After this phase, `tests/fakes/` is a package with one module per outside system, re-exported by a
facade so that every existing `from tests.fakes import ...` line keeps working byte-identically; the
fifteen small overflow files are folded into the file they overflowed from; the thirteen substantial
or colliding ones are renamed for the behaviour they actually cover; and the mapping is written in the
spec and in `docs/progress.md` so a reader of an older review can still find a file. For the owner
nothing observable changes: the same 1896 tests collect and pass, no assertion moves or weakens, and
the next provider's fake is a new file rather than another 300 lines in a shared one.

## 2. Out of scope

- Any change under `src/mailroom/`, including `scripts/critical_modules.txt` (no module is added or
  removed from the critical list).
- Splitting `tests/support.py`. The row names `tests/fakes.py` only; `support.py` keeps `run`,
  `fixed_times` and `fixed_ids` where they are.
- Creating `tests/fakes/yahoo.py`. Phase 5 adds it; this phase only establishes the per-provider
  module convention it will follow (`docs/roadmap.md:58`).
- Filling the empty `tests/e2e/` layer. Roadmap finding 9's e2e half belongs to 4t and 6b.
- Editing `tests/sections.toml`, `tests/conftest.py`, `pyproject.toml` or `scripts/check.py`.
- Rewriting test paths inside `docs/reviews/` and the earlier `docs/specs/`. They are the record of
  their own date and stay as written.
- Adding, deleting, splitting, merging, re-parametrising or re-asserting any test case. Cases move;
  they do not change.
- The interaction-code items parked for Phase 4t (§9).

## 3. Decisions

| # | Question | Decision |
|---|---|---|
| D1 | Facade shape (Q1-A) | `tests/fakes/` becomes a package whose `__init__.py` re-exports all eight fake names. Every existing importer and `tests/conftest.py` stay byte-identical; no importer is rewritten. |
| D2 | Module boundaries (Q2-A) | Seven modules: `keychain.py`, `gmail.py`, `graph.py`, `model.py`, `discord_rest.py`, `discord_gateway.py`, `tasks.py`. `FakeGateway` and `FakeGatewayConnection` stay together. No `yahoo.py` stub. |
| D3 | Fold-or-rename rule (Q3-A, amended 2026-12-22 by Q5-A) | Fold a `_more` file into its same-stem home when it holds two or fewer test functions **or** the merged file stays under about 300 lines, **and** the merge requires no identifier rename; otherwise rename it for its behaviour. Applied in §4: 15 folds, 13 renames. |
| D4 | The "29th" file (Q3-A) | `glob tests/{unit,integration,e2e}/*_more.py` and `tests/**/*_more.py` both return exactly **28** files. The earlier count of 29 was a miscount; there is no unaccounted file, and §4's inventory is complete and closed. |
| D5 | Test contents (Q4-A) | Bodies, function names, parametrisations and assertions move verbatim. Only module docstrings and import blocks are rewritten, with duplicate imports deduped. No exception: where a merge would have required renaming a fixture or constant, the file is renamed instead of folded (D3, and the three cases in §9). |
| D6 | Sections (Q5-A) | `tests/sections.toml` is not edited. Pinned by AC: every tooling-section file still matches a `tooling` pattern, each section's case count from `scripts/check.py` is unchanged, and the collected total stays 1896. |
| D7 | Inventory home (Q6-A) | §4's tables are authoritative; the `docs/progress.md` Phase 4s entry repeats every fold and rename as `old -> new`. No new document. |
| D8 | Historical docs (Q7-A) | Update `docs/testing.md` (rules 3, 4 and 10), `docs/roadmap.md` and `docs/progress.md` only. |
| D9 | Roadmap step | Two stages: the coder sets the 4s row to `Implemented`; only the verifier-PASS commit sets `Done` and moves the status line, per `AGENTS.md` "Keeping progress current". |
| D10 | Count guard | The total collected test count is **1896** before and after. Fold and rename must neither lose nor duplicate a case. |

## 4. Files

### Create

| Path | Change |
|---|---|
| `tests/fakes/__init__.py` | The facade: module docstring, seven re-export lines, `__all__` with the eight fake names. Exact content in §5. |
| `tests/fakes/keychain.py` | `FakeKeychain`, moved verbatim from `tests/fakes.py:16-47`. |
| `tests/fakes/gmail.py` | `FakeGmail`, moved verbatim from `tests/fakes.py:50-339`. |
| `tests/fakes/graph.py` | `FakeGraph`, moved verbatim from `tests/fakes.py:1044-1348`. |
| `tests/fakes/model.py` | `FakeOllama`, moved verbatim from `tests/fakes.py:342-385`. |
| `tests/fakes/discord_rest.py` | `FakeDiscord`, moved verbatim from `tests/fakes.py:388-735`. |
| `tests/fakes/discord_gateway.py` | `FakeGateway` and `FakeGatewayConnection`, moved verbatim from `tests/fakes.py:738-911`, in that order. |
| `tests/fakes/tasks.py` | `FakeTasksApp`, moved verbatim from `tests/fakes.py:914-1041`. |

### Delete

| Path | Change |
|---|---|
| `tests/fakes.py` | Removed. The package at `tests/fakes/` takes its import path; nothing re-exports from the old path because the old path no longer exists. |

### Modify — fakes package only

Nothing else. No test file is edited for the fakes split: `git diff` must show no change to any
`from tests.fakes import ...` line anywhere, including `tests/conftest.py`.

### Rename and fold — the complete inventory

Fifteen folds. Each `_more` file's cases are appended, verbatim and in their existing order, to the
end of the destination file; the `_more` file is deleted. "Lines" and "tests" are the current counts.

| Old path | Lines | Tests | Folds into | Destination lines |
|---|---|---|---|---|
| `tests/integration/test_interactions_combined_more.py` | 43 | 1 | `tests/integration/test_interactions_combined.py` | 197 |
| `tests/integration/test_gmail_sync_more.py` | 58 | 2 | `tests/integration/test_gmail_sync.py` | 329 |
| `tests/integration/test_store_combined_more.py` | 30 | 1 | `tests/integration/test_store_combined.py` | 104 |
| `tests/integration/test_interactions_second_more.py` | 41 | 1 | `tests/integration/test_interactions_second.py` | 270 |
| `tests/integration/test_store_posts_more.py` | 8 | 1 | `tests/integration/test_store_posts.py` | 144 |
| `tests/integration/test_commands_more.py` | 123 | 7 | `tests/integration/test_commands.py` | 150 |
| `tests/integration/test_discord_post_more.py` | 63 | 3 | `tests/integration/test_discord_post.py` | 162 |
| `tests/integration/test_triage_more.py` | 5 | 1 | `tests/integration/test_triage.py` | 198 |
| `tests/integration/test_store_triage_more.py` | 36 | 3 | `tests/integration/test_store_triage.py` | 263 |
| `tests/integration/test_outlook_login_more.py` | 12 | 1 | `tests/integration/test_outlook_login.py` | 274 |
| `tests/integration/test_outlook_sync_more.py` | 52 | 1 | `tests/integration/test_outlook_sync.py` | 227 |
| `tests/unit/test_config_extractor_more.py` | 28 | 3 | `tests/unit/test_config_extractor.py` | 46 |
| `tests/unit/test_checkpoint_second_more.py` | 12 | 1 | `tests/unit/test_checkpoint_second.py` | 156 |
| `tests/unit/test_sender_auth_outlook_more.py` | 11 | 1 | `tests/unit/test_sender_auth_outlook.py` | 112 |
| `tests/unit/test_sender_auth_more.py` | 55 | 3 | `tests/unit/test_sender_auth.py` | 155 |

Thirteen renames. `git mv` each one; the only edit inside is its module docstring (and a dedupe of
imports is not needed, since nothing merges). The last three are renamed rather than folded because
the merge would have collided with an identifier in the destination (§9 names them); their new names
are behaviour names, not overflow labels, and each marks a real split of subject.

| Old path | New path | Lines | Tests | Why this name |
|---|---|---|---|---|
| `tests/integration/test_gateway_more.py` | `tests/integration/test_gateway_reconnect.py` | 296 | 8 | closes, resumes, backoff, fatal stop |
| `tests/integration/test_gmail_login_more.py` | `tests/integration/test_gmail_login_callback.py` | 46 | 3 | the callback and its HTTP client |
| `tests/integration/test_providers_more.py` | `tests/integration/test_providers_wiring.py` | 94 | 3 | alert and client wiring per account |
| `tests/integration/test_gmail_more.py` | `tests/integration/test_gmail_validation.py` | 114 | 4 | fetch and history reply validation |
| `tests/integration/test_outlook_more.py` | `tests/integration/test_outlook_validation.py` | 173 | 12 | message, delta and token validation |
| `tests/integration/test_extractor_more.py` | `tests/integration/test_extractor_validation.py` | 109 | 12 | what model output is refused |
| `tests/integration/test_interactions_more.py` | `tests/integration/test_interactions_refusals.py` | 156 | 9 | refused, empty and late answers |
| `tests/integration/test_service_more.py` | `tests/integration/test_service_errors.py` | 165 | 5 | round and listener failures |
| `tests/unit/test_mime_more.py` | `tests/unit/test_mime_unreadable.py` | 140 | 10 | unreadable headers and bodies |
| `tests/unit/test_reports_more.py` | `tests/unit/test_reports_parsing.py` | 234 | 18 | review and progress parsing |
| `tests/integration/test_alerts_more.py` | `tests/integration/test_alerts_posting.py` | 143 | 7 | `post_alerts` and the round's delivery failures, where `test_alerts.py` covers `track`/`notice` queuing |
| `tests/unit/test_reports_phase_more.py` | `tests/unit/test_reports_phase_matching.py` | 66 | 5 | phase-id matching edges, where `test_reports_phase.py` covers the spec-and-entry pair |
| `tests/integration/test_token_clients_more.py` | `tests/integration/test_token_clients_refusals.py` | 86 | 4 | what the token session refuses to send |

Totals: 28 `_more` files in, 0 out; 15 destinations grow, 13 files are renamed. All thirteen new
paths are new: `glob` confirms none of them exists today.
`tests/unit/test_reports_phase_matching.py` keeps the `test_reports` prefix, so `tests/sections.toml`
stays unedited and the `tooling` tally is unchanged (D6, AC13). The three late renames keep the
directory their `_more` file is in: `test_alerts_posting.py` and `test_token_clients_refusals.py` in
`tests/integration/`, `test_reports_phase_matching.py` in `tests/unit/`.

### Modify — documentation

| Path | Change |
|---|---|
| `docs/testing.md` | Rules 3, 4 and 10 (`:18`, `:19`, `:25`): the new fakes paths and the per-system module convention, plus the "no `_more`" naming rule. Exact text in §5. |
| `docs/roadmap.md` | The 4s row's Status cell `Planned` → `Implemented` (line 124). Nothing else, until the verifier's PASS commit. |
| `docs/progress.md` | A new Phase 4s entry in the 4r house style, carrying the full old-to-new inventory. |

## 5. Interfaces

No public interface of `mailroom` changes. The interfaces this phase defines are the fakes package's
module layout and import blocks, the facade, and the documentation wording.

### The facade: `tests/fakes/__init__.py`

Exact content, written as `ruff format` leaves it (`line-length = 100`, isort `I` with `tests` as
first-party, so the seven `from tests.fakes.<module> import` lines are in alphabetical order):

```python
"""Fakes for the outside systems mailroom talks to. Nothing here imports mailroom."""

from tests.fakes.discord_gateway import FakeGateway, FakeGatewayConnection
from tests.fakes.discord_rest import FakeDiscord
from tests.fakes.gmail import FakeGmail
from tests.fakes.graph import FakeGraph
from tests.fakes.keychain import FakeKeychain
from tests.fakes.model import FakeOllama
from tests.fakes.tasks import FakeTasksApp

__all__ = [
    "FakeDiscord",
    "FakeGateway",
    "FakeGatewayConnection",
    "FakeGmail",
    "FakeGraph",
    "FakeKeychain",
    "FakeOllama",
    "FakeTasksApp",
]
```

`__all__` is what keeps ruff's `F401` quiet about the re-exports; do not use `as` aliases or a
`# noqa`. The docstring is 80 characters, inside the 100-character limit (the 4r deviation to avoid).

### Module layout and import blocks

Each module holds exactly the classes named and imports exactly what those classes use. `F401` fails
a surplus import and a missing one is a `NameError` at collection, so `scripts/check.py` pins both.

| Module | Exports | Import block |
|---|---|---|
| `tests/fakes/keychain.py` | `FakeKeychain(KeyringBackend)` | `from keyring.backend import KeyringBackend`, `from keyring.compat import properties` |
| `tests/fakes/gmail.py` | `FakeGmail` | `import base64`, `import hashlib`, `import httpx` |
| `tests/fakes/graph.py` | `FakeGraph` | `import base64`, `import hashlib`, `from urllib.parse import unquote`, `import httpx` |
| `tests/fakes/model.py` | `FakeOllama` | `import json`, `import httpx` |
| `tests/fakes/discord_rest.py` | `FakeDiscord` | `import json`, `import httpx` |
| `tests/fakes/discord_gateway.py` | `FakeGateway`, `FakeGatewayConnection` | `import json`, `from datetime import UTC, datetime, timedelta`, `from websockets.exceptions import ConnectionClosedError, ConnectionClosedOK`, `from websockets.frames import Close` |
| `tests/fakes/tasks.py` | `FakeTasksApp` | `import json`, `from datetime import datetime`, `import httpx` |

The table is the expectation, not a licence to guess: the coder moves each class, runs
`.venv/bin/python -m ruff check tests/`, and lets `F401` and the first test run settle any import the
table got wrong. An import the table omits but the moved code needs is added; an import the table
names but the code does not use is dropped. No class body changes either way.

Each module takes a one-line docstring naming its system, at most 100 characters, for example
`"""Google's token endpoint and the four Gmail calls mailroom reads, for httpx.MockTransport."""`
(the first line of the existing `FakeGmail` docstring at `tests/fakes.py:51`). Where a class already
carries a multi-line docstring describing the real system's shapes, that docstring moves with the
class unchanged and the module needs no second copy of it.

`FakeGateway.connect` builds `FakeGatewayConnection`, and the connection reads `gateway.seq`,
`.token`, `.events`, `.heartbeat_interval`, `.session_id`, `.resume_url`, `.seconds()` and
`.advance()`. That is why D2 keeps them in one module; `discord_gateway.py` must not import
`discord_rest.py` and vice versa. No fakes module imports another fakes module, and no fakes module
imports `tests.fakes` itself.

### `docs/testing.md` wording

Rule 3 (`:18`), replacing the parenthesised path only:

> A test that needs secrets takes the `fake_keychain` fixture (`tests/fakes/keychain.py`) and fills `fake_keychain.secrets`.

Rule 4 (`:19`), first sentence replaced:

> Each gets a fake in the `tests/fakes/` package in the phase that first needs it, one module per outside system and one per mail provider, checked against the real system's documented request and response shapes.

Rule 10 (`:25`), replaced in full:

> Tests for a module live in the matching layer folder, named `test_<module>.py`; a file that covers one behaviour rather than one module is named for that behaviour, never `_more`. Shared helpers live in `tests/support.py`; fakes live in the `tests/fakes/` package, whose `__init__.py` re-exports every fake and which imports nothing from `mailroom`.

No other line of `docs/testing.md` changes. The Critical modules list is untouched: this phase adds
no module to `src/mailroom/`.

### Roadmap and progress updates

Two stages, per `AGENTS.md` "Keeping progress current":

1. **At the coder's finish**: in `docs/roadmap.md:124`, the 4s row's Status cell reads `Implemented`.
   The status line (`:5`), the next-build-order line (`:11`) and the Phase 5 Yahoo bullet (`:58`)
   are **not** touched. `:58` already reads correctly once this phase lands — the provider-specific
   fake module it promises is `tests/fakes/gmail.py` and `tests/fakes/graph.py`.
2. **Only in the verifier-PASS commit**: the row becomes `Done` and `:5` becomes
   "Done through Phase 4s; next is Phase 4t".

The `docs/progress.md` entry follows the 4r house style (`docs/progress.md:392-411`): `## Phase 4s:
Organize fakes and behavior tests (YYYY-MM-DD)`, then `- Tests:`, `- New public names:`,
`- Changed files:`, `- Deviations:`, `- Follow-ups:`, each with `  - ` sub-bullets. `New public
names:` lists `tests.fakes` as a package with its seven modules (no `mailroom` name is added).
`Changed files:` carries all 28 `old -> new` lines (15 folds as `old -> destination`, 13 as
`old -> new path`), which is the permanent inventory D7 requires. `Deviations:` records that three
planned folds became renames, naming the colliding identifiers.

## 6. Data flow

Nothing in the product's data flow changes. What changes is how a test reaches a fake, and the order
the migration runs in.

**Import resolution, before and after.** `tests/` has no `__init__.py`, so `tests` resolves as a
PEP 420 namespace package from the rootdir that pytest's `--import-mode=importlib` puts on the path
(`pyproject.toml:44`). Today `tests.fakes` resolves to the module `tests/fakes.py`. After the split
it resolves to the package `tests/fakes/`, whose `__init__.py` runs the seven re-export lines; a
regular package inside a namespace package resolves the same way, so `from tests.fakes import
FakeDiscord, FakeKeychain` in `tests/integration/test_interactions.py` binds the same class object by
the same name, and `tests/conftest.py`'s `FakeKeychain` import and `fake_keychain` fixture are
unaffected. No test learns the submodule paths; only `__init__.py` names them.

**Collection, before and after.** `scripts/check.py:110-119` (`section_files`) globs
`tests/{unit,integration,e2e}/test_*.py`; `section_of` (`:68-72`) matches each path against
`tests/sections.toml` in order, `tooling` first (`unit/test_reports*.py`, `unit/test_agent_tools.py`,
`unit/test_check_quiet.py`), then `core` (`*`); `tally` (`:80-94`) counts the JUnit cases per section.
`tests/fakes/` is not matched by that glob (it holds no `test_*.py`), so the package is invisible to
sectioning. Both renamed tooling files keep the `test_reports` prefix
(`test_reports_more.py -> test_reports_parsing.py`, and `test_reports_phase_more.py` folds into the
already-matching `test_reports_phase.py`), so `unit/test_reports*.py` still claims them and the
`tooling` tally is unchanged. Every other old and new name falls to `core` exactly as before.
`_case_path` (`:77`) takes `classname.split(".")[1:3]`, so no new test file may sit deeper than one
level under its layer folder — none does.

**Migration order.** Run it in this sequence so a failure lands on one step:

1. `git mv tests/fakes.py tests/fakes/__init__.py` (creating the directory), then move each class out
   of `__init__.py` into its module per §5, cutting and pasting bodies without edits.
2. Write `__init__.py`'s final content from §5 and fix each module's import block.
3. `.venv/bin/python -m pytest -q` — the whole suite must pass with zero test-file edits. If an
   import is wrong, fix the fakes module, never a test.
4. Fold the fifteen files: for each, append its cases verbatim to the destination, merge the import
   blocks (dedupe, keep isort order), delete the `_more` file, run that destination's file alone. If
   a merge would need an identifier renamed, stop and treat the file as a rename instead (D3).
5. `git mv` the thirteen renames and rewrite only their module docstrings.
6. Update `docs/testing.md`, `docs/roadmap.md` and `docs/progress.md`.
7. `.venv/bin/python scripts/check.py`.

**Three duplicate names, all safe.** `test_a_message_the_store_did_not_add_is_omitted` is in both
`test_gmail_sync_more.py` and `test_outlook_sync_more.py`; `test_a_direct_message_uses_the_user_id`
in both `test_interactions_more.py` and `test_commands_more.py`;
`test_new_http_ignores_proxy_settings_and_times_out` in both `test_gmail_login_more.py` and
`test_outlook_login_more.py`. Each member of each pair has a different destination
(`test_gmail_sync.py` / `test_outlook_sync.py`; `test_interactions_refusals.py` /
`test_commands.py`; `test_gmail_login_callback.py` / `test_outlook_login.py`), so no merge collides
and D5 holds: not one test function is renamed. No `_more` case name collides with a name already in
its own destination file.

**Identifier collisions are a different matter, and are resolved by not folding.** Three `_more`
files share a fixture or constant *name*, with a different body, with their intended destination
(§9). Appending their cases would have forced a rename inside a moved test, which D5 forbids, so
those three are renamed instead (D3). After that, every one of the fifteen folds appends into a file
whose module-level names it does not touch, which is exactly the property AC14's per-fold check
measures.

## 7. Tests

No test is added. The suite is the subject, and the existing 1896 cases are the acceptance set:
they must all still collect and pass, unmodified apart from their file and import lines.

| Layer | What this phase does to it |
|---|---|
| `tests/unit/` | 7 `_more` files resolved: 4 folds, 3 renames (`test_mime_unreadable.py`, `test_reports_parsing.py`, `test_reports_phase_matching.py`). No case edited. |
| `tests/integration/` | 21 `_more` files resolved: 11 folds, 10 renames. No case edited. |
| `tests/e2e/` | Untouched (still empty; 4t/6b). |
| `tests/conftest.py` | Untouched — its network block, keyring block and `MAILROOM_*` isolation stay as they are, so every test stays offline. |
| `tests/support.py` | Untouched. |

Checks the coder runs beyond the gate:

- `.venv/bin/python -m pytest -q` after step 3 and after each fold, to localise a break.
- `.venv/bin/python scripts/check.py --section tooling` before and after, to compare the tooling
  tally directly.
- The AC3 and AC14 comparisons, which read the pre-phase files from `HEAD` and therefore must run
  **before** the commit; they are the proof that bodies and cases moved verbatim, so run them before
  asking for verification, not after.
- Before touching anything, record the baseline: the collected total (1896) and
  `grep -rho "^def test_[a-z0-9_]*" tests/unit tests/integration | sort | uniq -c`. The same two
  commands must give the same output at the end. Write the baseline under
  `/private/var/folders/2d/386g2_8d69915k8_pvkhdq3c0000gn/T/opencode/`, not into the repository.

All data in the suite stays synthetic; this phase invents none, copies none, and moves no fixture
between files.

## 8. Acceptance criteria

1. **AC1** — `tests/fakes.py` no longer exists and `tests/fakes/` is a package of exactly eight
   files: `__init__.py`, `keychain.py`, `gmail.py`, `graph.py`, `model.py`, `discord_rest.py`,
   `discord_gateway.py`, `tasks.py`. `ls tests/fakes/` lists those eight and nothing else.
2. **AC2** — Each fake is defined in exactly one module, the one §4 names:
   `grep -rn "^class Fake" tests/fakes/` returns eight lines — `FakeKeychain` in `keychain.py`,
   `FakeGmail` in `gmail.py`, `FakeGraph` in `graph.py`, `FakeOllama` in `model.py`, `FakeDiscord` in
   `discord_rest.py`, `FakeGateway` and `FakeGatewayConnection` in `discord_gateway.py`,
   `FakeTasksApp` in `tasks.py`.
3. **AC3** — The class bodies moved verbatim, proved by content equality against `HEAD` rather than
   by a similarity score. Everything before the first top-level `class` in each module is header
   (docstring and imports) and `tests/fakes.py` had no module-level constant, so the classes are the
   whole remainder. Run this while `tests/fakes.py` is still at `HEAD`, before the commit; it must
   print nothing:
   ```zsh
   T=/private/var/folders/2d/386g2_8d69915k8_pvkhdq3c0000gn/T/opencode
   git show HEAD:tests/fakes.py | grep -n "^class "
   git show HEAD:tests/fakes.py | awk '/^class /{f=1} f' > "$T/fakes-before.txt"
   for m in keychain gmail model discord_rest discord_gateway tasks graph; do
     awk '/^class /{f=1} f' "tests/fakes/$m.py"
   done > "$T/fakes-after.txt"
   diff -B "$T/fakes-before.txt" "$T/fakes-after.txt"
   ```
   The `for` list is the original definition order and must equal the order the first command prints:
   `FakeKeychain`, `FakeGmail`, `FakeOllama`, `FakeDiscord`, `FakeGateway`, `FakeGatewayConnection`,
   `FakeTasksApp`, `FakeGraph` (source lines 16, 50, 342, 388, 738, 808, 914, 1044). If `HEAD`
   disagrees, reorder the list to match `HEAD` and say so; do not reorder the classes inside a
   module. `-B` is there for one reason only: the two blank lines that separated classes in the
   monolith become file boundaries. Any other difference is a failure, and the fix is the fakes
   module, never the comparison.
4. **AC4** — `tests/fakes/__init__.py` is exactly §5's content: a module docstring of at most 100
   characters, seven `from tests.fakes.<module> import` lines in alphabetical order, an `__all__`
   with the eight names, no `as` alias and no `# noqa`. It defines no class and no function.
5. **AC5** — No importer was rewritten: `git diff -- tests/conftest.py` is empty, and
   `git diff -U0 -- tests/unit tests/integration | grep "^[+-].*from tests.fakes import"` returns
   nothing except lines belonging to the ten renamed files' own move (identical text on both sides).
   `grep -rn "from tests.fakes import" tests/ | wc -l` drops from 68 to 64, and by exactly that
   much: the only four removals are the fold-source files whose own import line merges into the
   destination's, which §6 step 4 and D5 require. No other importer line disappears. (Restated by
   Revision 2026-12-23; the original wording said the count "is unchanged", which the dedupe rule
   makes impossible.)
6. **AC6** — The fakes still import nothing from `mailroom`:
   `grep -rn "mailroom" tests/fakes/` matches only docstrings and string literals, never an `import`
   line, and no fakes module imports another fakes module or `tests.fakes`
   (`grep -rn "^from tests\|^import tests" tests/fakes/` returns only `__init__.py`'s seven lines).
7. **AC7** — Per-module imports match §5's table, with the §5 escape for a correction the table got
   wrong, and `.venv/bin/python -m ruff check tests/` reports no `F401`.
8. **AC8** — No `_more` file is left anywhere: `ls tests/**/*_more.py` finds nothing, and
   `grep -rn "_more" tests/` returns nothing.
9. **AC9** — All fifteen folds landed: each destination file in §4's fold table contains every test
   function name listed for its `_more` file (verify by grepping each name in its destination), and
   each of the fifteen `_more` paths is gone from `git ls-files`.
10. **AC10** — All thirteen renames landed under exactly the names in §4's rename table, in the
    directory each `_more` file was in, and `git diff -M` detects each as a rename whose only changed
    hunk is its module docstring: no `assert`, no `def test_`, no `@pytest.mark.parametrize` line
    appears as changed in those thirteen files. In particular `tests/integration/test_alerts.py`,
    `tests/unit/test_reports_phase.py` and `tests/integration/test_token_clients.py` — the three
    destinations whose folds became renames — are byte-identical to `HEAD`
    (`git diff -- tests/integration/test_alerts.py tests/unit/test_reports_phase.py
    tests/integration/test_token_clients.py` is empty).
11. **AC11** — No case was lost, duplicated or renamed:
    `grep -rho "^def test_[a-z0-9_]*" tests/unit tests/integration | sort | uniq -c` gives output
    identical to the baseline taken before the phase, including the three duplicated names, which
    still appear twice each.
12. **AC12** — The collected total is unchanged: `.venv/bin/python scripts/check.py` reports **1896**
    tests, the same number as before the phase, all passing, none skipped and none errored.
13. **AC13** — Sectioning is unchanged: `tests/sections.toml` is byte-identical
    (`git diff -- tests/sections.toml` is empty), `tests/unit/test_reports_parsing.py` and
    `tests/unit/test_reports_phase.py` both match `unit/test_reports*.py`, and the per-section case
    counts `scripts/check.py` prints are the same before and after.
14. **AC14** — No assertion is dropped or weakened, proved per fold by content equality against
    `HEAD` rather than by reading the diff. For each of the fifteen folds, the old file's cases must
    appear verbatim as the tail of its destination. Run this while the old paths are still at `HEAD`,
    before the commit; every iteration must print nothing but its own heading:
    ```zsh
    T=/private/var/folders/2d/386g2_8d69915k8_pvkhdq3c0000gn/T/opencode
    while read -r old new; do
      echo "== $old"
      git show "HEAD:$old" | awk '/^def test_/{f=1} f' > "$T/fold-before.txt"
      tail -n "$(wc -l < "$T/fold-before.txt")" "$new" > "$T/fold-after.txt"
      diff -B "$T/fold-before.txt" "$T/fold-after.txt"
    done < "$T/folds.txt"
    ```
    where `$T/folds.txt` holds the fifteen `old new` pairs of §4's fold table, one per line. `awk`
    starts at the first line beginning `def test_`, so the old file's docstring, imports and any
    module-level constant or fixture are excluded — those merge into the destination's header, and
    AC9 plus the suite itself cover them. Starting there is deliberate: a `@pytest.mark.parametrize`
    decorator above the first moved case is simply outside the compared window on both sides, and the
    remaining lines still align exactly. As a cross-check, the count of `assert` occurrences under
    `tests/` is unchanged from the baseline.
15. **AC15** — Nothing under `src/` changed: `git diff --name-only src/ scripts/ pyproject.toml` is
    empty, so `scripts/critical_modules.txt`, `scripts/check.py` and the dependency set are untouched.
16. **AC16** — Tests stay offline and synthetic: `tests/conftest.py` is unchanged, no new network
    address, hostname or port appears in the diff, and no fixture data is added.
17. **AC17** — `docs/testing.md` rules 3, 4 and 10 carry §5's wording: `grep -n "tests/fakes.py"
    docs/testing.md` returns nothing, rule 4 names "the `tests/fakes/` package ... one module per
    outside system and one per mail provider", and rule 10 names both `tests/support.py` and the
    package and forbids `_more`. The Critical modules list is unchanged.
18. **AC18** — `docs/roadmap.md`'s 4s row Status cell reads `Implemented` at the coder's finish (not
    `Done`), and line 5, line 11 and line 58 are untouched until the verifier's PASS commit, per §5
    "Roadmap and progress updates".
19. **AC19** — `docs/progress.md` has a new Phase 4s entry in the 4r house style — title and date,
    tests, new public names, changed files, deviations, follow-ups, every field present with at least
    one `  - ` line — and its changed-files field lists all 28 mappings as `old -> new`, which a
    reader can check against §4 line by line.
20. **AC20** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **The facade hides the boundary it draws.** Because `__init__.py` re-exports all eight names
  (D1), a test can keep importing every fake from one place, and nothing stops the next phase from
  putting a new fake in the wrong module — only `docs/testing.md` rule 4 does. **Open:** whether a
  later phase rewrites the ~67 importers to the precise submodule and empties the facade. Q1-B was
  offered and declined for this row; the row's own words are "preserving existing imports with a
  facade during migration", and the migration is not over until that decision is made.
- **`tests` is a namespace package.** There is no `tests/__init__.py`, so `tests.fakes` resolves
  through the rootdir path entry pytest's `--import-mode=importlib` provides. A regular package
  nested in a namespace package is ordinary Python and `tests.fakes` already resolves today, so this
  is expected to be a non-event; if it is not, the symptom is a collection-time `ModuleNotFoundError`
  at step 3 of §6, before any test file has been touched, and the fix is an `__init__.py` question
  for `@spec`, not an import rewrite by the coder.
- **Fold destinations grow.** `test_commands.py` goes from 150 to about 265 lines and
  `test_gmail_sync.py` from 329 to about 377. That is the point of the row, but it means the 300-line
  figure in D3 is a judgement, not a measured limit: nothing in `scripts/check.py` enforces a file
  length, so a future file can drift past it unnoticed.
- **`test_extractor_validation.py` was the borderline call.** At 109 lines and 12 cases its merged
  size would be about 325 lines, just over D3's threshold, so it is renamed rather than folded
  (Q3-D was offered and declined). If a later reader finds `test_extractor.py` and
  `test_extractor_validation.py` an artificial split, folding them is a one-commit change.
- **Historical references go stale by choice** (D8). About 62 mentions in `docs/reviews/` and 85 in
  `docs/specs/` name test paths, many of them `*_more.py`; after this phase some name a file that no
  longer exists. Nothing fails — `reports.py` parses only the `given n` counts in `docs/progress.md`
  and no check compares a historical file list to the tree — and §4 plus the progress entry are the
  map. **Open:** whether the verifier's own report should cite new paths only (it should).
- **Three planned folds became renames because of identifier collisions** (Revision 2026-12-22, D3,
  D5). A later phase that reconsiders them must rename an identifier inside a moved test, which is
  why they are recorded here by name:
  - `tests/integration/test_alerts_more.py` → `test_alerts_posting.py`: `now` is a fixture returning
    `None` that pins `clock.now` (`test_alerts_more.py:33-35`) against one returning a mutable
    `Clock` the destination's seven cases advance (`test_alerts.py:23-27`); `store` queues an alert
    and fixes ids (`:38-43`) against a plain `open_store` (`test_alerts.py:30-33`); and `NOW` is
    *defined* in the destination (`test_alerts.py:11`) but *imported* from
    `tests/integration/test_service_alerts.py` in the moved file (`:17`).
  - `tests/unit/test_reports_phase_more.py` → `test_reports_phase_matching.py`: `ENTRY` is
    `## Phase 5: routing` with `- Tests: 1 -> 2 (given 1)` (`:7-15`) against `## Phase 5a: routing`
    with `- Tests: 423 -> 460 (given 37)` (`test_reports_phase.py:7-15`).
  - `tests/integration/test_token_clients_more.py` → `test_token_clients_refusals.py`: `token_http`
    is the real module (`:6`, used as `token_http.TokenSession` at `:54` and `:75`) against a fixture
    of that name in the destination (`test_token_clients.py:19-21`), so a fold would not merely read
    oddly — the name would resolve to the fixture object and raise `AttributeError`. `gmail` is the
    `FakeGmail` fixture in the moved file (`:11`) against `mailroom.gmail` in the destination
    (`:8`), which already aliases the same fixture as `gmail_fake` (`:11`).
- **The verbatim checks depend on `HEAD`.** AC3 and AC14 read the pre-phase files with `git show`,
  so both must run before the commit and neither can be re-run afterwards from the same reference.
  If verification happens after a commit, the verifier substitutes that commit's parent
  (`git show <commit>^:tests/fakes.py`) and says so; nothing else about the criteria changes.
- **Open, deferred again to Phase 4t:** the `_slash`-versus-press refusal asymmetry (4p §9, 4q §9,
  4r §9) — which still needs the owner's decision about which way it should go — and a table-driven
  `_handle` dispatch (4q §9, `docs/specs/phase-04q-separate-deadline-and-follow-up-decisions.md:767-769`).
  Both are interaction source code; this row touches no `src/` file.
- **Open, still carried from 4r §9:** Discord card posting is not retry-safe at the transport (a card
  nonce would have to fit Discord's 25-character limit); the owner-visible `waiting` count is partial
  by design; `no_id` is a deliberate hole in the link loop. All three are `src/mailroom/send_loop.py`
  concerns and none is affected by moving fakes.
- **Open:** `docs/architecture.md` still names no module in `src/mailroom/`, so `safe_text.py`,
  `interaction_*.py` and `send_loop.py` remain absent from it (4o/4p/4r §9). Unchanged by this row.
