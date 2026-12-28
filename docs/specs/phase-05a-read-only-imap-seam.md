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

Also binding: rule 4, email text stays on this machine — §5's error contract and §7's logging tests
exist because `imapclient` embeds raw server responses in its exception messages **and hands every
FETCH response to the logging system**, and a FETCH response *is* email text. See the revision below.

## Revision 2026-12-28

Written after the coder ran §8's AC1 to AC3, stopped on AC3 fact (d) exactly as §9 predicted, and
the owner answered five more questions (A to E). **No source file was written before the stop**; the
resumed coder's starting state is in §9's last bullet.

Three of AC3's four facts matched §5. The fourth did not, and verifying it turned up a second,
larger problem in the same constructor. Both are now fixed here.

1. **`INTERNALDATE` was wrong in §5, and the coder was right to stop.** `IMAPClient.__init__` sets
   `self.normalise_times = True` unconditionally (`imapclient/imapclient.py:277`) with no constructor
   parameter; `fetch` passes it to `parse_fetch_response` (`:1423`) and on to
   `parse_to_datetime(..., normalise=True)` (`response_parser.py:181-189`), which **converts an
   offset-bearing `INTERNALDATE` to the host's local time and returns it naive**
   (`datetime_util.py:33-34`, `:39-40`). The original offset is then unrecoverable. §5's old rule —
   "a naive value is read as UTC with `value.replace(tzinfo=UTC)`" — would have shifted every Yahoo
   message by the host's UTC offset, and the conversion reads `time.altzone` or `time.timezone`
   according to the host's **current** DST state rather than the message's
   (`fixed_offset.py:41-45`), so the same message would parse differently in summer and in winter.
   The service resolves deadlines from these times: this was a wrong-day bug, not a cosmetic one.
   **Fix:** `open_connection` sets the documented public attribute `client.normalise_times = False`
   (`imapclient.py:223-229`: "This attribute can be changed between `fetch()` calls if required"),
   so `INTERNALDATE` arrives aware with its original offset and the seam converts with
   `astimezone(UTC)`. A naive value is then only possible from a malformed reply — RFC 3501 makes the
   zone mandatory — and is a **hard error**, never a guess (Q-A, Q-B).
2. **`imapclient` routes email text into the logging system, and this spec's check for it was
   decorative.** `IMAPClient.__init__` ends with `self._imap.debug = 5` and
   `self._imap._mesg = imaplib_logger.debug` (`imapclient.py:299-300`), unconditionally. At debug
   level 5 `imaplib` reports every command **and every response line** through `_mesg`, so raw
   message bodies are passed to `logging.getLogger("imapclient.imaplib")` at DEBUG on every fetch.
   Its `IMAPlibLoggerAdapter` redacts only `LOGIN` and `AUTHENTICATE` lines (`:2121-2134`) and does
   nothing about bodies. Nothing is written today only because mailroom configures no handler and
   `logging.lastResort` is WARNING — one `logging.basicConfig(level=DEBUG)` anywhere in the process
   would put the owner's mail in a log file, against rule 4. The old AC10 and
   `test_nothing_raises_the_imapclient_logger_to_debug` asserted `imaplib.Debug == 0`, the **module
   global**, which `imapclient` never touches; they would have passed on a service that was handing
   every body to the logging system. That was `@spec`'s error. **Fix:** `open_connection` sets
   `client._imap.debug = 0` so the text is never formatted, and gives
   `logging.getLogger("imapclient.imaplib")` `propagate = False` and a `NullHandler` so a future
   `basicConfig` cannot resurrect it. The `imapclient` connection logger is **not** silenced — it
   carries the host and connection state, no email text, and is worth keeping (Q-D).
3. **Tests now fail if the host's time zone is wrong.** The old tests would have passed on a UTC
   machine while being wrong everywhere else. `tests/integration/test_imap.py` and
   `tests/integration/test_imap_wire.py` gain a fixture pinning `TZ=Pacific/Chatham` with
   `time.tzset()`, restored the same way on teardown. Chatham is +12:45/+13:45, so any accidental
   local conversion moves a result by a non-whole-hour amount that cannot be mistaken for anything
   else; `TZ=UTC` would have hidden the very bug this revision fixes. A pure conversion test in the
   unit module covers the same rule with no library in the path (Q-C).

Counts: **25** new tests, not 22; the suite goes 1921 → **1946** (Q-E). §7.1 is 15, §7.2 stays 1 with
a pinned zone and one added assertion, §7.3 is 9.

**AC numbering is unchanged for AC1 to AC22.** AC3 is marked settled, AC10 is rewritten in place
around the instance debug flag and the log channel, AC17's total becomes 1946, and the new
`normalise_times` criterion is appended as **AC23** rather than inserted, so no existing number
moves. The file list in §4 is unchanged: still twelve paths.

Sections 1, 3 (D11, D12, D16), 4, 5, 6, 7, 8 and 9 carry these changes. The goal, the scope, the
six-method surface, the error contract and every read-only proof are as they were.

## Revision 2026-12-28 (second)

**Wording only. Phase 5a stays `Done`** (verified PASS, commit `e5388f4`; roadmap `b0be696`). Written
by `@spec` while specifying 5b, to correct the three wording defects
`docs/reviews/phase-05a-read-only-imap-seam.md` records as findings. The verifier judged all three
non-substantive and none is a coder deviation; **no shipped code or test changes because of this
note**, and nothing here reopens the phase. The reason to fix them in place is that 5b and 5c read
this spec as their reference for command literals and for how a census is predicted.

1. **The wire line is `EXAMINE "INBOX"`, with the folder name quoted** (finding 1).
   `IMAPClient.select_folder` calls `self._command_and_check("select", self._normalise_folder(folder),
   readonly)` (`imapclient.py:840`), and `_normalise_folder` ends in `_quote(folder_name)`
   (`imapclient.py:1838-1843`), so every folder name reaches stdlib `imaplib` in double quotes. §7.2's
   bullet and AC7 said `EXAMINE INBOX` unquoted. The shipped test asserts
   `"EXAMINE" in line and '"INBOX"' in line` (`tests/integration/test_imap_wire.py:124-125`) together
   with `not any("SELECT " in line for line in lines)` (`:128`), which is **stronger** than the single
   literal the spec asked for: `SELECT ` cannot occur as a substring of `EXAMINE "INBOX"`. §7.2 and
   AC7 below now say so. Any later phase asserting IMAP command text must use the quoted form.
2. **AC11's grep description was imprecise** (finding 2). `grep -n "def [a-z]" src/mailroom/imap.py`
   matches **13** lines — the six `ImapConnection` protocol stubs and the six `ImapClientConnection`
   methods and `open_connection` — not "exactly the six public methods plus `__init__`,
   `open_connection` and the `_`-prefixed helpers": `[a-z]` cannot match `__init__`, `_item`, `_to_utc`
   or `_quiet` at all. The substantive guarantee is proved by
   `test_the_seam_exposes_only_read_methods` and `test_the_imapclient_instance_stays_private`, both
   passing. AC11 below now describes what the command actually returns.
3. **AC17's 1946 was off by 35, and the method was the problem, not the arithmetic** (finding 3). The
   real figure is **1981**, `given 60` (`docs/progress.md:490`). Every one of the 35 comes from
   parametrize-id expansion of the lists this spec itself gives:
   `test_a_failure_names_only_the_account_and_the_command` collects **3** (one per exception type),
   `test_no_write_command_exists_on_the_connection` **16** and
   `test_the_fake_refuses_every_write_command` **16** (one per forbidden name), and
   `test_an_internal_date_becomes_the_same_instant_in_utc` **4** (one per offset). §7.4's table counted
   each as 1. No test function is extra. **The rule this establishes, and which 5b's spec follows: a
   census must itemize every parametrize list with its own id count and derive the total from those,
   never state a nominal one-per-function number.** AC17 and §7.4 below record the actual.

One further note, for readers coming from 5b: **`peek_headers`'s `reply[uid][headers_key]` lookup
(`src/mailroom/imap.py:121`) is not inside an `except`**, so a server echoing the field list in a
different case or order would raise a bare `KeyError` where `examine_inbox` (`:94`) would have raised
constant-text `ImapError`. That is a real gap in this phase's module, found while specifying 5b and
fixed there (`docs/specs/phase-05b-yahoo-client.md` §4 and AC8), not by reopening 5a.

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
| D10 | How is the connection built? | `IMAPClient(host, port=PORT, ssl=True, ssl_context=ssl.create_default_context(), timeout=TIMEOUT, use_uid=True)` with `PORT = 993` and `TIMEOUT = 30`, every value explicit rather than inherited from the library's defaults. 30 seconds matches `new_http`'s timeout, pinned in `docs/reviews/phase-04c-outlook-login.md:38`. The installed 4.3.0 signature accepts every one of those names (`imapclient.py:245-254`). (Round 2, E) |
| D10a | What happens immediately after construction? | Three settings, before the client is used for anything, all in `open_connection` and all added by Revision 2026-12-28: `client.normalise_times = False` (D16a), `client._imap.debug = 0` and the `imapclient.imaplib` log channel silenced (D12). **Each is beyond the constructor call the owner pinned in round 2 E, and each is separately owner-approved** (Q-A, Q-D). §9 lists them as beyond-approval items. |
| D11 | How do `imapclient`'s exceptions map? | Caught at the seam: `imapclient.exceptions.IMAPClientError` (the base of its hierarchy), `OSError` (which covers `socket.timeout` and `ConnectionError`) and `ssl.SSLError`. Re-raised as `ImapAuthError` or `ImapError` carrying **constant text plus the account name, and for a command failure one of mailroom's own literal command labels**. Never chained with `from exc`, never formatted into the message, never logged. The reason is rule 4: `imapclient`'s `LoginError` carries the server's raw rejection and a FETCH-time error can carry email text. (Round 2, F) |
| D12 | Can the library log email text? | **Yes, and it does by default — verified in the installed source.** `IMAPClient.__init__` sets `self._imap.debug = 5` and `self._imap._mesg = imaplib_logger.debug` (`imapclient.py:299-300`), so `imaplib` passes every command and every response line — including whole message bodies — to `logging.getLogger("imapclient.imaplib")` at DEBUG. The `IMAPlibLoggerAdapter` redacts `LOGIN` and `AUTHENTICATE` only (`:2121-2134`). `open_connection` therefore sets `client._imap.debug = 0` **and** gives that logger `propagate = False` and a `NullHandler`. The `imapclient` logger itself (`:34`) is left alone: it carries the host and connection state, never email text. §7.3's two log tests and AC10 pin both halves. The earlier claim that "mailroom configures neither" was wrong, and so was the check built on it. (Round 2 F; corrected by Revision 2026-12-28, Q-D) |
| D13 | What does `FakeImap` guarantee? | It mirrors the six-method surface with its own dataclasses (it imports nothing from mailroom, `docs/testing.md:25`), **records every command as a literal string** in `commands`, and raises `AssertionError` from `__getattr__` for any attribute outside that surface — so `add_flags`, `copy`, `move`, `append`, `delete_messages`, `expunge`, `store`, `select_folder` and `fetch` all fail loudly, including names nobody anticipated. It also refuses to record a body fetch whose item string lacks `.PEEK`. **The authoritative `PEEK` proof is §7.2's wire test**; the fake's check is a mirror that keeps a future seam method honest. (Round 2, G, and the owner's fold-in list) |
| D14 | Polling or `IDLE`? | Polling, through the existing `mailroom run` loop. No `idle()` call anywhere. (Round 1, F) |
| D15 | Who edits the roadmap? | A **separate docs-only commit before 5a** applies §10's stage 5 restructure and status line. The 5a coder then changes **only** the `5a` bullet's trailing status word from `Planned.` to `Implemented.`; the status line and the move to `Done.` belong to the commit that carries the verifier's PASS, the house convention recorded in `docs/reviews/phase-04s-organize-fakes-and-behavior-tests.md:51`. (Round 2, H — the owner chose B over `@spec`'s A.) |
| D16 | What still needs verifying from the library? | **Nothing: all four facts are settled**, read from the installed 4.3.0 by the coder and then by `@spec`. (a) `select_folder(folder, readonly=True)` reaches `EXAMINE`; (b) `fetch` passes `BODY.PEEK[...]` through unchanged and the reply key is `b"BODY[]"`; (c) the constructor signature is `(host, port=None, use_uid=True, ssl=True, stream=False, ssl_context=None, timeout=None)`, accepting every name D10 uses (`imapclient.py:245-254`); (d) **`INTERNALDATE` is normalised to naive host-local time by default** — see D16a. §9 lists the file and line for each. AC3 is complete. |
| D16a | How does `INTERNALDATE` become a usable instant? | `open_connection` sets `client.normalise_times = False`, a documented public attribute (`imapclient.py:223-229`). `INTERNALDATE` then arrives **aware**, carrying the server's own offset, and `peek_headers` converts it with `astimezone(UTC)`. A naive value is a **hard error** — `ImapError(f"{COMMAND_FAILED}: {account}: headers")`, constant text, no guess — because RFC 3501 makes the zone mandatory, so naive can only mean a malformed reply. The default was unusable: `parse_to_datetime(..., normalise=True)` converts to the host's local zone and drops the offset (`datetime_util.py:33-34`, `:39-40`), using the host's **current** DST state rather than the message's (`fixed_offset.py:41-45`). (Revision 2026-12-28, Q-A and Q-B) |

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
"""A read-only IMAP session: EXAMINE the inbox, search by UID, peek without marking mail read.

`open_connection` also turns off two IMAPClient defaults that are unsafe here: time normalisation,
which would convert each INTERNALDATE to this machine's local zone and drop the original offset, and
imaplib's debug channel, which hands every response line — whole message bodies — to the logging
system. See `docs/specs/phase-05a-read-only-imap-seam.md` §5.
"""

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

`LOG_CHANNEL = "imapclient.imaplib"` is a fourth module constant, used only by `_quiet` below.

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
| `peek_headers` | `fetch(list(uids), [_item(fields), "INTERNALDATE"])` where `_item(fields)` is `f"BODY.PEEK[HEADER.FIELDS ({' '.join(fields)})]"` | One `PeekedHeaders` per uid in `uids` order, skipping a uid the reply does not carry. `headers` is the reply's `b"BODY[HEADER.FIELDS (...)]"` value; `internal_date` is the reply's `b"INTERNALDATE"` converted with `astimezone(UTC)`, or a refusal — see the rule below. Each field is checked against `_FIELD` first; a field that fails raises `ValueError(FIELD_MESSAGE)` **before any command is sent**, so nothing from a caller can be spliced into an IMAP command line. |
| `peek_raw` | `fetch([uid], ["BODY.PEEK[]"])` | `reply[uid][b"BODY[]"]` as `bytes`, or `None` when the reply has no entry for that uid — the message was expunged between the search and the fetch, which is normal and must not raise. |
| `close` | `logout()` | `None`. Idempotent: the first call sets `self._closed = True`, a second returns at once, and an exception from `logout()` is swallowed — a failed goodbye must not mask the caller's own error or leave a half-closed object. |

**`INTERNALDATE`: the library's default is turned off, and a naive value is refused**
(Revision 2026-12-28, D16a). `open_connection` sets `client.normalise_times = False` as its first act
after construction, so `fetch` returns the server's own offset instead of converting to this
machine's local zone and discarding it (`imapclient.py:277`, `:1423`;
`response_parser.py:181-189`; `datetime_util.py:33-34`, `:39-40`). `peek_headers` then:

```python
if found.tzinfo is None:
    raise ImapError(f"{COMMAND_FAILED}: {self._account}: headers") from None
internal_date = found.astimezone(UTC)
```

**There is no naive-to-UTC fallback, and adding one would be a bug.** RFC 3501 makes the zone part of
`INTERNALDATE`'s grammar, so with normalisation off a naive value can only come from a malformed
reply; guessing a zone for it would silently move the message in time, and the determinism rule says
reject rather than repair. Both branches are covered by §7.1, and §7.3's pure test covers the
conversion with no library in the path. `PeekedHeaders.internal_date` is therefore always
timezone-aware UTC and always the instant the server recorded, which is what `mail_sync.Fetched`
needs (`src/mailroom/mail_sync.py:36`).

**Quieting the library's log channel** (D12). `open_connection`'s second and third acts after
construction, in a small `_quiet(client)` helper:

```python
client._imap.debug = 0
channel = logging.getLogger(LOG_CHANNEL)
channel.propagate = False
channel.addHandler(logging.NullHandler())
```

The first stops `imaplib` formatting response lines at all, which is the complete fix — the text
never reaches a log record. The second is the guard that survives a future `logging.basicConfig`
elsewhere in the process. `_quiet` is idempotent: it adds a `NullHandler` only when the channel has
none, so repeated connections do not pile handlers up. `client._imap` is `imapclient`'s private
attribute and `logging.getLogger` is mailroom's only logging call anywhere; both are deliberate, both
are owner-approved, and both are named in §9.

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
and nothing else: a `ValueError` from our own field check is a programming error and propagates. Its
order is fixed and matters: **construct, then `normalise_times = False` and `_quiet(client)`, then
`login`.** Both settings are in place before the first command crosses the socket, so no reply can
be parsed with the wrong time rule and no `LOGIN` line can be formatted by `imaplib`'s debug channel
— `IMAPlibLoggerAdapter` would redact that one line (`imapclient.py:2130-2133`), but the guarantee
should not rest on the library's redaction list.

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

`add_message` requires a **timezone-aware** `internal_date` and raises `AssertionError("internal_date
needs a zone")` for a naive one, so the fake cannot hand 5b or 5c a shape the real seam would have
refused (D16a). `FakeHeaders.internal_date` is that value converted to UTC, matching
`PeekedHeaders.internal_date`'s contract exactly.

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
  reachable, the library's body-logging channel silenced, and errors that echo no server text;
  Phase 5a)
```

### `docs/decisions.md` row

Added after the `Gateway library` row (`:48`):

```
| IMAP library | `IMAPClient`, wrapped behind a read-only seam of six methods, with its time normalisation and its imaplib debug channel turned off at connection | Its response parsing and UID mode are the fiddly part; the mailbox-writing methods are unreachable because the client instance is private; the two defaults it ships would localise every message time and pass whole bodies to the logging system | Standard library `imaplib` |
```

### `docs/progress.md` entry

```
## Phase 5a: the read-only IMAP seam (<the date the coder finishes>)
- Tests: 1921 -> 1946 (given 25)
- New public names: mailroom.imap.ImapConnection, ImapClientConnection, InboxState, PeekedHeaders, ImapError, ImapAuthError, open_connection, PORT, TIMEOUT, INBOX, LOG_CHANNEL, SIGN_IN_FAILED, CONNECTION_FAILED, COMMAND_FAILED, FIELD_MESSAGE; tests.fakes.yahoo.FakeImap
- Changed files: 12
- Deviations:
  - <the pip show output, verbatim on one line, per AC2>
  - <the two Revision 2026-12-28 corrections as the installed source states them: normalise_times and the imaplib debug channel, per AC3 and AC10>
- Follow-ups:
  - <the check_reports count, per AC18>
```

The `- Tests:` line's shape is what `src/mailroom/reports.py:34` requires. 1921 is 4t's verified total
(`docs/progress.md:476`). If the observed total is not 1946, the coder reports the actual number and
names the missing or extra case rather than editing the line to agree (AC17).

## 6. Data flow

One read-only session, naming every function. Nothing in this phase calls it yet; 5b will.

1. **Open.** A caller (5b's `open_yahoo`, later) has a host, a user and a password and calls
   `imap.open_connection(account, host, user, password)`. It builds
   `imapclient.IMAPClient(host, port=993, ssl=True, ssl_context=ssl.create_default_context(),
   timeout=30, use_uid=True)` (D10). `create_default_context()` means certificate verification and
   hostname checking are on, asserted in §7.1 rather than assumed.
2. **Make the client safe before it is used** (D10a, new in Revision 2026-12-28).
   `client.normalise_times = False`, so `INTERNALDATE` keeps the server's offset instead of being
   converted to this machine's local zone; then `_quiet(client)` sets `client._imap.debug = 0` and
   gives the `imapclient.imaplib` logger `propagate = False` and a `NullHandler`, so no response line
   — no message body — is ever formatted into a log record. Both happen before `login`, so the first
   command on the socket is already covered.
3. **Sign in.** `client.login(user, password)`. On any `IMAPClientError`, `OSError` or `ssl.SSLError`
   the client is closed and `ImapAuthError(f"{SIGN_IN_FAILED}: {account}")` is raised, with
   `from None` so the server's rejection text cannot reach a traceback. On success the wrapper
   `ImapClientConnection(account, client)` is returned; the client is private from here on.
4. **Open the inbox read-only.** `conn.examine_inbox()` calls
   `select_folder("INBOX", readonly=True)` — `EXAMINE`, never `SELECT` — and returns
   `InboxState(uid_validity, uid_next, exists)`. The `uid_validity` is what 5c will compare against
   its stored bookmark; the seam neither stores nor interprets it.
5. **List.** Either `conn.search_since(day)` (`UID SEARCH SINCE <day>`, whole days only) for a first
   run or catch-up, or `conn.search_above(uid)` (`UID SEARCH UID <uid+1>:*`, filtered to strictly
   greater) to resume. Both return a sorted tuple of UIDs and nothing else. `SINCE` is encoded by
   `format_criteria_date` (`datetime_util.py:67-70`) as `dd-Mon-yyyy` with no time and no zone, and
   `normalise_times` does not touch this path — but **the server applies `SINCE` in its own
   timezone**, which is 5c's problem, not the seam's (§9).
6. **Peek the headers.** `conn.peek_headers(uids, fields)` validates each field against `_FIELD`,
   builds `BODY.PEEK[HEADER.FIELDS (...)]`, asks for it together with `INTERNALDATE`, and returns one
   `PeekedHeaders` per uid the server answered for, with `internal_date` carried over from the
   server's own offset by `astimezone(UTC)` — or refused outright if it arrives naive (D16a).
   **No flag changes**, because `PEEK` is what `\Seen` turns on without. 5c uses this to learn each
   message's `Message-ID` before deciding whether it needs the body at all, which is also how dedup
   avoids fetching a body it already has.
7. **Peek the body.** `conn.peek_raw(uid)` returns the whole RFC 822 message as `bytes`, or `None`
   when it has gone. Those bytes are what `mime.parse_message` will receive in 5c; the seam does not
   parse, decode, log or truncate them — and after step 2 neither does `imaplib`.
8. **Close.** `conn.close()` calls `logout()` once, swallows any failure, and is safe to call again.

Steps 4 to 7 are the only commands this code can send. There is no method that moves, copies, flags,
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

### 7.0 The pinned time zone (Revision 2026-12-28, Q-C)

`tests/integration/test_imap.py` and `tests/integration/test_imap_wire.py` each define the same
module-scoped fixture, applied to every test in the file:

```python
@pytest.fixture(autouse=True)
def chatham_time() -> Iterator[None]:
    """Run under a non-UTC, non-whole-hour zone, so a local-time slip cannot hide."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "Pacific/Chatham"
    time.tzset()
    try:
        yield
    finally:
        if before is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = before
        time.tzset()
```

Three things about it are deliberate. **`Pacific/Chatham` is +12:45 or +13:45**, so if any code path
ever falls back to local time the result moves by a non-whole-hour amount that no rounding or
off-by-one could explain; `TZ=UTC` would have hidden exactly the bug Revision 2026-12-28 fixes.
**`time.tzset()` is called by hand on the way in and on the way out**, because `monkeypatch.setenv`
restores the environment variable but not the C library's cached zone — relying on it would leak
Chatham into every later test in the session. And **the fixture does not use `monkeypatch`** at all,
so the restore order is explicit rather than dependent on fixture teardown ordering. `time.tzset()`
is Unix-only, which is fine: `AGENTS.md` says development and deployment are macOS.

### 7.1 `tests/integration/test_imap.py` — 15 tests

| Test | What it pins |
| --- | --- |
| `test_the_connection_is_built_with_tls_and_a_timeout` | With `imapclient.IMAPClient` monkeypatched to a recorder class, `open_connection("personal", "imap.example.test", "someone@example.test", "pw")` constructs it with the literal kwargs `port=993`, `ssl=True`, `timeout=30`, `use_uid=True`, and an `ssl_context` whose `check_hostname` is `True` and whose `verify_mode` is `ssl.CERT_REQUIRED`. `login` is then called once with the user and password. (D10) |
| `test_the_inbox_is_opened_read_only` | `examine_inbox()` produces exactly one call, `("select_folder", ("INBOX",), {"readonly": True})`, and returns `InboxState(uid_validity=12, uid_next=40, exists=3)` from the scripted reply. The recorder's `calls` contains no `select_folder` without `readonly=True`. |
| `test_an_inbox_reply_missing_a_key_is_refused` | A reply without `b"UIDVALIDITY"` raises `ImapError` whose `str` is exactly `"imap command failed: personal: examine"`. |
| `test_a_search_since_asks_for_whole_days` | `search_since(date(2026, 12, 24))` calls `search(["SINCE", date(2026, 12, 24)])` and returns the sorted tuple of the reply's UIDs. |
| `test_a_search_above_a_uid_ignores_the_wildcard_tail` | `search_above(41)` calls `search(["UID", "42:*"])`, and a reply of `[41]` — IMAP's `n:*` answering with the highest existing UID below `n` — returns `()`, while `[42, 45]` returns `(42, 45)`. |
| `test_headers_are_peeked_with_the_requested_fields` | `peek_headers((7, 9), ("DATE", "FROM", "MESSAGE-ID"))` calls `fetch([7, 9], ["BODY.PEEK[HEADER.FIELDS (DATE FROM MESSAGE-ID)]", "INTERNALDATE"])` and returns two `PeekedHeaders` in uid order with the reply's literal header bytes. |
| `test_a_uid_the_reply_skips_is_left_out` | A reply carrying only uid 7 of the two asked for returns one `PeekedHeaders`, for 7, with no error. |
| `test_the_connection_turns_off_time_normalisation` | **New in Revision 2026-12-28.** After `open_connection`, the recorder's `normalise_times` attribute is `False`, and it was set **before** `login` was called — asserted from the recorder's call order, not just its final state. Without this, every `INTERNALDATE` would be silently localised (D16a). |
| `test_an_internal_date_without_a_zone_is_refused` | **Renamed, assertion inverted** (was `..._is_read_as_utc`). A naive `INTERNALDATE` in the reply raises `ImapError` whose `str` is exactly `"imap command failed: personal: headers"`. No `PeekedHeaders` is returned and no zone is guessed. |
| `test_an_internal_date_with_a_zone_becomes_utc` | An aware `INTERNALDATE` at `+02:00` comes back as the same instant in UTC — `13:36:04+02:00` becomes `11:36:04+00:00`. Under §7.0's pinned zone, a local-time slip would give `00:21:04` the next day instead, so this test is the host-zone proof as well. |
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

The test runs under §7.0's pinned `Pacific/Chatham` zone. It constructs the wrapper over a real
client — `imapclient.IMAPClient("127.0.0.1", port=port, ssl=False, use_uid=True, timeout=5)`, with
`normalise_times = False` and `_quiet` applied exactly as `open_connection` does, since
`open_connection` itself always builds a TLS client — runs `examine_inbox()`, `search_above(0)`,
`peek_headers((1,), ("DATE", "FROM"))`, `peek_raw(1)` and `close()`, and asserts on the captured
lines:

- one line contains `"EXAMINE"` **and** `'"INBOX"'` — the folder name is quoted on the wire, because
  `_normalise_folder` ends in `_quote` (`imapclient.py:1838-1843`); the unquoted `EXAMINE INBOX` this
  bullet asked for until Revision 2026-12-28 (second) never appears;
- one line contains `"BODY.PEEK[HEADER.FIELDS (DATE FROM)]"` and one contains `"BODY.PEEK[]"`;
- **no** line contains `"SELECT "`, `" STORE"`, `" COPY"`, `" MOVE"`, `"EXPUNGE"` or `"APPEND"`;
- **no** line contains `"BODY["` that is not preceded by `"BODY.PEEK["` — asserted by removing every
  `"BODY.PEEK["` occurrence from the joined transcript and then asserting `"BODY["` is absent.

**And one assertion about the answer, not the question** (Revision 2026-12-28): the server's
`UID FETCH` reply carries `INTERNALDATE "20-Nov-2026 13:36:04 +0200"`, and the returned
`PeekedHeaders.internal_date` must equal `datetime(2026, 11, 20, 11, 36, 4, tzinfo=UTC)` exactly.
This is the only place the whole chain — real `imapclient`, real `imaplib`, real socket, real
response parser — is proved to produce the right instant, and under Chatham the old default would
have produced a naive `2026-11-21 00:21:04` instead.

`ssl=False` appears **only here**, and only because a TLS listener would need a certificate to prove
something about plaintext command bytes. `no_network` permits the bind and connect because the host is
`127.0.0.1` (`tests/conftest.py:11,22-33`), and `docs/testing.md:17` already sanctions a local server.
The server thread is joined in a `finally`, and the socket closed, so no test leaks a listener.

This is the one test in the phase that would catch an `imapclient` release changing what `readonly=True`
means.

### 7.3 `tests/unit/test_imap_read_only.py` — 9 tests

| Test | What it pins |
| --- | --- |
| `test_the_seam_exposes_only_read_methods` | The set of public callables on `ImapClientConnection` equals the literal `{"examine_inbox", "search_since", "search_above", "peek_headers", "peek_raw", "close"}`. A seventh public method fails this test. |
| `test_no_write_command_exists_on_the_connection` | Parametrized over `add_flags`, `remove_flags`, `set_flags`, `copy`, `move`, `append`, `delete_messages`, `expunge`, `store`, `create_folder`, `delete_folder`, `rename_folder`, `select_folder`, `fetch`, `search`, `idle`: `hasattr(conn, name) is False` for every one. |
| `test_the_imapclient_instance_stays_private` | `"_client" in vars(conn)`, and no public attribute of `conn` returns the client object — checked by iterating the public names and asserting none `is` the stub. |
| `test_the_fake_refuses_every_write_command` | The same parametrized name list against `FakeImap`: each raises `AssertionError` whose `str` is `f"mail is read-only: {name}"`, and `fake.commands` stays empty. |
| `test_the_fake_records_every_command_literally` | A `FakeImap` with two synthetic messages, driven through all six read methods, has `commands` equal to the literal six-element list in §5's table, and `messages`/`internal_dates` unchanged by any read. |
| `test_the_imaplib_debug_channel_is_off` | **New in Revision 2026-12-28, replacing `test_nothing_raises_the_imapclient_logger_to_debug`.** After `open_connection` against the recorder, the client's `_imap.debug` is `0`. The old test asserted `imaplib.Debug == 0` — the **module global**, which `imapclient` never sets — and so would have passed while the instance sat at the `5` that `imapclient.py:299` assigns. (D12) |
| `test_the_imapclient_imaplib_log_emits_nothing` | **New in Revision 2026-12-28.** After `open_connection`: `logging.getLogger("imapclient.imaplib").propagate is False` and it has at least one `NullHandler`; and with `logging.basicConfig(level=logging.DEBUG)` applied to a fresh root handler captured by `caplog`, a synthetic `_mesg`-style call on that channel reaches **no** record. The `imapclient` connection logger (`"imapclient"`) is checked to be **untouched** — `level == logging.NOTSET` and `propagate is True` — because D12 silences only the body-carrying channel. The test restores root logging in a `finally`. |
| `test_an_internal_date_becomes_the_same_instant_in_utc` | **New in Revision 2026-12-28 (Q-C), the pure conversion test.** No `imapclient` and no connection: the `astimezone(UTC)` rule and the naive refusal are exercised directly on `datetime` values, parametrized over `+02:00`, `-08:00`, `+12:45` and `+00:00`, each asserting the exact expected UTC instant, plus one naive value asserting `ImapError`. This is the layer that keeps the rule readable if the library ever changes shape again. |
| `test_the_yahoo_fake_imports_nothing_from_mailroom` | `ast.parse` of `tests/fakes/yahoo.py`: no `Import` or `ImportFrom` node names a module starting with `mailroom`. (`docs/testing.md:25`) |

### 7.4 Count

| Source | New collected cases |
| --- | --- |
| `tests/integration/test_imap.py` (§7.1) | 15 |
| `tests/integration/test_imap_wire.py` (§7.2) | 1 |
| `tests/unit/test_imap_read_only.py` (§7.3) | 9 |
| **Total** | **25** |

15 + 1 + 9 = **25 new collected tests**. The suite goes 1921 → **1946**.

> **Superseded by Revision 2026-12-28 (second): the actual figures are 17 + 1 + 42 = 60, and
> 1921 → 1981.** This table counted each parametrize list as a single case. The nine test *functions*
> in §7.3 and the fifteen in §7.1 are exactly what shipped; the extra 35 cases are id expansions of
> the name, exception and offset lists named in §7.1 and §7.3. A later phase's census must itemize
> each parametrize list with its own id count and add those up.

Revision 2026-12-28 moved this from 22 and 1943: §7.1 gained
`test_the_connection_turns_off_time_normalisation` (a rename does not change the count), and §7.3
gained `test_the_imaplib_debug_channel_is_off` and `test_the_imapclient_imaplib_log_emits_nothing`
in place of one test, plus `test_an_internal_date_becomes_the_same_instant_in_utc`.

Parametrized cases are counted as one each in the table above only where the parametrize list is the
test's whole body; `test_no_write_command_exists_on_the_connection`,
`test_the_fake_refuses_every_write_command` and `test_a_failure_names_only_the_account_and_the_command`
collect one case **per id**, as do the four-zone ids of
`test_an_internal_date_becomes_the_same_instant_in_utc`. The coder reports the observed total and,
if it is not 1946, which parametrize expansion accounts for the difference, rather than editing the
line (AC17). This is the one number in the spec most likely to need correcting, and §9 says so.

## 8. Acceptance criteria

Every command runs from the repository root with `.venv/bin/python`. **AC1, AC2 and AC3 are already
done** — the coder ran them, the facts are settled in D16 and D16a, and the resumed coder does not
repeat them (§9's last bullet). Revision 2026-12-28 kept every number from AC1 to AC22: AC3 is
marked complete, AC10 is rewritten in place, AC17's total changed, and the new criterion is
appended as AC23.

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
3. **AC3 — The four library facts are checked against the installed source, and recorded. Done.**
   The coder read the installed `imapclient` and reported: (a) `select_folder(folder, readonly=True)`
   reaches `EXAMINE`; (b) `fetch` passes a `BODY.PEEK[...]` item through unchanged and the reply key
   is `b"BODY[]"`; (c) the constructor signature accepts every name D10 uses
   (`imapclient.py:245-254`); (d) **`INTERNALDATE` is normalised to naive host-local time by
   default**, which contradicted §5 and is now fixed by D16a. Verifying (d) also turned up the
   logging hazard in D12. All five findings carry the file and line references in §9, and they go
   into the `docs/progress.md` entry. **The resumed coder does not redo this step.** The standing
   rule still holds for anything else: a mismatch with §5 is a spec gap — stop and report, do not
   re-aim the code.
4. **AC4 — The module exists with exactly §5's public surface.**
   `.venv/bin/python -c "import mailroom.imap as m; print(sorted(n for n in dir(m) if not n.startswith('_')))"`
   lists `COMMAND_FAILED`, `CONNECTION_FAILED`, `FIELD_MESSAGE`, `INBOX`, `ImapClientConnection`,
   `ImapConnection`, `ImapError`, `ImapAuthError`, `InboxState`, `LOG_CHANNEL`, `PORT`,
   `PeekedHeaders`, `SIGN_IN_FAILED`, `TIMEOUT`, `open_connection` and the imported names it needs,
   and **no other mailroom-defined name**. `PORT == 993`, `TIMEOUT == 30`, `INBOX == "INBOX"`,
   `LOG_CHANNEL == "imapclient.imaplib"`.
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
   the literal captured lines per §7.2 — one line carrying `EXAMINE` and the **quoted** `"INBOX"`
   (Revision 2026-12-28 (second)) — including that no line carries `SELECT `, ` STORE`, ` COPY`,
   ` MOVE`, `EXPUNGE`, `APPEND`, or a `BODY[` that is not part of `BODY.PEEK[`.
8. **AC8 — No write command is reachable.**
   `.venv/bin/python -m pytest tests/unit/test_imap_read_only.py -q` passes, and
   `grep -nE "add_flags|remove_flags|set_flags|\.copy\(|\.move\(|\.append\(|delete_messages|expunge|create_folder|delete_folder|rename_folder|\.store\(|\.idle" src/mailroom/imap.py`
   returns nothing.
9. **AC9 — No server text in any message.** `test_a_failure_names_only_the_account_and_the_command`
   passes, and `grep -nE "from exc|from error|str\(exc|\{exc|%s|format\(" src/mailroom/imap.py`
   returns nothing: every `raise` inside an `except` ends `from None`, and no exception's text is
   interpolated.
10. **AC10 — No email text can reach a log** (rewritten by Revision 2026-12-28; the old wording
    checked `imaplib.Debug`, a module global `imapclient` never sets, and would have passed on a
    service that was logging every body). Three checks:
    (i) `test_the_imaplib_debug_channel_is_off` and `test_the_imapclient_imaplib_log_emits_nothing`
    pass.
    (ii) `grep -n "logging" src/mailroom/imap.py` shows **only** the `import logging` line and the
    `_quiet` helper's three lines — `getLogger(LOG_CHANNEL)`, `propagate = False` and
    `addHandler(logging.NullHandler())` — and
    `grep -nE "print\(|\.info\(|\.debug\(|\.warning\(|\.error\(|basicConfig|setLevel" src/mailroom/imap.py`
    returns nothing: mailroom silences a channel, it never writes to one.
    (iii) `grep -n "_imap" src/mailroom/imap.py` shows exactly one occurrence,
    `client._imap.debug = 0` inside `_quiet`.
11. **AC11 — The seam is six methods and the client is private.**
    `test_the_seam_exposes_only_read_methods` and `test_the_imapclient_instance_stays_private` pass;
    `grep -n "self\._client" src/mailroom/imap.py` shows the attribute is only ever used inside
    `ImapClientConnection`'s own methods, and `grep -n "def [a-z]" src/mailroom/imap.py` lists **13**
    lines — the six `ImapConnection` protocol stubs, the six `ImapClientConnection` methods and
    `open_connection` — and **no public method beyond those six**. (Corrected by Revision
    2026-12-28 (second): the earlier prose claimed nine lines including `__init__` and the
    `_`-prefixed helpers, which `[a-z]` cannot match.)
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
17. **AC17 — The census. Settled at 1981, not the 1946 this criterion predicted** (Revision
    2026-12-28 (second)). A full `.venv/bin/python -m pytest` collects and passes **1981**, from 1921
    before the phase, **60** given: 17 in `tests/integration/test_imap.py`, 1 in
    `tests/integration/test_imap_wire.py` and 42 in `tests/unit/test_imap_read_only.py`. The
    `docs/progress.md` line reads `- Tests: 1921 -> 1981 (given 60)`. The 25 in §7.4 counted each
    parametrize list as one case; the 35-case difference is entirely id expansion of the lists §7.1
    and §7.3 name, itemized in the revision note above, and no test function is extra. The reporting
    rule stood and worked: the coder reported the actual number rather than editing the line.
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
    AC2 `pip show` output and the AC3 findings, including the two Revision 2026-12-28 corrections.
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
23. **AC23 — Times are the server's, not this machine's** (added by Revision 2026-12-28; appended
    rather than inserted so AC1 to AC22 keep their numbers).
    (i) `grep -n "normalise_times" src/mailroom/imap.py` shows exactly one occurrence,
    `client.normalise_times = False`, inside `open_connection` and **before** the `login` call.
    (ii) `test_the_connection_turns_off_time_normalisation`,
    `test_an_internal_date_with_a_zone_becomes_utc`, `test_an_internal_date_without_a_zone_is_refused`
    and `test_an_internal_date_becomes_the_same_instant_in_utc` all pass.
    (iii) `grep -n "replace(tzinfo" src/mailroom/imap.py` returns **nothing**: there is no
    naive-to-UTC fallback anywhere, by design (D16a).
    (iv) The whole suite passes with the host in a non-UTC zone, which §7.0's fixture forces for the
    two IMAP integration modules regardless of the machine's own setting:
    `grep -n "Pacific/Chatham" tests/integration/test_imap.py tests/integration/test_imap_wire.py`
    shows the fixture in both files, and `grep -n "tzset" tests/integration/test_imap*.py` shows it
    called on both the setup and the teardown side.
    (v) `tests/integration/test_imap_wire.py` asserts the end-to-end instant
    `datetime(2026, 11, 20, 11, 36, 4, tzinfo=UTC)` from an `INTERNALDATE` of
    `"20-Nov-2026 13:36:04 +0200"`, through the real library (§7.2).

## 9. Risks and open questions

- **Verified from the installed 4.3.0 source** (Revision 2026-12-28). `@spec` had no web access and
  said so; the gap was closed by reading
  `.venv/lib/python3.12/site-packages/imapclient/`, first by the coder and then by `@spec`. Package
  metadata in D3 remains the **owner's** verification of the PyPI JSON on 2026-12-27. The five code
  facts are now settled:

  | Fact | Where | Outcome |
  | --- | --- | --- |
  | (a) `select_folder(folder, readonly=True)` issues `EXAMINE` | `imapclient.py:840`, into `imaplib`'s `select` | Matches §5 |
  | (b) `BODY.PEEK[...]` passes through; reply key is `b"BODY[]"` | `imapclient.py:1423` → `response_parser.py:109-158` | Matches §5 |
  | (c) Constructor signature `(host, port=None, use_uid=True, ssl=True, stream=False, ssl_context=None, timeout=None)` | `imapclient.py:245-254` | Matches D10 |
  | (d) `INTERNALDATE` is normalised to **naive host-local** by default | `imapclient.py:277`, `:1423`; `response_parser.py:181-189`; `datetime_util.py:14-36`, `:39-40`; `fixed_offset.py:41-45` | **Contradicted §5**; fixed by D16a |
  | (e) Every response line is passed to the logging system | `imapclient.py:299-300`, adapter at `:2121-2134` | **Not previously known**; fixed by D12 |

  `normalise_times` being a documented, caller-settable public attribute is stated in the class
  docstring at `imapclient.py:223-229`. The `SEARCH` encoder, `format_criteria_date`
  (`datetime_util.py:67-70`), emits `dd-Mon-yyyy` and is untouched by normalisation.
  **The remaining risk is what nobody thought to check.** Two facts are still trusted rather than
  proved: that nothing else in the library mutates process-wide state at construction, and that a
  4.x patch will not change what `readonly=True` sends. §7.2's wire test is the only guard against
  the second. Anything that does not behave as §5 says is a spec gap: stop and report it, do not
  improvise a shim.
- **`@spec` recommended stdlib `imaplib` and the owner chose `IMAPClient`.** The decision is recorded
  (D1) and this spec implements it fully. The residual concern is narrow and worth stating once: a
  `<5` upper bound lets a future 4.x patch change what `readonly=True` sends, and only §7.2's wire
  test would catch it. That test is therefore not optional and must not be weakened or skipped for
  speed.
- **`imapclient` wraps `imaplib`; it does not replace it.** The dependency buys response parsing,
  search-criteria encoding and UID mode. Transport, TLS, timeouts, error text and the read-only
  surface are still mailroom's own code, and that is deliberate: those are the parts rules 3, 4 and 6
  bear on. Revision 2026-12-28 widened this slightly in practice: the library also **instruments
  `imaplib` and localises times** on the instance it builds, so `open_connection` now undoes two of
  its defaults as well as configuring it. A library that changes global-ish state in its constructor
  is worth remembering when 5b reviews any further `IMAPClient` feature.
- **1946 was a prediction, and it was wrong by 35 — the actual is 1981.** This bullet's warning was
  right about the cause (four parametrized tests) and the mechanism worked: the coder reported
  instead of adjusting. Revision 2026-12-28 (second) records the real figures and the rule it
  establishes for later censuses.
- **For 5c, from this phase's reading, not a 5a task:** IMAP's `SEARCH SINCE` takes a **date, not an
  instant** (`format_criteria_date`, `datetime_util.py:67-70`), and **the server applies it in the
  server's own timezone**, which is not the owner's and not UTC. So `search_since(day)` returns a
  window that is both coarser and shifted relative to the 3-day first run and the 1-hour catch-up
  overlap `mail_sync` works in (`src/mailroom/mail_sync.py:12-14`). **5c must widen the day it asks
  for and then filter exactly on `PeekedHeaders.internal_date`**, which is now a true UTC instant and
  can be compared directly with `clock.now()`. Filtering on the search result alone would drop mail
  near the boundary or re-read a day of it. The seam deliberately does none of this: its method is
  named `search_since(day)` for that reason.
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
  8. **`client.normalise_times = False`** (D10a, D16a, AC23), one line beyond the constructor call
     the owner pinned in round 2 E. Added by Revision 2026-12-28 and separately approved (Q-A).
  9. **`client._imap.debug = 0` and the silenced log channel** (D10a, D12, AC10). Two things beyond
     anything approved earlier: it touches **`imapclient`'s private `_imap` attribute**, and it is
     **mailroom's first and only `logging` call anywhere in `src/`**. Both are documented in
     `imap.py`'s module docstring and in the `docs/decisions.md` row, and both are separately
     approved (Q-D). A reviewer should read them as deliberate, not as drift — and if a later phase
     adds real logging to the service, this channel must stay silenced.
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
- **The resumed coder's starting state** (Revision 2026-12-28). `IMAPClient==4.3.0` is installed in
  `.venv`, `pip show` reports an empty `Requires:`, and `pyproject.toml` already carries the one
  dependency line and is the **only** modified file in the tree. The 1921 baseline is recorded.
  **AC1, AC2 and AC3 are complete** and are not repeated; AC3's four facts are settled as D16, D16a
  and this section state them. No `src/` file, no test file and no fake has been written yet. Work
  resumes at AC4 with §5 as revised, and the first thing to write is `src/mailroom/imap.py`.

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
