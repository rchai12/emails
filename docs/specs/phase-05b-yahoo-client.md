# Phase 5b: The Yahoo client

Spec for `docs/roadmap.md:61`, the stage 5 sub-phase "**5b** the Yahoo client: the app password from
the Keychain, inbox only, `UIDVALIDITY`, UID search windows and the header and body reads". Written
after the owner answered eight clarifying questions; every answer is recorded in §3 as D1 to D14.

Phase 5a is `Done` (PASS, commit `e5388f4`; roadmap `b0be696`) and supplies the whole transport.
This phase adds **one new production file**, `src/mailroom/yahoo.py`, plus one two-line fix to
`src/mailroom/imap.py` that specifying this phase uncovered. It adds **no sync, no bookmark, no
provider id, no thread id, no settings, no CLI command, no schema change and no dependency**, and it
needs **no network and no install**: `IMAPClient==4.3.0` is already in `.venv` from 5a.

**`AGENTS.md` applies in full. Three rules shape this phase:**

- Rule 6, secrets come only from the Keychain. This is the first mailroom module to read a password
  rather than a token, and the first to hold one in a local variable long enough to sign in. §5 pins
  where it comes from, how long it lives and that it reaches no message, attribute or `repr`.
- Rule 3, mail access is read-only. The client can reach only the six read methods 5a exposes, and
  it opens only `INBOX` — Yahoo's Bulk folder stays unreachable (`docs/ingestion.md:36,41`).
- Rule 4, email text stays on this machine. `YahooHeaders` carries header bytes, and `raw` returns a
  whole message. Neither is logged, cleaned, truncated or put in an error. Every error message is
  constant text plus the account name and one of mailroom's own labels.

## Revision 2026-12-29

**Wording only. Phase 5b stays `Done`** (verified PASS, commit `f7b16e8`; roadmap `bd89c4c`). Written
by `@spec` while specifying 5c, to correct the two defects
`docs/reviews/phase-05b-yahoo-client.md` records as findings. Both are greps in §8 whose literal
pattern cannot do what the prose claimed; the verifier judged both non-substantive and neither is a
coder failure. **No shipped code or test changes because of this note.**

1. **AC8's "two occurrences of `except KeyError`" was wrong; there is one** (finding 1).
   `examine_inbox` catches `(*_FAILURES, KeyError)` as a **tuple** (`src/mailroom/imap.py:94`), not as
   a bare `except KeyError`, so after 5b's fix `grep -n "except KeyError" src/mailroom/imap.py`
   matches exactly **one** line — `peek_headers`'s new one. AC8 below says so.
2. **AC9's `grep -n "mailroom" tests/fakes/yahoo.py` can never return nothing** (finding 2). That
   file's own 5a module docstring reads "No mailroom import." (`tests/fakes/yahoo.py:1`), so the word
   is present by design. The check that means what AC9 intended is a grep for an **import** of
   mailroom. AC9 below uses that instead.

The lesson is the one 5a's second revision already recorded in a different form: **a grep criterion
must be checked against the current file before it is written into a spec.** 5c's §8 states that
explicitly and every grep in it was run against the tree first.

## 1. Goal

After 5a there is a read-only IMAP session but nothing that knows it is Yahoo's. `src/mailroom/imap.py`
takes a host, a user and a password from its caller and has no opinion about any of them; nothing in
`src/mailroom/` calls it.

This phase writes that caller. `src/mailroom/yahoo.py` turns an account name into a signed-in,
inbox-only client: it reads the app password from the Keychain under the account's name, connects to
`imap.mail.yahoo.com`, and exposes exactly what a sync round needs — the inbox's `UIDVALIDITY`, the
two UID search windows, the header block of a list of UIDs, and one message's raw bytes. It maps
every failure 5a can raise into the provider-shaped error classes the service already understands,
with Gmail's and Outlook's message wording (`gmail.py:26-47`, `outlook.py:28-54`).

It also does the one piece of parsing that belongs to a *client* rather than to a sync adapter: it
reads the header block back into named fields. `mime.py` cannot help — it has no public header
helper, and `_header_text` (`:192`), `_sender` (`:202`) and `_sent_at` (`:220`) are private and
whole-message-oriented; nothing anywhere handles `Message-ID`, `References` or `In-Reply-To`. So
`read_headers` is new code, and it is deliberately dumb: it collapses folding whitespace and splits
`References` on whitespace, and does nothing else. **No decoding, no cleaning, no id policy** — those
are `mime.parse_message`'s job and 5c's job respectively.

What this phase does **not** do is as important: nothing here decides what a message's id is, which
thread it belongs to, what window to search, or when a bookmark is stale. 5c owns all of that, and
§10 collects what this phase learned for it.

## 2. Out of scope

- **Sync.** No `yahoo_sync.py`, no `Source` adapter, no `Page`, no `Fetched`, no bookmark, no
  `UIDVALIDITY` comparison, no first-run or catch-up window, no dedup. 5c (D3).
- **The provider id and the thread id.** No `Message-ID`-to-stored-id mapping, no fallback hash, no
  `References` root selection, no `stored_id` call, no link. 5c (D3, §10).
- **`provider = "yahoo"` anywhere in this phase.** The client carries no provider attribute; 5c's
  adapter declares it, exactly as `gmail_sync.py:31` and `outlook_sync.py:18` do (D14).
- **Sign-in.** No `yahoo-login`, no `cli.py` change, no `keychain.set_secret` call. 5d.
- **The service.** No `yahoo_accounts` setting, no `providers.py` entry, no `service.py` opener, no
  alert text, no card footer. 5e.
- **Exact time filtering.** `search_since` takes a `date` and passes it through; comparing
  `internal_date` to a moment is 5c's (D9, §10).
- **Any change to `mime.py`, `record.py`, `mail_sync.py`, `config.py`, `providers.py`, `service.py`
  or `cli.py`.** Not one line.
- **Touching 5a's read-only proofs.** `tests/integration/test_imap_wire.py` and
  `tests/unit/test_imap_read_only.py` are not edited. The one test added to
  `tests/integration/test_imap.py` is an addition, not an edit (D13).
- **`IDLE`, a second folder, a second mailbox, or any write command.** None is reachable.
- **A new dependency or any install step.** None.

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | Is 5b still the right size after imapclient absorbed the parsing? | Yes, and it stays the narrow client: one new production file. What is left is real — the Keychain read, the host, eager sign-in, five pass-through methods with error mapping, the header read, and 100% line-and-branch coverage as a critical module. Like 5a it ships code nothing calls yet, which 5a's PASS established as acceptable. (Q-A) |
| D2 | Merge it with 5c or 5d? | No. 5c is already the largest remaining phase; and 5d must edit `cli.py`, which would pull a file outside Yahoo into this diff. 5b's production diff is one new file plus the D13 fix. (Q-A) |
| D3 | Where is the 5b/5c line? | 5b reads and returns; 5c decides. The client returns header **fields**, and 5c turns them into a provider id, a fallback, a thread id and a link. **This moves a little parsing from 5c to 5b** — flagged in §9 — and splits on the roadmap's own words: `:61` gives 5b "the header and body reads", `:62` gives 5c "the `Message-ID` provider id and its fallback, the thread id from `References`". (Q-C) |
| D4 | What does `headers` return? | A frozen `YahooHeaders(uid, message_id, references, in_reply_to, raw_headers, internal_date)`. `raw_headers` is carried alongside the parsed fields so 5c can hash bytes deterministically for the missing-`Message-ID` fallback without re-deciding an encoding. (Q-C) |
| D5 | Which parser, and which header fields? | Stdlib `email.message_from_bytes` with the **compat32** default policy, not `policy.default`. Compat32 never raises on a malformed block and returns plain `str`; `policy.default` can raise when a structured header is malformed, and these values are ids, not display text. `mime.py:291` keeps `policy.default` for the whole message, deliberately. Fields: `("MESSAGE-ID", "REFERENCES", "IN-REPLY-TO", "FROM", "DATE", "SUBJECT")` — the last three **only** so 5c's fallback hash has its three inputs, never for display. (Q-C) |
| D6 | What about RFC 2047 and cleaning? | Neither. `Message-ID`, `References` and `In-Reply-To` are never encoded-words; `From`, `Date` and `Subject` travel only inside `raw_headers` as bytes. The only normalisation is collapsing folding whitespace. `mime.parse_message` remains the one place email text is cleaned for display. (Q-C) |
| D7 | An unparseable header block? | Empty fields, never an exception, and **no defensive `try`**: compat32 returns a message with defects rather than raising, and `get` returns `None` for an absent header, so the empty result falls out of the normal path. A `try/except` here would be unreachable code and `yahoo.py` is a critical module with no `pragma` allowed (D12). A test drives garbage bytes through it. (Q-C) |
| D8 | Where does the app password come from, and what if it is missing? | `open_yahoo` reads it **eagerly** from `yahoo.{account}.app-password` through `mailroom.keychain`; `keychain.SecretMissing` becomes `YahooAuthError(account)` — `"yahoo sign-in needed: {account}"`, Gmail's exact wording at `gmail.py:196-197,26-47` — while `KeychainUnavailable` propagates as `KeychainError`, which `providers.py:52` already handles for the other two providers. Eager is forced, not chosen: IMAP authenticates at connect, whereas `open_gmail`/`open_outlook` read nothing at open time (`gmail.py:264-266`, `outlook.py:253-255`). (Q-D) |
| D8a | What username does IMAP sign in with? | The mailbox address, read from a **second** Keychain item, `yahoo.{account}.address`. A `SecretMissing` on either item gives the same `YahooAuthError`. **The owner has not seen this decision** — it was not in the approved list, and it exists because an IMAP `LOGIN` needs the full address while the mailroom account name is a short label (`record.py:18`). Gmail already keeps three items per account, so a second item is precedented. §9 names the alternative. |
| D9 | The `SINCE` window | `search_since(day: date)` is a pass-through. The client gets no clock and no timezone policy; 5c widens the day and filters exactly on `internal_date`, which it must do anyway because **the server applies `SINCE` in the server's own zone** (D5 of 5a's §9, and §10 here). (Q-E) |
| D10 | How do 5a's errors map? | `ImapAuthError` → `YahooAuthError(account)`. `ImapError` and `KeyError` → `YahooUnavailable(account, detail)` where `detail` is one of mailroom's own literals: `"connect"`, `"inbox"`, `"search"`, `"headers"`, `"raw"`. Never the original text, never a chain: every raise ends `from None`. (Q-D, Q-G) |
| D11 | Does the client validate the account name? | Yes, as `GmailClient` does (`gmail.py:78`, `ValueError(ACCOUNT_MESSAGE)` against `record.ACCOUNT_PATTERN`), at both entry points. **Beyond the owner's listed contents for `yahoo.py`** and flagged in §9; it is one `if` and it keeps the house shape, and without it a bad account reaches `keychain.get_secret` and surfaces as `"invalid secret name"` instead. |
| D12 | Critical module? | Yes. `yahoo.py` is appended to `scripts/critical_modules.txt` and to `docs/testing.md`'s list: it holds a password, decides what folder is opened, and is the only code that turns a mailbox failure into a message the owner sees. **100% line and branch, with no `pragma` and no coverage exclusion.** (Q-F) |
| D13 | The `imap.py` `KeyError` gap | Fixed here, at the source. `peek_headers`'s `reply[uid][headers_key]` lookup (`imap.py:121`) is outside any `except`, so a server echoing the field list in another case or order raises a bare `KeyError` where `examine_inbox` (`:94`) raises constant-text `ImapError`. §4 gives the two-line fix and §7.3 the test. **The client maps `KeyError` as well** (D10), so the gap is closed at both levels. **This edits a `Done` phase's critical module and its test file, outside the roadmap's 5b row** — owner-approved, flagged in §9. (Q-G) |
| D14 | Does the client carry `provider`? | No. `GmailClient` has none (`gmail.py:77`); dispatch is `isinstance(client, entry.client_type)` (`providers.py:78-82`), so the attribute buys nothing and a second home for the string invites disagreement. 5c's adapter declares it. (Q-H) |

## 4. Files

### Create

| Path | Contents |
| --- | --- |
| `src/mailroom/yahoo.py` | The whole phase's new production code: `HOST`, `FIELDS`, the message constants, `YahooError`/`YahooAuthError`/`YahooUnavailable`, `YahooHeaders`, `read_headers`, `YahooClient` and `open_yahoo`. §5 gives every signature. |
| `tests/integration/test_yahoo.py` | The client against `FakeImap` and a monkeypatched `imap.open_connection`: 17 functions, 22 collected cases (§7.1). |
| `tests/unit/test_yahoo_headers.py` | `read_headers` as a pure function: 8 functions, 13 collected cases (§7.2). |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/imap.py` | **D13's fix only.** `peek_headers`'s `return tuple(...)` (`:118-126`) is wrapped so a missing reply key raises constant-text `ImapError` instead of a bare `KeyError`. §5 gives the exact form. Nothing else in the file changes — not a constant, not a signature, not another method. **A `Done` phase's critical module; flagged in §9.** |
| `tests/fakes/yahoo.py` | One addition: an `error: Exception | None` attribute, raised by a private `_maybe_fail()` that each of the six read methods calls. Copies `FakeKeychain`'s precedent (`tests/fakes/keychain.py:19,27-28`). The fake still imports nothing from `mailroom` — the **test** constructs the exception and assigns it. **A file 5a created; flagged in §9.** |
| `tests/integration/test_imap.py` | One test added, `test_a_header_reply_with_an_unexpected_key_is_refused` (§7.3). No existing test, fixture, stub or constant is edited. **A `Done` phase's test file; flagged in §9.** |
| `scripts/critical_modules.txt` | `yahoo.py` appended after `imap.py` (`:45`). |
| `docs/testing.md` | One bullet added to the critical-modules list, after `imap.py`'s (§5 gives the text). `:29` requires it. |
| `docs/progress.md` | The Phase 5b entry appended (§5). |
| `docs/roadmap.md` | **Only** the `5b` bullet's trailing `Planned.` → `Implemented.` (`:61`). The status line (`:5`), the build-order line (`:11`), the `5a` bullet and every other bullet stay byte-identical. The PASS commit moves `5b` to `Done.` and advances `:5`. |

Ten paths. **Not modified, and checked:** `mime.py`, `record.py`, `mail_sync.py`, `config.py`,
`providers.py`, `service.py`, `cli.py`, `schema.py`, `pyproject.toml` (no dependency, no install),
`tests/conftest.py`, `tests/support.py`, `tests/sections.toml` (both new test files match `core`'s
catch-all), `tests/integration/test_imap_wire.py`, `tests/unit/test_imap_read_only.py`, and every
other fake.

## 5. Interfaces

### `src/mailroom/yahoo.py`

```python
"""The Yahoo mailbox over the read-only IMAP seam: the app password, the inbox, headers and bodies."""

HOST = "imap.mail.yahoo.com"
FIELDS: tuple[str, ...] = ("MESSAGE-ID", "REFERENCES", "IN-REPLY-TO", "FROM", "DATE", "SUBJECT")

ACCOUNT_MESSAGE = "invalid account name"
SIGN_IN_NEEDED = "yahoo sign-in needed"
UNAVAILABLE = "yahoo unavailable"

_ACCOUNT = re.compile(ACCOUNT_PATTERN)


class YahooError(Exception):
    pass


class YahooAuthError(YahooError):
    def __init__(self, account: str) -> None:
        super().__init__(f"{SIGN_IN_NEEDED}: {account}")


class YahooUnavailable(YahooError):
    def __init__(self, account: str, detail: str) -> None:
        super().__init__(f"{UNAVAILABLE}: {account} ({detail})")


@dataclass(frozen=True)
class YahooHeaders:
    uid: int
    message_id: str
    references: tuple[str, ...]
    in_reply_to: str
    raw_headers: bytes
    internal_date: datetime


def read_headers(peeked: imap.PeekedHeaders) -> YahooHeaders: ...


class YahooClient:
    def __init__(self, account: str, connection: imap.ImapConnection) -> None: ...

    @property
    def account(self) -> str: ...

    def inbox(self) -> imap.InboxState: ...
    def search_since(self, day: date) -> tuple[int, ...]: ...
    def search_above(self, uid: int) -> tuple[int, ...]: ...
    def headers(self, uids: Sequence[int]) -> tuple[YahooHeaders, ...]: ...
    def raw(self, uid: int) -> bytes | None: ...
    def close(self) -> None: ...


def open_yahoo(account: str) -> YahooClient: ...
```

`ACCOUNT_PATTERN` is imported from `mailroom.record` (`record.py:18`), not restated. `imap` is
imported as a module (`from mailroom import imap`), so `imap.InboxState` is **re-exposed, not
copied** — the client returns the seam's own dataclass rather than a duplicate, and 5c reads
`.uid_validity` off it.

**`open_yahoo(account)`**, in this order:

1. `_check(account)` — `ValueError(ACCOUNT_MESSAGE)` if it fails `_ACCOUNT.fullmatch` (D11).
2. Two Keychain reads, in a single `try` (D8, D8a):
   ```python
   try:
       address = keychain.get_secret(f"yahoo.{account}.address")
       password = keychain.get_secret(f"yahoo.{account}.app-password")
   except keychain.SecretMissing:
       raise YahooAuthError(account) from None
   ```
   `KeychainUnavailable` is **not** caught: it propagates as `KeychainError`, which the service
   already treats as an account failure for the other two providers (`providers.py:52,62`).
3. `connection = imap.open_connection(account, HOST, address, password)` — default port and timeout
   from `imap.PORT` and `imap.TIMEOUT`, never restated here. `ImapAuthError` becomes
   `YahooAuthError(account)`; any other `ImapError` becomes `YahooUnavailable(account, "connect")`.
   Order matters: `ImapAuthError` subclasses `ImapError` (`imap.py:38`), so it is caught first.
4. `return YahooClient(account, connection)`.

`password` is a local name in one function, passed straight to `imap.open_connection`, and is never
stored on the client, never returned, never formatted and never logged. `YahooClient` holds only
`self._account` and `self._connection`, so no `repr` of a client can disclose it.

**`YahooClient`'s methods** are pass-throughs with one error contract. Each body is:

```python
try:
    return self._connection.<method>(...)
except imap.ImapError:
    raise YahooUnavailable(self._account, "<label>") from None
```

| Method | Seam call | Label | Returns |
| --- | --- | --- | --- |
| `inbox` | `examine_inbox()` | `"inbox"` | `imap.InboxState` unchanged — `uid_validity`, `uid_next`, `exists` |
| `search_since` | `search_since(day)` | `"search"` | the seam's sorted `tuple[int, ...]`, unchanged (D9) |
| `search_above` | `search_above(uid)` | `"search"` | likewise |
| `headers` | `peek_headers(uids, FIELDS)` | `"headers"` | `tuple(read_headers(peeked) for peeked in reply)`; also catches `KeyError` (D13) |
| `raw` | `peek_raw(uid)` | `"raw"` | `bytes` or `None` — `None` means the message went between the search and the fetch, which is normal and must not raise |
| `close` | `close()` | — | `None`. Already idempotent and already swallows failures at the seam (`imap.py:137-144`), so the client adds no `try` and no second flag. |

`headers` passes `FIELDS` and nothing else, so `imap._item`'s `ValueError(FIELD_MESSAGE)` is
unreachable from here — `FIELDS` is a module constant of valid names, and §7.1 pins that it is.

**`read_headers(peeked)`** is pure and has no error path (D7):

```python
parsed = email.message_from_bytes(peeked.headers)
return YahooHeaders(
    uid=peeked.uid,
    message_id=_one(parsed, "Message-ID"),
    references=tuple(_one(parsed, "References").split()),
    in_reply_to=_one(parsed, "In-Reply-To"),
    raw_headers=peeked.headers,
    internal_date=peeked.internal_date,
)
```

with `_one(parsed, name)` returning `" ".join(str(parsed.get(name, "")).split())` — the header value
with every run of whitespace, including a folded line's CRLF and leading spaces, collapsed to one
space, and the ends stripped. An absent header gives `""`; an absent `References` therefore gives
`()`, because `"".split()` is `[]`. Angle brackets, domains and case are left exactly as the sender
wrote them: deciding what part of `<id@host>` is the id is 5c's.

### `src/mailroom/imap.py` — the D13 fix

`peek_headers`'s construction of the result (currently `:118-126`) is wrapped, leaving the existing
`fetch` call and its `except _FAILURES` untouched:

```python
        try:
            return tuple(
                PeekedHeaders(
                    uid=uid,
                    headers=reply[uid][headers_key],
                    internal_date=_to_utc(reply[uid][b"INTERNALDATE"], self._account),
                )
                for uid in uids
                if uid in reply
            )
        except KeyError:
            raise ImapError(f"{COMMAND_FAILED}: {self._account}: headers") from None
```

Two things this must not do. It must **not** widen to `except (KeyError, Exception)` or catch
`ImapError`: `_to_utc`'s naive-date refusal already raises `ImapError`, which is not a `KeyError` and
must pass through unchanged (`imap.py:74-77`). And it must **not** chain — `from None`, like every
other raise in the module, because a `KeyError`'s argument is the reply key we built, and a future
variant could carry server text.

The message is byte-identical to the one the `fetch` failure already raises, so no new text enters
the module and `COMMAND_FAILED`'s four labels are unchanged.

### `tests/fakes/yahoo.py` — the one addition

```python
    def __init__(self, *, uid_validity: int = 1) -> None:
        ...
        self.error: Exception | None = None

    def _maybe_fail(self) -> None:
        if self.error is not None:
            raise self.error
```

`_maybe_fail()` is called as the **first** statement of `examine_inbox`, `search_since`,
`search_above`, `peek_headers`, `peek_raw` and `close`, so a failing call records no command and the
`commands` log stays a log of what happened. While `error` is set every call raises it; a test that
wants one failure and then success clears it. The attribute is set in `__init__`, so it is in
`__dict__` and `__getattr__`'s refusal (`:89-92`) never sees it; `_maybe_fail` starts with `_` and is
a real method, so the refusal does not see it either. **The fake still imports nothing from
`mailroom`**: the test writes `fake.error = imap.ImapError("imap command failed: personal: headers")`.

### `docs/testing.md` critical-modules bullet

Added after the `imap.py` bullet, in the same style:

```
- `yahoo.py` (the Yahoo mailbox: the app password read by name and never echoed, the inbox as the
  only folder opened, and every mailbox failure as constant text; Phase 5b)
```

### `docs/progress.md` entry

```
## Phase 5b: the Yahoo client (<the date the coder finishes>)
- Tests: 1981 -> 2017 (given 36)
- New public names: mailroom.yahoo.HOST, FIELDS, ACCOUNT_MESSAGE, SIGN_IN_NEEDED, UNAVAILABLE, YahooError, YahooAuthError, YahooUnavailable, YahooHeaders, read_headers, YahooClient, open_yahoo
- Changed files: 10
- Deviations:
  - <the imap.py KeyError fix as built, per AC8, and the tests/fakes/yahoo.py error attribute, per AC9>
- Follow-ups:
  - <the check_reports count, per AC16>
```

1981 is 5a's verified total (`docs/progress.md:490`, `1921 -> 1981 (given 60)`). The `- Tests:` shape
is what `src/mailroom/reports.py:34` requires.

## 6. Data flow

What one round will do through this client, naming every function. Nothing calls it yet; 5c will.

1. **Open.** `yahoo.open_yahoo("personal")` validates the account, reads
   `yahoo.personal.address` and `yahoo.personal.app-password` through `keychain.get_secret`
   (`keychain.py:24`), and calls `imap.open_connection(account, HOST, address, password)`. That
   builds the TLS client, sets `normalise_times = False`, silences the `imapclient.imaplib` log
   channel and signs in (`imap.py:155-179`). A missing secret or a rejected password both end as
   `YahooAuthError("yahoo sign-in needed: personal")`; the password itself appears nowhere.
2. **Open the inbox.** `client.inbox()` → `examine_inbox()` → `EXAMINE "INBOX"` on the wire, returning
   `InboxState(uid_validity, uid_next, exists)`. 5c compares `uid_validity` with its bookmark; this
   phase only hands it over.
3. **List.** Either `client.search_since(day)` (a whole-day window, D9) or
   `client.search_above(uid)` (strictly greater than `uid`, the seam already filtering out the
   wildcard tail, `imap.py:109`). Both give a sorted tuple of UIDs.
4. **Read the headers.** `client.headers(uids)` asks the seam for `FIELDS` and turns each
   `imap.PeekedHeaders` into a `YahooHeaders` through `read_headers`. `BODY.PEEK` means no message is
   marked read. 5c reads `message_id`, falls back to hashing `raw_headers` when it is empty, and
   picks a thread from `references`/`in_reply_to`.
5. **Read one body.** `client.raw(uid)` returns the whole RFC 822 message as bytes, or `None` if it
   has gone. Those bytes go to `mime.parse_message` in 5c, unexamined here.
6. **Close.** `client.close()` → the seam's idempotent `logout`.

At no point can this client issue a command that is not one of those five reads: the seam exposes no
other method, and the client stores the connection privately as `self._connection`.

## 7. Tests

Synthetic data only, offline, deterministic. Every address ends in `.test` or `.invalid`, every
subject, body, account name, password and Message-ID is invented, and nothing is copied from a
mailbox, from `MAILROOM_DATA_DIR` or from the Keychain. `tests/conftest.py`'s autouse `no_network`,
`no_real_keychain` and `isolated_settings` stay in force; tests that need secrets take
`fake_keychain` (`tests/conftest.py:45-50`).

**Two things about `FakeImap` these tests must respect**, both read from the fake as built:

- its `commands` log records the **unquoted** `"EXAMINE INBOX"` (`tests/fakes/yahoo.py:48`), not the
  wire's `EXAMINE "INBOX"`. The fake replaces the connection, not the wire; 5a's
  `test_imap_wire.py` owns the wire form. Assert the fake's literal.
- `search_since` filters on `when.date()` **in the zone the test stored** (`:57`), not in UTC. Every
  fixture here stores `internal_date` in UTC so the day filter is predictable.

### 7.1 `tests/integration/test_yahoo.py` — 17 functions, 22 cases

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_open_yahoo_signs_in_with_the_app_password_from_the_keychain` | 1 | With `fake_keychain.secrets` seeded for both items and `imap.open_connection` monkeypatched to a recorder, `open_yahoo("personal")` calls it exactly once with `("personal", "imap.mail.yahoo.com", "someone@yahoo.invalid", "synthetic-app-password")` and no keyword arguments, and `fake_keychain.calls` is exactly `[("mailroom", "yahoo.personal.address"), ("mailroom", "yahoo.personal.app-password")]`. |
| `test_a_missing_secret_asks_for_a_sign_in` | **2** (`address`, `app-password`) | With one of the two items absent, `open_yahoo` raises `YahooAuthError` whose `str` is exactly `"yahoo sign-in needed: personal"`, `imap.open_connection` was never called, and `__cause__` is `None`. |
| `test_an_unavailable_keychain_is_not_turned_into_a_sign_in` | 1 | With `fake_keychain.error` set to a `KeyringError`, `open_yahoo` raises `keychain.KeychainUnavailable` — not `YahooAuthError` — so the service can tell a broken Keychain from a revoked password (D8). |
| `test_a_rejected_app_password_asks_for_a_sign_in` | 1 | `imap.open_connection` raising `ImapAuthError("imap sign-in failed: personal")` gives `YahooAuthError("yahoo sign-in needed: personal")`, with the seam's text absent from the message. |
| `test_a_connection_failure_is_reported_as_unavailable` | 1 | `imap.open_connection` raising `ImapError("imap connection failed: personal")` gives `YahooUnavailable` whose `str` is exactly `"yahoo unavailable: personal (connect)"`. Caught in the right order: an `ImapAuthError` does **not** reach this branch. |
| `test_the_app_password_never_appears_anywhere` | 1 | After a successful `open_yahoo` and after each failure above: the password string is absent from every exception's `str`, from `repr(client)`, from `vars(client)` and from `client.__dict__` values; and `grep`-equivalent introspection shows the client holds only `_account` and `_connection`. |
| `test_a_bad_account_name_is_refused` | **2** (`open_yahoo`, `YahooClient`) | Both entry points raise `ValueError` whose `str` is exactly `"invalid account name"` for `"Personal"`, and `open_yahoo` reads no secret before refusing (D11). |
| `test_the_inbox_is_the_only_folder_the_client_opens` | 1 | `client.inbox()` returns the `imap.InboxState` the fake produced, field for field, and `fake.commands == ["EXAMINE INBOX"]` — the fake's unquoted literal. No other folder name appears in `commands` across the whole file. |
| `test_a_first_window_searches_whole_days` | 1 | `client.search_since(date(2026, 12, 24))` returns the fake's sorted uid tuple and records `"UID SEARCH SINCE 24-Dec-2026"`. The client passes the `date` through untouched (D9). |
| `test_a_resume_searches_above_the_last_uid` | 1 | `client.search_above(41)` records `"UID SEARCH UID 42:*"` and returns only uids greater than 41. |
| `test_headers_are_read_for_the_six_fields` | 1 | `client.headers((7, 9))` records `"UID FETCH 7,9 BODY.PEEK[HEADER.FIELDS (MESSAGE-ID REFERENCES IN-REPLY-TO FROM DATE SUBJECT)] INTERNALDATE"` — the literal `FIELDS` order — and returns two `YahooHeaders` in uid order. |
| `test_a_body_is_read_without_marking_it_read` | 1 | `client.raw(7)` returns the fixture's bytes unchanged and records `"UID FETCH 7 BODY.PEEK[]"`. |
| `test_a_message_that_has_gone_reads_as_none` | 1 | `client.raw(99)` on an absent uid returns `None` and raises nothing. |
| `test_a_seam_failure_becomes_a_yahoo_error` | **4** (`inbox`, `search_since`, `search_above`, `raw`) | With `fake.error` set to `imap.ImapError("imap command failed: personal: <label>")`, each method raises `YahooUnavailable` whose `str` is exactly `"yahoo unavailable: personal (<label>)"` with the expected label, `__cause__` is `None`, and the seam's text is absent. |
| `test_an_unexpected_header_key_becomes_a_yahoo_error` | 1 | A connection stub whose `peek_headers` raises `KeyError(b"BODY[HEADER.FIELDS (OTHER)]")` gives `YahooUnavailable("yahoo unavailable: personal (headers)")` and no `KeyError` escapes (D13's client half). |
| `test_closing_the_client_closes_the_connection` | 1 | `client.close()` records `"LOGOUT"` and sets `fake.closed`; a second `close()` is harmless, and the client adds no state of its own. |
| `test_the_fields_the_client_asks_for_are_valid_header_names` | 1 | Every entry of `yahoo.FIELDS` matches `[A-Z][A-Z0-9-]{0,63}` — the same shape `imap._item` enforces — so `FIELD_MESSAGE` is unreachable from this client, and `FIELDS` is exactly the six names in D5's order. |

### 7.2 `tests/unit/test_yahoo_headers.py` — 8 functions, 13 cases

Pure: each builds an `imap.PeekedHeaders` by hand and calls `read_headers`. No connection, no fake,
no clock.

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_the_ids_are_read_from_the_header_block` | 1 | A block with all six fields gives `message_id == "<a1@mail.example.test>"`, `in_reply_to == "<a0@mail.example.test>"` and the expected `references` tuple, with angle brackets, case and domain untouched. |
| `test_a_folded_header_is_collapsed_to_one_line` | 1 | A `References` header folded across three physical lines with leading tabs yields the same tuple as the unfolded form, and `message_id` of a folded `Message-ID` contains no `\r`, `\n` or double space. |
| `test_references_are_split_into_ids` | **4** (none, one, three, folded-three) | `references` is `()`, a 1-tuple, and a 3-tuple in header order; an absent header gives `()` because `"".split()` is `[]`. |
| `test_a_missing_header_reads_as_empty` | **3** (`Message-ID`, `In-Reply-To`, `References`) | Each absent header gives `""` or `()`, and nothing raises. |
| `test_a_block_that_is_not_headers_at_all_reads_as_empty` | 1 | Garbage bytes (`b"\xff\xfe not a header block at all\r\n\r\n"`) give every field empty, `raw_headers` unchanged, and **no exception** (D7). |
| `test_nothing_is_decoded_or_cleaned` | 1 | An RFC 2047 encoded-word `Subject` and a `From` with a display name survive **only** inside `raw_headers`, byte for byte; no field of `YahooHeaders` carries a decoded or cleaned form of them, and `YahooHeaders` has no `subject`, `sender` or `sent_at` field at all (D6). |
| `test_the_raw_block_is_carried_unchanged` | 1 | `read_headers(peeked).raw_headers is peeked.headers` — the same object, not a copy or a re-encoding. |
| `test_the_uid_and_internal_date_are_carried_unchanged` | 1 | `uid` and the aware-UTC `internal_date` pass through identically, including a `+00:00` offset. |

### 7.3 `tests/integration/test_imap.py` — 1 function, 1 case added

`test_a_header_reply_with_an_unexpected_key_is_refused`: with the existing `_Recorder` stub scripted
to return a fetch reply whose inner dict carries a **differently spelled** header key (the field list
in another order), `peek_headers` raises `ImapError` whose `str` is exactly
`"imap command failed: personal: headers"`, with `__cause__` `None` — not a bare `KeyError` (D13).
It is placed after `test_a_uid_the_reply_skips_is_left_out` and **edits nothing**: not `_Recorder`,
not `chatham_time`, not `_conn`, not any existing test.

### 7.4 Count

Itemized by parametrize list, as 5a's Revision 2026-12-28 (second) requires — a nominal
one-per-function figure is what made 5a's prediction wrong by 35.

| Source | Functions | Parametrized | Collected |
| --- | --- | --- | --- |
| `tests/integration/test_yahoo.py` | 17 | `test_a_missing_secret_asks_for_a_sign_in` 2, `test_a_bad_account_name_is_refused` 2, `test_a_seam_failure_becomes_a_yahoo_error` 4 | **22** |
| `tests/unit/test_yahoo_headers.py` | 8 | `test_references_are_split_into_ids` 4, `test_a_missing_header_reads_as_empty` 3 | **13** |
| `tests/integration/test_imap.py` | 1 | — | **1** |
| **Total** | 26 | — | **36** |

14 unparametrized + (2+2+4) + 6 unparametrized + (4+3) + 1 = 22 + 13 + 1 = **36 new collected
cases**. The suite goes 1981 → **2017**.

## 8. Acceptance criteria

Every command runs from the repository root with `.venv/bin/python`. **No install and no network
step**: `IMAPClient==4.3.0` is already present from 5a, and `pyproject.toml` must not change.

1. **AC1 — The module exists with exactly §5's public surface.**
   `.venv/bin/python -c "import mailroom.yahoo as y; print(sorted(n for n in dir(y) if not n.startswith('_')))"`
   lists `ACCOUNT_MESSAGE`, `FIELDS`, `HOST`, `SIGN_IN_NEEDED`, `UNAVAILABLE`, `YahooAuthError`,
   `YahooClient`, `YahooError`, `YahooHeaders`, `YahooUnavailable`, `open_yahoo`, `read_headers` and
   the imported names it needs, and **no other mailroom-defined name**. `HOST == "imap.mail.yahoo.com"`,
   `FIELDS == ("MESSAGE-ID", "REFERENCES", "IN-REPLY-TO", "FROM", "DATE", "SUBJECT")`.
2. **AC2 — The error texts are the house shape.**
   `.venv/bin/python -c "from mailroom.yahoo import YahooAuthError as A, YahooUnavailable as U; print(str(A('personal'))); print(str(U('personal','headers')))"`
   prints exactly `yahoo sign-in needed: personal` then `yahoo unavailable: personal (headers)`,
   matching `gmail.py:26-47`'s wording. `grep -nE "yahoo (sign-in needed|unavailable)" src/mailroom/yahoo.py`
   shows the two constants and nothing else.
3. **AC3 — The secret is read by name, eagerly, and never echoed.**
   `grep -n "get_secret" src/mailroom/yahoo.py` shows exactly two calls,
   `f"yahoo.{account}.address"` and `f"yahoo.{account}.app-password"`; `grep -n "set_secret\|delete"
   src/mailroom/yahoo.py` returns nothing; `test_open_yahoo_signs_in_with_the_app_password_from_the_keychain`,
   `test_a_missing_secret_asks_for_a_sign_in`, `test_an_unavailable_keychain_is_not_turned_into_a_sign_in`
   and `test_the_app_password_never_appears_anywhere` pass.
4. **AC4 — The password is not retained.** `grep -n "password" src/mailroom/yahoo.py` shows the name
   only inside `open_yahoo`'s body; `grep -n "self\._" src/mailroom/yahoo.py` shows `_account` and
   `_connection` as the only instance attributes, and `test_the_app_password_never_appears_anywhere`
   asserts it is absent from `repr`, `vars` and every error string.
5. **AC5 — Inbox only, and read-only.**
   `grep -nE "select_folder|INBOX|Bulk|folder" src/mailroom/yahoo.py` returns nothing — the client
   names no folder at all, because `imap.examine_inbox()` takes none — and
   `grep -nE "add_flags|set_flags|store|copy|move|append|expunge|delete_messages|idle" src/mailroom/yahoo.py`
   returns nothing. `test_the_inbox_is_the_only_folder_the_client_opens` passes.
6. **AC6 — No server text and no chaining.**
   `grep -nE "from exc|from error|str\(exc|\{exc|%s|\.format\(" src/mailroom/yahoo.py` returns
   nothing; every `raise` inside an `except` ends `from None`
   (`grep -c "from None" src/mailroom/yahoo.py` equals the number of such raises); and
   `test_a_seam_failure_becomes_a_yahoo_error`, `test_a_rejected_app_password_asks_for_a_sign_in` and
   `test_a_connection_failure_is_reported_as_unavailable` each assert the seam's text is absent from
   the message.
7. **AC7 — Headers are read, not interpreted.**
   `.venv/bin/python -m pytest tests/unit/test_yahoo_headers.py -q` passes; `YahooHeaders`'s fields
   are exactly `uid`, `message_id`, `references`, `in_reply_to`, `raw_headers`, `internal_date`
   (checked with `dataclasses.fields`); `grep -nE "decode_header|make_header|policy|clean_line|clean_text|sha256|hashlib|stored_id|https://" src/mailroom/yahoo.py`
   returns nothing — no decoding, no cleaning, no hashing, no id building, no link (D3, D5, D6).
8. **AC8 — `imap.peek_headers` refuses an unexpected reply key.**
   `test_a_header_reply_with_an_unexpected_key_is_refused` passes;
   `git diff -U0 -- src/mailroom/imap.py | grep "^-"` shows **only** the lines of the old
   `return tuple(...)` block, with no constant, signature or other method removed; and
   `grep -n "except KeyError" src/mailroom/imap.py` shows **one** occurrence, `peek_headers`'s new
   one — `examine_inbox` catches `(*_FAILURES, KeyError)` as a tuple (`:94`), which this pattern does
   not match (corrected by Revision 2026-12-29).
   `git diff -U0 -- tests/integration/test_imap.py | grep "^-"` returns only the file header:
   nothing existing was edited.
9. **AC9 — The fake gained exactly one capability.**
   `git diff -U0 -- tests/fakes/yahoo.py | grep "^-"` returns only the file header;
   `grep -nE "^(import|from) mailroom|import mailroom" tests/fakes/yahoo.py` returns nothing — a
   plain `grep -n "mailroom"` cannot, because that file's own 5a docstring reads "No mailroom
   import." (`:1`) (corrected by Revision 2026-12-29);
   `grep -n "_maybe_fail" tests/fakes/yahoo.py` shows one definition and six call sites, one at the
   top of each read method; and `tests/unit/test_imap_read_only.py`'s
   `test_the_yahoo_fake_imports_nothing_from_mailroom` and
   `test_the_fake_records_every_command_literally` still pass unchanged.
10. **AC10 — The critical module is registered and fully covered.** `yahoo.py` appears in
    `scripts/critical_modules.txt` and as a bullet in `docs/testing.md`'s critical list;
    `.venv/bin/python scripts/check.py`'s critical-coverage step reports **no missing line and no
    missing branch** for `src/mailroom/yahoo.py` **or** `src/mailroom/imap.py`; and
    `grep -rn "pragma" src/mailroom/yahoo.py src/mailroom/imap.py` returns nothing (D12).
11. **AC11 — No sync, no provider, no id policy.**
    `grep -nE "provider|Source|Page|Fetched|bookmark|thread" src/mailroom/yahoo.py` returns
    **nothing at all**, including in docstrings and comments; `yahoo.py` imports only
    `email`, `re`, `dataclasses`, `datetime`, `collections.abc`, `mailroom.imap`,
    `mailroom.keychain` and `mailroom.record` — checked with
    `grep -n "^import\|^from" src/mailroom/yahoo.py` — and **imports no other mailroom module**,
    in particular not `mail_sync`, `mime`, `config`, `providers` or `service`.
12. **AC12 — The named tests exist, with these case counts.**
    `.venv/bin/python -m pytest tests/integration/test_yahoo.py tests/unit/test_yahoo_headers.py --collect-only -q`
    lists **35** cases — 22 and 13 — and every function name in §7.1 and §7.2 appears, with no extra
    test function. `.venv/bin/python -m pytest tests/integration/test_imap.py --collect-only -q`
    lists **18**, one more than 5a's 17.
13. **AC13 — The census.** A full `.venv/bin/python -m pytest` collects and passes **2017**, from
    1981 before the phase, **36** given, itemized by parametrize list in §7.4. The
    `docs/progress.md` line reads `- Tests: 1981 -> 2017 (given 36)`. If the observed total differs,
    the coder **reports the actual number and which parametrize list explains it, and does not edit
    the line to agree** — 5a's AC17 was wrong by 35 and this is the lesson it taught.
14. **AC14 — Offline and synthetic.** `grep -rnE "yahoo\.com|@yahoo|mail\.yahoo" tests/integration/test_yahoo.py tests/unit/test_yahoo_headers.py`
    shows no real address — every mailbox is `@yahoo.invalid` or `.test`, and the one
    `imap.mail.yahoo.com` occurrence is the assertion that `open_yahoo` passes `yahoo.HOST`;
    no test opens a socket; and the suite passes with `no_network` and `no_real_keychain` in force.
15. **AC15 — The changed-file set.** `git diff --name-only HEAD` lists exactly these **ten** paths,
    plus this spec, which `@spec` owns and the coder does not touch: `src/mailroom/yahoo.py`,
    `src/mailroom/imap.py`, `tests/fakes/yahoo.py`, `tests/integration/test_yahoo.py`,
    `tests/unit/test_yahoo_headers.py`, `tests/integration/test_imap.py`,
    `scripts/critical_modules.txt`, `docs/testing.md`, `docs/progress.md`, `docs/roadmap.md`.
    `git diff --name-only HEAD -- pyproject.toml` is **empty**: no dependency, no install.
16. **AC16 — The report checker is unchanged, not clean.** The coder runs
    `.venv/bin/python scripts/check_reports.py` **before touching anything**, records the count, and
    runs it again at the end: the count is **the same** (it was `10 problems.` at 5a's finish,
    `docs/progress.md:500-501`), and none of the reported lines falls inside the new Phase 5b entry.
    The verifier's own review file will add one more of the same pre-existing kind, which is expected
    and is not a 5b defect. Do not pass `--phase` (`src/mailroom/reports.py:207-212`).
17. **AC17 — The roadmap and progress.** Only the `5b` bullet's trailing word changes,
    `Planned.` → `Implemented.`: `git diff -U0 -- docs/roadmap.md` shows exactly one changed line,
    and `docs/roadmap.md:5`, `:11`, `:60` and every other stage 5 bullet are byte-identical to
    `HEAD`. `docs/progress.md` has the Phase 5b entry per §5. The PASS commit — not the coder —
    moves `5b` to `Done.` and advances the status line.
18. **AC18 — `.venv/bin/python scripts/check.py` ends with `All checks passed.`**

## 9. Risks and open questions

- **D8a is a decision the owner has not seen, and it is the one to challenge first.** An IMAP `LOGIN`
  needs the mailbox address as its username, and nothing in mailroom knows it: the account name is a
  short label (`ACCOUNT_PATTERN`, `record.py:18`), and Gmail and Outlook learn their address from a
  `profile` call (`gmail.py:93`, `outlook.py:103`) that IMAP has no equivalent of. This spec reads a
  second Keychain item, `yahoo.{account}.address`, which 5d's login must then write. **The
  alternative** is a settings field, which would put a mailbox address in an environment variable
  rather than the Keychain; the item is not a secret, so either is defensible. If the owner prefers
  settings, that is a spec change to §5's `open_yahoo` and to two tests, and it also changes 5d.
  Nothing else in the phase depends on the answer.
- **Beyond the roadmap row, each owner-approved except where noted:**
  1. **The `imap.py` fix** (D13, AC8) — a `Done` phase's **critical module**, outside the 5b row.
     Approved. It re-opens a 100%-covered module, so the new branch must be covered or `check.py`
     fails.
  2. **One test added to `tests/integration/test_imap.py`** (§7.3) — a `Done` phase's test file.
     Approved; an addition, with AC8 proving nothing existing changed.
  3. **The `error` attribute on `tests/fakes/yahoo.py`** (§5, AC9) — a file 5a created. Approved;
     required because the fake cannot raise a mailroom exception itself.
  4. **Header parsing in 5b rather than 5c** (D3, D4) — a boundary move, flagged as the owner asked.
     5c keeps every *decision*; 5b only reads.
  5. **`scripts/critical_modules.txt` and `docs/testing.md`** both gain an entry (D12);
     `docs/testing.md:29` requires it, but neither file is in the roadmap row.
  6. **Account-name validation in the client** (D11) — not in the owner's listed contents for
     `yahoo.py`. One `if` at each entry point, following `gmail.py:78`.
  7. **`docs/specs/phase-05a-read-only-imap-seam.md` carries a `Revision 2026-12-28 (second)` note**,
     written by `@spec` with this spec, correcting the three wording defects the 5a review found.
     Approved. 5a stays `Done`; no 5a code or test changes because of it; **the coder does not touch
     that file**.
- **2017 is a prediction, and §7.4 is why it should be closer than 5a's was.** Every parametrize list
  is itemized with its own id count. The remaining uncertainty is whether the coder writes exactly
  those ids; AC13 says report, do not adjust.
- **The compat32 choice deserves re-reading if a header ever looks wrong.** `email.message_from_bytes`
  without a policy returns compat32 `str` values and never raises, which is what D5 and D7 want, but
  it also means a header with a raw non-ASCII byte comes back with surrogate escapes rather than
  raising. That is harmless for ids and for `raw_headers`, and `mime.parse_message` re-reads the whole
  message with `policy.default` for everything the owner actually sees (`mime.py:291`). If 5c finds a
  `Message-ID` it cannot use, the fallback hash is the designed answer, not a change here.
- **Still open and not this phase's:** `mail_sync.py`'s `Source.resumed` literal (5c, §10);
  `service.py:129`'s hardcoded openers and `_account`'s client union (5e); Yahoo still gets no
  `AUTHSERV_IDS` entry, so Yahoo senders are never header-verified, recorded as a hardening item; and
  `scripts/check_reports.py`'s backlog belongs to 6b (AC16).

## 10. Notes for the 5c spec

Read out of the code while specifying 5b. Not tasks for this phase; written down so 5c does not have
to rediscover them.

1. **A malformed link makes mail vanish silently.** `Envelope`'s validation requires `link` to start
   with `https://`, be printable, contain no space and be at most 2000 characters
   (`record.py:59-71`), and `_store_one` wraps `Envelope(...)` in `try: ... except ValueError: return
   None` (`mail_sync.py:100-108`) — so a bad Yahoo link **drops the message with no error and no
   log**. The same applies to an empty `thread_id`. 5c must build
   `https://mail.yahoo.com/...` as a constant and pin it with a literal test, and should consider
   whether a dropped-on-ValueError message deserves a problem row rather than silence.
2. **`Page.ids` must already be the `Message-ID`-derived ids.** `_store_one` calls
   `store.get(provider, stored_id(account, message_id))` and returns early **before** it calls
   `source.fetch` (`mail_sync.py:92-98`). So the adapter's `start`/`resume` must return ids that are
   stable across a `UIDVALIDITY` change — which is exactly why 5a and 5b expose a cheap header peek:
   list UIDs, peek the headers, derive the ids, and keep a **uid ↔ id map** on the adapter so
   `fetch(message_id)` can find its uid again. The body is fetched only for ids that survive dedup.
3. **`Source.resumed` needs a third literal.** It is `Literal["history", "delta"]`
   (`mail_sync.py:43`) and `SyncResult.kind` is `Literal["first", "history", "delta", "catch_up"]`
   (`:20`). Yahoo's resume is neither, so both gain `"uid"` — a two-line edit to a shared,
   100%-covered critical module, which 5c must budget for along with any test that asserts on `kind`.
4. **`SINCE` is date-only and server-zoned.** `format_criteria_date`
   (`imapclient/datetime_util.py:67-70`) emits `dd-Mon-yyyy`, and the server applies it in **its** own
   timezone. `mail_sync` hands the adapter a `datetime` (3-day first run, 1-hour catch-up overlap,
   `mail_sync.py:12-14`). 5c must widen the day it asks for and then filter exactly on
   `YahooHeaders.internal_date`, which is a true aware-UTC instant. Filtering on the search result
   alone would drop mail near the boundary or re-read a day of it; over-reading is harmless because
   dedup catches it, under-reading loses mail.
5. **What 5b hands over, and what 5c must still decide:** `message_id` may be `""` (then hash
   `raw_headers`, per `docs/ingestion.md:33`); `references` is a tuple in header order with angle
   brackets intact (pick the root, fall back to `in_reply_to`, then to the message's own id); and
   `internal_date` is the server's instant, while the `Date` header — inside `raw_headers` — is the
   sender's claim and is what `mime.parse_message` reads into `Record.sent_at` (`mime.py:220`).
