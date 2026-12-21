# Phase 4o: Share safe text and card primitives

Roadmap entry: `docs/roadmap.md:118`. Covers findings 5 (private rendering helper) and 7 (text
rules and card envelopes). Previous phase: 4n, provider registration
(`docs/reviews/phase-04n-provider-registration.md`).

## 1. Goal

Three small duplications in the Discord rendering path become one shared primitive each, with no
change to anything the owner sees. The fenced-code-block renderer stops being a private name
imported across modules (`from mailroom.checkpoint import _block` in `interactions.py:11` and
`commands.py:10`) and becomes public `safe_text.code_block`. The Unicode category frozenset,
defined verbatim twice (`extractor.py:35`, `interactions.py:36`), becomes one
`safe_text.is_plain` predicate that both boundaries call while keeping their own differing limits
and failure behaviour. The six card builders in `checkpoint.py` stop hand-assembling the same
`embeds` / `components` / `allowed_mentions` wrapper and share one `_envelope` helper. Every card,
button, `allowed_mentions` value and nonce that Discord receives stays byte-for-byte identical;
the existing unit and integration tests are the regression net.

## 2. Out of scope

- `mime.clean_line` and `mime.clean_text` (`mime.py:72-87`). They stay where they are, keep their
  `Cc`/`Cf`-only category rule, and are not merged with `is_plain`.
- Centralizing the scattered length constants (`mime.py:12-17`, `extractor_prompt.py:79-83`,
  `discord_layout.py`, `record.py:15-16`). They stay in their current modules.
- Truncation inside `code_block`, and any enforcement of Discord's API limits (2000-character
  message, 1024-character embed field, 4096-character description). None are enforced in the
  codebase today and adding them here would change emitted card bytes.
- `mailroom.store.posts.choose_card` (`store/posts.py:148`). It is persistence logic, not
  rendering.
- Any module beyond `safe_text.py`, and any new class, CLI command, config field, dependency or
  error message.
- `docs/phases/phase-01h-discord-posting.md:87`, which quotes the old `_block` body. It is a
  superseded historical phase document and is left untouched.

## 3. Decisions

Recorded from the owner's answers to the clarifying questions.

1. **D1 — Module layout.** One new leaf module `src/mailroom/safe_text.py` holding
   `code_block`, `is_plain` and the category set. The card envelope helper stays private inside
   `checkpoint.py`. No `cards.py`.
2. **D2 — Scope of the move.** `mime.clean_line` / `mime.clean_text` and all existing limit
   constants are left alone.
3. **D3 — Title rules stay explicit.** Only the predicate `is_plain(value, limit) -> bool` is
   shared. `interactions._accepted_title` keeps its own empty-string check and its own
   `L.FORM_TITLE_LIMIT`, so the model-title and owner-title rules remain visible at each boundary.
4. **D4 — `code_block` is pure.** Escape plus fence only: no truncation, no Discord API limits.
   Callers keep truncating before the call, as `interactions.py:238` already does.
5. **D5 — Backtick constants move.** `BACKTICK` and `BACKTICK_STAND_IN` move from
   `discord_layout.py:53-54` into `safe_text.py`, leaving a pointer in the `discord_layout`
   module docstring, so the text primitive does not depend on the Discord copy module.
6. **D6 — Coverage gate.** `safe_text.py` is added to `scripts/critical_modules.txt` (100% line
   and branch coverage).
7. **D7 — Envelope signature.** `_envelope` takes an optional `nonce: str | None = None`. All six
   builders are refactored onto it. Existing tests assert identical output; no new card fixtures.
8. **D8 — Exclusion.** `store/posts.py:148` `choose_card` is out of scope.

## 4. Files

### Create

| Path | Change |
| --- | --- |
| `src/mailroom/safe_text.py` | New leaf utility: module docstring, `BACKTICK`, `BACKTICK_STAND_IN`, `BAD_CATEGORIES`, `code_block`, `is_plain`. |
| `tests/unit/test_safe_text.py` | New unit tests covering every line and branch of `safe_text.py`. |

### Modify

| Path | Change |
| --- | --- |
| `src/mailroom/checkpoint.py` | Delete `_block` (lines 6-7). Import `code_block` from `safe_text` and replace all 20 remaining `_block(` call sites. Add `_embed` and `_envelope`. Refactor the six builders onto them. |
| `src/mailroom/commands.py` | Change the import at line 10 from `from mailroom.checkpoint import _block` to `from mailroom.safe_text import code_block`; rename the 4 call sites (lines 57, 109, 110, 125). |
| `src/mailroom/interactions.py` | Drop `_block` from the `mailroom.checkpoint` import (line 11); import `code_block` and `is_plain` from `safe_text`; rename the 2 call sites (lines 238, 249). Delete `_BAD_CATEGORIES` (line 36); rewrite `_accepted_title` (lines 647-652) to delegate the category check. Remove the now-unused `import unicodedata` (line 2). |
| `src/mailroom/extractor.py` | Delete `_BAD_CATEGORIES` (line 35) and `_plain` (lines 96-101). Call `safe_text.is_plain` at the single call site (line 123). Remove the now-unused `import unicodedata` (line 4). |
| `src/mailroom/discord_layout.py` | Delete `BACKTICK` and `BACKTICK_STAND_IN` (lines 53-54). Update the module docstring (lines 1-7) to point at `mailroom.safe_text` for the escaping rule. |
| `scripts/critical_modules.txt` | Append `safe_text.py`. |
| `docs/testing.md` | Add a `safe_text.py` bullet to the Critical modules list (lines 31-55). Required by the rule at `docs/testing.md:29`: "a phase that adds a critical module adds it there and here." |
| `docs/progress.md` | Append the Phase 4o entry in the house style of the 4n entry (`docs/progress.md:339-346`). |

## 5. Interfaces

### `src/mailroom/safe_text.py`

Module docstring, in the style of the other leaf utilities (`clock.py`, `ids.py`): a short
statement of the invariant and who depends on it. It must say that email-derived text reaches
Discord only through `code_block`, and that `code_block` does not truncate.

```python
BACKTICK = "`"
BACKTICK_STAND_IN = "ˋ"
BAD_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})


def code_block(text: str) -> str: ...


def is_plain(value: object, limit: int) -> bool: ...
```

- `code_block` returns `"```\n" + text.replace(BACKTICK, BACKTICK_STAND_IN) + "\n```"`. This is
  the exact body of the deleted `checkpoint._block` (`checkpoint.py:7`) with the constants
  renamed. It does not truncate, does not strip, and does not reject.
- `is_plain` returns `isinstance(value, str) and len(value) <= limit and` no character's
  `unicodedata.category` is in `BAD_CATEGORIES`. This is the exact body of the deleted
  `extractor._plain` (`extractor.py:96-101`) with the constant renamed. `value` stays typed
  `object` because the extractor passes unvalidated model output.
- No `__all__`; the other leaf modules do not use one.

### `src/mailroom/checkpoint.py`

Two new private helpers, placed after `_footer` (so `_colour` and `_footer` are defined above
them):

```python
def _embed(
    title: str, record: Record, verdict: Verdict, fields: list[dict[str, str]]
) -> dict[str, object]:
    return {
        "title": title,
        "color": _colour(verdict),
        "fields": fields,
        "footer": {"text": _footer(record, verdict)},
    }


def _envelope(
    embed: dict[str, object],
    components: list[dict[str, object]],
    nonce: str | None = None,
) -> dict[str, object]:
    card: dict[str, object] = {
        "embeds": [embed],
        "components": components,
        "allowed_mentions": {"parse": []},
    }
    if nonce is not None:
        card["nonce"] = nonce[: L.NONCE_LENGTH]
        card["enforce_nonce"] = True
    return card
```

`_envelope` owns the `L.NONCE_LENGTH` truncation, so callers pass the raw `item_id`. Insertion
order matches today's literals exactly: `embeds`, `components`, `allowed_mentions`, `nonce`,
`enforce_nonce`.

The six public signatures are unchanged:

```python
def checkpoint_message(record: Record, verdict: Verdict, item_id: str) -> dict[str, object]: ...
def followup_message(
    record: Record, verdict: Verdict, item_id: str, task_title: str
) -> dict[str, object]: ...
def answered_message(
    record: Record,
    verdict: Verdict,
    item_id: str,
    answer: str,
    title: str,
    task_title: str = "",
) -> dict[str, object]: ...
def checkpoint2_message(
    record: Record, verdict: Verdict, item_id: str, title: str
) -> dict[str, object]: ...
def combined_message(record: Record, verdict: Verdict, item_id: str) -> dict[str, object]: ...
def approved_message(
    record: Record, verdict: Verdict, item_id: str, approval: Approval
) -> dict[str, object]: ...
```

Each builder's `return` becomes a single `_envelope(...)` call. The mapping is exact:

| Builder | Embed title | `nonce` argument |
| --- | --- | --- |
| `checkpoint_message` (was 97-113) | `L.TITLE` | `item_id` |
| `followup_message` (was 136-152) | `L.FOLLOWUP_TITLE` | `item_id` |
| `answered_message` (was 177-181) | reuses the embed taken from `card["embeds"][0]`, not `_embed` | omitted |
| `checkpoint2_message` (was 208-219) | `L.SECOND_TITLE` | omitted |
| `combined_message` (was 240-256) | `L.COMBINED_TITLE` | `item_id` |
| `approved_message` (was 274-285) | `L.SECOND_TITLE` | omitted |

`answered_message` keeps its current shape: it builds the underlying card via
`followup_message` or `checkpoint_message`, pulls `card["embeds"][0]`, appends the answer field,
then returns `_envelope(embed, [{"type": 1, "components": row}])`. It does not call `_embed`.

### `src/mailroom/interactions.py`

```python
def _accepted_title(title: str) -> str | None:
    if title == "" or not is_plain(title, L.FORM_TITLE_LIMIT):
        return None
    return title
```

Behaviour is identical to lines 647-652: empty is refused, over `L.FORM_TITLE_LIMIT` is refused,
any `Cc`/`Cf`/`Zl`/`Zp` character is refused, everything else is returned unchanged.

### Imports

`safe_text` is a pure function module with nothing to stub, so its names are imported directly,
matching the existing `from mailroom.record import Record, account_of` style rather than the
module-attribute style that `clock` and `ids` require:

- `checkpoint.py`: `from mailroom.safe_text import code_block`
- `commands.py`: `from mailroom.safe_text import code_block`
- `interactions.py`: `from mailroom.safe_text import code_block, is_plain`
- `extractor.py`: `from mailroom.safe_text import is_plain`

`safe_text.py` imports only `unicodedata` from the standard library. It must not import
`discord_layout`, `config`, or anything else from `mailroom`.

### Errors and configuration

No new error messages, no changed error messages, no new configuration fields, no new CLI
commands, no new schemas. `is_plain` returns `False`; it never raises and never echoes the value
it rejected. Existing rejection logging in `extractor.py` continues to log by field name only.

## 6. Data flow

1. **Rendering a card.** `discord_post` / `service` calls a builder in `checkpoint.py`.
   The builder assembles `fields` via `_identity_fields`, `_summary`, `_deadline_line` and
   `_button`; each email-derived string passes through `safe_text.code_block`, which replaces
   every backtick with `BACKTICK_STAND_IN` and wraps the result in a fence. The builder calls
   `_embed(title, record, verdict, fields)` for the embed and `_envelope(embed, components,
   nonce)` for the outer payload, which always sets `allowed_mentions={"parse": []}` and adds
   `nonce` / `enforce_nonce` only when a nonce was passed.
2. **Replying to a command.** `commands.py` builds its reply text, then wraps the untrusted part
   with `safe_text.code_block` (trust/untrust/trusted/muted replies). Length limits stay at the
   call sites (`L.LIST_LIMIT`).
3. **Show full text.** `interactions.py:238` truncates to `L.FULL_LIMIT` first, then calls
   `safe_text.code_block`, then `_private`. The truncation stays outside the primitive per D4.
4. **Validating model output.** `extractor.py:123` calls `safe_text.is_plain(value, limit)`;
   a `False` result rejects the field by name, unchanged from today.
5. **Validating an owner-typed title.** `interactions._accepted_title` applies its own
   empty check and `L.FORM_TITLE_LIMIT`, delegating only the Unicode category test to
   `safe_text.is_plain`, and returns `None` to refuse.

## 7. Tests

All data is synthetic: invented titles, senders and bodies. No network, no real accounts.

### New: `tests/unit/test_safe_text.py`

Covering every line and branch of `safe_text.py` (required by D6). Test function names follow the
repo's sentence style (`test_<what_it_does>`):

- `test_plain_text_is_wrapped_in_a_fence` — `code_block("hello")` is exactly
  `"```\nhello\n```"`.
- `test_backticks_cannot_close_the_block` — input containing ` ``` ` comes back with every
  backtick replaced by `BACKTICK_STAND_IN` and no backtick left inside the fenced body.
- `test_an_empty_string_still_makes_a_block` — `code_block("")` is `"```\n\n```"`.
- `test_newlines_and_length_are_left_alone` — a multi-line, 5000-character synthetic body is
  returned in full with its newlines intact (locks D4: no truncation).
- `test_a_non_string_is_not_plain` — `is_plain(None, 10)`, `is_plain(5, 10)`, `is_plain(["a"], 10)`
  are all `False`.
- `test_a_value_over_the_limit_is_not_plain` and `test_a_value_at_the_limit_is_plain` — boundary
  on `len(value) <= limit`, including `is_plain("", 0) is True`.
- `test_each_refused_category_is_not_plain` — parametrized over one character per category:
  `"\x07"` (Cc), `"​"` (Cf), `" "` (Zl), `" "` (Zp), each inside an otherwise
  ordinary synthetic title.
- `test_ordinary_text_with_accents_and_emoji_is_plain` — confirms the set refuses only control
  and separator categories.

### Changed: existing tests

No test imports `_block` or `_BAD_CATEGORIES`, so no test file needs re-pointing. The following
already assert the rendered output and must keep passing unchanged — they are the regression net
for the envelope refactor and the renderer move:

- `tests/unit/test_checkpoint.py:136` `test_email_text_stays_inside_code_blocks_and_cannot_close_them`
- `tests/unit/test_checkpoint_combined.py:61` `test_email_text_stays_inside_its_blocks`
- `tests/unit/test_checkpoint_second.py:98` `test_a_title_cannot_break_out_of_its_block`
- `tests/unit/test_checkpoint_followup.py:69` `test_the_existing_task_title_stays_inside_its_block`
- `tests/unit/test_checkpoint_answered.py`, `test_checkpoint_second_more.py`,
  `test_checkpoint_account.py`
- `tests/integration/test_interactions.py:170` `test_show_full_text_is_a_private_code_block`
- `tests/integration/test_commands.py:100` `test_the_lists_are_sorted_in_code_blocks`
- `tests/integration/test_discord_post.py`, `test_post_incomplete.py`, `test_post_followup.py`,
  `test_post_combined.py`, `test_interactions_second.py`, `test_interactions_followup.py`,
  `test_interactions_combined.py`, `test_interactions_busy.py`

No new fixtures, no golden files, no snapshot files (D7).

### Formatting note

`checkpoint.py:194` is 98 characters today; `_block` → `code_block` pushes it past the
`line-length = 100` limit in `pyproject.toml:32`. Let `ruff format` wrap it rather than
restructuring the expression.

## 8. Acceptance criteria

1. **AC1** — `src/mailroom/safe_text.py` exists, imports only `unicodedata`, and defines exactly
   `BACKTICK`, `BACKTICK_STAND_IN`, `BAD_CATEGORIES`, `code_block` and `is_plain` with the
   signatures in §5. It imports nothing from `mailroom`.
2. **AC2** — `grep -rn "_block" src/mailroom/` returns no definition or call of `_block`; the name
   no longer exists in `checkpoint.py`, `commands.py` or `interactions.py`, and no module imports
   a private name from another module in those three files.
3. **AC3** — `grep -rn "_BAD_CATEGORIES\|BAD_CATEGORIES" src/mailroom/` shows the frozenset
   defined once, in `safe_text.py`. `extractor._plain` and `interactions._BAD_CATEGORIES` are
   gone, and `import unicodedata` remains only in `safe_text.py` and `mime.py`.
4. **AC4** — `interactions._accepted_title` still refuses the empty string and still uses
   `L.FORM_TITLE_LIMIT` in its own body, delegating only the category test (D3 is visible in the
   diff).
5. **AC5** — `BACKTICK` and `BACKTICK_STAND_IN` no longer appear in `src/mailroom/discord_layout.py`,
   and its module docstring names `mailroom.safe_text` as the home of the escaping rule.
6. **AC6** — `checkpoint.py` defines `_embed` and `_envelope` with the signatures in §5, and all
   six builders return through `_envelope`. No builder contains a literal
   `"allowed_mentions": {"parse": []}`, `"enforce_nonce"` or `"embeds":` key outside `_envelope`.
7. **AC7** — `_envelope` applies `[: L.NONCE_LENGTH]` itself, and `nonce` / `enforce_nonce` are
   present in the output of `checkpoint_message`, `followup_message` and `combined_message` and
   absent from `answered_message`, `checkpoint2_message` and `approved_message`.
8. **AC8** — `code_block` performs no truncation and no Discord API limit is introduced: no new
   `1024`, `4096` or `2000` constant appears in the diff.
9. **AC9** — `tests/unit/test_safe_text.py` exists with the cases listed in §7, uses only
   synthetic data, and `safe_text.py` reaches 100% line and branch coverage.
10. **AC10** — `scripts/critical_modules.txt` contains a `safe_text.py` line, and the Critical
    modules list in `docs/testing.md` has a matching bullet naming Phase 4o, per the rule at
    `docs/testing.md:29`.
11. **AC11** — Every existing test listed in §7 passes without being edited; the total test count
    rises only by the new `test_safe_text.py` cases, and no existing card assertion is loosened or
    deleted.
12. **AC12** — `src/mailroom/mime.py`, `src/mailroom/record.py`, `src/mailroom/extractor_prompt.py`
    and `src/mailroom/store/posts.py` are unchanged (D2, D8).
13. **AC13** — `docs/progress.md` has a new Phase 4o entry in the 4n house style: date, spec path,
    files changed, test counts, deviations, follow-ups.
14. **AC14** — `.venv/bin/python scripts/check.py` ends with `All checks passed.`

## 9. Risks and open questions

- **Byte-identical output is the whole safety argument.** The refactor is only safe because the
  existing card tests compare full dicts. If the coder finds a builder whose output changes, that
  is a spec gap: stop and report rather than adjusting a test.
- **`answered_message` mutates a borrowed embed.** It reads `card["embeds"][0]` out of a card built
  by another builder and appends to its `fields`. That stays as-is; it is the one builder that does
  not call `_embed`, which is deliberate but slightly asymmetric.
- **Discord's real API limits remain unenforced** anywhere in the codebase (no 1024/4096/2000
  constant exists). D4 keeps it that way. Worth a later phase; a long summary or body can still be
  rejected by Discord at send time.
- **Open question:** should `docs/architecture.md` gain a line for `safe_text.py` in its module
  inventory? This spec does not require it, to keep the diff tight. If the verifier expects it, it
  is a one-line follow-up.
- **Naming collision to watch.** `docs/testing.md:25` requires `tests/<layer>/test_<module>.py`.
  There is no existing `test_safe_text.py`, so the new file is unambiguous, but the coder should
  confirm nothing in `tests/support.py` or `tests/fakes.py` already exports a `code_block` or
  `is_plain` helper that would now shadow the real one.
