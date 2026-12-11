# Phase 4n: Remove copied provider wiring

## Goal

A new module, `mailroom/providers.py`, registers each mail provider the service polls
as one `Provider` entry: its name, account setting, client class, sync function,
reported errors, account alerts and catch-up key. The service polls every client
through its entry, so it has no Gmail or Outlook branch, and a third provider needs one
new entry, not another copied path.

Three smaller copies go too:

- the two login commands share one private helper;
- the three Discord-id validators become one, and so do the two account-list validators;
- Gmail and Outlook keep their own header selection, then decide with one public
  predicate, `sender_auth.domain_passes`.

Nothing the owner sees changes:

- the poll order, health lines, alert keys and text;
- the login command names, help and output;
- each setting's error message;
- every sender verdict.

This closes audit finding 4's service, CLI, settings and sender-auth copies, and finding
7's id validators.

Sections: `core`. The full check also runs `tooling`.

Follow `docs/phase-conventions.md`. N is **1644**, from the passing Phase 4m review
(`9f3e3c9`). The coder's clean start is the planning and given-file commit made after
this document.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_providers.py --ignore=tests/unit/test_cli_login.py --ignore=tests/unit/test_config_shared.py --ignore=tests/unit/test_sender_auth_shared.py`
must show `1644 passed`. Nothing needs a missing-module stub. The four new given files
import only names that exist today. `test_providers.py` reaches `mailroom.providers`
through `importlib.import_module` in a fixture, so its cases error with
`ModuleNotFoundError` on today's code.

## Facts

- **The service's copies** (`service.py`, 456 lines):
  - `run_round` picks a path with `isinstance(client, OutlookClient)`, and anything
    else goes to Gmail.
  - `_gmail_account` and `_outlook_account` are the same steps with different errors:
    1. sync;
    2. on an error, report it and maybe track an alert;
    3. on success, report `ok`, resolve the alerts, then announce a catch-up.
  - The alert helpers are `_gmail`, `_outlook` and `_outlook_token`. Each calls
    `alerts.track(store, f"<problem>:{account}", failing, wait=timedelta(0),
    raised=<text>.format(account=account), ping=True,
    resolved=<text>.format(account=account))`.

  | Provider | Alert error, in order | Problem | Raised / resolved text | Plain errors | Catch-up key |
  |---|---|---|---|---|---|
  | Gmail | `GmailAuthError` | `gmail-auth` | `ALERT_GMAIL_AUTH` / `ALERT_GMAIL_FIXED` | `GmailError`, `KeychainError` | `catch-up:{account}:{since}` |
  | Outlook | `OutlookAuthError` | `outlook-auth` | `ALERT_OUTLOOK_AUTH` / `ALERT_OUTLOOK_FIXED` | `OutlookError`, `KeychainError` | `catch-up:outlook:{account}:{since}` |
  | Outlook | `OutlookTokenUnsaved` | `outlook-token` | `ALERT_OUTLOOK_UNSAVED` / `ALERT_OUTLOOK_SAVED` | | |

  - An alert error tracks only its own problem. On success, every problem resolves, in
    table order, before the catch-up notice. `{since}` is
    `result.offline_since.isoformat()`. The text is
    `alerts.catch_up_text(account, clock.now() - since, len(result.stored), result.gap, provider)`.
  - The health part is `f"{provider} {account}"`, and its state is `str(error)` or `ok`.
    Any other exception propagates out of `run_round`.
- **`run_service`** opens every Gmail account (`open_gmail`), then every Outlook account
  (`open_outlook`), in settings order. Its keyword arguments are a test contract.
- **What tests depend on in `service.py`:**
  - Tests pass raw `GmailClient` and `OutlookClient` lists to `run_round`, and the
    given tests also pass a client of an invented class.
  - Tests patch `gmail_sync.sync_gmail` at module level.
  - `test_mail_sync.py` reads `service.SyncResult`.
  - `test_lock_waits.py` patches `service.alerts` and `service._listener_alert`.
  - No test or probe names `_gmail_account`, `_outlook_account`, `_gmail`, `_outlook`,
    `_outlook_token` or `_catch_up`.
- **`cli.py`:** `gmail_login_command` and `outlook_login_command` are copies. They
  differ only in:
  - the login module, `gmail_login` or `outlook_login`;
  - the sign-in name, `Google` or `Microsoft`;
  - the provider error class, `GmailError` or `OutlookError`.

  Each catches `(oauth.LoginError, <error>, KeychainError, ValueError)`, prints the
  error to stderr and exits 1.
- **`config.py`:**
  - `_check_discord_channel_id`, `_check_discord_owner_id` and
    `_check_discord_guild_id` are one rule with three messages: empty, or
    `_CHANNEL_ID.fullmatch`.
  - `_check_gmail_accounts` and `_check_outlook_accounts` are one rule with two
    messages.
  - `get_settings` maps the first failing field to `_FIELD_MESSAGES[field]`, so each
    message comes from that table, not from the validator's own text.
  - Tests and probes name none of these validators.
- **`sender_auth.py`:** `verified` for Gmail and `_outlook_verified` both end with the
  same expression: `_dmarc_passes(...) or (_method_passes(..., "spf", ...) and
  _method_passes(..., "dkim", ...))`. Header selection differs:
  - Gmail parses the first header and requires authserv id `mx.google.com`.
  - Outlook parses the first header's leading result and the rest, and requires a
    `compauth` result.
  - Both require a sender domain.

  13 existing tests across four files pin verdicts.
- **Probes:** `probe-01d.py`, `01e.py`, `04c.py`, `04f.py` and `04h.py` end
  `FAILURES 0` today. `probe-01c.py`, `01l.py` and `01m.py` already fail on today's
  code, so they are not gates.
- **Validated with a throwaway scratch stand-in only, never copied in:**
  - All 1644 earlier tests and the 171 given cases pass on it.
  - The given tests pass 5 of 5 runs.
  - `providers.py`, `service.py`, `cli.py`, `config.py` and `sender_auth.py` reach 100%
    line and branch coverage.
  - Every existing probe gives the same result as on today's code.

## Owner's decisions

- **2026-11-23:** the registry is a new module, `mailroom/providers.py`, holding a
  frozen `Provider` entry per provider and a `PROVIDERS` tuple. The other choice was
  private entries inside `service.py`.
- **2026-11-23:** `run_round` keeps its signature and finds each client's entry by its
  type. An unregistered client raises a constant error instead of falling through to
  Gmail. The other choice was a provider-name attribute on each client class.
- **2026-11-23:** the login commands stay two thin typer commands with their own names
  and docstrings, both calling one private helper. The other choice was generating the
  commands from the registry.
- **2026-11-23:** one phase covers the service, the CLI, the settings validators and
  the sender-auth predicate. The other choice was splitting the settings and
  sender-auth work into a later phase.

## Architect's decisions

- **Entries hold data, and the service holds the steps.** `providers.py` decides
  nothing at run time except `provider_for`. The service's one `_account`-style path
  runs every entry.
- **Each sync is looked up when it runs.** The entry's `sync` calls
  `gmail_sync.sync_gmail` or `outlook_sync.sync_outlook` through its module. Tests
  patch the module attribute, so a function bound at import would ignore the patch.
- **`provider_for` reads `PROVIDERS` when called,** so appending an entry is enough.
  The given tests and the probe register a third provider that way.
- **Alert texts are templates.** An entry keeps the `discord_layout` constant
  unformatted, and the service formats it with `account=`.
- **`run_service` keeps `open_gmail` and `open_outlook`.** It opens accounts by entry
  order and settings order, with the opener for each entry's name taken from its
  keyword arguments. A third provider adds an entry and its opener keyword, not a
  service branch.
- **The shared predicate is public.** Both providers call `domain_passes` through the
  module global, so one change or one patch reaches both.
- **The validators are found by name.** One validator, `_check_discord_id`, covers the
  three Discord ids, and one, `_check_account_list`, covers the two lists. Each raises
  `ValueError(_FIELD_MESSAGES[info.field_name])`. A given test reads Pydantic's
  validator table, so the names and field tuples are fixed.
- **`providers.py` is a critical module.** This spec adds it to `docs/testing.md`. The
  coder adds it to `scripts/critical_modules.txt`.

## Requirements

1. **`mailroom/providers.py`.** Create it with these public names:
   - `UnknownProvider(Exception)`.
   - `AccountAlert`, a frozen dataclass with these fields, in this order:
     - `problem: str`;
     - `error: type[Exception]`;
     - `raised: str`, a template with `{account}`;
     - `resolved: str`, a template with `{account}`.
   - `Provider`, a frozen dataclass with these fields, in this order:
     - `name: str`;
     - `setting: str`, the `Settings` attribute holding its accounts;
     - `client_type: type`;
     - `sync: Callable[[Any, Store], SyncResult]`;
     - `errors: tuple[type[Exception], ...]`, the errors reported with no alert;
     - `alerts: tuple[AccountAlert, ...]`;
     - `catch_up_key: str`, a template with `{account}` and `{since}`.
   - `GMAIL` and `OUTLOOK`, with exactly the values in the Facts table. Their `sync`
     reaches `gmail_sync.sync_gmail` or `outlook_sync.sync_outlook` through the module
     each time it runs.
   - `PROVIDERS: tuple[Provider, ...] = (GMAIL, OUTLOOK)`.
   - `provider_for(client: object) -> Provider`. It returns the first entry in the
     current `PROVIDERS` whose `client_type` the client is an instance of. Otherwise it
     raises `UnknownProvider(f"no provider for {type(client).__name__}")`.
2. **`run_round`.** For each client in the given order, it gets the entry from
   `providers.provider_for(client)` and runs one shared account path. With
   `part = f"{entry.name} {client.account}"`:
   1. Call `entry.sync(client, store)`.
   2. An exception that is an instance of an alert's `error` or of one of `entry.errors`
      is reported as `health.report(part, str(error))`. The first alert, in entry order,
      whose `error` matches is tracked as failing. Nothing else happens for that
      account.
   3. Any other exception propagates.
   4. On success: `health.report(part, "ok")`. Then every alert of the entry is tracked
      as not failing, in entry order. Then, when `result.kind == "catch_up"` and
      `result.offline_since` is set, call `alerts.notice` with:
      - the key `entry.catch_up_key.format(account=..., since=offline_since.isoformat())`;
      - the text `alerts.catch_up_text(account, clock.now() - offline_since,
        len(result.stored), result.gap, entry.name)`.

   Tracking an alert is `alerts.track(store, f"{alert.problem}:{account}", failing,
   wait=timedelta(0), raised=alert.raised.format(account=account), ping=True,
   resolved=alert.resolved.format(account=account))`. The rest of the round is
   unchanged: triage, tasks, posting and alerts.
3. **`run_service`.** Keep its signature and checks. Open clients for each entry in
   `providers.PROVIDERS`, in order, and for each account in
   `getattr(settings, entry.setting)`, in order. The opener is `open_gmail` for
   `gmail` and `open_outlook` for `outlook`. The `_ACCOUNTS` text is unchanged.
4. **No provider branch in `service.py`.** It names no `gmail_sync`, `outlook_sync`,
   provider error class or `ALERT_GMAIL_*`/`ALERT_OUTLOOK_*` constant. It tests no
   concrete client type. Remove `_gmail_account`, `_outlook_account`, `_gmail`,
   `_outlook`, `_outlook_token` and `_catch_up`. Keep `service.SyncResult` and
   `service.alerts` as imported names: tests read them. A type annotation keeps
   `SyncResult` used.
5. **`cli.py`.** Both commands keep their names, parameters and docstrings. Each makes
   one call to `_login_command(account, new_client, *, flow, sign_in, error)`:
   - `gmail_login_command` passes `flow=gmail_login`, `sign_in="Google"` and
     `error=GmailError`;
   - `outlook_login_command` passes `flow=outlook_login`, `sign_in="Microsoft"` and
     `error=OutlookError`.

   The helper does what each command does today, through `flow.new_http()` and
   `flow.login(...)`:
   - it prints `Opening {sign_in} sign-in. If no browser opens, visit:`, then the
     address, before opening the browser;
   - it prompts with hidden input;
   - it passes `new_client` through;
   - it reports exactly `(oauth.LoginError, error, KeychainError, ValueError)` to
     stderr and exits 1;
   - on success it prints `Signed in: {account} ({signed_in})`.

   The other provider's error is not caught.
6. **`config.py`.**
   - Replace the three Discord-id validators with one,
     `_check_discord_id(cls, value: str, info: ValidationInfo) -> str`, for
     `("discord_channel_id", "discord_owner_id", "discord_guild_id")` in the default
     `after` mode.
   - Replace the two account validators with one, `_check_account_list(cls, value:
     object, info: ValidationInfo) -> tuple[str, ...]`, for
     `("gmail_accounts", "outlook_accounts")` with `mode="before"`.
   - Each raises `ValueError(_FIELD_MESSAGES[info.field_name])` and keeps today's rule
     exactly. No other validator names any of these five fields.
   - Every message constant, `_FIELD_MESSAGES`, the field order and `get_settings` stay
     the same.
7. **`sender_auth.py`.**
   - Add `domain_passes(results: tuple[AuthResult, ...], domain: str) -> bool`. It
     returns `_dmarc_passes(results, domain) or (_method_passes(results, "spf",
     "smtp.mailfrom", domain) and _method_passes(results, "dkim", "header.d", domain))`.
   - `verified(record)` returns `False` for:
     - a provider with no selection;
     - no header;
     - no sender domain;
     - a header its provider's selection refuses: Gmail's authserv id, or Outlook's
       leading result and `compauth`, both exactly as today.
   - Otherwise it returns `domain_passes(results, domain)`, called through the module
     global, after the selection.
   - The predicate expression appears once. Remove `_outlook_verified`.
   - `AUTHSERV_IDS`, `AuthResult` and `parse_results` stay the same.
8. **Compatibility.** Existing tests and probes keep passing unchanged. These stay the
   same:
   - every health line, alert key, text and ping;
   - the poll and open order;
   - the CLI output;
   - each setting's message;
   - every verdict.
9. **Critical module.** Add `providers.py` to `scripts/critical_modules.txt`, after
   `token_http.py`. The `docs/testing.md` line comes with this spec.
10. **Progress entry** for `## Phase 4n: Remove copied provider wiring (YYYY-MM-DD)` at
    the end of `docs/progress.md`, with actual counts.

## Given files

Committed with the finalized spec before coding. The coder never changes them.

| File | What it is |
|---|---|
| `tests/integration/test_providers.py` | 14 cases. The registry: `PROVIDERS`, both entries' fields, `provider_for` for each real client, an unregistered client refused by type name (also from `run_round`), and each entry's sync reaching a patched module function. `run_service` opens and polls `work,personal` Gmail accounts, then Outlook. A third provider registered only by appending an entry (two alerts, one listed error) is polled beside Gmail. The round reports a listed failure and still polls the next account. An unlisted error propagates. An alert error pings with its account and its fix is announced. One alert's error leaves the other open until a success resolves both, in order. A catch-up uses the entry's key and display name |
| `tests/unit/test_cli_login.py` | 15 cases. Both commands call `_login_command` with their flow, sign-in name and error. Through patched `login` and `new_http`, each command prints its sign-in line, the address and `Signed in`, hides the typed secret and passes `--new-client`. It reports four error kinds with exit 1, lets the other provider's error raise, and keeps its help text |
| `tests/unit/test_config_shared.py` | 43 cases. Pydantic's validator table names `_check_discord_id` for the three ids (`after`) and `_check_account_list` for the two lists (`before`), and no other validator for them. Five bad ids per field get that field's message, and empty, 17-digit and 20-digit ids are kept. Four bad lists per field get that field's message, and three good ones are read in order |
| `tests/unit/test_sender_auth_shared.py` | 99 cases. Ten `domain_passes` cases, including a DMARC domain in another case, an exact DMARC domain, SPF/DKIM subdomains, `header.i`, and a lookalike domain. 80 combinations of SPF, DKIM and DMARC parts give Gmail and Outlook the predicate's verdict. A patched predicate decides both providers, with the results each one selected. Eight forged or misplaced headers never reach the predicate: a wrong server, no header, Gmail's header second, no sender domain, no `compauth`, Outlook's header second, a server name first, and an unregistered provider |
| `docs/verification/probe-04n.py` | It checks the registry, and with `ast` that `service.py` names no provider-specific error, sync module or alert text and has no concrete client `isinstance`. 120 seeded round scripts over Gmail, Outlook and an appended third provider, in seeded poll orders, are predicted by the probe's own table and alert model, down to every health line and queued alert. 60 seeded login runs predict exit codes, sign-in lines and reported or raised errors. It checks both validator groups, then 400 seeded setting values against its own rule. 500 seeded result lists give both providers the verdict of its own DMARC-or-SPF-and-DKIM model, and five forged or misplaced variants of each fail |

Given test count: **171** new cases, so the minimum final suite is **1815**.

## Tests to write

Add behavior tests in `tests/integration/test_providers_more.py`. `providers.py`,
`service.py`, `cli.py`, `config.py` and `sender_auth.py` are critical: cover every line
and branch. Add tests for behavior the given and existing tests leave unpinned, at
least:

- A real Outlook account through `run_round`:
  1. an `OutlookTokenUnsaved` round pings with `ALERT_OUTLOOK_UNSAVED`;
  2. a following `OutlookAuthError` round pings with `ALERT_OUTLOOK_AUTH` and does not
     resolve the token alert;
  3. a successful round then posts `ALERT_OUTLOOK_FIXED` and then
     `ALERT_OUTLOOK_SAVED`, in that order.

  Patch `outlook_sync.sync_outlook` to raise the real errors.
- `provider_for` given an instance of a subclass of `GmailClient` returns `GMAIL`.
- When both `MAILROOM_DISCORD_CHANNEL_ID` and `MAILROOM_DISCORD_GUILD_ID` are bad,
  `get_settings` reports the channel's message: the first field in declaration order.

Assert through health lines, posted Discord content and raised messages, not private
helpers.

Use synthetic data. Do not edit given or earlier tests.

## Scope

| Path | Change |
|---|---|
| `src/mailroom/providers.py` | New: `UnknownProvider`, `AccountAlert`, `Provider`, `GMAIL`, `OUTLOOK`, `PROVIDERS`, `provider_for` |
| `src/mailroom/service.py` | One account path through the registry; registry-ordered opening; the copied account and alert helpers removed |
| `src/mailroom/cli.py` | `_login_command`; both commands call it |
| `src/mailroom/config.py` | `_check_discord_id` and `_check_account_list` replace five validators |
| `src/mailroom/sender_auth.py` | `domain_passes`; per-provider selection; `_outlook_verified` removed |
| `scripts/critical_modules.txt` | Add `providers.py` |
| `tests/integration/test_providers_more.py` | New coder-written behavior tests |
| `docs/progress.md` | Append the Phase 4n entry |

New tests fall in `core`, so `tests/sections.toml` stays unchanged.

## Out of scope

- Yahoo, any new provider, setting, command or alert.
- Renaming or moving the login modules, the sync modules, the clients or their errors.
- Changing `run_service`'s keyword arguments, health text, alert keys or texts,
  `catch_up_text`, `PROVIDER_NAMES`, or how alerts are posted.
- Generating CLI commands from the registry.
- Other settings validators: data folder, URLs, time zone and poll seconds.
- Sharing text rules or card envelopes (4o), and Discord dispatch (4p).
- Adding `oauth.py` and `mail_sync.py` to `scripts/critical_modules.txt`. That gap is
  known and is left to a later documentation task.
- Changes to fakes, given files, earlier tests, earlier probes, dependencies or design
  documents. The `docs/testing.md` line comes with this spec.

## Rules that bite

All checks are synthetic and offline, against FakeGmail, FakeGraph, FakeDiscord and
scripted functions. Never touch real mail, Google, Microsoft, Discord, the Keychain or
the data folder.

- **Look the sync up at call time.** `sync=gmail_sync.sync_gmail` binds the function
  at import, so a test's `monkeypatch.setattr(gmail_sync, "sync_gmail", ...)` is
  ignored. Write a small function or lambda that reads the module attribute. Never use
  `from mailroom.gmail_sync import sync_gmail`.
- **Read `PROVIDERS` at call time** in `provider_for` and `run_service`. A copy taken
  at import hides an appended entry.
- **Catch only the entry's errors.** Build the tuple from the alerts' errors plus
  `entry.errors`. `except Exception` would swallow a programming error that tests
  expect to propagate. An empty tuple is fine to `except`.
- **Track only the matching alert on failure**, and every alert on success, in entry
  order. Outlook's sign-in error must not resolve the unsaved-token alert.
- **Gmail's catch-up key has no provider in it.** Changing it re-announces old
  catch-ups. Keep each entry's template.
- **Keep `service.SyncResult` and `service.alerts`.** Tests import or patch them.
  Ruff flags an unused import, so use `SyncResult` in an annotation; do not add `noqa`.
- **`get_settings` chooses the message.** A shared validator's own text never reaches
  the owner, but use `_FIELD_MESSAGES[info.field_name]` anyway, so a direct
  `Settings(...)` error names the right field.
- **Call `domain_passes` through the module global.** A local alias, a default
  argument or a closure captured at import ignores a patch, and the given tests patch
  it.
- **Keep each selection's checks before the predicate.** Gmail's authserv id, Outlook's
  leading result and `compauth`, and the sender domain must refuse before
  `domain_passes` is called.

## Acceptance

Run from the repository root, in order. The coverage row reads the data the check left;
the given-only run has `--no-cov` and does not overwrite it.

| Command | Must show |
|---|---|
| `.venv/bin/python scripts/check.py --first core` | The last line is `All checks passed.`. The tests (core) passed: at least 1815 passed; 0 failed, skipped or xfailed; no warnings. Every Sections row has 0 failed |
| `.venv/bin/python -m coverage report --include='src/mailroom/providers.py,src/mailroom/service.py,src/mailroom/cli.py,src/mailroom/config.py,src/mailroom/sender_auth.py' --fail-under=100` | exit 0; TOTAL 100% |
| `.venv/bin/python -m pytest tests/integration/test_providers.py tests/unit/test_cli_login.py tests/unit/test_config_shared.py tests/unit/test_sender_auth_shared.py --no-cov -q` | 171 passed |
| `.venv/bin/python docs/verification/probe-04n.py` | each check line ends ok; final FAILURES 0 |
| `.venv/bin/python docs/verification/probe-01d.py` | final FAILURES 0 |
| `.venv/bin/python docs/verification/probe-01e.py` | final FAILURES 0 |
| `.venv/bin/python docs/verification/probe-04c.py` | final FAILURES 0 |
| `.venv/bin/python docs/verification/probe-04f.py` | final FAILURES 0 |
| `.venv/bin/python docs/verification/probe-04h.py` | final FAILURES 0 |
| `git grep -c -E 'new_http\(\)\|webbrowser\.open\(\|hide_input=True\|sign-in\. If no browser' -- src/mailroom/cli.py` | `src/mailroom/cli.py:4` |
| `git grep -c -F '"spf", "smtp.mailfrom"' -- src/mailroom/sender_auth.py` | `src/mailroom/sender_auth.py:1` |
| `grep -c '^providers.py$' scripts/critical_modules.txt` | 1 |
| `grep -c '^## Phase 4n: ' docs/progress.md` | 1 |
| `.venv/bin/python scripts/check_reports.py --phase 4n` | Reports OK. |
| `git diff HEAD --stat -- docs/phases/phase-04n-provider-registration.md docs/verification/phase-04n-provider-registration.md tests/integration/test_providers.py tests/unit/test_cli_login.py tests/unit/test_config_shared.py tests/unit/test_sender_auth_shared.py docs/verification/probe-04n.py docs/testing.md` | no output |
| `git status --short --untracked-files=all` | only Scope paths; a verifier may also write its named review |

The two `git grep -c` rows count one copy each: the shared login lines, and the shared
predicate's SPF call. The `\|` in the first row is written that way only for this table.
In the shell it is `|`.

### Searches

Each prints nothing. A git grep exit of 1 means no matches, and an exit above 1 is an
error.

```zsh
git grep --untracked -n -E 'gmail_sync|outlook_sync|GmailAuthError|GmailError|OutlookAuthError|OutlookError|OutlookTokenUnsaved|ALERT_GMAIL|ALERT_OUTLOOK|isinstance\(client|_gmail_account|_outlook_account|_outlook_token|"(gmail|outlook)-(auth|token)' -- src/mailroom/service.py
git grep --untracked -n -E 'sync_gmail|sync_outlook' -- src/mailroom ':!src/mailroom/gmail_sync.py' ':!src/mailroom/outlook_sync.py' ':!src/mailroom/providers.py'
git grep --untracked -n -E 'from mailroom\.(gmail|outlook)_sync import|except|print\(|logging|noqa|pragma: no cover|datetime\.now|from mailroom\.(clock|ids) import' -- src/mailroom/providers.py
git grep --untracked -n -E '_check_(gmail|outlook)_accounts|_check_discord_(channel|owner|guild)_id|raise ValueError\((GMAIL|OUTLOOK)_ACCOUNTS_MESSAGE|raise ValueError\(DISCORD_' -- src/mailroom/config.py
git grep --untracked -n -E '_outlook_verified|except (Exception|BaseException)[ :]|except:|noqa|pragma: no cover' -- src/mailroom/sender_auth.py src/mailroom/cli.py src/mailroom/config.py
git grep --untracked -n -E 'except BaseException|except:|noqa|pragma: no cover|print\(|logging' -- src/mailroom/service.py
```

## Architect validation and handoff

No feature implementation was built. The given tests collect on predecessor imports.
On today's code, 118 contract cases fail or error and the 53 behavior guards pass:

- 13 of the 14 `test_providers.py` cases error with
  `ModuleNotFoundError: mailroom.providers`; the `run_service` order test already
  passes;
- `_login_command`, the two validator names and `domain_passes` do not exist.

The guards pin behavior that must not change.

A throwaway scratch stand-in did the following. It was about 250 changed lines,
including a 69-line `providers.py`, and was deleted with the scratch clone. It is not a
reference for the coder.

- It passed the given tests 5 of 5 runs, and all 1644 earlier tests.
- It left the five modules at 100% line and branch coverage.
- Every existing probe gave the same result on it as on today's code.
- 23 of 23 mutations of it were caught by a given test:
  - the registry: a fallthrough to Gmail, a fixed tuple, a sync bound at import, a
    provider in Gmail's catch-up key, swapped Outlook alerts, and a dropped
    `KeychainError`;
  - the shared path: the wrong alert opened, only the first resolved, every part
    labelled `gmail`, listed errors not caught, and the display name dropped;
  - reversed opening;
  - the CLI: both providers' errors caught, `Google` for Outlook, and `--new-client`
    dropped;
  - the validators: the guild id unchecked, and repeated account names allowed;
  - sender auth: Gmail's server name ignored, `compauth` not required, the last header
    read, DMARC `and` instead of `or`, and Outlook given Gmail's selection.

The first run missed reversed opening: no given or existing test checked
`run_service`'s order. The given `run_service` order test was added for it.

The probe results:

- On predecessor code it ends FAILURES 4. Its login and settings-value checks already
  pass there, as they should: they check behavior that must not change.
- On the stand-in it ends FAILURES 0.
- It catches 22 of the 23 mutations. The test alone catches reversed opening.

The searches print nothing on the stand-in, and each catches a planted line. On
predecessor code, searches 1, 2, 4 and 5 print the old copies, and the two count rows
give 8 and 2. Start shows 1644 passed.
The given files are linted and formatted.

Before coder use, commit the finalized planning docs and given artifacts, including the
roadmap, decisions, history and `docs/testing.md` updates, and require a clean checkout.
