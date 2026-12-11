# Verification guide: Phase 4n (Remove copied provider wiring)

Spec: `docs/phases/phase-04n-provider-registration.md`. Follow AGENTS.md and
docs/phase-conventions.md. Use the independent phase-verifier role in a fresh session.
Everything is synthetic: FakeGmail, FakeGraph, FakeDiscord and scripted functions.
Never access real mail, Google, Microsoft, Discord, the Keychain or the data folder.

## 1. Coder ran

Before the gates, inspect status, the tracked diff and untracked files. Require one
`## Phase 4n: ` progress entry and implementation changes in these paths:

- `src/mailroom/providers.py` (new);
- `service.py`, `cli.py`, `config.py` and `sender_auth.py`;
- `scripts/critical_modules.txt`.

A stopped entry is not a completed implementation. If the coder did not run or stopped,
report that. Do not treat every missing behavior as a new defect.

Require these to be committed:

- the spec and this guide;
- the four new given test files;
- the probe;
- the `docs/testing.md` line that lists `providers.py`.

Record the full planning-baseline commit and verify that their bytes match it (G7). Do
not call a dirty planning tree a coder diff. Do not waive this gate, and do not commit.

The only permitted implementation paths are the spec's Scope. Your report adds only
`docs/reviews/phase-04n-provider-registration.md`.

## 2. Gates

Run them in order from the repository root. G2 reads G1's coverage data before any
other test run. 171 given cases are new, so the minimum suite is 1644 + 171.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python scripts/check.py --first core` | `All checks passed.`; tests (core) passed with at least 1815 passed, 0 failed, skipped or xfailed, and no warnings; every Sections row has 0 failed |
| G2 | `.venv/bin/python -m coverage report --include='src/mailroom/providers.py,src/mailroom/service.py,src/mailroom/cli.py,src/mailroom/config.py,src/mailroom/sender_auth.py' --fail-under=100` | exit 0; TOTAL 100% |
| G3 | `.venv/bin/python -m pytest tests/integration/test_providers.py tests/unit/test_cli_login.py tests/unit/test_config_shared.py tests/unit/test_sender_auth_shared.py --no-cov -q` | 171 passed |
| G4 | `.venv/bin/python docs/verification/probe-04n.py` | check lines end ok; final FAILURES 0 |
| G4b | `.venv/bin/python docs/verification/probe-01d.py` | final FAILURES 0 |
| G4c | `.venv/bin/python docs/verification/probe-01e.py` | final FAILURES 0 |
| G4d | `.venv/bin/python docs/verification/probe-04c.py` | final FAILURES 0 |
| G4e | `.venv/bin/python docs/verification/probe-04f.py` | final FAILURES 0 |
| G4f | `.venv/bin/python docs/verification/probe-04h.py` | final FAILURES 0 |
| G5 | `grep -c '^## Phase 4n: ' docs/progress.md` | 1 |
| G5b | `grep -c '^providers.py$' scripts/critical_modules.txt` | 1 |
| G5c | `git grep -c -E 'new_http\(\)\|webbrowser\.open\(\|hide_input=True\|sign-in\. If no browser' -- src/mailroom/cli.py` | `src/mailroom/cli.py:4` |
| G5d | `git grep -c -F '"spf", "smtp.mailfrom"' -- src/mailroom/sender_auth.py` | `src/mailroom/sender_auth.py:1` |
| G6 | `.venv/bin/python scripts/check_reports.py --phase 4n` | Reports OK. |
| G7 | `git diff HEAD --stat -- docs/phases/phase-04n-provider-registration.md docs/verification/phase-04n-provider-registration.md tests/integration/test_providers.py tests/unit/test_cli_login.py tests/unit/test_config_shared.py tests/unit/test_sender_auth_shared.py docs/verification/probe-04n.py docs/testing.md` | no output |
| G8 | `git status --short --untracked-files=all` | only spec Scope paths, plus this review if already written |

In G5c, type `|` in the shell where the table shows `\|`. G5c and G5d count one copy
each: the shared login lines in `cli.py`, and the shared predicate's SPF call in
`sender_auth.py`. On predecessor code they give 8 and 2.

Run G3 two more times. Every run must show 171 passed. The tests replace the clock,
and the one `run_service` test stops after one round, so any failure is a finding.

`probe-01c.py`, `probe-01l.py` and `probe-01m.py` already end FAILURES 2, 1 and 1 on
predecessor code. They are not gates. Do not report their results as defects of this
phase.

Inspect the full diff for these:

- unlisted changes to earlier tests, fakes or probes;
- dependencies;
- coverage exclusions;
- new logging or output;
- a changed health line, alert key, alert text, ping, poll or open order, CLI text,
  setting message or verdict;
- a provider branch, provider error class or `ALERT_GMAIL_*`/`ALERT_OUTLOOK_*` name
  left in `service.py`;
- a sync function bound at import (`sync=gmail_sync.sync_gmail`, or
  `from mailroom.gmail_sync import sync_gmail`);
- `PROVIDERS` copied at import, where an appended entry would be missed;
- `except Exception` in the account path;
- a second copy of the login plumbing, the Discord-id rule, the account-list rule or
  the DMARC-or-SPF-and-DKIM expression;
- `domain_passes` reached through a local alias, so a patch is ignored;
- a selection check (authserv id, leading result, `compauth`, sender domain) moved
  after the predicate;
- `service.SyncResult` or `service.alerts` removed;
- weak assertions in the coder's tests, and whether they pin the three "Tests to write"
  cases through health lines, posted content and messages rather than private helpers.

## Requirement checks

Test prefixes:

- PR is `tests/integration/test_providers.py::`;
- CL is `tests/unit/test_cli_login.py::`;
- CS is `tests/unit/test_config_shared.py::`;
- SA is `tests/unit/test_sender_auth_shared.py::`.

| Requirement | Deciding evidence |
|---|---|
| 1: `providers.py` | PR test_gmail_and_outlook_are_registered_in_poll_order, test_gmail_s_entry_keeps_its_errors_alert_and_catch_up_key, test_outlook_s_entry_keeps_its_errors_alerts_and_catch_up_key, test_each_client_is_matched_to_its_entry, test_an_unregistered_client_is_refused_by_its_type_name, test_each_entry_syncs_through_its_module_at_call_time; the coder's subclass test; probe line 1; Q2, Q3 |
| 2: `run_round` | PR tests under "A registered provider in the service's round"; the coder's Outlook two-alert test; `tests/integration/test_service*.py` unchanged; probe line 2; G4e, G4f |
| 3: `run_service` | PR test_the_service_opens_and_polls_accounts_in_registry_order; `test_service_outlook.py` Outlook-alone test; G4e |
| 4: no provider branch | probe line 1; Q1, Q2, Q6; `test_mail_sync.py` and `test_lock_waits.py` unchanged |
| 5: `cli.py` | every CL test; `test_gmail_login.py` and `test_outlook_login.py` command tests unchanged; probe line 3; G4b, G4d; G5c |
| 6: `config.py` | every CS test; the coder's first-field test; the `tests/unit/test_config*.py` files unchanged; probe lines 4a, 4b; Q4 |
| 7: `sender_auth.py` | every SA test; the `tests/unit/test_sender_auth*.py` files unchanged; probe line 5; G4c; G5d; Q5 |
| 8: compatibility | full suite; G4b to G4f; probe lines 2 to 5; source review of texts and order |
| 9: critical module | G5b; G2 |
| 10: progress | G5/G6 and the entry's factual contents |

## 3. Spot checks

Run spot checks only in disposable scratch copies of the current implementation and
tests:

- Use the existing venv and `PYTHONPATH=src:.`. Confirm that `mailroom.__file__` is
  inside the copy.
- Set `PYTHONDONTWRITEBYTECODE=1` and remove the copy's `__pycache__` folders first.
  Otherwise, two same-size mutations written within one second can run stale bytecode.
- Never mutate the implementation under review.
- Start each row from the original bytes and run the deciding test with `--no-cov`.
  Then discard only your mutation and compare bytes.
- If the coder's private code differs, locate the equivalent line. The function names
  below are a planning stand-in's: `_account` is the shared account path, and
  `_gmail_results`, `_outlook_results` and `_SELECTORS` are its header selection. Do not
  prescribe private helper names.

| # | Function/boundary | One-line mutation | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| Y1 | provider_for | Fall through to Gmail | PR test_an_unregistered_client_is_refused_by_its_type_name | UnknownProvider | Gmail entry |
| Y2 | provider_for | Search a fixed tuple | PR test_a_registered_provider_is_polled_without_a_service_branch | appended entry found | UnknownProvider |
| Y3 | GMAIL | Bind sync at import | PR test_each_entry_syncs_through_its_module_at_call_time[GMAIL-module0-sync_gmail] | patched sync runs | real sync runs |
| Y4 | OUTLOOK | Bind sync at import | PR test_each_entry_syncs_through_its_module_at_call_time[OUTLOOK-module1-sync_outlook] | patched sync runs | real sync runs |
| Y5 | GMAIL | Add the provider to Gmail's catch-up key | PR test_gmail_s_entry_keeps_its_errors_alert_and_catch_up_key | catch-up:{account}:… | new key, repeat notice |
| Y6 | OUTLOOK | Swap the two alerts | PR test_outlook_s_entry_keeps_its_errors_alerts_and_catch_up_key | auth, then token | token first |
| Y7 | OUTLOOK | Drop KeychainError | PR test_outlook_s_entry_keeps_its_errors_alerts_and_catch_up_key | reported | round crashes |
| Y8 | _account failure | Open the first alert for any alert error | PR test_one_alert_s_error_leaves_the_other_alert_open_until_a_success | matching alert | first alert |
| Y9 | _account success | Resolve only the first alert | PR test_one_alert_s_error_leaves_the_other_alert_open_until_a_success | both fixed | second stays open |
| Y10 | _account | Label every account gmail | PR test_a_registered_provider_is_polled_without_a_service_branch | fake one: ok | gmail one: ok |
| Y11 | _account | Catch only alert errors | PR test_a_listed_failure_is_reported_and_the_next_account_still_polls | reported, next polls | round crashes |
| Y12 | _account catch-up | Drop the provider name from the text | PR test_a_catch_up_is_announced_under_the_entry_s_key | Fake one caught up | Gmail one caught up |
| Y13 | run_service | Open providers in reverse | PR test_the_service_opens_and_polls_accounts_in_registry_order | gmail, then outlook | outlook first |
| Y14 | _login_command | Report both providers' errors | CL test_the_other_provider_s_error_is_not_reported_as_this_one_s[gmail] | raised | reported, exit 1 |
| Y15 | outlook_login_command | Say Google for Outlook | CL test_both_commands_call_the_one_helper | Opening Microsoft | Opening Google |
| Y16 | _login_command | Drop --new-client | CL test_a_login_opens_the_browser_and_names_the_account[gmail] | new_client True | False |
| Y17 | _check_discord_id | Leave the guild id unchecked | CS test_a_bad_discord_id_keeps_its_own_message[16-digits-discord_guild_id] | refused | accepted |
| Y18 | _check_account_list | Allow repeated names | CS test_a_bad_account_list_keeps_its_own_message[repeat-gmail_accounts] | refused | accepted |
| Y19 | _gmail_results | Ignore the server name | SA test_forged_or_misplaced_headers_never_reach_the_predicate[gmail-forged-server] | False | verified |
| Y20 | _outlook_results | Drop the compauth check | SA test_forged_or_misplaced_headers_never_reach_the_predicate[outlook-no-compauth] | False | verified |
| Y21 | _outlook_results | Read the last header (leading result and the rest) | SA test_forged_or_misplaced_headers_never_reach_the_predicate[outlook-good-header-second] | False | verified |
| Y22 | domain_passes | DMARC and SPF/DKIM | SA test_the_shared_predicate_is_dmarc_or_both_spf_and_dkim[parts0-True] | True | False |
| Y23 | _SELECTORS | Give Outlook Gmail's selector | SA test_both_providers_decide_through_the_shared_predicate | Outlook verified | never verified |
| Y24 | OUTLOOK | Swap the two alerts (as Y6) | the coder's Outlook two-alert test | FIXED, then SAVED | SAVED first |
| Y25 | provider_for | Exact type match (`type(client) is entry.client_type`) | the coder's `GmailClient` subclass test | GMAIL | UnknownProvider |
| Y26 | get_settings | Report the last failing field (`errors()[-1]`) | the coder's channel-and-guild test | channel message | guild message |

These mutations were run against a throwaway scratch stand-in at planning time, not
against the coder's code. If a row fails in a different way, diagnose it. If a mutation
passes, the test may be weak rather than the product defective. Report the difference
either way.

- Y8 makes every alert error open the entry's first alert. The given fake provider has
  two alerts, so its second error opens the wrong problem.
- Y13 was missed by every existing test at planning time. The given `run_service` order
  test was added for it. It already passes on predecessor code, as a guard should.
- Y21 must move both reads, the leading result and the rest, to the last header.
  Moving only one leaves no `compauth` and still refuses, so that is not the mutation.
- Y24 reuses Y6 against the real Outlook constants. Y25 and Y26 were missed by the
  whole planning-time suite, given tests included. If the coder's tests do not catch
  them, report the missing test as a finding against "Tests to write". Y26 edits
  `get_settings`, which this phase does not change. It checks the coder's test, not the
  diff.

## 4. Probe

`.venv/bin/python docs/verification/probe-04n.py` runs offline. A seeded random
generator fixes every choice. The probe checks these:

- **Registration.** `provider_for` returns `GMAIL` for a `GmailClient`, `OUTLOOK` for
  an `OutlookClient`, and refuses another class with `no provider for <Name>`. It
  parses `service.py` with `ast`. Any name, attribute, import or `from` module among
  the sync modules, the provider error classes and the `ALERT_GMAIL_*` and
  `ALERT_OUTLOOK_*` constants fails it, and so does an `isinstance` on `GmailClient` or
  `OutlookClient`.
- **Rounds.** 120 seeded scripts of 3 to 8 rounds. Each script has two Gmail accounts,
  one Outlook account, and one or two accounts of a third provider registered only by
  appending an entry, in a seeded poll order. Each account's step each round is:
  - ok;
  - a catch-up (1 to 47 hours, 0 to 3 messages, with or without a gap);
  - a listed plain failure;
  - one of its provider's alert errors.

  The sync modules are replaced at module level, and `Store.queue_alert` is spied on.
  The probe's own provider table and alert model predict every health line (with
  `Health`'s repeat suppression) and every queued alert key, text and ping, in order.
- **Login commands.** 60 seeded runs of either command, with or without
  `--new-client`. Each run succeeds or raises one of six errors: `LoginError`,
  `GmailError`, `OutlookError`, `KeychainError`, `ValueError` or `RuntimeError`. The
  probe predicts:
  - the sign-in line;
  - the exit code and last line;
  - that the typed secret is never echoed;
  - which errors are reported, and which raise.
- **Settings.**
  - The validator table has exactly one validator for the three Discord ids and one for
    the two account lists.
  - 400 seeded values for the five fields match the probe's own rule: 17 to 20 ASCII
    digits, and a list of unique `ACCOUNT_PATTERN` names. A refused value must give its
    field's message.
- **Sender auth.**
  - 500 seeded lists of SPF, DKIM and DMARC results, with mixed domains, cases,
    comments and `header.i`, give `domain_passes`, Gmail and Outlook the verdict of the
    probe's own model.
  - Five forged or misplaced variants of each list must fail.
  - A patched predicate must decide both providers.

It does not check `run_service`'s open order or the help text; the tests cover those.
It reports names, keys and counts, never secrets or email text, and always reaches
`FAILURES N`. Never edit the probe. An oracle disagreement that is not a product defect
belongs to the architect.

## 5. Searches

Each search prints nothing. A grep exit of 1 means no match, and an exit above 1 is an
error.

| # | Rule | Command |
|---|---|---|
| Q1 | No provider-specific name or copied path in the service | `git grep --untracked -n -E 'gmail_sync\|outlook_sync\|GmailAuthError\|GmailError\|OutlookAuthError\|OutlookError\|OutlookTokenUnsaved\|ALERT_GMAIL\|ALERT_OUTLOOK\|isinstance\(client\|_gmail_account\|_outlook_account\|_outlook_token\|"(gmail\|outlook)-(auth\|token)' -- src/mailroom/service.py` |
| Q2 | Only the registry and the sync modules name the sync functions | `git grep --untracked -n -E 'sync_gmail\|sync_outlook' -- src/mailroom ':!src/mailroom/gmail_sync.py' ':!src/mailroom/outlook_sync.py' ':!src/mailroom/providers.py'` |
| Q3 | The registry binds no sync at import, catches nothing and logs nothing | `git grep --untracked -n -E 'from mailroom\.(gmail\|outlook)_sync import\|except\|print\(\|logging\|noqa\|pragma: no cover\|datetime\.now\|from mailroom\.(clock\|ids) import' -- src/mailroom/providers.py` |
| Q4 | No copied validator or its own message | `git grep --untracked -n -E '_check_(gmail\|outlook)_accounts\|_check_discord_(channel\|owner\|guild)_id\|raise ValueError\((GMAIL\|OUTLOOK)_ACCOUNTS_MESSAGE\|raise ValueError\(DISCORD_' -- src/mailroom/config.py` |
| Q5 | No old Outlook verdict path, broad catch or exclusion | `git grep --untracked -n -E '_outlook_verified\|except (Exception\|BaseException)[ :]\|except:\|noqa\|pragma: no cover' -- src/mailroom/sender_auth.py src/mailroom/cli.py src/mailroom/config.py` |
| Q6 | No new bare catch, exclusion or output in the service | `git grep --untracked -n -E 'except BaseException\|except:\|noqa\|pragma: no cover\|print\(\|logging' -- src/mailroom/service.py` |

The escaped pipes in the table are ordinary alternation pipes. Q6 leaves out
`except Exception`, because the listener's existing `_attempt` has one. Source review
checks that the account path has none.

## 6. Reasonable variations

- Private helpers in `service.py`, `cli.py`, `config.py` and `sender_auth.py`, under
  any names.
- The entry's `sync` as a lambda or a named module function, as long as it reads the
  sync module's attribute when it runs.
- The header selection as a dict, an `if` chain or a small function per provider, as
  long as the checks and their order stay as today.
- The account path's catch tuple built once per call or stored on the entry, as long as
  it holds the alert errors and `entry.errors` only.
- The opener mapping in `run_service` written inline or as a local dict.
- Extra behavior tests in the coder's test file.

Not variations:

- a provider branch, a provider error or an alert constant in `service.py`;
- `except Exception` in the account path;
- a sync bound at import, or `PROVIDERS` copied at import;
- a second copy of the predicate expression, the login plumbing or either validator
  rule;
- a changed health line, alert key, text, ping, order, CLI line, message or verdict;
- `service.SyncResult` or `service.alerts` removed.

## 7. Verdict

Write `docs/reviews/phase-04n-provider-registration.md`, starting `# Review: Phase 4n`,
with the exact conventions-format head and findings. Include:

- the gate and Sections output;
- coverage;
- the repeated G3 runs;
- the searches;
- the probe results;
- the spot-check results.

Classify each defect by its requirement, the observed result and the required result.
Do not repair code or tests. Run G6 after writing it.

## Handoff prompts

Only after the final planning documents and given files are committed and the coder's
checkout is clean:

> Use $phase-coder to implement only Phase 4n from
> docs/phases/phase-04n-provider-registration.md in this checkout. Read the required
> project docs and every given test. Run Start and all Acceptance commands; append
> progress. Do not read the verification guide or write a review.

In another fresh session after the coder completes:

> Use $phase-verifier to review Phase 4n against
> docs/phases/phase-04n-provider-registration.md and
> docs/verification/phase-04n-provider-registration.md. Check the committed given-file
> baseline, exact diff and untracked files. Run all gates, probes, searches and
> scratch-only spot checks; write only docs/reviews/phase-04n-provider-registration.md.
