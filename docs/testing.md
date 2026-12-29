# Testing strategy

Applies to every phase. Phase specs list the specific tests; this file sets the rules and the layers.

## Layers

| Layer | Location | What it covers | Runs |
|---|---|---|---|
| Unit | `tests/unit/` | Pure functions and single modules: settings, the keychain reader, parsing, rules, ranking, validation | Every run; fast |
| Integration | `tests/integration/` | Modules together: an adapter against a fake provider, triage with a fake model, the database in a temporary folder | Every run |
| End-to-end | `tests/e2e/` | Commands through Typer's `CliRunner`; an email from fetch to Discord prompt to approved task, with every outside system faked | Every run |
| Evaluation | by hand (a later phase) | Extractor accuracy against the real local model on synthetic emails | By hand, never in `scripts/check.py` |

## Rules

1. **Synthetic data only** (`AGENTS.md` rule 2). Test emails are invented, never copied from a mailbox.
2. **No network.** `tests/conftest.py` blocks every connection and name lookup that is not to 127.0.0.1, ::1, localhost or a Unix socket. A test that needs an HTTP answer starts its own server on 127.0.0.1.
3. **No real Keychain.** `tests/conftest.py` replaces the keyring backend with one that fails on every call, so a test that forgets the fake fails instead of reading a real secret. A test that needs secrets takes the `fake_keychain` fixture (`tests/fakes/keychain.py`) and fills `fake_keychain.secrets`.
4. **No real mail provider, model, Discord or tasks app.** Each gets a fake in the `tests/fakes/` package in the phase that first needs it, one module per outside system and one per mail provider, checked against the real system's documented request and response shapes. Behaviour that depends on the real model is measured by the evaluation, not asserted in tests.
5. **Deterministic**: no dependence on today's date, the machine's time zone, dict or file-system order, or randomness. Time comes from replacing `mailroom.clock.now`, ids from replacing `mailroom.ids.new_id` (`tests/support.py` has `fixed_times` and `fixed_ids`).
6. **Isolated settings.** `tests/conftest.py` removes every `MAILROOM_*` variable from the environment, sets `HOME` to a fresh temporary folder, and sets `MAILROOM_DATA_DIR` to another, for each test. A phase that adds a setting adds nothing here: the prefix covers it.
7. **Every bug fix adds a test** that fails before the fix.
8. **Coverage**: branch coverage on every run, overall at least 90%. Every line and branch of each critical module is covered; `scripts/check.py` checks it.
9. **Expected values are literal**: whole lines, whole messages and whole rows written out, never built by the code under test or by `str.format`.
10. Tests for a module live in the matching layer folder, named `test_<module>.py`; a file that covers one behaviour rather than one module is named for that behaviour, never `_more`. Shared helpers live in `tests/support.py`; fakes live in the `tests/fakes/` package, whose `__init__.py` re-exports every fake and which imports nothing from `mailroom`.

## Critical modules

A bug here lets the service leak a secret or email text, act without approval, or accept output it should refuse, so every line and branch must be covered. The list lives in `scripts/critical_modules.txt` (paths relative to `src/mailroom/`), which `scripts/check.py` reads; a phase that adds a critical module adds it there and here.

- `reports.py` (progress entries and reviews; Phase 0)
- `config.py` (where the data folder is, and that it is private; Phase 0)
- `keychain.py` (secrets read only by name, and never echoed; Phase 0)
- `mime.py` (untrusted email text cleaned, limited, and never a crash; Phase 1a)
- `store/` (deduplication, email text cleared from the file after 24 hours, and every write committed or rolled back as a whole; Phase 1a, a package from Phase 2a)
- `gmail.py` (read-only Gmail calls, secrets never echoed; Phase 1b)
- `outlook.py` (read-only Graph calls, the rotated refresh token kept, the token sent only to Graph; Phase 4a)
- `token_http.py` (the cached access token, one retry after a 401, a token sent only inside the provider's API, and errors that echo nothing; Phase 4m)
- `providers.py` (each provider's polling, errors and alerts in one entry; Phase 4n)
- `gmail_sync.py` (what reaches the database: inbox only, once each, nothing lost on a failure; Phase 1c)
- `mail_sync.py` (every provider's sync round: the first-run and catch-up windows, a stored message never fetched again, the bookmark saved only after a completed round; Phase 4l)
- `gmail_login.py` (read-only scope only, secrets never shown, nothing stored on a failed sign-in; Phase 1d)
- `oauth.py` (the sign-in callback's state and timeout, PKCE, and one constant error for any bad token reply; Phase 4k)
- `sender_auth.py` and `rules.py` (who is verified and trusted, and what is dropped; Phase 1e)
- `extractor.py` (what model output is accepted; Phase 1f)
- `triage.py` (what reaches you, and in what order; Phase 1g)
- `deadlines.py` (which emails count as clearly dated, so skip a checkpoint; Phase 2b)
- `store/approvals.py` (a checkpoint 2 decision is recorded only after Yes, once; Phase 2d)
- `store/tasks.py` and `tasks_app.py` (only approved tasks are sent, once each, with no email text; Phase 2f)
- `checkpoint.py` and `discord_post.py` (what email text Discord shows; each email posted once, never lost; Phase 1h)
- `interactions.py` (who can answer, what is recorded, what text goes back to Discord; Phase 1i)
- `gateway.py` (the bot token, where the Gateway connects, and that a fatal close stops; Phase 1j)
- `commands.py` (who is trusted or muted, and what goes back to Discord; Phase 1k)
- `service.py` (nothing lost when a part fails, nothing private in the log; Phase 1l)
- `alerts.py` (what is announced, once, without email text; Phase 1m)
- `safe_text.py` (the fenced-code-block renderer and the Unicode plain-text check that model
  output and owner-typed titles are validated against; Phase 4o)
- `interaction_routing.py` (the owner, channel, shape and registration gate, and the HTTP
  callback; Phase 4p)
- `interaction_first.py` (the checkpoint 1 answers; Phase 4p, 4q)
- `interaction_forms.py` (the title and task forms, submitted-form validation, and the
  write-or-already-answered/update-card tail; Phase 4q)
- `interaction_second.py` (the checkpoint 2 decisions, the combined card and the follow-up card's
  link; Phase 4q)
- `send_loop.py` (the shared queued-delivery driver: iteration, the status/id branches and the
  counts every destination reports; Phase 4r)
- `imap.py` (the read-only IMAP seam: EXAMINE not SELECT, BODY.PEEK not BODY, no write command
  reachable, the library's body-logging channel silenced, and errors that echo no server text;
  Phase 5a)
- `yahoo.py` (the Yahoo mailbox: the app password read by name and never echoed, the inbox as the
  only folder opened, and every mailbox failure as constant text; Phase 5b)
- `yahoo_sync.py` (what reaches the database from Yahoo: the id that survives a UIDVALIDITY change,
  the thread from References, inbox only, once each, and the bookmark saved only after a completed
  round; Phase 5c)

## Commands

```zsh
.venv/bin/python scripts/check.py                   # lint, format, tests with coverage, critical coverage
.venv/bin/python scripts/check.py --first core      # the core section first; the full check only once it passes
.venv/bin/python scripts/check.py --section tooling # one section alone, no coverage (names in tests/sections.toml)
.venv/bin/python scripts/check.py --section e2e     # one section alone, no coverage (names in tests/sections.toml)
.venv/bin/python scripts/check.py --first tooling --quiet # same full gates; compact output and full temporary logs
.venv/bin/python -m pytest                          # the tests alone, with coverage
```

A new test file belongs in the section of the code it tests: add a pattern to `tests/sections.toml` when `core` would take it otherwise.

The sections are `tooling`, `e2e` and `core`; the first pattern that matches a file wins, and `core` takes everything the others leave.
