# Phase 5d: Yahoo login

Spec for `docs/roadmap.md:63`, the stage 5 sub-phase "**5d** `mailroom yahoo-login`: the app password
verified once and stored in the Keychain, with no OAuth". Written after the owner answered six
clarifying questions with `1a 2a 3a 4a 5a 6a`; every answer is recorded in §3 as D1 to D12.

5a (`e5388f4`) gave the read-only IMAP seam, 5b (`f7b16e8`) the Yahoo client, and 5c the sync
adapter. This phase adds the one-time sign-in those three assume already happened: **one new
production file**, `src/mailroom/yahoo_login.py`, plus a **new CLI command** in `src/mailroom/cli.py`.
It adds no settings, no provider registration, no opener, no schema change, no migration and no
dependency, and it needs **no network and no install**.

**`AGENTS.md` applies in full. Four rules decide this phase's shape:**

- **Secrets come only from the Keychain.** The command is the first writer of
  `yahoo.<account>.address` and `yahoo.<account>.app-password`, the two items 5b's `open_yahoo`
  already reads (`yahoo.py:116-117`). The password is typed hidden, held only long enough to sign
  in and store, and never printed, logged or put in an error.
- **Read-only.** Verification is one `LOGIN` through 5a's `open_connection` and one `EXAMINE` of
  `INBOX`. No `SELECT`, no fetch, no write command.
- **No OAuth.** Yahoo has no modern mail API. This command does not open a browser, start a
  loopback listener, or import `mailroom.oauth`.
- **Error messages are constant text plus identifiers.** A refusal never repeats the typed address
  or password. A non-ASCII password is refused **before** IMAP sees it, because `imaplib` encodes
  the password as ASCII and `UnicodeEncodeError` is a `ValueError` whose text names the offending
  character (`imap.py:175`; existing login commands print `ValueError`, `cli.py:68-69`).

## 1. Goal

After 5c the Yahoo adapter can sync, but nothing can put a Yahoo address or app password into the
Keychain. `open_yahoo` reads both items and raises `YahooAuthError` (`"yahoo sign-in needed:
{account}"`) when either is missing (`yahoo.py:113-119`). Gmail and Outlook already have
`gmail-login` and `outlook-login`; Yahoo has no equivalent.

This phase writes that command. `mailroom yahoo-login <account>` asks for the mailbox address and
the app password, checks them with one IMAP sign-in and one inbox `EXAMINE`, then stores both
items. Success prints `Signed in: {account} ({address})`, matching the other two login commands
(`cli.py:71`). Failure prints constant text and exits 1. Nothing is stored unless the check
succeeds.

The check cannot go through `open_yahoo`: that function always reads the Keychain first, so it
cannot test a password that is not stored yet. `yahoo_login.py` therefore calls
`imap.open_connection` with the typed address and password, then `examine_inbox`, then `close`.
`yahoo.py` and `imap.py` stay unchanged.

## 2. Out of scope

- **Service wiring.** No `yahoo_accounts` setting, no `providers.py` entry, no `service.py` opener,
  no alert text, no card footer. 5e.
- **Any change to `src/mailroom/yahoo.py` or `src/mailroom/imap.py`.** Not one line. In particular
  `open_yahoo` is not given a "try this password" path, and `open_connection` is not taught to
  catch `UnicodeEncodeError`.
- **Any change to `keychain.py`.** No delete, no rollback. A failed second write is repaired by
  re-running the command (D4).
- **OAuth, a browser, `--new-client`, or reuse of `_login_command`.** That helper is built around
  an HTTP client, a browser and `--new-client` (`cli.py:46-71`). Yahoo needs its own command body.
- **Reading existing Keychain items.** Every run asks for both values and replaces both (D1).
- **Retrying a failed sign-in or a failed `EXAMINE`.** One attempt each (D3).
- **The Yahoo accounts setting and all service wiring.** 5e.
- **Any change to an existing test other than** `tests/e2e/test_cli_entry_points.py` as D5 names.
  `tests/unit/test_cli_login.py`, `tests/integration/test_yahoo.py`, `tests/integration/test_gmail_login.py`
  and every 5a/5b/5c test are untouched.
- **A new dependency or any install step.** None.
- **Connecting to Yahoo, reading the real Keychain, or using a real mailbox.** Tests fake both.

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | How is the address entered? | `mailroom yahoo-login <account>`, then a visible `Yahoo address` prompt and a hidden `Yahoo app password` prompt. Every run asks for both and replaces both. No `--new-client`. The address stays out of shell history. (Q1 A) |
| D2 | Clean and check typed values? | Yes. Strip all whitespace from the password (`"".join(raw.split())`), trim the address (`raw.strip()`), refuse an empty or non-ASCII password, and refuse an address that is not plain ASCII `name@domain` as §5 defines. Refusals use the fixed texts in §5 and never repeat the input. This closes the `UnicodeEncodeError` leak. (Q2 A) |
| D3 | Where does the check live, and what do failures say? | New `src/mailroom/yahoo_login.py`. Log in, one `EXAMINE`, close, then store. No retries. `yahoo.py` and `imap.py` stay unchanged. Messages: `yahoo sign-in failed: {account}`, `yahoo unavailable: {account} (connect)`, `yahoo unavailable: {account} (inbox)`. The existing `yahoo sign-in needed` text is for a missing stored secret, not for a password the owner just typed. (Q3 A) |
| D4 | Check passes, second Keychain write fails? | Write address, then password. If either write fails, show the Keychain error (`keychain unavailable: {name}`), exit 1, and re-run. No rollback. "Store nothing" still holds for every failed check. (Q4 A) |
| D5 | Existing test edit? | Yes. `tests/e2e/test_cli_entry_points.py`: add `yahoo-login` to the inventory, rename `test_the_registered_commands_are_the_expected_five` to `test_the_registered_commands_are_the_expected_six`, and add one new `yahoo-login` case. No other existing test changes. (Q5 A) |
| D6 | Docs beyond the roadmap row? | Yes, limited to a Yahoo sign-in recipe in `docs/ingestion.md`, the two Keychain item names in `docs/security-and-privacy.md`, and `yahoo_login.py` in `scripts/critical_modules.txt` and `docs/testing.md`. `docs/roadmap.md` and `docs/progress.md` get their usual updates. (Q6 A) |
| D7 | Invalid account name? | Refused before any prompt, with `ValueError("invalid account name")` against `record.ACCOUNT_PATTERN`, the same check `yahoo.py:63-65` already uses. Default; the owner did not object. |
| D8 | Success text? | `Signed in: {account} ({address})`, the cleaned address. Default; the owner did not object. |
| D9 | No-OAuth test target? | `yahoo_login.py`, not `cli.py`. `cli.py:10` already imports `oauth` for the other two commands. Default; the owner did not object. |
| D10 | Dependencies? | None. Default; the owner did not object. |
| D11 | Address rule, filled here | The owner said "plain ASCII `name@domain`" and did not give a regex. After trim: non-empty, `isascii()`, `isprintable()`, exactly one `@`, non-empty local part, non-empty domain, domain contains `.`, domain does not start or end with `.`, domain does not contain `..`. `+` in the local part is allowed. The address is **not** lowercased. |
| D12 | Error types | `ImapAuthError` becomes a new `YahooLoginError` whose text is `yahoo sign-in failed: {account}`. Connect and inbox failures reuse `yahoo.YahooUnavailable`, whose text already matches D3 (`yahoo.py:32-34`). `YahooAuthError` is not raised by this phase. |

## 4. Files

### Create

| Path | Contents |
| --- | --- |
| `src/mailroom/yahoo_login.py` | The whole phase's new production code: labels, refusal texts, `YahooLoginError`, `clean_address`, `clean_password`, and `login`. §5 gives every signature. |
| `tests/unit/test_yahoo_login.py` | `clean_address` and `clean_password` as pure functions: 5 functions, 18 collected cases (§7.1). |
| `tests/integration/test_yahoo_login.py` | `login` against `FakeImap` and `FakeKeychain`, the CLI command, and the no-OAuth subprocess: 19 functions, 22 collected cases (§7.2). |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/cli.py` | Import `yahoo` and `yahoo_login`. Add `yahoo_login_command`. Do **not** route it through `_login_command`. §5 gives the command body. |
| `tests/e2e/test_cli_entry_points.py` | Rename the inventory test to `test_the_registered_commands_are_the_expected_six`, add `"yahoo-login"` to the expected set, and add `test_yahoo_login_signs_in_through_the_cli` (§7.3). No other change in this file. |
| `scripts/critical_modules.txt` | `yahoo_login.py` appended after `yahoo_sync.py` (currently the last line). |
| `docs/testing.md` | One bullet added to the critical-modules list, after `yahoo_sync.py`'s (§5 gives the text). |
| `docs/ingestion.md` | One **Login** bullet added to the Yahoo section (§5 gives the text). |
| `docs/security-and-privacy.md` | The two Keychain item names added (§5 gives the text). |
| `docs/progress.md` | The Phase 5d entry appended (§5). |
| `docs/roadmap.md` | **Only** the `5d` bullet's trailing `Planned.` → `Implemented.` (`:63`). The status line (`:5`), the build-order line (`:11`) and every other bullet stay byte-identical. The PASS commit moves `5d` to `Done.` and advances `:5`. |

Eleven paths. **Not modified, and checked:** `src/mailroom/yahoo.py`, `src/mailroom/imap.py`,
`src/mailroom/keychain.py`, `src/mailroom/yahoo_sync.py`, `config.py`, `providers.py`, `service.py`,
`pyproject.toml`, `tests/fakes/yahoo.py`, `tests/fakes/keychain.py`, `tests/conftest.py`,
`tests/sections.toml` (the two new test files match `core`'s catch-all; the e2e file already
matches `e2e`), `tests/unit/test_cli_login.py`, and every existing test other than
`tests/e2e/test_cli_entry_points.py`.

## 5. Interfaces

### `src/mailroom/yahoo_login.py`

```python
"""Yahoo sign-in: the address and app password, checked once over IMAP, then stored."""

from collections.abc import Callable

ADDRESS_LABEL = "Yahoo address"
PASSWORD_LABEL = "Yahoo app password"
ADDRESS_MESSAGE = "invalid Yahoo address"
PASSWORD_MESSAGE = "invalid Yahoo app password"
ACCOUNT_MESSAGE = "invalid account name"
SIGN_IN_FAILED = "yahoo sign-in failed"


class YahooLoginError(Exception):
    def __init__(self, account: str) -> None: ...


def clean_address(raw: str) -> str: ...
def clean_password(raw: str) -> str: ...
def login(
    account: str,
    *,
    ask: Callable[[str], str],
    ask_secret: Callable[[str], str],
) -> str: ...
```

`YahooLoginError.__init__` calls `super().__init__(f"{SIGN_IN_FAILED}: {account}")`.

Imports: `collections.abc`, `re`, and from mailroom only `imap`, `keychain`, `yahoo` (for `HOST`,
`YahooUnavailable`) and `record` (for `ACCOUNT_PATTERN`). **No `oauth`, `httpx`, `webbrowser`,
`gmail_login`, `outlook_login`, `gmail`, `outlook`, `config`, `providers` or `service` import.**

**`clean_address(raw)`.** `address = raw.strip()`. Refuse with `ValueError(ADDRESS_MESSAGE)` unless
all of the following hold:

1. `address` is non-empty
2. `address.isascii()`
3. `address.isprintable()`
4. `address.count("@") == 1`
5. local part and domain, split on that `@`, are both non-empty
6. the domain contains `.`
7. the domain does not start with `.`, does not end with `.`, and does not contain `..`

Otherwise return `address` unchanged. Do not lowercase. Do not strip internal characters.

**`clean_password(raw)`.** `password = "".join(raw.split())`. Refuse with
`ValueError(PASSWORD_MESSAGE)` when `password` is empty or `not password.isascii()`. Otherwise
return `password`. Do not require a length. Do not require letters only.

**`login(account, *, ask, ask_secret)`.** Returns the cleaned address.

1. If `re.fullmatch(ACCOUNT_PATTERN, account)` is `None`, raise `ValueError(ACCOUNT_MESSAGE)`.
   Do not call `ask` or `ask_secret`. Do not touch the Keychain or IMAP.
2. `raw_address = ask(ADDRESS_LABEL)` then `raw_password = ask_secret(PASSWORD_LABEL)`. Always
   both, even when Keychain items already exist. Never call `keychain.get_secret`.
3. `address = clean_address(raw_address)` then `password = clean_password(raw_password)`. A
   refusal here stores nothing and opens no connection.
4. `connection = imap.open_connection(account, yahoo.HOST, address, password)` with no keyword
   arguments. Map `imap.ImapAuthError` to `YahooLoginError(account)` and `imap.ImapError` to
   `yahoo.YahooUnavailable(account, "connect")`. Every raise ends `from None`. Do not retry.
5. In a `try` / `finally` that always calls `connection.close()`: `connection.examine_inbox()`.
   Map `imap.ImapError` to `yahoo.YahooUnavailable(account, "inbox")` `from None`. Ignore the
   returned `InboxState`. Do not search, fetch or peek.
6. Only after the `try` / `finally` completes without error:
   `keychain.set_secret(f"yahoo.{account}.address", address)` then
   `keychain.set_secret(f"yahoo.{account}.app-password", password)`.
7. Return `address`.

A `KeychainError` from either write propagates unchanged. If the address write succeeded and the
password write failed, the new address stays; the owner re-runs the command.

`login` never catches `ValueError` from `clean_*` or from the account check: those already carry
fixed text. It never catches `UnicodeEncodeError`: D2 makes that path unreachable, and a critical
module may not carry an unreachable `except`.

### `src/mailroom/cli.py`

Add `yahoo` and `yahoo_login` to the existing `from mailroom import ...` line (`:10`). Add:

```python
@app.command("yahoo-login")
def yahoo_login_command(account: str) -> None:
    """Sign in to one Yahoo account and store its address and app password."""
    try:
        signed_in = yahoo_login.login(
            account,
            ask=lambda label: typer.prompt(label),
            ask_secret=lambda label: typer.prompt(label, hide_input=True),
        )
    except (
        yahoo_login.YahooLoginError,
        yahoo.YahooUnavailable,
        KeychainError,
        ValueError,
    ) as caught:
        typer.echo(str(caught), err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Signed in: {account} ({signed_in})")
```

No `--new-client` option. The address prompt is visible (`typer.prompt(label)` with no
`hide_input`). The password prompt is hidden. `_login_command`, `gmail-login` and `outlook-login`
are unchanged.

### Docs text the coder inserts verbatim

**`docs/ingestion.md`**, a new bullet in the Yahoo section, immediately after the opening
paragraph (`:26`) and before **Read-only in code.** (`:28`):

```
- **Login.** `mailroom yahoo-login <account>` asks for the Yahoo address (visible) and the app password (hidden). Every run asks for both and replaces both. The password is checked with one IMAP login and one `EXAMINE` of the inbox; nothing is stored unless that check succeeds. It finishes by showing the account's address. There is no OAuth and no `--new-client`.
```

**`docs/security-and-privacy.md`**, replace the **Secrets** bullet (`:25`) with:

```
- **Secrets.** OAuth tokens and the Yahoo app password are kept in the Keychain or a vault, and can be revoked from your phone if the machine is lost: Google and Microsoft from their account security pages, Yahoo from its app password settings. Each Yahoo account's mailbox address and app password are Keychain items `yahoo.<account>.address` and `yahoo.<account>.app-password`.
```

**`docs/testing.md`**, a new bullet immediately after `yahoo_sync.py`'s (`:72-74`):

```
- `yahoo_login.py` (the Yahoo sign-in: the address and app password checked once, stored only after a successful inbox examine, and never shown; Phase 5d)
```

### `docs/progress.md` entry

```
## Phase 5d: Yahoo login (<the date the coder finishes>)
- Tests: 2066 -> 2107 (given 41)
- New public names: mailroom.yahoo_login.ADDRESS_LABEL, PASSWORD_LABEL, ADDRESS_MESSAGE, PASSWORD_MESSAGE, ACCOUNT_MESSAGE, SIGN_IN_FAILED, YahooLoginError, clean_address, clean_password, login
- Changed files: 11
- Deviations:
  - <none, or each departure from this spec>
- Follow-ups:
  - <the check_reports count, per AC18>
```

2066 is the suite total collected while this spec was written. The `- Tests:` shape is what
`src/mailroom/reports.py:34` requires.

## 6. Data flow

One command, naming every function.

1. The owner runs `mailroom yahoo-login personal`. Typer calls `yahoo_login_command("personal")`.
2. The command calls `yahoo_login.login("personal", ask=..., ask_secret=...)`.
3. `login` checks the account name. A bad name raises `ValueError("invalid account name")` before
   any prompt. The command prints that text on stderr and exits 1.
4. `ask("Yahoo address")` runs `typer.prompt("Yahoo address")` (visible).
   `ask_secret("Yahoo app password")` runs `typer.prompt("Yahoo app password", hide_input=True)`.
5. `clean_address` and `clean_password` produce the values IMAP will see. A refusal raises
   `ValueError` with `invalid Yahoo address` or `invalid Yahoo app password`. Nothing is stored.
6. `imap.open_connection("personal", "imap.mail.yahoo.com", address, password)` connects on port
   993 and logs in (`imap.py:158-182`). `ImapAuthError` becomes
   `YahooLoginError` (`yahoo sign-in failed: personal`). `ImapError` becomes
   `YahooUnavailable(account, "connect")`.
7. `connection.examine_inbox()` sends `EXAMINE` of `INBOX` (`imap.py:86-95`). Failure becomes
   `YahooUnavailable(account, "inbox")`. `connection.close()` runs in `finally` either way
   (`imap.py:140-147`).
8. `keychain.set_secret("yahoo.personal.address", address)` then
   `keychain.set_secret("yahoo.personal.app-password", password)`.
9. `login` returns the address. The command prints `Signed in: personal ({address})` and exits 0.

A later `open_yahoo("personal")` reads the two items this command wrote (`yahoo.py:116-117`).
This phase does not call `open_yahoo`.

## 7. Tests

Synthetic data only, offline, deterministic. Every address ends in `.test` or `.invalid`. The
account name is `personal`. The password is `synthetic-app-password`, or
`synthetic app password` when the test is proving whitespace stripping. `tests/conftest.py`'s
autouse `no_network`, `no_real_keychain` and `isolated_settings` stay in force.

Login tests monkeypatch `imap.open_connection` the way `tests/integration/test_yahoo.py:20-24`
does, and return a `FakeImap`. `FakeImap.commands` records the unquoted `"EXAMINE INBOX"`
(`tests/fakes/yahoo.py:54`) and `"LOGOUT"` on `close` (`:95-98`). `FakeKeychain.writes` records
`(service, name)` in write order (`tests/fakes/keychain.py:31-35`). `FakeKeychain.error` fails
every call, so a test that needs the **second** write to fail monkeypatches
`keychain.set_secret` rather than setting `error`. `FakeImap.error` is also the wrong tool for
an inbox failure: `close` calls `_maybe_fail` too (`tests/fakes/yahoo.py:95-96`), so a blanket
`error` would make `close` raise after `examine_inbox` already failed. The inbox-failure test
monkeypatches that instance's `examine_inbox` to raise `imap.ImapError`, and leaves `close`
working.

CLI tests use `tests.support.runner` and pass both answers as `input=`. The hidden prompt still
reads a line from stdin. A successful command's `result.output` must not contain the password.

### 7.1 `tests/unit/test_yahoo_login.py`: 5 functions, 18 cases

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_a_trimmed_address_is_accepted` | 1 | `clean_address("  someone@yahoo.invalid  ")` returns `"someone@yahoo.invalid"`. `clean_address("someone+tag@yahoo.invalid")` returns that same string. |
| `test_an_invalid_address_is_refused` | **11** | Each of `""`, `"   "`, `"someone.yahoo.invalid"`, `"a@b@c.invalid"`, `"someone@yahoo"`, `"sömeone@yahoo.invalid"`, `"some one@yahoo.invalid"`, `"@yahoo.invalid"`, `"someone@"`, `"someone@.invalid"`, `"someone@yahoo."` raises `ValueError` whose `str` is exactly `"invalid Yahoo address"` and does not contain the input (when the input is non-empty). |
| `test_password_whitespace_is_stripped` | 1 | `clean_password("  synthetic app password  ")` returns `"syntheticapppassword"`. |
| `test_an_invalid_password_is_refused` | **3** | Each of `""`, `"   "`, `"pässword"` raises `ValueError` whose `str` is exactly `"invalid Yahoo app password"`. The non-ASCII case's message does not contain `ä` or `pässword`. |
| `test_a_refusal_does_not_repeat_the_input` | **2** (`address`, `password`) | Address input `"not-an-address"` and password input `"pässword-secret"` each raise, and `str(caught)` is the matching fixed text with neither input present. |

Ids for the 11-address list, in that order: `empty`, `spaces`, `no-at`, `two-at`, `no-dot`,
`non-ascii`, `internal-space`, `empty-local`, `empty-domain`, `leading-dot`, `trailing-dot`.
Ids for the 3-password list: `empty`, `spaces`, `non-ascii`. Ids for the refusal pair:
`address`, `password`.

### 7.2 `tests/integration/test_yahoo_login.py`: 19 functions, 22 cases

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_login_verifies_then_stores_address_and_password` | 1 | `ask` / `ask_secret` return `"  someone@yahoo.invalid  "` and `"synthetic app password"`. `imap.open_connection` is called once with `("personal", "imap.mail.yahoo.com", "someone@yahoo.invalid", "syntheticapppassword")` and no keywords. `login` returns `"someone@yahoo.invalid"`. `fake_keychain.writes` is exactly `[("mailroom", "yahoo.personal.address"), ("mailroom", "yahoo.personal.app-password")]`. Stored values are the cleaned address and the stripped password. `fake.commands` is exactly `["EXAMINE INBOX", "LOGOUT"]`. `fake_keychain.calls` is `[]`. |
| `test_login_asks_for_both_on_every_run` | 1 | Keychain already holds an old address and password. `login` still calls `ask` with `"Yahoo address"` and `ask_secret` with `"Yahoo app password"`, still does not call `get_secret`, and replaces both stored values. |
| `test_an_invalid_account_is_refused_before_any_prompt` | 1 | `login("Personal", ...)` raises `ValueError("invalid account name")`. `ask` and `ask_secret` are not called. `imap.open_connection` is not called. `fake_keychain.writes` is `[]`. |
| `test_a_non_ascii_password_never_reaches_imap` | 1 | Password `"pässword"`. `login` raises `ValueError("invalid Yahoo app password")`. `imap.open_connection` is not called. The message contains neither `ä` nor `pässword`. Writes are `[]`. |
| `test_a_rejected_password_says_sign_in_failed` | 1 | `open_connection` raises `imap.ImapAuthError("imap sign-in failed: personal")`. `login` raises `YahooLoginError` whose `str` is exactly `"yahoo sign-in failed: personal"`, `__cause__` is `None`, `"imap sign-in failed"` is absent, and writes are `[]`. |
| `test_a_connect_failure_says_unavailable_connect` | 1 | `open_connection` raises `imap.ImapError("imap connection failed: personal")`. `login` raises `yahoo.YahooUnavailable` whose `str` is exactly `"yahoo unavailable: personal (connect)"`. Writes are `[]`. |
| `test_an_inbox_failure_closes_and_says_unavailable_inbox` | 1 | That `FakeImap` instance's `examine_inbox` is monkeypatched to raise `imap.ImapError`. `login` raises `YahooUnavailable` whose `str` is exactly `"yahoo unavailable: personal (inbox)"`. `close` still ran (`fake.closed is True`). Writes are `[]`. Do not set `FakeImap.error`. |
| `test_login_does_not_retry` | 1 | `open_connection` raises `ImapAuthError`. The recorder shows exactly one call. |
| `test_a_failed_check_stores_nothing` | 1 | An invalid address (`"not-an-address"`) raises `ValueError("invalid Yahoo address")`, `open_connection` is not called, and writes are `[]`. |
| `test_a_failed_address_write_does_not_write_the_password` | 1 | After a successful check, `keychain.set_secret` raises `KeychainUnavailable("keychain unavailable: yahoo.personal.address")` on the address name. `login` lets that error propagate. The password item is not written. |
| `test_a_failed_password_write_leaves_the_new_address` | 1 | Address write succeeds; password write raises `KeychainUnavailable("keychain unavailable: yahoo.personal.app-password")`. The new address is stored. The password item is absent or still the old value. The error propagates. |
| `test_yahoo_login_loads_no_oauth_module` | 1 | A subprocess runs `import sys, mailroom.yahoo_login; print("mailroom.oauth" in sys.modules)` with the same `PYTHONPATH` pattern as `tests/integration/test_oauth.py:70-83`, and stdout is `False`. |
| `test_the_command_signs_in_and_names_the_account` | 1 | `runner.invoke(app, ["yahoo-login", "personal"], input="someone@yahoo.invalid\nsynthetic-app-password\n")` exits 0. Last output line is exactly `Signed in: personal (someone@yahoo.invalid)`. |
| `test_the_command_hides_the_password` | 1 | Same successful invoke. `"synthetic-app-password"` is not in `result.output`. `"Yahoo address"` is in `result.output`. |
| `test_the_command_reports_a_failure_and_exits_1` | **4** (`sign-in`, `connect`, `keychain`, `account`) | Each invoke exits 1, last line is the matching fixed text (`yahoo sign-in failed: personal`, `yahoo unavailable: personal (connect)`, `keychain unavailable: yahoo.personal.address`, `invalid account name`), and `"Signed in"` is absent. The account case uses `"Personal"` and empty input, and must not hang. |
| `test_the_command_has_no_new_client_option` | 1 | `runner.invoke(app, ["yahoo-login", "personal", "--new-client"])` exits non-zero. Help for `yahoo-login` does not contain `--new-client`. |
| `test_the_command_help_text` | 1 | `yahoo-login --help` exits 0 and contains `Sign in to one Yahoo account and store its address and app password.` |
| `test_an_invalid_account_command_exits_before_prompting` | 1 | `yahoo-login Personal` with empty input exits 1, last line `invalid account name`, and `"Yahoo address"` is absent from the output. |
| `test_login_does_not_read_the_keychain` | 1 | A successful `login` leaves `fake_keychain.calls == []`. |

The four CLI failure ids, in that order: `sign-in`, `connect`, `keychain`, `account`.

### 7.3 `tests/e2e/test_cli_entry_points.py`: rename plus 1 new case

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_the_registered_commands_are_the_expected_six` | 1 | The existing inventory test, renamed. The expected set is `{"version", "gmail-login", "outlook-login", "yahoo-login", "discord-commands", "run"}`. |
| `test_yahoo_login_signs_in_through_the_cli` | 1 | **New.** Monkeypatch `imap.open_connection` to return `FakeImap()`. Invoke `yahoo-login personal` with input `someone@yahoo.invalid\nsynthetic-app-password\n` through `tests.support.run` or `runner`. Exit 0. Last line `Signed in: personal (someone@yahoo.invalid)`. Password absent from output. `fake_keychain` holds both cleaned items. |

The existing `test_the_run_command_polls_one_full_round_and_stops` is byte-identical.

### 7.4 Census

| File | Functions | Extra collected | Cases |
| --- | --- | --- | --- |
| `tests/unit/test_yahoo_login.py` | 5 | `test_an_invalid_address_is_refused` 11, `test_an_invalid_password_is_refused` 3, `test_a_refusal_does_not_repeat_the_input` 2 | **18** |
| `tests/integration/test_yahoo_login.py` | 19 | `test_the_command_reports_a_failure_and_exits_1` 4 | **22** |
| `tests/e2e/test_cli_entry_points.py` | +1 | none (the rename keeps 1) | **+1** |
| **Total** | 25 | none | **41** |

2 unparametrized unit + 11 + 3 + 2 = 18; 18 unparametrized integration + 4 = 22; e2e +1.
**41 new collected cases**, so the suite goes 2066 → **2107**. The inventory rename does not
change the collected count.

## 8. Acceptance criteria

Every command runs from the repository root with `.venv/bin/python`. **No install and no network
step.** Every grep whose baseline is the current tree was run while this spec was written.

1. **AC1: The module defines exactly §5's names.**
   `.venv/bin/python -c "import mailroom.yahoo_login as y; print(sorted(n for n, o in vars(y).items() if getattr(o, '__module__', None) == 'mailroom.yahoo_login'))"`
   prints exactly
   `['YahooLoginError', 'clean_address', 'clean_password', 'login']`.
   And the constants:
   `.venv/bin/python -c "import mailroom.yahoo_login as y; print(y.ADDRESS_LABEL, '|', y.PASSWORD_LABEL, '|', y.ADDRESS_MESSAGE, '|', y.PASSWORD_MESSAGE, '|', y.SIGN_IN_FAILED)"`
   prints `Yahoo address | Yahoo app password | invalid Yahoo address | invalid Yahoo app password | yahoo sign-in failed`.
2. **AC2: `yahoo.py` and `imap.py` are unchanged.**
   `git diff --name-only HEAD -- src/mailroom/yahoo.py src/mailroom/imap.py src/mailroom/keychain.py`
   is empty.
3. **AC3: The CLI command is new and is not the OAuth helper.**
   `grep -n "yahoo-login" src/mailroom/cli.py` shows the command decorator.
   `grep -n "def yahoo_login_command" src/mailroom/cli.py` shows one definition.
   `grep -n "_login_command" src/mailroom/cli.py` still shows only the helper and the two existing
   calls (`gmail-login`, `outlook-login`).
   `grep -n "new-client" src/mailroom/cli.py` does not mention `yahoo-login`.
4. **AC4: Success stores both items and names the address.**
   `test_login_verifies_then_stores_address_and_password`,
   `test_the_command_signs_in_and_names_the_account` and
   `test_yahoo_login_signs_in_through_the_cli` pass.
5. **AC5: Cleaning and refusals.**
   `test_a_trimmed_address_is_accepted`, `test_an_invalid_address_is_refused`,
   `test_password_whitespace_is_stripped`, `test_an_invalid_password_is_refused`,
   `test_a_refusal_does_not_repeat_the_input`, `test_a_non_ascii_password_never_reaches_imap` and
   `test_a_failed_check_stores_nothing` pass.
6. **AC6: Failure messages and store-nothing.**
   `test_a_rejected_password_says_sign_in_failed`,
   `test_a_connect_failure_says_unavailable_connect`,
   `test_an_inbox_failure_closes_and_says_unavailable_inbox` and
   `test_login_does_not_retry` pass.
7. **AC7: Keychain write order and partial failure.**
   `test_a_failed_address_write_does_not_write_the_password` and
   `test_a_failed_password_write_leaves_the_new_address` pass.
   `grep -n "set_secret" src/mailroom/yahoo_login.py` shows exactly two calls, address first.
   `grep -n "get_secret" src/mailroom/yahoo_login.py` returns nothing.
8. **AC8: Read-only verification.**
   `test_login_verifies_then_stores_address_and_password` asserts
   `fake.commands == ["EXAMINE INBOX", "LOGOUT"]`.
   `grep -nE "search_|peek_|SELECT|STORE|COPY|MOVE|EXPUNGE|APPEND" src/mailroom/yahoo_login.py`
   returns nothing.
9. **AC9: No OAuth in `yahoo_login.py`.**
   `test_yahoo_login_loads_no_oauth_module` passes, and
   `grep -nE "oauth|httpx|webbrowser|gmail_login|outlook_login" src/mailroom/yahoo_login.py`
   returns nothing.
10. **AC10: Account refused before any prompt.**
    `test_an_invalid_account_is_refused_before_any_prompt` and
    `test_an_invalid_account_command_exits_before_prompting` pass.
11. **AC11: Every run asks for both and replaces both.**
    `test_login_asks_for_both_on_every_run` and `test_login_does_not_read_the_keychain` pass.
12. **AC12: The password is hidden and never printed.**
    `test_the_command_hides_the_password` passes.
    `grep -n "hide_input=True" src/mailroom/cli.py` shows the existing login helper **and** the
    Yahoo password prompt.
13. **AC13: The named tests exist, with these case counts.**
    `.venv/bin/python -m pytest tests/unit/test_yahoo_login.py tests/integration/test_yahoo_login.py tests/e2e/test_cli_entry_points.py --collect-only -q`
    lists the §7 names. The two new files collect **18** and **22**. The e2e file collects one
    more case than it does at `HEAD`.
14. **AC14: The census.** A full `.venv/bin/python -m pytest` collects and passes **2107**, from
    2066 before the phase, **41** given, itemized in §7.4. The `docs/progress.md` line reads
    `- Tests: 2066 -> 2107 (given 41)`. If the observed total differs, the coder **reports the
    actual number and which parametrize list explains it, and does not edit the line to agree.**
15. **AC15: The critical module is registered and fully covered.** `yahoo_login.py` appears in
    `scripts/critical_modules.txt` and as a bullet in `docs/testing.md`'s critical list;
    `.venv/bin/python scripts/check.py`'s critical-coverage step reports **no missing line and no
    missing branch** for `src/mailroom/yahoo_login.py`; and
    `grep -n "pragma" src/mailroom/yahoo_login.py` returns nothing.
16. **AC16: The approved docs landed, and only those.**
    `docs/ingestion.md` contains the Login bullet from §5.
    `docs/security-and-privacy.md` contains both `yahoo.<account>.address` and
    `yahoo.<account>.app-password`.
    `git diff --name-only HEAD -- docs/` lists only `docs/ingestion.md`,
    `docs/security-and-privacy.md`, `docs/testing.md`, `docs/progress.md` and `docs/roadmap.md`
    (plus this spec, which `@spec` owns and the coder does not touch).
17. **AC17: The existing-test edit is only the approved one.**
    `git diff --name-only HEAD -- tests/` lists only
    `tests/unit/test_yahoo_login.py`, `tests/integration/test_yahoo_login.py` and
    `tests/e2e/test_cli_entry_points.py`.
    `git diff -U0 -- tests/e2e/test_cli_entry_points.py` shows the rename, the added
    `"yahoo-login"` line, and the new test function, and does not change
    `test_the_run_command_polls_one_full_round_and_stops`.
18. **AC18: The report checker is unchanged, not clean.** The coder runs
    `.venv/bin/python scripts/check_reports.py` **before touching anything**, records the count,
    and runs it again at the end: the count is **the same** (it was `13 problems.` while this
    spec was written), and none of the reported lines falls inside the new Phase 5d entry. The
    verifier's own review file will add one more of the same pre-existing kind, which is expected
    and is not a 5d defect. Do not pass `--phase`.
19. **AC19: The changed-file set.** `git diff --name-only HEAD` lists exactly these **eleven**
    paths, plus this spec, which `@spec` owns and the coder does not touch:
    `src/mailroom/yahoo_login.py`, `src/mailroom/cli.py`,
    `tests/unit/test_yahoo_login.py`, `tests/integration/test_yahoo_login.py`,
    `tests/e2e/test_cli_entry_points.py`, `scripts/critical_modules.txt`, `docs/testing.md`,
    `docs/ingestion.md`, `docs/security-and-privacy.md`, `docs/progress.md`, `docs/roadmap.md`.
    `git diff --name-only HEAD -- pyproject.toml` is empty.
20. **AC20: The roadmap and progress.** Only the `5d` bullet's trailing word changes,
    `Planned.` → `Implemented.`: `git diff -U0 -- docs/roadmap.md` shows exactly one changed line,
    and `docs/roadmap.md:5`, `:11`, `:62` and every other stage 5 bullet are byte-identical to
    `HEAD`. `docs/progress.md` has the Phase 5d entry per §5. The PASS commit, not the coder,
    moves `5d` to `Done.` and advances the status line.
21. **AC21: `.venv/bin/python scripts/check.py` ends with `All checks passed.`**

## 9. Risks and open questions

- **Beyond the roadmap row, each owner-approved except where noted:**
  1. **`src/mailroom/cli.py`**: the command has to live somewhere. The 5b spec already recorded
     that 5d must edit `cli.py` (`docs/specs/phase-05b-yahoo-client.md:96`).
  2. **`tests/e2e/test_cli_entry_points.py`** (D5, AC17): one existing test file. Approved.
  3. **`docs/ingestion.md`, `docs/security-and-privacy.md`, `scripts/critical_modules.txt` and
     `docs/testing.md`** (D6, AC15, AC16). Approved. `docs/testing.md:29` requires the critical
     list update.
  4. **The address rule in D11**: the owner said "plain ASCII `name@domain`" without a regex.
     D11 is this spec's reading. If the owner wants a different rule, that is a spec change
     before coding.
  5. **`YahooLoginError` as a new type** (D12): needed because `YahooAuthError` prints
     `yahoo sign-in needed`, which D3 rejected for this command.
- **A connection dropped during login reads as `yahoo sign-in failed`.** `imap.py:174-181` maps
  every login-time `IMAPClientError`, `OSError` and `ssl.SSLError` to `ImapAuthError`. Separating
  a drop from a rejected password would mean editing 5a's critical module. Left out, as the
  clarifying question already said.
- **A failed second Keychain write can leave a new address with an old password** (D4). There is
  no delete in `keychain.py`. Re-running the command is the repair. "Store nothing" still holds
  whenever the IMAP check itself failed.
- **What this phase cannot prove.** Nothing here connects to Yahoo or reads the real Keychain.
  The owner runs `mailroom yahoo-login` after verification. The Yahoo section's
  **Verify before building** bullet still asks the owner to confirm that the account can create
  app passwords (two-step verification) and that IMAP is enabled. That bullet is unchanged.
- **Left ready for 5e, and nothing more:**
  - `yahoo.<account>.address` and `yahoo.<account>.app-password` can be written by the owner.
  - `open_yahoo` already reads those two names.
  - 5e still owns the `yahoo_accounts` setting, the `providers.py` entry, the `service.py`
    opener, the alert text and the card footer.
- **Still open and not this phase's:** `mail_sync.py` is absent from
  `scripts/critical_modules.txt` while `docs/testing.md:41` lists it (4t's open item);
  `scripts/check_reports.py`'s backlog belongs to 6b (AC18).
