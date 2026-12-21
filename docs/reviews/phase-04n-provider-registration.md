# Review: Phase 4n

- Verdict: PASS
- Passed: 1818
- Findings: 0
- Approved deviations: None
- For the architect: None

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none

## Detail

Judged with `git diff 67a639c HEAD`. Planning baseline is `67a639cf7b1f1d7fda8e13ebfff3580a1822d9bd`. Implementation commit is `6f87e9867542152af0ae71a34b37c31f21d241c7`. The working tree was clean before this review. The range changes only the eight Scope paths: `providers.py`, `service.py`, `cli.py`, `config.py`, `sender_auth.py`, `scripts/critical_modules.txt`, `tests/integration/test_providers_more.py`, and `docs/progress.md`. Given files, the spec, the guide, the probe, and `docs/testing.md` match the planning commit. Earlier tests, fakes, probes, and dependencies are unchanged.

The coder ran. The progress entry is `## Phase 4n: Remove copied provider wiring (2026-12-21)`, with tests `1644 -> 1818 (given 171)` and changed files `8`. The Deviations line records the specified `run_service` opener mapping, so it is not a departure.

`providers.py` registers `GMAIL` then `OUTLOOK`. Each `sync` reads `gmail_sync.sync_gmail` or `outlook_sync.sync_outlook` when it runs. `provider_for` walks the current `PROVIDERS` and uses `isinstance`. `run_round` has one `_account` path: it catches the entry's alert errors plus `entry.errors`, tracks only the matching alert on failure, and on success resolves every alert in entry order before a catch-up notice. `run_service` opens accounts in `PROVIDERS` order, then settings order. `cli.py` keeps both command names and sends both through `_login_command`. `config.py` has `_check_discord_id` and `_check_account_list`. `sender_auth.verified` selects the header, refuses a missing sender domain, then calls `domain_passes` as a module global. `_outlook_verified` is gone. The coder tests pin Outlook's two alerts through posted Discord text, a `GmailClient` subclass through `provider_for`, and the first bad Discord id through `get_settings`.

All evidence below is fresh.

G1 `.venv/bin/python scripts/check.py --first core` exit 0. The tests step is `1818 passed` in 14.55s. Sections: tooling 85 passed, 0 failed, 0 skipped; core 1733 passed, 0 failed, 0 skipped. Last lines:

```
Summary:
  lint: passed
  format: passed
  tests (core): passed
  tests: passed
  critical coverage: passed
All checks passed.
```

G2, run on that coverage data before any later test command, exit 0. `TOTAL` is 100% (607 statements, 148 branches) for `providers.py`, `service.py`, `cli.py`, `config.py`, and `sender_auth.py`.

G3 three times: each run `171 passed`. Those `--no-cov -q` runs also printed pytest `rm_rf` cleanup warnings for leftover temporary directories from other tests. G1's tests step had no warnings summary. The three G3 runs did not fail.

G4 `probe-04n.py`: registration ok; 120 seeded rounds ok; 60 login runs ok; validator table ok; 400 setting values ok; 500 sender-auth lists ok; `FAILURES 0`.

G4b `probe-01d.py`, G4c `probe-01e.py`, G4d `probe-04c.py`, G4e `probe-04f.py`, and G4f `probe-04h.py` each end `FAILURES 0`.

G5 prints `1`. G5b prints `1`. G5c prints `src/mailroom/cli.py:4`. G5d prints `src/mailroom/sender_auth.py:1`. G7 prints nothing. G8 before this review printed nothing. After this review it lists only `docs/reviews/phase-04n-provider-registration.md`.

Q1 through Q6 each exit 1 and print nothing.

Spot checks ran in a scratch copy. `mailroom.__file__` resolved inside that copy. Each row started from the original bytes, ran its deciding test with `--no-cov`, and restored the file. Original repository hashes were unchanged afterwards. Y1 through Y26 were all caught: each deciding test failed, and each restored file matched the original. The guide's Y3 and Y4 node ids use `module0` and `module1`; pytest collected `mailroom.gmail_sync` and `mailroom.outlook_sync` instead. The same tests were used.

G6 `.venv/bin/python scripts/check_reports.py --phase 4n` prints `Reports OK.`
