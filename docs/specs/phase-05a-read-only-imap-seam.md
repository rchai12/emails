# Phase 5a: The read-only IMAP seam

Spec for the first sub-phase of `docs/roadmap.md:56-58`, stage 5, "**Yahoo adapter** over IMAP using
the same pipeline". Written after the owner answered eight clarifying questions in two rounds; every
answer is recorded in §3 as D1 to D16.

This phase adds **one new module, one new fake and the project's sixth runtime dependency**. It adds
**no Yahoo mail semantics at all**: no `yahoo.py`, no account setting, no provider registration, no
CLI command, no Keychain read, no schema change, no change to any existing `src/mailroom/` file. What
it delivers is a transport the later sub-phases build on, and the proof — at three levels — that the
transport cannot write to a mailbox.

**`AGENTS.md` applies in full, and three of its rules are the reason this phase exists:**

- Rule 3, mail access is read-only. For Yahoo IMAP: `EXAMINE` never `SELECT`, `BODY.PEEK[]` never
  `BODY[]`, never `STORE`, `COPY`, `MOVE`, `EXPUNGE` or `APPEND`. §5's seam exposes **only** read
  methods, and §7 proves the wire bytes.
- Rule 6, secrets come only from the Keychain. `mailroom.imap` imports no keychain and reads no
  secret; it takes a password as an argument and never logs, formats or echoes it. The
  `yahoo.<account>.app-password` name belongs to 5d.
- Rule 7, no network in tests. `tests/conftest.py`'s `no_network` (`:16-36`) stays in force. The one
  test in this phase that opens a socket binds `127.0.0.1`, which that fixture allows and
  `docs/testing.md:17` explicitly sanctions ("A test that needs an HTTP answer starts its own server
  on 127.0.0.1"). The `pip install` in §8 AC1 is a **development** action, not a runtime or test one:
  see D4.

Also binding: rule 4, email text stays on this machine — §5's error contract and §7's logging test
exist because `imapclient` embeds raw server responses in its exception messages and can log protocol
traffic, and a FETCH response *is* email text.

## 1. Goal

`src/mailroom/` has no IMAP code of any kind, and `grep -rn "imap" src/` returns nothing today. Yahoo
has no modern mail API (`docs/ingestion.md:26`), so the third provider's transport is IMAP with an app
password — and that app password "cannot be limited to read-only, so the adapter enforces it in code"
(`docs/security-and-privacy.md:8`, which calls it "the weakest point in the access model" and "the
most sensitive secret the service holds").

The other two providers get read-only for free: Gmail's and Graph's OAuth scopes are read-only, so a
mistake in `gmail.py` or `outlook.py` cannot mark mail as read. Yahoo's app password grants full
mailbox access — send, move, delete, expunge — and only our own code stands between that credential
and the owner's mailbox. **That difference in kind is why the transport gets its own sub-phase, its
own spec and its own verifier PASS, ahead of any mail logic.**

This phase creates `src/mailroom/imap.py`: a narrow `ImapConnection` protocol with six read methods
and nothing else, an implementation that wraps `imapclient.IMAPClient` as a **private** attribute so
that library's `add_flags`, `set_flags`, `copy`, `move`, `append`, `delete_messages` and `expunge` are
unreachable from the rest of mailroom, and an error contract that turns every `imapclient` exception
into constant text plus the account name. It creates `tests/fakes/yahoo.py` with `FakeImap`, the
in-memory mailbox 5b and 5c will drive, which records every command literally and raises
`AssertionError` on any command outside the read surface.

The read-only guarantee is then proved three times over, because one proof is not enough once a
third-party library sits between mailroom and `imaplib`:

1. **Structurally** — no write method exists on the seam, and the `IMAPClient` instance is private
   (§7.3).
2. **At the library boundary** — a recorder stub in place of `IMAPClient` shows that mailroom calls
   `select_folder(folder, readonly=True)` and `fetch(..., ["BODY.PEEK[]"])` and never `select_folder`
   without `readonly`, never a bare `BODY[]` (§7.1).
3. **On the wire** — one test drives a real `IMAPClient` against a tiny server bound to `127.0.0.1`
   and asserts the literal bytes `EXAMINE INBOX` and `BODY.PEEK[` arrive, and that `SELECT `,
   `BODY[`, `STORE`, `COPY`, `MOVE`, `EXPUNGE` and `APPEND` never do (§7.2).

Level 3 exists because levels 1 and 2 both trust `imapclient`'s internals to map `readonly=True` to
`EXAMINE`. A patch release that changed that would pass levels 1 and 2 and silently mark the owner's
mail as read. Level 3 is the only proof that does not depend on the library behaving as documented.

## 2. Out of scope

- **Everything Yahoo-specific.** No `src/mailroom/yahoo.py`, no `yahoo_sync.py`, no `yahoo_login.py`.
  No `MAILROOM_YAHOO_ACCOUNTS`, no `yahoo_accounts` field in `config.py`, no `YAHOO` entry in
  `providers.py`, no opener in `service.py`, no `yahoo-login` in `cli.py`.
- **The Yahoo IMAP host.** `imap.mail.yahoo.com` does not appear in this phase. `open_connection`
  takes a host; the constant is 5b's (D6).
- **Any Keychain read or secret name.** `mailroom.imap` does not import `mailroom.keychain` (D7).
- **Mail semantics**: `Message-ID` provider ids, the `References`/`In-Reply-To` thread derivation, the
  `UIDVALIDITY`-plus-last-UID bookmark, the first-run and catch-up windows, the inbox link, dedup.
  Those are 5b and 5c. This phase returns raw bytes, UIDs and an `INTERNALDATE`; it interprets none of
  them.
- **Any change to an existing `src/mailroom/` file.** Not one line. `mail_sync.py`'s `Source` protocol
  and its `Literal["history", "delta"]` are widened in **5c**, not here.
- **IMAP `IDLE`.** `imapclient` offers `idle()`, `idle_check()` and `idle_done()`; mailroom polls and
  uses none of them (D14, owner answer F).
- **Any second mailbox.** The seam can open `INBOX` and nothing else, which is also how Yahoo's Bulk
  (spam) folder stays unreadable (`docs/ingestion.md:36,41`). No folder-listing method exists.
- **An `ssl=False` path in shipping code.** Confined to the one wire test; AC14 is the machine check.
- **Re-pinning or upgrading any existing dependency.** Exactly one line is added to
  `pyproject.toml:6-12` and no existing specifier changes.
- **The roadmap's stage 5 restructure.** It is a **separate docs-only commit before this phase**
  (D15). §10 holds its exact text; the coder of 5a does not apply it.

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | stdlib `imaplib` or a library? | **`IMAPClient`**, against `@spec`'s recommendation and with the owner's explicit decision (round 2, A). It is used only for what it helps with — response parsing, search-criteria encoding and UID mode. Transport policy, TLS, timeouts, error text and the read-only surface stay mailroom's own. `imapclient` wraps stdlib `imaplib` internally, so this is a parsing dependency, not a protocol one. |
| D2 | The specifier and its home | `"IMAPClient>=4.3,<5"` in `[project] dependencies` (`pyproject.toml:6-12`), matching the house `>=floor,<next major` style of all five existing entries. Not in `dev`: `mailroom.imap` imports it at runtime. There is no lock or constraints file in the repository, and nothing under `scripts/` reads the dependency list, so nothing else needs updating. (Round 2, A) |
| D3 | The verified package facts | The owner verified `https://pypi.org/pypi/IMAPClient/json` on 2026-12-27: latest **4.3.0**, released 2026-11-17; licence **BSD-3-Clause**; `requires_dist` is **null** — no dependencies; `requires_python` is `>=3.8.0`; the vulnerabilities list is empty; the release line is active (4.0.0 Sep 2026, 4.0.1, 4.1.0, 4.2.0 and 4.3.0 Nov 2026); the README states it is heavily tested against Yahoo among others and that it uses `imaplib` internally. **`@spec` did not verify these and had no web access; they are the owner's.** `@spec`'s earlier `<4` bound was wrong — the current major is 4. (Round 2, C) |
| D4 | Who installs it, and the network allowance | The coder, as **numbered step 1** of §8: `.venv/bin/python -m pip install "IMAPClient==4.3.0"`, after editing `pyproject.toml`. This is the `AGENTS.md` carve-out "do not reinstall packages **unless the spec has a step for it**". **This one command reaches `pypi.org`. It is a development action.** `AGENTS.md` rule 7 governs *runtime and test* network: no shipped code and no test in this phase opens any connection except the wire test's `127.0.0.1` socket, and `tests/conftest.py:16-36` enforces that. **No other network access is authorised** — not to Yahoo, not to any IMAP server, not to a package index for any other package. (Round 2, B) |
| D5 | What if the install shows a dependency? | The coder records the full output of `.venv/bin/python -m pip show IMAPClient` in `docs/progress.md` (§8 AC2). If `Requires:` is anything but empty, **stop and report** — the owner approved a zero-dependency package, and anything else is a new decision, not a coder's judgement call. (Round 2, C) |
| D6 | Is the module Yahoo-named or neutral? | Neutral: `src/mailroom/imap.py`, a transport like `token_http.py`, with no Yahoo string in it. It is **not** registered in `providers.py` and nothing imports it yet; 5b's `yahoo.py` is its only future caller, and that is where `imap.mail.yahoo.com`, port and account policy live. This is a design choice beyond the roadmap row's wording ("Yahoo adapter") and is flagged in §9. (Round 1, G) |
| D7 | Where does the password come from? | `open_connection` takes `user` and `password` as arguments. `mailroom.imap` does **not** import `mailroom.keychain` and knows no secret name; 5d reads `yahoo.<account>.app-password` and 5b passes it in. The same shape as `GmailClient(account, client)` receiving a configured client. AC13 checks the absent import. |
| D8 | What does the seam expose? | Exactly six read methods — `examine_inbox`, `search_since`, `search_above`, `peek_headers`, `peek_raw`, `close` — and nothing else. The `IMAPClient` instance is a private `_client` attribute. `examine_inbox` takes no folder argument, so no mailbox but `INBOX` is reachable and Yahoo's Bulk folder cannot be opened even by mistake. (Round 2, G) |
| D9 | How is `EXAMINE` proved? | Three ways, §1's list: structural (§7.3), a recorder stub at the library boundary (§7.1), and **one narrow test driving a real `IMAPClient` with `ssl=False` against a `127.0.0.1` server that captures the literal bytes** (§7.2). The third is beyond `@spec`'s original recommendation and is the owner's explicit choice. `ssl=False` is confined to that one test and forbidden in `src/` by AC14. (Round 2, D) |
| D10 | How is the connection built? | `IMAPClient(host, port=PORT, ssl=True, ssl_context=ssl.create_default_context(), timeout=TIMEOUT, use_uid=True)` with `PORT = 993` and `TIMEOUT = 30`, every value explicit rather than inherited from the library's defaults. 30 seconds matches `new_http`'s timeout, pinned in `docs/reviews/phase-04c-outlook-login.md:38`. (Round 2, E) |
| D11 | How do `imapclient`'s exceptions map? | Caught at the seam: `imapclient.exceptions.IMAPClientError` (the base of its hierarchy), `OSError` (which covers `socket.timeout` and `ConnectionError`) and `ssl.SSLError`. Re-raised as `ImapAuthError` or `ImapError` carrying **constant text plus the account name, and for a command failure one of mailroom's own literal command labels**. Never chained with `from exc`, never formatted into the message, never logged. The reason is rule 4: `imapclient`'s `LoginError` carries the server's raw rejection and a FETCH-time error can carry email text. (Round 2, F) |
| D12 | Can the library log email text? | `imapclient` logs protocol traffic through its own `logging` logger, and `imaplib` has a module-level `Debug` global. Mailroom configures neither. §7.3's `test_nothing_raises_the_imapclient_logger_to_debug` pins it, and AC15 greps `src/` for any logging configuration. (Round 2, F) |
| D13 | What does `FakeImap` guarantee? | It mirrors the six-method surface with its own dataclasses (it imports nothing from mailroom, `docs/testing.md:25`), **records every command as a literal string** in `commands`, and raises `AssertionError` from `__getattr__` for any attribute outside that surface — so `add_flags`, `copy`, `move`, `append`, `delete_messages`, `expunge`, `store`, `select_folder` and `fetch` all fail loudly, including names nobody anticipated. It also refuses to record a body fetch whose item string lacks `.PEEK`. **The authoritative `PEEK` proof is §7.2's wire test**; the fake's check is a mirror that keeps a future seam method honest. (Round 2, G, and the owner's fold-in list) |
| D14 | Polling or `IDLE`? | Polling, through the existing `mailroom run` loop. No `idle()` call anywhere. (Round 1, F) |
| D15 | Who edits the roadmap? | A **separate docs-only commit before 5a** applies §10's stage 5 restructure and status line. The 5a coder then changes **only** the `5a` bullet's trailing status word from `Planned.` to `Implemented.`; the status line and the move to `Done.` belong to the commit that carries the verifier's PASS, the house convention recorded in `docs/reviews/phase-04s-organize-fakes-and-behavior-tests.md:51`. (Round 2, H — the owner chose B over `@spec`'s A.) |
| D16 | What still needs verifying from the library? | Four facts `@spec` could not check (no web access): that `select_folder(folder, readonly=True)` reaches `EXAMINE`; that `fetch` passes `BODY.PEEK[...]` through and returns it under the `b"BODY[]"` key; the exact 4.3.0 constructor signature; and whether `INTERNALDATE` comes back naive-UTC or aware. §8 AC3 makes the coder read the **installed** source and record what it says, and §5's wrapper handles both datetime shapes. Any mismatch with §5 is a spec gap: stop and report (§9). |

## 4. Files

### Create

| Path | Contents |
| --- | --- |
| `src/mailroom/imap.py` | The whole phase's production code: `ImapError`, `ImapAuthError`, the four message constants, `PORT`, `TIMEOUT`, `INBOX`, `FIELD_MESSAGE`, `InboxState`, `PeekedHeaders`, the `ImapConnection` protocol, `ImapClientConnection` and `open_connection`. §5 gives every signature. |
| `tests/fakes/yahoo.py` | `FakeImap`, `FakeInboxState`, `FakeHeaders`. Imports nothing from `mailroom` (`docs/testing.md:25`). §5 gives its surface. |
| `tests/integration/test_imap.py` | The wrapper against a recorder stub: 14 tests (§7.1). |
| `tests/integration/test_imap_wire.py` | The literal-bytes proof: a module-level `_Server` helper and 1 test (§7.2). |
| `tests/unit/test_imap_read_only.py` | The structural and fake proofs: 7 tests (§7.3). |

### Modify

| Path | Change |
| --- | --- |
| `pyproject.toml` | One line added to `dependencies` (`:6-12`): `    "IMAPClient>=4.3,<5",` after `"websockets>=17.3,<18",`. Nothing else in the file changes — not `requires-python`, not `dev`, not a `[tool.*]` section. |
| `tests/fakes/__init__.py` | `from tests.fakes.yahoo import FakeImap` in import order, and `"FakeImap",` in `__all__` in alphabetical order (between `FakeGraph` and `FakeKeychain`). **This edits a file 4s created**; it is the mechanism `docs/testing.md:25` requires and the roadmap's "Add its fake in the provider-specific test module established by 4s" (`:58`) anticipates. Flagged in §9. |
| `scripts/critical_modules.txt` | `imap.py` appended as a new line. |
| `docs/testing.md` | One bullet added to the critical-modules list (§5 gives the text); `:29` requires a phase that adds a critical module to add it "there and here". |
| `docs/decisions.md` | One row added to the table, after the `Gateway library` row (`:48`), per §5. **Beyond the original roadmap row and owner-approved** (round 2, A), because `decisions.md` currently argues standard-library-first in three places (`:21`, `:31`, `:48`) and would otherwise contradict the code. |
| `docs/progress.md` | The Phase 5a entry appended, per §5. |
| `docs/roadmap.md` | **Only** the `5a` bullet's trailing `Planned.` → `Implemented.` (D15). The status line (`:5`), the build-order line (`:11`) and every other bullet are left byte-identical. |

**Not modified, and checked:** `scripts/check.py` (nothing in it reads the dependency list; the
critical-coverage step reads `critical_modules.txt` at `:198`, which the new line feeds automatically),
`tests/sections.toml` (the three new test files match `core`'s catch-all, which is where a transport
module's tests belong), `tests/conftest.py`, `tests/support.py`, `src/mailroom/mail_sync.py`,
`src/mailroom/providers.py`, `src/mailroom/config.py`, `src/mailroom/service.py`,
`src/mailroom/cli.py`, `src/mailroom/schema.py`, and every existing fake and test.

## 5. Interfaces

### `src/mailroom/imap.py`

```python
"""A read-only IMAP session: EXAMINE the inbox, search by UID, peek without marking mail read."""

PORT = 993
TIMEOUT = 30
INBOX = "INBOX"

SIGN_IN_FAILED = "imap sign-in failed"
CONNECTION_FAILED = "imap connection failed"
COMMAND_FAILED = "imap command failed"
FIELD_MESSAGE = "invalid header field"

_FIELD = re.compile(r"[A-Z][A-Z0-9-]{0,63}")


class ImapError(Exception): ...
class ImapAuthError(ImapError): ...


@dataclass(frozen=True)
class InboxState:
    uid_validity: int
    uid_next: int
    exists: int


@dataclass(frozen=True)
class PeekedHeaders:
    uid: int
    headers: bytes
    internal_date: datetime


class ImapConnection(Protocol):
    def examine_inbox(self) -> InboxState: ...
    def search_since(self, day: date) -> tuple[int, ...]: ...
    def search_above(self, uid: int) -> tuple[int, ...]: ...
    def peek_headers(
        self, uids: Sequence[int], fields: Sequence[str]
    ) -> tuple[PeekedHeaders, ...]: ...
    def peek_raw(self, uid: int) -> bytes | None: ...
    def close(self) -> None: ...


class ImapClientConnection:
    def __init__(self, account: str, client: Any) -> None: ...


def open_connection(
    account: str, host: str, user: str, password: str, *, port: int = PORT, timeout: int = TIMEOUT
) -> ImapClientConnection: ...
```

`ImapClientConnection.__init__` stores `self._account = account` and `self._client = client` and
does nothing else. **`client` is typed `Any` deliberately**: it is an `imapclient.IMAPClient` in
production and a recorder stub in tests, and typing it as the concrete class would make the stub a
lie. The attribute is private, so no caller can reach `add_flags`, `copy`, `move`, `append`,
`delete_messages` or `expunge` through it (D8, AC11).

**Behaviour, method by method.** Every one wraps its library call in the error contract below.

| Method | What it calls on `self._client` | What it returns |
| --- | --- | --- |
| `examine_inbox` | `select_folder(INBOX, readonly=True)` | `InboxState(uid_validity=int(reply[b"UIDVALIDITY"]), uid_next=int(reply[b"UIDNEXT"]), exists=int(reply[b"EXISTS"]))`. A missing key raises `ImapError` with the `COMMAND_FAILED` text and the label `examine`. |
| `search_since` | `search(["SINCE", day])` | `tuple(sorted(int(uid) for uid in reply))`. IMAP's `SINCE` is **date-only**; narrowing to an exact moment is 5c's job, not the seam's, and the method name says `day`. |
| `search_above` | `search(["UID", f"{uid + 1}:*"])` | `tuple(sorted(found for found in ... if found > uid))`. The filter is required, not belt-and-braces: IMAP's `n:*` returns the highest existing UID even when it is **below** `n`, so without it an empty inbox tail would re-report the last message every poll. |
| `peek_headers` | `fetch(list(uids), [_item(fields), "INTERNALDATE"])` where `_item(fields)` is `f"BODY.PEEK[HEADER.FIELDS ({' '.join(fields)})]"` | One `PeekedHeaders` per uid in `uids` order, skipping a uid the reply does not carry. `headers` is the reply's `b"BODY[HEADER.FIELDS (...)]"` value; `internal_date` is normalised per the rule below. Each field is checked against `_FIELD` first; a field that fails raises `ValueError(FIELD_MESSAGE)` **before any command is sent**, so nothing from a caller can be spliced into an IMAP command line. |
| `peek_raw` | `fetch([uid], ["BODY.PEEK[]"])` | `reply[uid][b"BODY[]"]` as `bytes`, or `None` when the reply has no entry for that uid — the message was expunged between the search and the fetch, which is normal and must not raise. |
| `close` | `logout()` | `None`. Idempotent: the first call sets `self._closed = True`, a second returns at once, and an exception from `logout()` is swallowed — a failed goodbye must not mask the caller's own error or leave a half-closed object. |

**`INTERNALDATE` normalisation.** The wrapper accepts either shape (D16): a naive value is read as UTC
with `value.replace(tzinfo=UTC)`, an aware one with `value.astimezone(UTC)`. Both branches are covered
by §7.1. `PeekedHeaders.internal_date` is always timezone-aware UTC, which is what `mail_sync.Fetched`
needs (`src/mailroom/mail_sync.py:36`).

**The error contract** (D11). Each method body is:

```python
_FAILURES = (IMAPClientError, OSError, ssl.SSLError)

try:
    ...
except _FAILURES:
    raise ImapError(f"{COMMAND_FAILED}: {self._account}: {label}") from None
```

A tuple, not a `|` union: `except A | B` is not valid syntax. `ssl.SSLError` subclasses `OSError`, so
it is already covered — it is named anyway, because the rule that matters is "every library exception
becomes constant text", and a reader should not have to know the hierarchy to see that `ssl` failures
are handled. `label` is one of mailroom's own literals — `"examine"`, `"search"`, `"headers"` or
`"raw"`. In
`open_connection`, a failure constructing or connecting raises
`ImapError(f"{CONNECTION_FAILED}: {account}")` and a failure in `login(user, password)` raises
`ImapAuthError(f"{SIGN_IN_FAILED}: {account}")`, after closing the half-open client so no socket is
left behind. **`from None` on every one.** `raise ... from exc` would print the library's original
message in any traceback, and that message can carry the server's rejection text or part of a FETCH
response; `str(exc)` never reaches a message, a log or a return value. The account name is the only
variable part, exactly as `keychain.py:30,32` names a secret and nothing more.

`open_connection` catches the same three exception types around both the constructor and the login,
and nothing else: a `ValueError` from our own field check is a programming error and propagates.

### `tests/fakes/yahoo.py`

```python
"""An in-memory IMAP mailbox. Read commands only; every other attribute fails. No mailroom import."""

@dataclass(frozen=True)
class FakeInboxState:
    uid_validity: int
    uid_next: int
    exists: int


@dataclass(frozen=True)
class FakeHeaders:
    uid: int
    headers: bytes
    internal_date: datetime


class FakeImap:
    def __init__(self, *, uid_validity: int = 1) -> None: ...
    def add_message(self, uid: int, raw: bytes, *, internal_date: datetime) -> None: ...
    def set_uid_validity(self, value: int) -> None: ...
    # the read surface, matching mailroom.imap.ImapConnection
    def examine_inbox(self) -> FakeInboxState: ...
    def search_since(self, day: date) -> tuple[int, ...]: ...
    def search_above(self, uid: int) -> tuple[int, ...]: ...
    def peek_headers(self, uids: Sequence[int], fields: Sequence[str]) -> tuple[FakeHeaders, ...]: ...
    def peek_raw(self, uid: int) -> bytes | None: ...
    def close(self) -> None: ...
    def __getattr__(self, name: str) -> object: ...
```

Public attributes: `uid_validity`, `messages: dict[int, bytes]`, `internal_dates: dict[int, datetime]`,
`commands: list[str]`, `closed: bool`. It returns **its own** dataclasses, not mailroom's, because the
`ImapConnection` protocol is structural and nothing anywhere does an `isinstance` check on it; this is
how the fake keeps `docs/testing.md:25`'s "imports nothing from `mailroom`".

`commands` holds one literal string per call, which is what 5b's and 5c's tests will assert on:

| Call | Recorded |
| --- | --- |
| `examine_inbox()` | `"EXAMINE INBOX"` |
| `search_since(date(2026, 12, 24))` | `"UID SEARCH SINCE 24-Dec-2026"` |
| `search_above(41)` | `"UID SEARCH UID 42:*"` |
| `peek_headers((7, 9), ("DATE", "FROM"))` | `"UID FETCH 7,9 BODY.PEEK[HEADER.FIELDS (DATE FROM)] INTERNALDATE"` |
| `peek_raw(7)` | `"UID FETCH 7 BODY.PEEK[]"` |
| `close()` | `"LOGOUT"` |

`peek_headers` and `peek_raw` build that item string themselves and `assert ".PEEK[" in item` before
recording it, so a future seam method that fetched a body without peeking would fail inside the fake
too (D13).

`__getattr__` is the catch-all refusal:

```python
def __getattr__(self, name: str) -> object:
    if name.startswith("_"):
        raise AttributeError(name)
    raise AssertionError(f"mail is read-only: {name}")
```

The `_`-prefixed escape keeps `copy`, pickling and pytest's introspection from turning into confusing
failures, while every mailbox-mutating name `imapclient` offers — `add_flags`, `remove_flags`,
`set_flags`, `copy`, `move`, `append`, `delete_messages`, `expunge`, `create_folder`, `delete_folder`,
`rename_folder` — plus `select_folder`, `store` and `fetch` raise `AssertionError` with constant text.
Because it refuses by exclusion rather than by a list, a name nobody anticipated fails too.

### `tests/fakes/__init__.py`

```python
from tests.fakes.yahoo import FakeImap
```

in import order (after `tests.fakes.tasks`), and `"FakeImap",` in `__all__` between `"FakeGraph",` and
`"FakeKeychain",`.

### `scripts/critical_modules.txt`

`imap.py` on its own line, appended after the last entry.

### `docs/testing.md` critical-modules bullet

Added after the `send_loop.py` bullet (`:65-66`), in the same style:

```
- `imap.py` (the read-only IMAP seam: EXAMINE not SELECT, BODY.PEEK not BODY, no write command
  reachable, and errors that echo no server text; Phase 5a)
```

### `docs/decisions.md` row

Added after the `Gateway library` row (`:48`):

```
| IMAP library | `IMAPClient`, wrapped behind a read-only seam of six methods | Its response parsing and UID mode are the fiddly part; the mailbox-writing methods are unreachable because the client instance is private | Standard library `imaplib` |
```

### `docs/progress.md` entry

```
## Phase 5a: the read-only IMAP seam (<the date the coder finishes>)
- Tests: 1921 -> 1943 (given 22)
- New public names: mailroom.imap.ImapConnection, ImapClientConnection, InboxState, PeekedHeaders, ImapError, ImapAuthError, open_connection, PORT, TIMEOUT, INBOX, SIGN_IN_FAILED, CONNECTION_FAILED, COMMAND_FAILED, FIELD_MESSAGE; tests.fakes.yahoo.FakeImap
- Changed files: 12
- Deviations:
  - <the pip show output, verbatim on one line, per AC2; and the four D16 facts as the installed source states them, per AC3>
- Follow-ups:
  - <the check_reports count, per AC18>
```

The `- Tests:` line's shape is what `src/mailroom/reports.py:34` requires. 1921 is 4t's verified total
(`docs/progress.md:476`). If the observed total is not 1943, the coder reports the actual number and
names the missing or extra case rather than editing the line to agree (AC17).

## 6. Data flow

One read-only session, naming every function. Nothing in this phase calls it yet; 5b will.

1. **Open.** A caller (5b's `open_yahoo`, later) has a host, a user and a password and calls
   `imap.open_connection(account, host, user, password)`. It builds
   `imapclient.IMAPClient(host, port=993, ssl=True, ssl_context=ssl.create_default_context(),
   timeout=30, use_uid=True)` (D10). `create_default_context()` means certificate verification and
   hostname checking are on, asserted in §7.1 rather than assumed.
2. **Sign in.** `client.login(user, password)`. On any `IMAPClientError`, `OSError` or `ssl.SSLError`
   the client is closed and `ImapAuthError(f"{SIGN_IN_FAILED}: {account}")` is raised, with
   `from None` so the server's rejection text cannot reach a traceback. On success the wrapper
   `ImapClientConnection(account, client)` is returned; the client is private from here on.
3. **Open the inbox read-only.** `conn.examine_inbox()` calls
   `select_folder("INBOX", readonly=True)` — `EXAMINE`, never `SELECT` — and returns
   `InboxState(uid_validity, uid_next, exists)`. The `uid_validity` is what 5c will compare against
   its stored bookmark; the seam neither stores nor interprets it.
4. **List.** Either `conn.search_since(day)` (`UID SEARCH SINCE <day>`, whole days only) for a first
   run or catch-up, or `conn.search_above(uid)` (`UID SEARCH UID <uid+1>:*`, filtered to strictly
   greater) to resume. Both return a sorted tuple of UIDs and nothing else.
5. **Peek the headers.** `conn.peek_headers(uids, fields)` validates each field against `_FIELD`,
   builds `BODY.PEEK[HEADER.FIELDS (...)]`, asks for it together with `INTERNALDATE`, and returns one
   `PeekedHeaders` per uid the server answered for, with `internal_date` normalised to aware UTC.
   **No flag changes**, because `PEEK` is what `\Seen` turns on without. 5c uses this to learn each
   message's `Message-ID` before deciding whether it needs the body at all, which is also how dedup
   avoids fetching a body it already has.
6. **Peek the body.** `conn.peek_raw(uid)` returns the whole RFC 822 message as `bytes`, or `None`
   when it has gone. Those bytes are what `mime.parse_message` will receive in 5c; the seam does not
   parse, decode, log or truncate them.
7. **Close.** `conn.close()` calls `logout()` once, swallows any failure, and is safe to call again.

Steps 3 to 6 are the only commands this code can send. There is no method that moves, copies, flags,
deletes, expunges, appends or lists folders, and no way to reach one through the wrapper.

## 7. Tests

Synthetic data only, offline, deterministic. Expected values are literal whole strings, tuples and
dicts (`docs/testing.md:24`). Every RFC 822 fixture is invented: addresses end in `.test`, subjects
and bodies are made up, and no value is copied from a mailbox or the data folder.

The recorder stub used by §7.1 is file-local to `tests/integration/test_imap.py`: a small class with
`select_folder`, `search`, `fetch`, `login` and `logout` that appends `(name, args, kwargs)` to a
`calls` list and returns a scripted reply, with an `error` attribute that makes the next call raise.
It is **not** added to `tests/fakes/` — it stands in for a third-party class, not for an outside
system, and `tests/fakes/` holds the latter (`docs/testing.md:19`).

### 7.1 `tests/integration/test_imap.py` — 14 tests

| Test | What it pins |
| --- | --- |
| `test_the_connection_is_built_with_tls_and_a_timeout` | With `imapclient.IMAPClient` monkeypatched to a recorder class, `open_connection("personal", "imap.example.test", "someone@example.test", "pw")` constructs it with the literal kwargs `port=993`, `ssl=True`, `timeout=30`, `use_uid=True`, and an `ssl_context` whose `check_hostname` is `True` and whose `verify_mode` is `ssl.CERT_REQUIRED`. `login` is then called once with the user and password. (D10) |
| `test_the_inbox_is_opened_read_only` | `examine_inbox()` produces exactly one call, `("select_folder", ("INBOX",), {"readonly": True})`, and returns `InboxState(uid_validity=12, uid_next=40, exists=3)` from the scripted reply. The recorder's `calls` contains no `select_folder` without `readonly=True`. |
| `test_an_inbox_reply_missing_a_key_is_refused` | A reply without `b"UIDVALIDITY"` raises `ImapError` whose `str` is exactly `"imap command failed: personal: examine"`. |
| `test_a_search_since_asks_for_whole_days` | `search_since(date(2026, 12, 24))` calls `search(["SINCE", date(2026, 12, 24)])` and returns the sorted tuple of the reply's UIDs. |
| `test_a_search_above_a_uid_ignores_the_wildcard_tail` | `search_above(41)` calls `search(["UID", "42:*"])`, and a reply of `[41]` — IMAP's `n:*` answering with the highest existing UID below `n` — returns `()`, while `[42, 45]` returns `(42, 45)`. |
| `test_headers_are_peeked_with_the_requested_fields` | `peek_headers((7, 9), ("DATE", "FROM", "MESSAGE-ID"))` calls `fetch([7, 9], ["BODY.PEEK[HEADER.FIELDS (DATE FROM MESSAGE-ID)]", "INTERNALDATE"])` and returns two `PeekedHeaders` in uid order with the reply's literal header bytes. |
| `test_a_uid_the_reply_skips_is_left_out` | A reply carrying only uid 7 of the two asked for returns one `PeekedHeaders`, for 7, with no error. |
| `test_an_internal_date_without_a_zone_is_read_as_utc` | A naive `INTERNALDATE` comes back as the same wall time with `tzinfo=UTC`. |
| `test_an_internal_date_with_a_zone_becomes_utc` | An aware `INTERNALDATE` at `+02:00` comes back converted to UTC. |
| `test_an_invalid_header_field_is_refused_before_any_command` | `peek_headers((7,), ("DATE", "FROM: x\r\nAPPEND"))` raises `ValueError` whose `str` is exactly `"invalid header field"`, and the recorder's `calls` is **empty** — nothing was sent. Lower case and an over-long field are refused the same way. |
| `test_a_body_is_peeked_and_returned_as_bytes` | `peek_raw(7)` calls `fetch([7], ["BODY.PEEK[]"])` and returns the reply's `b"BODY[]"` value unchanged, byte for byte, including its CRLFs. |
| `test_a_message_the_server_no_longer_has_gives_none` | An empty `fetch` reply returns `None` and raises nothing. |
| `test_a_failure_names_only_the_account_and_the_command` | Parametrized over `IMAPClientError("server said: user@real.example BAD")`, `OSError("connect: 10.0.0.1")` and `ssl.SSLError("cert for mail.real.example")`, and over the four labels: each raises `ImapError` whose `str` is exactly `"imap command failed: personal: <label>"`, whose `__cause__` is `None` and whose `__suppress_context__` is `True` (what `from None` sets, so no traceback prints the original), and **whose message contains none of the original text** (asserted by searching for a distinctive word of each). A `LoginError` during `open_connection` raises `ImapAuthError("imap sign-in failed: personal")` and the half-open client's `logout` was called; a constructor failure raises `ImapError("imap connection failed: personal")`. |
| `test_closing_twice_is_safe` | `close()` calls `logout()` once; a second `close()` adds no call; a `logout()` that raises is swallowed and `close()` still returns `None`. |

### 7.2 `tests/integration/test_imap_wire.py` — 1 test

`test_examine_and_peek_are_what_reach_the_server` (D9, the owner's round-2 D answer).

A module-level `_Server` helper binds a socket to `127.0.0.1` on port 0, accepts one connection on a
daemon thread, and speaks the minimum IMAP a session needs: the greeting, `CAPABILITY`, `LOGIN` OK,
`EXAMINE` OK with a `UIDVALIDITY`/`UIDNEXT`/`EXISTS` block, `UID SEARCH` with one uid, `UID FETCH`
with a small synthetic message, and `LOGOUT`. It records **every line the client sends**, decoded as
ASCII, in `self.lines`.

The test constructs the wrapper directly over a real client —
`ImapClientConnection("personal", imapclient.IMAPClient("127.0.0.1", port=port, ssl=False, use_uid=True, timeout=5))`
— runs `examine_inbox()`, `search_above(0)`, `peek_headers((1,), ("DATE", "FROM"))`, `peek_raw(1)` and
`close()`, and asserts on the captured lines:

- one line contains `"EXAMINE INBOX"`;
- one line contains `"BODY.PEEK[HEADER.FIELDS (DATE FROM)]"` and one contains `"BODY.PEEK[]"`;
- **no** line contains `"SELECT "`, `" STORE"`, `" COPY"`, `" MOVE"`, `"EXPUNGE"` or `"APPEND"`;
- **no** line contains `"BODY["` that is not preceded by `"BODY.PEEK["` — asserted by removing every
  `"BODY.PEEK["` occurrence from the joined transcript and then asserting `"BODY["` is absent.

`ssl=False` appears **only here**, and only because a TLS listener would need a certificate to prove
something about plaintext command bytes. `no_network` permits the bind and connect because the host is
`127.0.0.1` (`tests/conftest.py:11,22-33`), and `docs/testing.md:17` already sanctions a local server.
The server thread is joined in a `finally`, and the socket closed, so no test leaks a listener.

This is the one test in the phase that would catch an `imapclient` release changing what `readonly=True`
means.

### 7.3 `tests/unit/test_imap_read_only.py` — 7 tests

| Test | What it pins |
| --- | --- |
| `test_the_seam_exposes_only_read_methods` | The set of public callables on `ImapClientConnection` equals the literal `{"examine_inbox", "search_since", "search_above", "peek_headers", "peek_raw", "close"}`. A seventh public method fails this test. |
| `test_no_write_command_exists_on_the_connection` | Parametrized over `add_flags`, `remove_flags`, `set_flags`, `copy`, `move`, `append`, `delete_messages`, `expunge`, `store`, `create_folder`, `delete_folder`, `rename_folder`, `select_folder`, `fetch`, `search`, `idle`: `hasattr(conn, name) is False` for every one. |
| `test_the_imapclient_instance_stays_private` | `"_client" in vars(conn)`, and no public attribute of `conn` returns the client object — checked by iterating the public names and asserting none `is` the stub. |
| `test_the_fake_refuses_every_write_command` | The same parametrized name list against `FakeImap`: each raises `AssertionError` whose `str` is `f"mail is read-only: {name}"`, and `fake.commands` stays empty. |
| `test_the_fake_records_every_command_literally` | A `FakeImap` with two synthetic messages, driven through all six read methods, has `commands` equal to the literal six-element list in §5's table, and `messages`/`internal_dates` unchanged by any read. |
| `test_nothing_raises_the_imapclient_logger_to_debug` | After `import mailroom.imap`: `logging.getLogger("imapclient").level == logging.NOTSET`, that logger has no handler, and `imaplib.Debug == 0`. (D12) |
| `test_the_yahoo_fake_imports_nothing_from_mailroom` | `ast.parse` of `tests/fakes/yahoo.py`: no `Import` or `ImportFrom` node names a module starting with `mailroom`. (`docs/testing.md:25`) |

### 7.4 Count

| Source | New collected cases |
| --- | --- |
| `tests/integration/test_imap.py` (§7.1) | 14 |
| `tests/integration/test_imap_wire.py` (§7.2) | 1 |
| `tests/unit/test_imap_read_only.py` (§7.3) | 7 |
| **Total** | **22** |

14 + 1 + 7 = **22 new collected tests**. The suite goes 1921 → **1943**.

Parametrized cases are counted as one each in the table above only where the parametrize list is the
test's whole body; `test_no_write_command_exists_on_the_connection`,
`test_the_fake_refuses_every_write_command` and `test_a_failure_names_only_the_account_and_the_command`
collect one case **per id**. The coder reports the observed total and, if it is not 1943, which
parametrize expansion accounts for the difference, rather than editing the line (AC17). This is the
one number in the spec most likely to need correcting, and §9 says so.

## 8. Acceptance criteria

Every command runs from the repository root with `.venv/bin/python`. AC1 to AC3 are the numbered
install steps and run **before** any other work.

1. **AC1 — The dependency is declared and installed, and nothing else moved.** `pyproject.toml:6-12`
   gains exactly the line `    "IMAPClient>=4.3,<5",`; `git diff -U0 -- pyproject.toml | grep "^-"`
   returns only the file header, so no existing specifier changed. Then
   `.venv/bin/python -m pip install "IMAPClient==4.3.0"` runs once, and
   `.venv/bin/python -c "import imapclient; print(imapclient.__version__)"` prints `4.3.0`. **This is
   the only command in this phase that reaches the network, it reaches only `pypi.org`, and no other
   network access is authorised** (D4).
2. **AC2 — The package is what the owner approved.**
   `.venv/bin/python -m pip show IMAPClient` prints `Version: 4.3.0`, a BSD-3-Clause licence, and an
   **empty** `Requires:`. Its output goes verbatim into the `docs/progress.md` entry. If `Requires:`
   names anything, the coder **stops and reports** instead of continuing (D5). The freeze check also
   holds: `.venv/bin/python -m pip list --format=freeze` is the same set as before this phase **plus
   `IMAPClient==4.3.0` only**. `pygame_ce==2.5.8` is in that list already and is **pre-existing**, not
   this phase's doing — it is in no `pyproject.toml` entry today.
3. **AC3 — The four unverified library facts are checked against the installed source, and recorded.**
   The coder reads the installed `imapclient` and records, in the `docs/progress.md` entry, with file
   and line: (a) that `select_folder(folder, readonly=True)` reaches `EXAMINE`; (b) that `fetch`
   passes a `BODY.PEEK[...]` item through unchanged and that the reply key is `b"BODY[]"`; (c) the
   `IMAPClient.__init__` signature, confirming `port`, `ssl`, `ssl_context`, `timeout` and `use_uid`
   are accepted as D10 names them; (d) whether `INTERNALDATE` arrives naive or aware. **Any mismatch
   with §5 is a spec gap: stop and report, do not re-aim the code** (D16, §9).
4. **AC4 — The module exists with exactly §5's public surface.**
   `.venv/bin/python -c "import mailroom.imap as m; print(sorted(n for n in dir(m) if not n.startswith('_')))"`
   lists `COMMAND_FAILED`, `CONNECTION_FAILED`, `FIELD_MESSAGE`, `INBOX`, `ImapClientConnection`,
   `ImapConnection`, `ImapError`, `ImapAuthError`, `InboxState`, `PORT`, `PeekedHeaders`,
   `SIGN_IN_FAILED`, `TIMEOUT`, `open_connection` and the imported names it needs, and **no other
   mailroom-defined name**. `PORT == 993`, `TIMEOUT == 30`, `INBOX == "INBOX"`.
5. **AC5 — `EXAMINE`, never `SELECT`, at the library boundary.** In
   `tests/integration/test_imap.py`, `test_the_inbox_is_opened_read_only` asserts the recorded call is
   exactly `("select_folder", ("INBOX",), {"readonly": True})`. And
   `grep -n "select_folder" src/mailroom/imap.py` shows exactly one occurrence, with `readonly=True`
   on the same line.
6. **AC6 — `BODY.PEEK[]`, never `BODY[]`, at the library boundary.**
   `grep -n "BODY" src/mailroom/imap.py` shows only `"BODY.PEEK[]"`, the
   `f"BODY.PEEK[HEADER.FIELDS ({...})]"` builder, and the `b"BODY[]"` / `b"BODY[HEADER.FIELDS` reply
   **keys** — no request string containing `BODY[` without `.PEEK`.
7. **AC7 — `EXAMINE` and `BODY.PEEK` on the wire.**
   `.venv/bin/python -m pytest tests/integration/test_imap_wire.py -q` passes, and that test asserts
   the literal captured lines per §7.2, including that no line carries `SELECT `, ` STORE`, ` COPY`,
   ` MOVE`, `EXPUNGE`, `APPEND`, or a `BODY[` that is not part of `BODY.PEEK[`.
8. **AC8 — No write command is reachable.**
   `.venv/bin/python -m pytest tests/unit/test_imap_read_only.py -q` passes, and
   `grep -nE "add_flags|remove_flags|set_flags|\.copy\(|\.move\(|\.append\(|delete_messages|expunge|create_folder|delete_folder|rename_folder|\.store\(|\.idle" src/mailroom/imap.py`
   returns nothing.
9. **AC9 — No server text in any message.** `test_a_failure_names_only_the_account_and_the_command`
   passes, and `grep -nE "from exc|from error|str\(exc|\{exc|%s|format\(" src/mailroom/imap.py`
   returns nothing: every `raise` inside an `except` ends `from None`, and no exception's text is
   interpolated.
10. **AC10 — Nothing is logged.** `grep -nE "logging|logger|print\(|Debug" src/mailroom/imap.py`
    returns nothing, and `test_nothing_raises_the_imapclient_logger_to_debug` passes.
11. **AC11 — The seam is six methods and the client is private.**
    `test_the_seam_exposes_only_read_methods` and `test_the_imapclient_instance_stays_private` pass;
    `grep -n "self\._client" src/mailroom/imap.py` shows the attribute is only ever used inside
    `ImapClientConnection`'s own methods, and `grep -n "def [a-z]" src/mailroom/imap.py` lists exactly
    the six public methods plus `__init__`, `open_connection` and the `_`-prefixed helpers.
12. **AC12 — The fake is in place and imports nothing from mailroom.** `tests/fakes/yahoo.py` exists;
    `grep -n "mailroom" tests/fakes/yahoo.py` returns nothing;
    `test_the_yahoo_fake_imports_nothing_from_mailroom` passes;
    `.venv/bin/python -c "from tests.fakes import FakeImap; print(FakeImap.__module__)"` prints
    `tests.fakes.yahoo`; and `tests/fakes/__init__.py`'s `__all__` is alphabetical with `"FakeImap",`
    between `"FakeGraph",` and `"FakeKeychain",`.
13. **AC13 — No Yahoo semantics and no secret.**
    `grep -niE "yahoo|keychain|get_secret|app.?password|mail\.yahoo" src/mailroom/imap.py` returns
    nothing, and `git diff --name-only HEAD -- src/` lists **only** `src/mailroom/imap.py`.
14. **AC14 — TLS is on everywhere but the one wire test.** `grep -rn "ssl=False" src/` returns
    nothing; `grep -rln "ssl=False" tests/` returns exactly `tests/integration/test_imap_wire.py`;
    and `test_the_connection_is_built_with_tls_and_a_timeout` asserts `ssl=True` with a context whose
    `check_hostname` is `True` and `verify_mode` is `ssl.CERT_REQUIRED`.
15. **AC15 — The critical module is registered and fully covered.** `imap.py` appears in
    `scripts/critical_modules.txt` and as a bullet in `docs/testing.md`'s critical list, and
    `.venv/bin/python scripts/check.py`'s critical-coverage step reports **no missing line and no
    missing branch** for `src/mailroom/imap.py`.
16. **AC16 — The named tests exist.**
    `.venv/bin/python -m pytest tests/integration/test_imap.py tests/integration/test_imap_wire.py tests/unit/test_imap_read_only.py --collect-only -q`
    lists every test name in §7.1, §7.2 and §7.3, one for one, with no extra test function.
17. **AC17 — The census.** A full `.venv/bin/python -m pytest` collects and passes **1943**, from
    1921 before the phase, **22** given, itemized in §7.4. The `docs/progress.md` line reads
    `- Tests: 1921 -> 1943 (given 22)`. If the observed total differs, the coder reports the actual
    number and which parametrize expansion explains it, and does not edit the line to agree.
18. **AC18 — The report checker is unchanged, not clean.** The coder runs
    `.venv/bin/python scripts/check_reports.py` **before touching anything**, records the count it
    prints, and runs it again at the end: the count is **the same**, and none of the reported lines
    falls inside the new Phase 5a entry. (The count is a pre-existing backlog that 6b owns; the
    verifier's own review file will add one more of the same pre-existing kind, which is expected and
    is not a 5a defect. Do not pass `--phase`: it looks specs up under `docs/phases/` only,
    `src/mailroom/reports.py:207-212`.)
19. **AC19 — Documentation.** `docs/decisions.md` has §5's IMAP-library row after the
    `Gateway library` row; `docs/testing.md` has §5's critical-modules bullet; `docs/progress.md` has
    the Phase 5a entry with the date, the spec path, `- Changed files: 12`, the AC17 test line, the
    AC2 `pip show` output and the AC3 findings.
20. **AC20 — The roadmap.** Only the `5a` bullet's trailing word changes, `Planned.` → `Implemented.`:
    `git diff -U0 -- docs/roadmap.md` shows exactly one changed line, and `docs/roadmap.md:5`, `:11`
    and every other stage 5 bullet are byte-identical to `HEAD` (D15).
21. **AC21 — The changed-file set.** `git diff --name-only HEAD` lists exactly these **twelve** paths,
    plus this spec, which `@spec` owns and the coder does not touch: `pyproject.toml`,
    `src/mailroom/imap.py`, `tests/fakes/yahoo.py`, `tests/fakes/__init__.py`,
    `tests/integration/test_imap.py`, `tests/integration/test_imap_wire.py`,
    `tests/unit/test_imap_read_only.py`, `scripts/critical_modules.txt`, `docs/testing.md`,
    `docs/decisions.md`, `docs/progress.md`, `docs/roadmap.md`.
22. **AC22 — `.venv/bin/python scripts/check.py` ends with `All checks passed.`**

## 9. Risks and open questions

- **`@spec` could not verify the library and says so.** `@spec` had no web access in the session that
  wrote this spec; its subagent with web tools was refused. Every package fact in D3 is the **owner's**
  verification of the PyPI JSON on 2026-12-27, and the four API facts in D16 are `@spec`'s recollection,
  explicitly unverified. That is why AC3 makes the coder read the installed source and record what it
  finds, and why §7.2 proves the wire bytes empirically rather than trusting documentation. **The
  likeliest spec gap in this phase is a signature or reply-key detail in §5.** If one does not match
  the installed 4.3.0, that is a spec gap: stop and report it, do not improvise a shim.
- **`@spec` recommended stdlib `imaplib` and the owner chose `IMAPClient`.** The decision is recorded
  (D1) and this spec implements it fully. The residual concern is narrow and worth stating once: a
  `<5` upper bound lets a future 4.x patch change what `readonly=True` sends, and only §7.2's wire
  test would catch it. That test is therefore not optional and must not be weakened or skipped for
  speed.
- **`imapclient` wraps `imaplib`; it does not replace it.** The dependency buys response parsing,
  search-criteria encoding and UID mode. Transport, TLS, timeouts, error text and the read-only
  surface are still mailroom's own code, and that is deliberate: those are the parts rules 3, 4 and 6
  bear on.
- **1943 is a prediction.** It is 1921 plus §7.4's 22, and three of those tests are parametrized, so
  the real collected count depends on how many ids the coder writes for each. AC17 tells the coder to
  report rather than adjust.
- **Beyond the roadmap row, each owner-approved and flagged here:**
  1. **A new runtime dependency** (D1-D5). The roadmap row says nothing about one, and `AGENTS.md`
     requires asking. The owner approved `IMAPClient` explicitly after `@spec` recommended against it.
  2. **A `docs/decisions.md` row** (D2, AC19). A docs edit the row does not call for, needed because
     `decisions.md` argues standard-library-first at `:21`, `:31` and `:48` and would otherwise
     contradict the code.
  3. **The `ssl=False` wire test** (D9, §7.2, AC7). Beyond `@spec`'s own recommendation; the owner
     chose it over the recorder-stub proof alone.
  4. **Editing `tests/fakes/__init__.py`**, a file 4s created. It is the only way a fake becomes
     importable under `docs/testing.md:25`, and roadmap `:58` anticipates it, but it is still an edit
     to a completed phase's file and is named here so the verifier does not read it as drift.
  5. **A provider-neutral module name**, `imap.py` rather than `yahoo_imap.py` (D6), for a row titled
     "Yahoo adapter".
  6. **`scripts/critical_modules.txt` and the `docs/testing.md` critical list** both gain an entry;
     `docs/testing.md:29` requires it, but neither file is named by the roadmap row.
  7. **The roadmap restructure is a separate commit before this phase** (D15, §10). The 5a coder must
     not apply §10.
- **What this phase deliberately leaves unproven.** Nothing here connects to Yahoo, so "a poll leaves
  every message unread and unchanged in Yahoo" (the stage 5 test, `docs/roadmap.md:57`) is proved
  against a fake and a local socket only. The owner runs the real check after 5e, as
  `AGENTS.md` rule 1 requires. `docs/ingestion.md:37` also asks the owner to confirm, before the real
  run, that the Yahoo account can still create app passwords and that IMAP access is enabled.
- **Still open, inherited, and not this phase's:** `mail_sync.py`'s `Source.resumed` and
  `SyncResult.kind` literals must gain a `"uid"` member in **5c**; `service.py:129`'s hardcoded
  `openers` map, `run_service`'s `open_gmail`/`open_outlook` keywords (`:108-109`) and `_account`'s
  client union (`:337`) widen in **5e**; Yahoo gets no `AUTHSERV_IDS` entry, so Yahoo senders are
  never header-verified, which follows Outlook's precedent and is recorded as a hardening item (round
  1, E); and the `scripts/check_reports.py` backlog belongs to 6b (AC18).

## 10. Appendix: the roadmap restructure (a separate docs-only commit, applied before 5a)

**Not part of 5a's diff** (D15). A docs-only coder applies this and `@ops` commits it; 5a starts
afterwards. The 5a coder's only roadmap edit is AC20's one word.

### Replace `docs/roadmap.md:5`

Only the phrase `next is Phase 5` changes, to `next is Phase 5a`. The rest of the line stays
byte-identical:

```
Status (2026-12-27): Done through Phase 4t; next is Phase 5a. Phases 0 to 3b and 4a to 4t are done, verified and committed. The owner has verified the [codebase audit](codebase-audit.md); its remediation phases 4e to 4t are done; parked follow-ups remain open. Phase 3c's tasks-app implementation prerequisite now exists; its authenticated integration and cross-check remain to be specified.
```

`docs/roadmap.md:11`, the build-order line, is **not** changed.

### Replace `docs/roadmap.md:56-58`

Lines 56 and 57 stay as they are; line 58's framing paragraph stays as it is; six bullets are appended
in the `4a`-to-`4d` style:

```
5. **Yahoo adapter** over IMAP using the same pipeline.
   Test: identical emails give identical verdicts from all three providers; a poll leaves every message unread and unchanged in Yahoo; a `UIDVALIDITY` change creates no duplicates.
   4e to 4t have passed. Reuse provider-neutral sync policy and account dispatch; Yahoo's IMAP/app-password behavior stays provider-specific and must not acquire an OAuth dependency. Add its fake in the provider-specific test module established by 4s. Split the client, sync and service/sign-in work into bounded specs before implementation.
   Sub-phases (later ones are planned when each is specified):
   - **5a** the read-only IMAP seam: six read methods over `IMAPClient`, write commands unreachable, `EXAMINE` and `BODY.PEEK` proved on the wire, against a fake IMAP mailbox. Planned.
   - **5b** the Yahoo client: the app password from the Keychain, inbox only, `UIDVALIDITY`, UID search windows and the header and body reads. Planned.
   - **5c** Yahoo sync: the `UIDVALIDITY`-and-last-UID bookmark, the `Message-ID` provider id and its fallback, the thread id from `References`, first run (3 days) and catch-up when `UIDVALIDITY` changes. Planned.
   - **5d** `mailroom yahoo-login`: the app password verified once and stored in the Keychain, with no OAuth. Planned.
   - **5e** Yahoo in the service: settings, provider registration, each round, alerts and the card footer. Planned.
   - **5f** stage 5's test: identical verdicts from all three providers, a poll that leaves every message unread, and a `UIDVALIDITY` change that creates no duplicates. Planned.
```

Each bullet's trailing word is its status: `Planned.` → `Implemented.` by that sub-phase's coder at
finish, → `Done.` in the commit that carries its verifier's PASS, which is also when the status line
moves on.
