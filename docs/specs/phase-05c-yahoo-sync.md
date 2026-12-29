# Phase 5c: Yahoo sync

Spec for `docs/roadmap.md:62`, the stage 5 sub-phase "**5c** Yahoo sync: the `UIDVALIDITY`-and-last-UID
bookmark, the `Message-ID` provider id and its fallback, the thread id from `References`, first run
(3 days) and catch-up when `UIDVALIDITY` changes". Written after the owner answered eight clarifying
questions; every answer is recorded in §3 as D1 to D16.

5a (`e5388f4`) gave the read-only transport and 5b (`f7b16e8`) the Yahoo client. This phase adds the
third `Source` adapter: **one new production file**, `src/mailroom/yahoo_sync.py`, plus **two
annotation lines** in the shared `src/mailroom/mail_sync.py`. It adds no settings, no provider
registration, no opener, no CLI command, no schema change, no migration and no dependency, and it
needs **no network and no install**.

**`AGENTS.md` applies in full. Three rules decide this phase's shape:**

- **Determinism.** Code decides. A message's id must be the same on every poll, across a
  `UIDVALIDITY` change and across a restart, or the owner gets a second card for mail already
  answered. §5's id rules are the whole phase in one sentence.
- **Read-only.** Everything reaches the mailbox through 5b's client, which reaches it through 5a's
  six-method seam. This phase issues no command of its own.
- **Email text stays on this machine.** The adapter handles whole messages as bytes and header
  blocks as bytes. It parses three header values to hash them and never logs, cleans, truncates or
  puts any of them in an error.

## 1. Goal

`mail_sync.run_round` already does every provider-neutral thing: the first-run window, the resume,
the catch-up window with its overlap and 14-day limit, the dedup check, the parse, and saving the
bookmark only after a whole round (`mail_sync.py:54-111`, Phase 4l). Gmail and Outlook each supply a
60-ish-line adapter that answers four questions — where am I, what is new, what changed, and give me
that message (`gmail_sync.py`, 68 lines; `outlook_sync.py`, 63 lines).

Yahoo's adapter has to answer the same four questions with an API that gives it none of the help the
other two get. Graph and Gmail hand over a stable message id, a thread id and a delta token. IMAP
gives a **UID**, which changes whenever the server resets `UIDVALIDITY`, and no thread at all. So
this adapter derives what the pipeline needs:

- **The id** comes from the `Message-ID` header, not the UID, because UIDs are not stable and the
  roadmap's own acceptance test is "a `UIDVALIDITY` change creates no duplicates"
  (`docs/roadmap.md:57`). When that header is missing or unusable, the id is a SHA-256 of the
  sender, date and subject — `docs/ingestion.md:33`.
- **The thread** comes from the root of the `References` chain, falling back to `In-Reply-To` and
  then to the message's own id — `docs/ingestion.md:34`. Threading is what lets a follow-up attach to
  an approved task instead of making a second one (Phase 3a).
- **The bookmark** is `UIDVALIDITY` and the last UID seen, in the `sync_state.bookmark` column that
  already exists — `docs/ingestion.md:32,48`.
- **The link** is the Yahoo inbox, because IMAP exposes no per-message web address —
  `docs/ingestion.md:35`.

Because `_store_one` checks `store.get` **before** it calls `fetch` (`mail_sync.py:94-96`), the ids
must be known before any body is fetched. That is what 5a's and 5b's cheap header peek is for: list
the UIDs, read six header fields for the whole list in one `FETCH`, derive the ids, and keep a
uid-by-id map so `fetch` can find the body again. A poll that finds nothing new costs three commands
and fetches no bodies at all.

## 2. Out of scope

- **Service wiring.** No `providers.py` entry, no `yahoo_accounts` setting, no `service.py` opener,
  no alert text, no card footer. 5e; §9 lists what this phase leaves ready for it.
- **Sign-in.** No `yahoo-login`, no `cli.py` change, no `keychain` call of any kind: the adapter
  takes a `YahooClient` that is already open.
- **Three-provider parity.** `tests/integration/test_sync_parity.py` is **not** touched. Adding Yahoo
  to its `PROVIDERS` dict (`:90-93`) and `sorted(PROVIDERS)` parametrize (`:109`) is
  `docs/roadmap.md:65`'s 5f (D15).
- **Any change to `src/mailroom/yahoo.py` or `src/mailroom/imap.py`.** Not one line. In particular
  `YahooHeaders` does not gain `sender`, `date` or `subject` fields; this phase re-parses
  `raw_headers` for the three values it hashes (D5).
- **Any change to `mime.py`, `record.py`, `store/`, `schema.py` or `config.py`**, and **no
  migration**: `schema.py:36-41` already has `bookmark TEXT NOT NULL` with no format constraint.
- **Any change to an existing test.** `tests/integration/test_mail_sync.py`,
  `test_gmail_sync.py`, `test_outlook_sync.py`, `test_sync_adapters.py`, `test_sync_parity.py` and
  every 5a/5b test are untouched (D14, D15).
- **Registering `mail_sync.py` as a critical module.** It is not in `scripts/critical_modules.txt`
  today even though `docs/testing.md:41` says it is; that pre-existing mismatch is 4t's open item,
  not this phase's (D2).
- **The Bulk folder, a second folder, `IDLE`, or any write command.** None is reachable.

## 3. Decisions

| # | Question | Answer |
| --- | --- | --- |
| D1 | One phase or two? | One. Splitting at the pure-functions seam would leave a 5c1 of ~45 lines that no round exercises and a 5c2 still carrying every hard case. **If this spec had passed ~660 lines it would have been split instead**; it did not. (Q-A) |
| D2 | The `mail_sync.py` edit | Exactly two annotation lines: `"uid"` joins `Source.resumed`'s Literal (`:43`) and `SyncResult.kind`'s (`:20`). `resumed` is read at one place, `mail_sync.py:67`; `kind` is consumed at `service.py:353` (`== "catch_up"`) and in per-adapter test assertions. `Literal` is not enforced at runtime and `scripts/check.py` runs no type checker, so **no behaviour changes and no existing test is edited**. `mail_sync.py` is **not** added to the critical list. **This edits a shared module outside Yahoo** — flagged in §9. (Q-B) |
| D3 | Why not reuse `"delta"`? | It would make a Yahoo resume report a kind that is false in the stored `SyncResult` and in any future alert naming it. Two lines is a fair price for a true value. (Q-B) |
| D4 | The provider id | `Message-ID` with angle brackets stripped, when usable: non-empty, printable, no space, and short enough that `stored_id` stays inside `record.ID_LIMIT`. Otherwise the fallback hash. (Q-C) |
| D5 | The fallback | `"sha256-" + sha256(material).hexdigest()`, where `material` is `From`, `Date` and `Subject` re-parsed from `YahooHeaders.raw_headers` with the **same whitespace collapsing `yahoo.read_headers` uses**, joined by `"\n"`. Hashing the raw block instead would not be deterministic: a server may fold or order the returned header block differently between fetches, and a different hash means a duplicate card. The three values are read here rather than added to `YahooHeaders`, so `yahoo.py` — a `Done` critical module — is untouched. (Q-C) |
| D6 | Unusable, not just missing | An unusable `Message-ID` also falls back. `docs/ingestion.md:33` says "if it is missing"; extending it matters because an unusable id dies in `Envelope` and `mail_sync.py:100-108` **drops the message with no error and no log**. This is a deliberate extension of the documented rule, named in §9. (Q-C) |
| D7 | `Page.ids` and the maps | `Page.ids` are the derived ids. `begin()` does one `EXAMINE` and clears the maps; the page pass fills `_uids: dict[str, int]`, `_dates: dict[str, datetime]` and `_threads: dict[str, str]`. **`_threads` is a third map the owner's answer did not name** (§9): without it `fetch` would have to re-read headers or re-parse the whole body for `References`, and the page pass has already derived it. An **empty uid list does no header fetch at all** (an explicit branch). Duplicate derived ids inside one page keep the first uid and are removed from `ids`, order preserved. (Q-C) |
| D8 | The thread id | The first **usable** entry of `references`, else `in_reply_to`, else the message's own id — each stripped of angle brackets by the same rule as the id, so a root message's own id equals its replies' thread id. It is therefore never empty, which makes `Envelope`'s `thread_id` refusal unreachable for Yahoo; AC11 proves it. (Q-D) |
| D9 | The link | The module constant `INBOX_LINK = "https://mail.yahoo.com/"`, mirroring `outlook_sync.py:12`'s `INBOX_LINK`. It satisfies `record._is_link`: `https://` prefix, 23 characters against `LINK_LIMIT` 2000, printable, no space. The trailing-slash root is used rather than a folder path so it cannot rot if Yahoo renumbers its routes; `docs/ingestion.md:35` only promises the inbox. (Q-D) |
| D10 | The rest of the record | `received_at` is `internal_date` from the prefetch — the server's instant, already aware UTC from `imap._to_utc`. `raw` is `yahoo.raw(uid)`. Sender, sender name, subject, `sent_at`, body text, `List-Unsubscribe` and `Authentication-Results` all come from `mime.parse_message` on those bytes, and this phase reads none of them. (Q-D) |
| D11 | The bookmark | `f"{uid_validity}:{last_uid}"` in the existing TEXT column; **no migration**. `resume` returns `None` when the stored validity differs **or the bookmark does not parse**, which routes `run_round` into catch-up with dedup. `last_uid` is the highest uid the round's **search** returned — including uids the date filter dropped, or a round would re-read them forever — else the previous `last_uid` on a resume, else `uid_next - 1`. (Q-E) |
| D12 | The windows | `start(after)` searches `(after - 1 day).date()` and then keeps only `internal_date >= after`. The widening is needed because `SINCE` is date-only and **the server applies it in the server's own timezone**; offsets run −12 to +14, so one day covers it. Over-reading is harmless because `store.get` dedups; under-reading loses mail. `run_round` owns the 3-day first run, the 1-hour overlap and the 14-day limit (`mail_sync.py:12-14`); this phase adds no window constant but `SEARCH_SLACK`. (Q-E) |
| D13 | Tests | `tests/integration/test_yahoo_sync.py` and `tests/unit/test_yahoo_ids.py`, mirroring `test_gmail_sync.py`/`test_outlook_sync.py`. **`tests/fakes/yahoo.py` needs no change**: `set_uid_validity` (`:49`), `error`/`_maybe_fail` (`:37-41`) and a fixture that simply omits a `Message-ID` cover every case. If one turns out to be needed, the coder stops and reports (§9). (Q-F) |
| D14 | `test_mail_sync.py`'s `"yahoo"` double | Left untouched. Its `Scripted` source declares `provider = "yahoo"` (`:40`) with `resumed = "delta"` (`:41`) and asserts on `store.sync_state("yahoo", ...)`; it picked the name because the `provider` CHECK allows only three and Yahoo was the unreal one. It is a **distinct test account name, not a Yahoo test** — §9 says so rather than editing a shared test file for cosmetics. (Q-H) |
| D15 | Parity | 5f's. (Q-F) |
| D16 | The 5b spec's two grep defects | Corrected by a `Revision 2026-12-29` note on `docs/specs/phase-05b-yahoo-client.md`, written by `@spec` with this spec. 5b stays `Done`; wording only; **the coder does not touch that file**. The rule it establishes is applied here: **every grep in §8 was run against the current tree before being written down.** (Q-G) |

## 4. Files

### Create

| Path | Contents |
| --- | --- |
| `src/mailroom/yahoo_sync.py` | The whole phase's new code: `INBOX_LINK`, `HASH_PREFIX`, `SEARCH_SLACK`, the pure functions `fallback_id`, `message_id`, `thread_id`, `read_bookmark`, `write_bookmark`, the `_Yahoo` adapter and `sync_yahoo`. §5 gives every signature. |
| `tests/integration/test_yahoo_sync.py` | The adapter through `mail_sync.run_round` against `FakeImap` and a real store: 22 functions, 26 cases (§7.1). |
| `tests/unit/test_yahoo_ids.py` | The pure functions: 12 functions, 23 cases (§7.2). |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/mail_sync.py` | **Two lines.** `:20` becomes `kind: Literal["first", "history", "delta", "uid", "catch_up"]` and `:43` becomes `resumed: Literal["history", "delta", "uid"]`. Nothing else: not `run_round`, not `_store_one`, not a constant, not an import. **A shared module outside Yahoo; flagged in §9.** |
| `scripts/critical_modules.txt` | `yahoo_sync.py` appended after `yahoo.py` (`:46`), since `gmail_sync.py` (`:17`) and `outlook_sync.py` (`:35`) are both listed. |
| `docs/testing.md` | One bullet added to the critical-modules list, after `yahoo.py`'s (§5 gives the text). `:29` requires it. |
| `docs/progress.md` | The Phase 5c entry appended (§5). |
| `docs/roadmap.md` | **Only** the `5c` bullet's trailing `Planned.` → `Implemented.` (`:62`). The status line (`:5`), the build-order line (`:11`) and every other bullet stay byte-identical. The PASS commit moves `5c` to `Done.` and advances `:5`. |

Eight paths. **Not modified, and checked:** `src/mailroom/yahoo.py`, `src/mailroom/imap.py`,
`mime.py`, `record.py`, `store/sync.py`, `schema.py`, `config.py`, `providers.py`, `service.py`,
`cli.py`, `pyproject.toml`, `tests/fakes/yahoo.py`, `tests/conftest.py`, `tests/sections.toml` (both
new test files match `core`'s catch-all), and every existing test.

## 5. Interfaces

### `src/mailroom/yahoo_sync.py`

```python
"""Yahoo's sync round: ids from Message-ID, threads from References, a UIDVALIDITY bookmark."""

INBOX_LINK = "https://mail.yahoo.com/"
HASH_PREFIX = "sha256-"
SEARCH_SLACK = timedelta(days=1)


def fallback_id(raw_headers: bytes) -> str: ...
def message_id(headers: YahooHeaders, limit: int) -> str: ...
def thread_id(headers: YahooHeaders, own: str, limit: int) -> str: ...
def read_bookmark(bookmark: str) -> tuple[int, int] | None: ...
def write_bookmark(uid_validity: int, last_uid: int) -> str: ...


class _Yahoo:
    provider = "yahoo"
    resumed: Literal["history", "delta", "uid"] = "uid"

    def __init__(self, client: YahooClient) -> None: ...
    def begin(self) -> None: ...
    def start(self, after: datetime) -> Page: ...
    def resume(self, bookmark: str) -> Page | None: ...
    def fetch(self, message_id: str) -> Fetched | None: ...


def sync_yahoo(client: YahooClient, store: Store) -> SyncResult: ...
```

`sync_yahoo` is one line, `return mail_sync.run_round(_Yahoo(client), store)`, exactly as
`gmail_sync.py:67-68` and `outlook_sync.py:51-52`. Imports: `email`, `hashlib`, `datetime`, `typing`,
`collections.abc`, and from mailroom only `mail_sync`, `record` (for `ID_LIMIT`), `store` (for the
`Store` type) and `yahoo`. **No `gmail`, `outlook`, `imap`, `mime`, `keychain`, `config`,
`providers` or `service` import** — `imap` included, because everything reaches the seam through the
client.

**The three private helpers.**

```python
def _one(parsed: email.message.Message, name: str) -> str:
    return " ".join(str(parsed.get(name, "")).split())


def _usable(value: str, limit: int) -> bool:
    return 0 < len(value) <= limit and value.isprintable() and " " not in value


def _bare(value: str) -> str:
    inner = value[1:-1].strip() if value.startswith("<") and value.endswith(">") else value
    return inner
```

`_one` is the same one-liner as `yahoo._one` (`yahoo.py:47-48`), duplicated rather than imported
because that one is private to a `Done` module. `_usable` mirrors `record._is_id`'s three conditions
with a caller-supplied limit; it is **not** imported from `record`, which keeps `_is_id` private.

**The pure functions.**

| Function | Behaviour |
| --- | --- |
| `fallback_id(raw_headers)` | Parses the block with `email.message_from_bytes` (compat32, as `yahoo.read_headers` does), builds `material = "\n".join((_one(parsed, "From"), _one(parsed, "Date"), _one(parsed, "Subject")))`, and returns `HASH_PREFIX + hashlib.sha256(material.encode()).hexdigest()`. Always 71 characters, printable, no space — so always usable for any account name, since the tightest limit is `1000 - 32 - 1 = 967`. Deterministic by construction: folding and field order in the block cannot change `material`. |
| `message_id(headers, limit)` | `found = _bare(headers.message_id)`; returns `found` when `_usable(found, limit)`, else `fallback_id(headers.raw_headers)` (D4, D6). |
| `thread_id(headers, own, limit)` | Returns the first `_bare(candidate)` that is `_usable(..., limit)` over `(*headers.references, headers.in_reply_to)`, else `own` (D8). |
| `read_bookmark(bookmark)` | `validity, sep, last = bookmark.partition(":")`; returns `None` unless `sep` is non-empty and both parts are `isdigit()`; otherwise `(int(validity), int(last))`. `"".isdigit()` is `False`, so `"12:"`, `":5"` and `""` all give `None`. |
| `write_bookmark(uid_validity, last_uid)` | `f"{uid_validity}:{last_uid}"`. |

**The adapter.** `__init__` stores the client, `self.account = client.account`, and
`self._limit = ID_LIMIT - len(client.account) - 1` — the room a provider id has once `stored_id`
prefixes `"<account>/"` (`record.py:23-26`, `ID_LIMIT = 1000`). It also sets `self._validity = 0`,
`self._uid_next = 1` and three empty maps.

| Method | Behaviour |
| --- | --- |
| `begin()` | One `self._client.inbox()`. Stores `uid_validity` and `uid_next`; clears `_uids`, `_dates` and `_threads`. One `EXAMINE` per round, as `gmail_sync.py:39-42` makes one profile call. |
| `start(after)` | `uids = self._client.search_since((after - SEARCH_SLACK).date())`, then `self._page(uids, after, self._uid_next - 1)`. |
| `resume(bookmark)` | `found = read_bookmark(bookmark)`; returns `None` if `found is None or found[0] != self._validity`. Otherwise `self._page(self._client.search_above(found[1]), None, found[1])`. |
| `_page(uids, after, floor)` | Returns `Page(tuple(ids), write_bookmark(self._validity, max(uids) if uids else floor))`. When `uids` is empty it **calls no `headers`** and `ids` is `()`. Otherwise, for each `YahooHeaders` the client returns, in reply order: skip it when `after is not None and headers.internal_date < after`; compute `found = message_id(headers, self._limit)`; skip it when `found in self._uids`; otherwise record `_uids[found] = headers.uid`, `_dates[found] = headers.internal_date`, `_threads[found] = thread_id(headers, found, self._limit)` and append `found` to `ids`. |
| `fetch(message_id)` | `uid = self._uids.get(message_id)`; returns `None` when it is absent — an id this round did not see. Then `raw = self._client.raw(uid)`; returns `None` when that is `None` — the message went between the search and the fetch, which is normal (`yahoo.py:103`). Otherwise `Fetched(raw, self._threads[message_id], self._dates[message_id], INBOX_LINK)`. `_threads` and `_dates` are indexed directly, not with `.get`: they are written in the same statement block as `_uids`, so a missing key is a bug that must fail loudly rather than a branch to cover. The parameter is named `message_id` to match `Source.fetch` (`mail_sync.py:51`) and `gmail_sync.py:55`, which shadows the module-level `message_id` function inside this method only; `fetch` does not call it. |

The high-water mark is `max(uids)` over everything the **search** returned, not over what survived
the date filter — a message one hour outside the window still advances the bookmark past itself, or
every later poll would re-read it (D11).

### `src/mailroom/mail_sync.py` — the two lines

```python
    kind: Literal["first", "history", "delta", "uid", "catch_up"]
```
```python
    resumed: Literal["history", "delta", "uid"]
```

`"uid"` goes before `"catch_up"` in `SyncResult.kind` so the three resume kinds stay together. The
word `uid` does not appear anywhere in `mail_sync.py` today, so AC2's grep is unambiguous.

### `docs/testing.md` critical-modules bullet

Added after the `yahoo.py` bullet, in the same style:

```
- `yahoo_sync.py` (what reaches the database from Yahoo: the id that survives a UIDVALIDITY change,
  the thread from References, inbox only, once each, and the bookmark saved only after a completed
  round; Phase 5c)
```

### `docs/progress.md` entry

```
## Phase 5c: Yahoo sync (<the date the coder finishes>)
- Tests: 2017 -> 2066 (given 49)
- New public names: mailroom.yahoo_sync.INBOX_LINK, HASH_PREFIX, SEARCH_SLACK, fallback_id, message_id, thread_id, read_bookmark, write_bookmark, sync_yahoo
- Changed files: 8
- Deviations:
  - <the two mail_sync.py Literal lines as built, per AC2, and the _threads map, per AC5>
- Follow-ups:
  - <the check_reports count, per AC17>
```

2017 is 5b's verified total (`docs/progress.md:504`). The `- Tests:` shape is what
`src/mailroom/reports.py:34` requires. `_Yahoo` is private and is not a new public name.

## 6. Data flow

One round, naming every function. `service.py` will call `sync_yahoo` from 5e; nothing calls it yet.

1. **`sync_yahoo(client, store)`** builds `_Yahoo(client)` and hands it to
   `mail_sync.run_round(source, store)` (`mail_sync.py:54`).
2. **`run_round`** reads `store.sync_state("yahoo", account)` (`store/sync.py:14-22`) and calls
   `source.begin()`.
3. **`begin()`** calls `client.inbox()` → `examine_inbox()` → `EXAMINE "INBOX"`, caching
   `uid_validity` and `uid_next` and clearing the three maps. A failure here raises
   `YahooUnavailable` out of the round; the bookmark is not saved.
4. **No stored state** → `run_round` sets `kind = "first"` and calls
   `source.start(now - FIRST_RUN)` with `FIRST_RUN = 3 days` (`mail_sync.py:12,63`).
   **Stored state** → `source.resume(state.bookmark)`; a page means `kind = source.resumed`, which
   is now `"uid"` (`:65-68`); `None` means `kind = "catch_up"` and
   `source.start(max(state.synced_at - 1 hour, now - 14 days))` (`:70-74`).
5. **`start`** widens the moment to `(after - 1 day).date()` and calls `client.search_since(...)`;
   **`resume`** parses the bookmark, compares `uid_validity`, and calls `client.search_above(last)`.
6. **`_page`** asks `client.headers(uids)` for one `FETCH` of six header fields across the whole
   list — unless the list is empty, in which case it asks for nothing. For each reply it derives the
   id, the thread and the date, filling the maps, and returns `Page(ids, "<validity>:<highest uid>")`.
7. **`run_round`** then calls `_store_one` per id (`:75-79`): `stored_id(account, found)` gives
   `"<account>/<id>"`, `store.get` skips anything already there **before any body is fetched**
   (`:94-96`), and `source.fetch(found)` supplies the rest.
8. **`fetch`** looks the uid up, calls `client.raw(uid)` → `BODY.PEEK[]` — nothing is marked read —
   and returns `Fetched(raw, thread, internal_date, INBOX_LINK)`.
9. **`_store_one`** builds the `Envelope` (`:100-106`) and, if that validates, calls
   `mime.parse_message(raw, envelope)` and `store.add` (`:109`). `parse_message` never raises; a
   malformed message still yields a `Record` with an empty sender and subject (`mime.py:175-189`).
10. **`run_round`** saves `SyncState(bookmark, now)` **only after the whole loop** (`:80-82`) and
    returns `SyncResult(account, kind, stored, offline_since, gap)`.

A `UIDVALIDITY` change enters at step 5: `resume` returns `None`, step 4 routes to catch-up, every
message comes back with the same derived id, and step 7 skips every one already stored.

## 7. Tests

Synthetic data only, offline, deterministic. Every address ends in `.test` or `.invalid`, every
subject, body, `Message-ID` and account name is invented. `tests/conftest.py`'s autouse `no_network`,
`no_real_keychain` and `isolated_settings` stay in force; time comes from a patched `clock.now`.

Both files drive `FakeImap` through a real `YahooClient` — `YahooClient("personal", FakeImap())` —
so no production code is bypassed and no Keychain is involved. Two things about the fake these tests
must respect, read from it as built: its `commands` log records the **unquoted** `"EXAMINE INBOX"`
(`tests/fakes/yahoo.py:54`), not the wire's quoted form; and `search_since` filters on
`when.date()` in the zone the test stored (`:64`), so every fixture stores `internal_date` in UTC.
`_maybe_fail` runs **before** `commands.append` (`:53,62,67,72,89,96`), so a failed call records
nothing — which is how §7.1 asserts how far an interrupted round got.

### 7.1 `tests/integration/test_yahoo_sync.py` — 22 functions, 26 cases

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_a_first_round_reads_three_days_and_keeps_the_bookmark` | 1 | No stored state: `kind == "first"`, the three messages inside the window are stored under `"personal/<message-id>"`, and `store.sync_state("yahoo", "personal")` holds `write_bookmark(1, 3)` with `synced_at == NOW`. |
| `test_the_first_window_is_widened_by_a_day_and_filtered_on_the_internal_date` | 1 | `fake.commands[1]` is the literal `UID SEARCH SINCE` for `(NOW - 3 days - 1 day).date()`, **and** a message whose `internal_date` is inside that widened day but before `NOW - 3 days` is **not** stored. Both halves in one test, because each is meaningless without the other (D12). |
| `test_a_later_round_resumes_above_the_last_uid` | 1 | With `write_bookmark(1, 3)` stored, the next round records `"UID SEARCH UID 4:*"`, `kind == "uid"`, and only the new message is stored. |
| `test_a_round_with_nothing_new_keeps_the_last_uid` | 1 | An empty search leaves the bookmark at `write_bookmark(1, 3)` — not at `0` — and `result.stored == ()`. |
| `test_a_round_with_no_new_uids_asks_for_no_headers` | 1 | After that empty round `fake.commands` is exactly `["EXAMINE INBOX", "UID SEARCH UID 4:*"]`: **no `UID FETCH` at all** (D7's branch). |
| `test_an_empty_mailbox_bookmarks_the_uid_before_the_next_one` | 1 | A first round against an empty mailbox stores nothing and bookmarks `write_bookmark(1, 0)`, from `uid_next - 1`. |
| `test_a_uidvalidity_change_catches_up_and_creates_no_duplicates` | 1 | **The roadmap's stage 5 test at adapter level.** A full round stores three messages; `fake.set_uid_validity(9)` and new uids for the same three messages; the next round has `kind == "catch_up"`, `result.stored == ()`, `offline_since` set, the store still holds exactly three rows, and the bookmark is now `write_bookmark(9, ...)`. |
| `test_a_bookmark_that_does_not_parse_catches_up` | 1 | A stored bookmark of `"nonsense"` gives `kind == "catch_up"` and a fresh bookmark, with no exception. |
| `test_a_message_without_a_message_id_is_stored_once_across_rounds` | 1 | A fixture with no `Message-ID` header is stored under `"personal/sha256-<hex>"`; a second round after a `UIDVALIDITY` change and a new uid stores nothing further. |
| `test_two_messages_with_the_same_message_id_are_stored_once` | 1 | Two uids carrying one `Message-ID`: `result.stored` has one entry, the body fetched is the **first** uid's, and `fake.commands` shows exactly one `BODY.PEEK[]` fetch (D7's first-uid rule). |
| `test_a_stored_message_is_not_fetched_again` | 1 | A repeat round over unchanged mail fetches **no** body: no `BODY.PEEK[]` appears in `commands` for the second round, proving `store.get` runs before `fetch` (`mail_sync.py:94-96`). |
| `test_a_repeat_round_stores_nothing_twice` | 1 | Running the same round twice leaves one row per message and the same bookmark. |
| `test_a_message_that_goes_between_the_search_and_the_fetch_is_skipped` | 1 | Driven through a directly constructed `_Yahoo`, because the removal has to happen inside one round: `begin()`, then `start(after)` to fill the maps, then `del fake.messages[uid]`, then `fetch(found)` returns `None` because `peek_raw` returns `None` for a uid that is gone (`tests/fakes/yahoo.py:93`, `yahoo.py:103`). |
| `test_an_id_the_round_did_not_see_is_not_fetched` | 1 | `source.fetch("personal-never-seen")` returns `None` and records no command, driven through a directly constructed `_Yahoo`. |
| `test_the_record_keeps_the_internal_date_and_the_inbox_link` | 1 | The stored `Record` has `received_at` equal to the fake's `internal_date` and `link == "https://mail.yahoo.com/"` exactly, and its `sender`, `subject` and `sent_at` come from `mime.parse_message` — the `Date` header, not `internal_date`, when the two differ. |
| `test_the_thread_links_a_reply_to_its_root` | 1 | A root and a reply whose `References` names it: both rows have the same `thread_id`, `"personal/<root id>"`, and the root's `thread_id` equals its own `message_id`. |
| `test_nothing_is_dropped_by_the_envelope` | 1 | A message with no `Message-ID`, no `References`, no `In-Reply-To`, no `From`, no `Subject` and no `Date` is still stored: `result.stored` has one entry, proving `mail_sync.py:100-108`'s silent-drop path is unreachable for Yahoo (D8, AC11). |
| `test_an_interrupted_round_keeps_the_bookmark_and_what_it_stored` | 1 | With `fake.error` set after the first body fetch, the round raises `YahooUnavailable`, the bookmark is **unchanged** from before, and the rows written before the failure are still there. |
| `test_a_failure_in_each_step_keeps_the_bookmark` | **4** (`inbox`, `search`, `headers`, `raw`) | `fake.error` set from the start of each step: `YahooUnavailable` propagates out of `sync_yahoo` with the step's own detail text, and `store.sync_state` is unchanged. |
| `test_only_read_commands_reach_the_mailbox` | 1 | Across a first round, a resume and a catch-up, every entry of `fake.commands` starts with `EXAMINE`, `UID SEARCH`, `UID FETCH` or `LOGOUT`, and every `UID FETCH` contains `BODY.PEEK[`. |
| `test_the_adapter_names_yahoo_and_the_uid_resume_kind` | 1 | `_Yahoo.provider == "yahoo"`, `_Yahoo.resumed == "uid"`, `_Yahoo(client).account == "personal"`, and `sync_yahoo`'s result carries `account == "personal"` — what 5e will register (§9). |
| `test_the_catch_up_window_overlaps_an_hour_and_stops_at_fourteen_days` | **2** (a short outage, a 20-day outage) | The widened `SINCE` day matches `max(synced_at - 1 hour, now - 14 days) - 1 day`, and `result.gap` is `False` then `True` — Yahoo's half of what `test_mail_sync.py:197` proves generically. |

### 7.2 `tests/unit/test_yahoo_ids.py` — 12 functions, 23 cases

Pure: each builds a `YahooHeaders` (or a bookmark string) by hand. No client, no fake, no store.

| Test | Cases | What it pins |
| --- | --- | --- |
| `test_a_message_id_is_used_with_its_angle_brackets_stripped` | 1 | `"<a1@mail.example.test>"` gives `"a1@mail.example.test"`; one without brackets is unchanged. |
| `test_an_unusable_message_id_falls_back_to_the_hash` | **4** (empty, a space inside, a control character, longer than the limit) | Each gives a `HASH_PREFIX` id, and none raises (D4, D6). |
| `test_the_fallback_hash_is_the_same_for_the_same_headers` | 1 | Two blocks with the same `From`, `Date` and `Subject` but different **field order** and different **folding** hash identically — the determinism D5 exists for. |
| `test_the_fallback_hash_differs_when_a_field_differs` | **3** (`From`, `Date`, `Subject`) | Changing any one changes the hash. |
| `test_the_fallback_hash_is_a_usable_id` | 1 | 71 characters, `HASH_PREFIX`-prefixed, 64 lower-case hex digits, printable, no space — usable at the tightest possible limit, `1000 - 32 - 1`. |
| `test_the_thread_is_the_root_of_the_references_chain` | 1 | Three references give the **first**, stripped of brackets. |
| `test_an_unusable_references_entry_is_skipped` | 1 | A first entry with a space is skipped for the second. |
| `test_in_reply_to_is_used_when_there_are_no_references` | 1 | Empty `references`, usable `in_reply_to` → that value, stripped. |
| `test_a_message_with_no_chain_threads_on_itself` | 1 | No `references`, no `in_reply_to` → the `own` argument, unchanged. |
| `test_a_bookmark_that_does_not_parse_is_rejected` | **7** (`""`, `"nonsense"`, `"12"`, `"12:"`, `":5"`, `"a:5"`, `"12:x"`) | Each gives `None`; every branch of `read_bookmark` is covered. |
| `test_a_bookmark_round_trips` | 1 | `read_bookmark(write_bookmark(9, 41)) == (9, 41)`, and `write_bookmark(9, 41) == "9:41"` literally. |
| `test_the_inbox_link_satisfies_the_envelope_rules` | 1 | `INBOX_LINK` starts with `https://`, is at most `record.LINK_LIMIT`, is printable and has no space — and an `Envelope` built with it does not raise (D9). |

### 7.3 Count

Itemized by parametrize list, as 5a's Revision 2026-12-28 (second) requires.

| Source | Functions | Parametrized | Collected |
| --- | --- | --- | --- |
| `tests/integration/test_yahoo_sync.py` | 22 | `test_a_failure_in_each_step_keeps_the_bookmark` 4, `test_the_catch_up_window_overlaps_an_hour_and_stops_at_fourteen_days` 2 | **26** |
| `tests/unit/test_yahoo_ids.py` | 12 | `test_an_unusable_message_id_falls_back_to_the_hash` 4, `test_the_fallback_hash_differs_when_a_field_differs` 3, `test_a_bookmark_that_does_not_parse_is_rejected` 7 | **23** |
| **Total** | 34 | — | **49** |

20 unparametrized + 4 + 2 = 26; 9 unparametrized + 4 + 3 + 7 = 23. **49 new collected cases**, so the
suite goes 2017 → **2066**.

## 8. Acceptance criteria

Every command runs from the repository root with `.venv/bin/python`. **No install and no network
step.** Every grep below was run against the current tree while this spec was written, so each
pattern's match count is what the criterion claims.

1. **AC1 — The module defines exactly §5's names, and nothing more.** Checked by what the module
   *defines*, not by `dir`, which would also list `YahooClient`, `YahooHeaders`, `Page`, `Fetched`,
   `SyncResult`, `Store` and `ID_LIMIT` because they are imported:
   `.venv/bin/python -c "import mailroom.yahoo_sync as y; print(sorted(n for n, o in vars(y).items() if getattr(o, '__module__', None) == 'mailroom.yahoo_sync'))"`
   prints exactly
   `['_Yahoo', '_bare', '_one', '_usable', 'fallback_id', 'message_id', 'read_bookmark', 'sync_yahoo', 'thread_id', 'write_bookmark']`.
   And the three constants:
   `.venv/bin/python -c "import mailroom.yahoo_sync as y; print(y.INBOX_LINK, y.HASH_PREFIX, y.SEARCH_SLACK)"`
   prints `https://mail.yahoo.com/ sha256- 1 day, 0:00:00`.
2. **AC2 — The shared edit is exactly two lines.**
   `git diff -U0 -- src/mailroom/mail_sync.py | grep "^-" | grep -v "^---"` prints exactly the two
   old `Literal` lines and nothing else, and `grep -c '"uid"' src/mailroom/mail_sync.py` prints `2`
   (the word `uid` appears nowhere in that file today). `grep -n "yahoo" src/mailroom/mail_sync.py`
   returns nothing: the shared module gains no Yahoo knowledge.
3. **AC3 — The adapter is registered the way 5e will expect.**
   `.venv/bin/python -c "from mailroom.yahoo_sync import _Yahoo; print(_Yahoo.provider, _Yahoo.resumed)"`
   prints `yahoo uid`, and
   `.venv/bin/python -c "import inspect, mailroom.yahoo_sync as y; print(inspect.signature(y.sync_yahoo))"`
   prints `(client: mailroom.yahoo.YahooClient, store: mailroom.store.Store) -> mailroom.mail_sync.SyncResult`.
4. **AC4 — The id survives a `UIDVALIDITY` change.**
   `test_a_uidvalidity_change_catches_up_and_creates_no_duplicates` and
   `test_a_message_without_a_message_id_is_stored_once_across_rounds` pass, and the first asserts the
   store still holds exactly three rows after the change.
5. **AC5 — The maps and the prefetch branch.**
   `grep -n "_uids\|_dates\|_threads" src/mailroom/yahoo_sync.py` shows all three initialised in
   `__init__`, cleared in `begin`, written in one block in `_page`, and read only in `fetch`;
   `test_a_round_with_no_new_uids_asks_for_no_headers` and
   `test_two_messages_with_the_same_message_id_are_stored_once` pass.
6. **AC6 — The fallback is deterministic and hashes the right three fields.**
   `grep -n "sha256" src/mailroom/yahoo_sync.py` shows one `hashlib.sha256` call;
   `grep -nE '"(From|Date|Subject)"' src/mailroom/yahoo_sync.py` shows exactly those three names, each
   once, all inside `fallback_id`; and
   `test_the_fallback_hash_is_the_same_for_the_same_headers`,
   `test_the_fallback_hash_differs_when_a_field_differs` and
   `test_the_fallback_hash_is_a_usable_id` pass.
7. **AC7 — No body text is read, logged or echoed.**
   `grep -nE "logging|logger|print\(|clean_line|clean_text|decode_header" src/mailroom/yahoo_sync.py`
   returns nothing, and the module raises no exception of its own:
   `grep -n "raise" src/mailroom/yahoo_sync.py` returns nothing — every failure is the client's
   `YahooUnavailable`, passed through untouched.
8. **AC8 — Only the client is used.**
   `grep -nE "^from mailroom|^import mailroom|from mailroom import" src/mailroom/yahoo_sync.py` lists
   imports of `mail_sync`, `record`, `store` and `yahoo` **only** — no `imap`, `mime`, `keychain`,
   `config`, `providers`, `service`, `gmail` or `outlook` — and
   `grep -nE "gmail|outlook|graph" src/mailroom/yahoo_sync.py` returns nothing.
9. **AC9 — Read-only all the way down.**
   `test_only_read_commands_reach_the_mailbox` passes, and
   `grep -oE "_client\.[a-z_]+" src/mailroom/yahoo_sync.py | sort -u` prints exactly
   `_client.headers`, `_client.inbox`, `_client.raw`, `_client.search_above` and
   `_client.search_since` — five of the client's six methods and nothing else. (`close` is the
   service's to call, not the adapter's, exactly as neither existing adapter closes its client.)
   A bare pattern such as `append\(` is **not** used here: `ids.append(found)` in `_page` would match
   it, which is the defect class Revision 2026-12-29 of the 5b spec records.
10. **AC10 — The bookmark, with no migration.**
    `test_a_later_round_resumes_above_the_last_uid`, `test_a_round_with_nothing_new_keeps_the_last_uid`,
    `test_an_empty_mailbox_bookmarks_the_uid_before_the_next_one`,
    `test_a_bookmark_that_does_not_parse_catches_up`, `test_a_bookmark_round_trips` and
    `test_a_bookmark_that_does_not_parse_is_rejected` all pass, and
    `git diff --name-only HEAD -- src/mailroom/schema.py src/mailroom/store/` is **empty**.
11. **AC11 — Nothing is silently dropped.** `test_nothing_is_dropped_by_the_envelope` and
    `test_the_thread_links_a_reply_to_its_root` pass; `thread_id` returns `own` on an empty chain, so
    `Envelope`'s `thread_id` refusal cannot fire for Yahoo, and `test_the_inbox_link_satisfies_the_envelope_rules`
    proves the link cannot fire it either (D8, D9).
12. **AC12 — The windows.**
    `test_the_first_window_is_widened_by_a_day_and_filtered_on_the_internal_date` and
    `test_the_catch_up_window_overlaps_an_hour_and_stops_at_fourteen_days` pass, and
    `grep -nE "days=|hours=|weeks=" src/mailroom/yahoo_sync.py` shows **one** line,
    `SEARCH_SLACK = timedelta(days=1)`: the 3-day, 1-hour and 14-day windows stay `mail_sync`'s
    (`mail_sync.py:12-14`). The pattern deliberately omits `timedelta`, which the `from datetime
    import` line would also match.
13. **AC13 — The fake was not touched.**
    `git diff --name-only HEAD -- tests/fakes/` is **empty** (D13). If the coder finds a case the
    fake cannot express, they **stop and report** rather than editing it.
14. **AC14 — The named tests exist, with these case counts.**
    `.venv/bin/python -m pytest tests/integration/test_yahoo_sync.py tests/unit/test_yahoo_ids.py --collect-only -q`
    lists **49** cases — 26 and 23 — and every function name in §7.1 and §7.2 appears, with no extra
    test function.
15. **AC15 — The census.** A full `.venv/bin/python -m pytest` collects and passes **2066**, from
    2017 before the phase, **49** given, itemized by parametrize list in §7.3. The
    `docs/progress.md` line reads `- Tests: 2017 -> 2066 (given 49)`. If the observed total differs,
    the coder **reports the actual number and which parametrize list explains it, and does not edit
    the line to agree.**
16. **AC16 — The critical module is registered and fully covered.** `yahoo_sync.py` appears in
    `scripts/critical_modules.txt` and as a bullet in `docs/testing.md`'s critical list;
    `.venv/bin/python scripts/check.py`'s critical-coverage step reports **no missing line and no
    missing branch** for `src/mailroom/yahoo_sync.py`, `src/mailroom/yahoo.py` or
    `src/mailroom/imap.py`; and `grep -rn "pragma" src/mailroom/yahoo_sync.py` returns nothing.
17. **AC17 — The report checker is unchanged, not clean.** The coder runs
    `.venv/bin/python scripts/check_reports.py` **before touching anything**, records the count, and
    runs it again at the end: the count is **the same** (it was `11 problems.` at 5b's finish,
    `docs/progress.md:514`), and none of the reported lines falls inside the new Phase 5c entry. The
    verifier's own review file will add one more of the same pre-existing kind, which is expected and
    is not a 5c defect. Do not pass `--phase` (`src/mailroom/reports.py:207-212`).
18. **AC18 — No existing test changed.**
    `git diff --name-only HEAD -- tests/` lists **only** `tests/integration/test_yahoo_sync.py` and
    `tests/unit/test_yahoo_ids.py`, and `git diff --diff-filter=RD --name-only HEAD -- tests/` is
    empty: nothing was renamed or deleted.
19. **AC19 — The changed-file set.** `git diff --name-only HEAD` lists exactly these **eight** paths,
    plus this spec and the 5b spec's revision note, which `@spec` owns and the coder does not touch:
    `src/mailroom/yahoo_sync.py`, `src/mailroom/mail_sync.py`,
    `tests/integration/test_yahoo_sync.py`, `tests/unit/test_yahoo_ids.py`,
    `scripts/critical_modules.txt`, `docs/testing.md`, `docs/progress.md`, `docs/roadmap.md`.
    `git diff --name-only HEAD -- pyproject.toml` is empty.
20. **AC20 — The roadmap and progress.** Only the `5c` bullet's trailing word changes,
    `Planned.` → `Implemented.`: `git diff -U0 -- docs/roadmap.md` shows exactly one changed line,
    and `docs/roadmap.md:5`, `:11`, `:60`, `:61` and every other stage 5 bullet are byte-identical to
    `HEAD`. `docs/progress.md` has the Phase 5c entry per §5. The PASS commit — not the coder —
    moves `5c` to `Done.` and advances the status line.
21. **AC21 — `.venv/bin/python scripts/check.py` ends with `All checks passed.`**

## 9. Risks and open questions

- **Beyond the roadmap row, each owner-approved except where noted:**
  1. **The two `mail_sync.py` lines** (D2, AC2) — a shared module outside Yahoo. Approved. The diff
     must be exactly two lines; AC2 is the check.
  2. **`_threads`, a third map** (D7, AC5) — the owner's answer named `_uids` and `_dates`. Without
     it `fetch` would re-read headers or re-parse the whole body for `References`, after the page
     pass already derived the thread. **Not previously approved**; it is one more dict written in the
     same statement block as the other two.
  3. **Falling back on an *unusable* id, not only a missing one** (D6) — a deliberate extension of
     `docs/ingestion.md:33`, because the alternative is a silent drop at `mail_sync.py:100-108`.
  4. **`scripts/critical_modules.txt` and `docs/testing.md`** both gain an entry (AC16);
     `docs/testing.md:29` requires it, but neither file is in the roadmap row.
  5. **`docs/specs/phase-05b-yahoo-client.md` carries a `Revision 2026-12-29` note** (D16), written
     by `@spec` with this spec. 5b stays `Done`; wording only; the coder does not touch it.
  6. **`_one` is duplicated** from `yahoo.py:47-48` rather than imported, because that copy is
     private to a `Done` module. Two identical one-liners is the lesser evil against either editing
     5b or making a private name public.
- **The determinism of the fallback is this phase's single point of failure.** If the hash input
  ever varies between polls — a server that rewrites `Subject`, or a change to the field list
  `yahoo.FIELDS` (`yahoo.py:14`) — the owner gets a second card for mail already answered. Three
  defences: `material` is built from three named values, not the raw block (D5);
  `test_the_fallback_hash_is_the_same_for_the_same_headers` varies order and folding; and the id
  appears in the stored `message_id`, so a regression is visible in the store rather than silent.
  **If `yahoo.FIELDS` is ever reordered or trimmed, this phase's ids change** — a note for whoever
  touches it.
- **`test_mail_sync.py`'s `Scripted` double declares `provider = "yahoo"`** (`:40`) with
  `resumed = "delta"` (`:41`) and asserts on `store.sync_state("yahoo", ...)` at `:160,182,213,242,248,263-264`.
  Those are **not Yahoo tests**: the double needed one of the three names the `provider` CHECK allows
  (`schema.py:11,37`) and Yahoo was the unreal one when 4l was written. Left untouched (D14); a
  reader coming to them after this phase should not mistake them for coverage of `yahoo_sync.py`.
- **What this phase cannot prove.** Nothing here connects to Yahoo, so "a poll leaves every message
  unread and unchanged in Yahoo" (`docs/roadmap.md:57`) is proved against `FakeImap` and, at the
  wire, by 5a's `test_imap_wire.py`. The owner runs the real check after 5e.
  `docs/ingestion.md:37` also asks the owner to confirm beforehand that the account can still create
  app passwords and that IMAP access is enabled.
- **Left ready for 5e, and nothing more:**
  - `sync_yahoo(client: YahooClient, store: Store) -> SyncResult`, named like `sync_gmail`
    (`gmail_sync.py:67`) and `sync_outlook` (`outlook_sync.py:51`). 5e wraps it in a `_sync_yahoo`
    the way `providers.py:39-44` wraps the other two, to satisfy
    `Provider.sync`'s `Callable[[Any, Store], SyncResult]` (`providers.py:33`).
  - `_Yahoo.provider = "yahoo"` and `_Yahoo.resumed = "uid"` as class attributes (AC3).
  - **The Yahoo `providers.Provider` entry must include `KeychainError` in its `errors` tuple**, as
    Gmail's and Outlook's do (`providers.py:52,62`): `open_yahoo` catches only
    `keychain.SecretMissing` (`yahoo.py:118`), so `KeychainUnavailable` propagates and would
    otherwise escape the per-account guard.
  - `YahooAuthError` and `YahooUnavailable` are already shaped for an `AccountAlert`
    (`providers.py:20-25`): a one-argument auth error and a two-argument unavailable error with
    constant text.
  - 5e still owns the `yahoo_accounts` setting, the `openers` map (`service.py:129`),
    `run_service`'s keyword list (`:103-116`), the "no accounts configured" guard (`:117`, which
    names only `gmail_accounts` and `outlook_accounts` today), `_account`'s client union (`:337`),
    the alert text and the `catch_up_key`.
- **Still open and not this phase's:** `mail_sync.py` is absent from `scripts/critical_modules.txt`
  while `docs/testing.md:41` lists it (4t's open item); Yahoo gets no `AUTHSERV_IDS` entry, so Yahoo
  senders are never header-verified, recorded as a hardening item; and
  `scripts/check_reports.py`'s backlog belongs to 6b (AC17).
