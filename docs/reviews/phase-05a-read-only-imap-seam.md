# Verification: Phase 5a — the read-only IMAP seam

Verdict: **PASS**

Spec: `docs/specs/phase-05a-read-only-imap-seam.md` (revised 2026-12-28, D1-D16a, §5-9, AC1-AC23)
Scope: uncommitted working tree at HEAD `fae209b`; `git status --porcelain=v1`, `git diff HEAD -- <path>`

## AC checklist

| AC | Criterion (short) | Result | Evidence |
| --- | --- | --- | --- |
| AC1 | Dependency declared, installed, nothing else moved | PASS | `pyproject.toml` diff adds exactly one line `"IMAPClient>=4.3,<5",` (`git diff -U0 HEAD -- pyproject.toml`); `pip show IMAPClient` → `Version: 4.3.0`; `import imapclient; imapclient.__version__` → `4.3.0` |
| AC2 | Package matches owner approval | PASS | `pip show IMAPClient`: BSD-3-Clause, `Requires:` empty; `pip list --format=freeze \| grep -i imap` → `IMAPClient==4.3.0` only new entry; `docs/progress.md:490` records the verbatim output |
| AC3 | Four (five) library facts checked and recorded | PASS (pre-done, inherited) | `docs/progress.md` deviations bullet restates (a)-(e) with file:line citations; D16/D16a already settled this before the coder resumed, per spec §9 last bullet |
| AC4 | Module's exact public surface | PASS | `python -c "import mailroom.imap as m; print(sorted(n for n in dir(m) if not n.startswith('_')))"` → `COMMAND_FAILED, CONNECTION_FAILED, FIELD_MESSAGE, INBOX, ImapAuthError, ImapClientConnection, ImapConnection, ImapError, InboxState, LOG_CHANNEL, PORT, PeekedHeaders, SIGN_IN_FAILED, TIMEOUT, open_connection` plus only imported names (`Any, IMAPClientError, Protocol, Sequence, UTC, dataclass, date, datetime, imapclient, logging, re, ssl`); `PORT==993`, `TIMEOUT==30`, `INBOX=="INBOX"`, `LOG_CHANNEL=="imapclient.imaplib"` confirmed by reading `src/mailroom/imap.py:20-23` |
| AC5 | `EXAMINE` never `SELECT` at library boundary | PASS | `tests/integration/test_imap.py:95-101` `test_the_inbox_is_opened_read_only` asserts `("select_folder", ("INBOX",), {"readonly": True})`; `grep -n select_folder src/mailroom/imap.py` → one hit, `imap.py:88`, `readonly=True` same line |
| AC6 | `BODY.PEEK[]` never `BODY[]` as a request | PASS | `grep -n BODY src/mailroom/imap.py` → 4 hits: `imap.py:71` builder, `:113` reply-key builder, `:130` request `"BODY.PEEK[]"`, `:135` reply key `b"BODY[]"`; no bare request string |
| AC7 | `EXAMINE`/`BODY.PEEK` on the wire | PASS, with a spec wording defect (see Findings) | `pytest tests/integration/test_imap_wire.py -q` → `1 passed`; the test asserts the captured lines contain `EXAMINE` + `"INBOX"` (quoted) and `BODY.PEEK[...]`/`BODY.PEEK[]`, and that no line contains `SELECT `, ` STORE`, ` COPY`, ` MOVE`, `EXPUNGE`, `APPEND`, or an unguarded `BODY[` |
| AC8 | No write command reachable | PASS | `pytest tests/unit/test_imap_read_only.py -q` → `42 passed`; `grep -nE "add_flags|remove_flags|set_flags|\.copy\(|\.move\(|\.append\(|delete_messages|expunge|create_folder|delete_folder|rename_folder|\.store\(|\.idle" src/mailroom/imap.py` → no matches |
| AC9 | No server text in any message | PASS | `test_a_failure_names_only_the_account_and_the_command` passes (part of the 15-test run above); `grep -nE "from exc|from error|str\(exc|\{exc|%s|format\(" src/mailroom/imap.py` → no matches; every `raise ... except` ends `from None` (`imap.py:95,101,108,117,132,168,178`) |
| AC10 | No email text can reach a log | PASS | (i) `test_the_imaplib_debug_channel_is_off` and `test_the_imapclient_imaplib_log_emits_nothing` pass; (ii) `grep -n logging src/mailroom/imap.py` → only `import logging` (`:9`) and `_quiet`'s `getLogger`/`addHandler` lines (`:149,152`); `grep -nE "print\(|\.info\(|\.debug\(|\.warning\(|\.error\(|basicConfig|setLevel" src/mailroom/imap.py` → no matches; (iii) `grep -n _imap src/mailroom/imap.py` → exactly one, `client._imap.debug = 0` at `:148` |
| AC11 | Six methods, client private | PASS, with a grep-wording defect (see Findings) | `test_the_seam_exposes_only_read_methods` and `test_the_imapclient_instance_stays_private` pass; `grep -n "self\._client"` shows the attribute used only inside `ImapClientConnection`'s own methods (`:83,88,99,106,115,130,142`); `grep -n "def [a-z]"` returns 13 lines (6 Protocol stubs + 6 real methods + `open_connection`), not the prose's "six plus `__init__`, `open_connection` and helpers" because `[a-z]` cannot match `__init__`/`_item`/`_to_utc`/`_quiet` and does match the Protocol's duplicate stubs — a description mismatch, not a behaviour gap (both tests independently prove the substance) |
| AC12 | Fake in place, imports nothing from mailroom | PASS | `tests/fakes/yahoo.py` exists; `grep -n mailroom tests/fakes/yahoo.py` → no matches; `test_the_yahoo_fake_imports_nothing_from_mailroom` passes; `from tests.fakes import FakeImap; FakeImap.__module__` → `tests.fakes.yahoo`; `tests/fakes/__init__.py` `__all__` alphabetical, `"FakeImap"` between `"FakeGraph"` and `"FakeKeychain"` (`tests/fakes/__init__.py:12-22`) |
| AC13 | No Yahoo semantics/secret | PASS | `grep -niE "yahoo\|keychain\|get_secret\|app.?password\|mail\.yahoo" src/mailroom/imap.py` → no matches; `git diff --name-only HEAD -- src/` → `src/mailroom/imap.py` only |
| AC14 | TLS everywhere but the one wire test | PASS | `grep -rn "ssl=False" src/` → no matches; `grep -rln "ssl=False" tests/` → exactly `tests/integration/test_imap_wire.py:108`; `test_the_connection_is_built_with_tls_and_a_timeout` asserts `ssl=True`, `check_hostname is True`, `verify_mode is ssl.CERT_REQUIRED` |
| AC15 | Critical module registered, fully covered | PASS | `imap.py` appended to `scripts/critical_modules.txt` (diff confirmed) and to `docs/testing.md`'s critical list; `scripts/check.py`'s coverage table shows `src/mailroom/imap.py 112 0 12 0 100%` |
| AC16 | Named tests exist, one for one | PASS | `pytest --collect-only -q` on the three files, deduplicated of parametrize ids: 15 unique names in `test_imap.py`, 1 in `test_imap_wire.py`, 9 in `test_imap_read_only.py` — all match §7.1/§7.2/§7.3's table names exactly, no extra function |
| AC17 | The census | PASS (reported honestly, not forced to match) | Full `pytest` via `scripts/check.py` → `1981 passed`; `docs/progress.md` reports `1921 -> 1981 (given 60)` with a full breakdown of which parametrize ids account for the extra 35 beyond the predicted 25, per AC17's instruction to report rather than edit |
| AC18 | Report checker unchanged | PASS | Ran `scripts/check_reports.py` before writing this review file: `10 problems.`, none referencing a Phase 5a entry (all existing `docs/phases/*` 404s and `docs/progress.md` formatting quirks unrelated to 5a); `docs/progress.md`'s follow-up line records the same count before and after |
| AC19 | Documentation | PASS | `docs/decisions.md` gains the IMAP-library row after `Gateway library` (diff confirmed); `docs/testing.md` gains the critical-modules bullet; `docs/progress.md` has the Phase 5a entry with date 2026-12-28, `- Changed files: 12`, the AC17 test line, the AC2 `pip show` output, and the AC3/D16a/D12 findings |
| AC20 | Roadmap: one word | PASS | `git diff -U0 HEAD -- docs/roadmap.md` → exactly one changed line, the `5a` bullet's `Planned.`→`Implemented.`; `docs/roadmap.md:5` and `:11` untouched |
| AC21 | Changed-file set, exactly 12 | PASS | `git status --porcelain=v1` lists exactly: `pyproject.toml`, `src/mailroom/imap.py`, `tests/fakes/yahoo.py`, `tests/fakes/__init__.py`, `tests/integration/test_imap.py`, `tests/integration/test_imap_wire.py`, `tests/unit/test_imap_read_only.py`, `scripts/critical_modules.txt`, `docs/testing.md`, `docs/decisions.md`, `docs/progress.md`, `docs/roadmap.md` — 12 paths, no more |
| AC22 | `scripts/check.py` passes | PASS | `.venv/bin/python scripts/check.py` ends `All checks passed.` (lint, format, tests, critical coverage all `passed`; `1981 passed in 13.44s`) |
| AC23 | Times are the server's | PASS | (i) `grep -n normalise_times src/mailroom/imap.py` → one occurrence, `imap.py:169`, before `login` at `:172`; (ii) all four named tests pass; (iii) `grep -n "replace(tzinfo" src/mailroom/imap.py` → no matches; (iv) `grep -n Pacific/Chatham tests/integration/test_imap*.py` → present in both files, `tzset()` called on setup and teardown in both; (v) `test_imap_wire.py:134-140` asserts the end-to-end `datetime(2026, 11, 20, 11, 36, 4, tzinfo=UTC)` from the server's `INTERNALDATE "20-Nov-2026 13:36:04 +0200"` |

## Findings (spec wording defects, not coder failures)

1. **AC7/§7.2's literal `EXAMINE INBOX` is wrong; the quoted form is correct.** Read from the installed
   source: `IMAPClient.select_folder` → `self._command_and_check("select", self._normalise_folder(folder), readonly)`
   (`imapclient.py:840`), and `_normalise_folder` → `_quote(folder_name)` (`imapclient.py:1838-1843`), which
   always wraps the folder name in double quotes before it reaches stdlib `imaplib`. I independently
   confirmed this by reading `_normalise_folder`'s body rather than trusting the coder's claim. The wire
   line is therefore `EXAMINE "INBOX"`. The adapted assertion in `tests/integration/test_imap_wire.py:124-125`
   (`"EXAMINE" in line and '"INBOX"' in line`) still proves EXAMINE-not-SELECT: the test separately asserts
   `not any("SELECT " in line for line in lines)` (`:128`), and `SELECT ` cannot appear as a substring of
   `EXAMINE "INBOX"`, so the two assertions together are strictly stronger than the spec's single literal
   check would have been. §7.2 and AC7's prose should be corrected the same way D16a corrected the
   `INTERNALDATE` rule; this is a spec gap, not a coder deviation, and the coder flagged it in
   `docs/progress.md` rather than silently rewording the text.
2. **AC11's grep description is imprecise.** `grep -n "def [a-z]" src/mailroom/imap.py` matches 13 lines —
   the six `ImapConnection` Protocol method stubs (which the character class can match because protocol
   stub names are lower-case) plus the six real `ImapClientConnection` methods plus `open_connection` —
   not "exactly the six public methods plus `__init__`, `open_connection` and the `_`-prefixed helpers" as
   the prose claims (`__init__`, `_item`, `_to_utc`, `_quiet` all start with `_` and `[a-z]` cannot match
   them). The substantive guarantee is independently proved by `test_the_seam_exposes_only_read_methods`
   and `test_the_imapclient_instance_stays_private`, both passing, so this is a wording defect in the
   spec's example command, not a gap in the proof.
3. **AC17's 1946 prediction was off by 35, exactly as §9 warned it might be.** `docs/progress.md`'s
   breakdown (17+1+42=60 instead of 15+1+9=25) is accounted for entirely by parametrize-id expansion:
   `test_a_failure_names_only_the_account_and_the_command` collects 3 ids (one per exception type, each id
   running all four command labels inside its body) instead of the table's nominal 1;
   `test_no_write_command_exists_on_the_connection` and `test_the_fake_refuses_every_write_command` each
   collect 16 ids (one per forbidden name) instead of 1; `test_an_internal_date_becomes_the_same_instant_in_utc`
   collects 4 ids instead of 1. I verified the id counts directly via `pytest --collect-only` and confirmed
   no parametrize list tests a behaviour beyond what §7.1/§7.3 describe — the expansions are the natural
   result of parametrizing over the literal name/exception/zone lists the spec itself gives, not added
   padding. No test function name is extra (confirmed against AC16 above).

## Code quality notes

- `peek_headers`'s generator expression inside `tuple(...)` (`imap.py:118-126`) is a natural, idiomatic
  way to build a filtered, transformed tuple; it reads no differently from how the rest of the module
  (`search_since`, `search_above`) already uses generator expressions inside `tuple(sorted(...))`. It
  is not a contortion to dodge AC8's grep — the same shape would have been written for this filter-and-map
  job regardless of that grep pattern.
- Error contract, `from None` discipline, and the six-method/private-client structural guarantees were all
  read directly in `src/mailroom/imap.py` and confirmed to match §5 and §9's AC9-AC11 line for line.

## Missing items

None.

## Regressions

None observed. Full suite passes (1981/1981) and `scripts/check.py` reports 100% total coverage, 100%
critical coverage for `imap.py`, lint and format clean.

## Edge cases not covered

None identified beyond what the spec itself names as 5c's job (SINCE's server-timezone coarseness,
`docs/specs/phase-05a-read-only-imap-seam.md` §9) — correctly left unaddressed here, by design.

## Out-of-scope changes

None. `git diff --name-only HEAD` lists exactly the 12 paths AC21 names; no other `src/`, `scripts/`, or
`tests/` file changed; `docs/specs/` untouched by the coder.

## Checks

```
Required test coverage of 90.0% reached. Total coverage: 100.00%
============================ 1981 passed in 13.44s =============================
Summary:
  lint: passed
  format: passed
  tests: passed
  critical coverage: passed
All checks passed.
```

## Progress status

`docs/roadmap.md`'s `5a` bullet now reads `Implemented.` (correct for this stage — not yet `Done.`,
which the spec correctly reserves for the commit that carries this verifier's PASS). The roadmap status
line (`docs/roadmap.md:5`) and build-order line (`:11`) are untouched, as AC20 requires, and still read
"next is Phase 5a" pending the commit of this PASS. `docs/progress.md` has the Phase 5a entry dated
2026-12-28 with all required fields. Nothing stale found.

## Overall verdict: PASS

All 23 acceptance criteria pass. The three findings above are spec wording defects (the quoted-`EXAMINE`
literal, the AC11 grep description, and the 1946 count prediction), each explicitly anticipated or
reasonably correctable without any change to the implementation's behaviour, and each already surfaced
honestly in `docs/progress.md` by the coder rather than silently worked around. `scripts/check.py` ends
`All checks passed.`, the changed-file set is exactly the 12 named paths, and `imap.py` has 100%
line/branch coverage with no `pragma: no cover`.
