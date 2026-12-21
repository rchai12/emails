"""Text primitives shared by the Discord rendering and extractor boundaries.

Email-derived text reaches Discord only through `code_block`, which fences it so Discord
renders no formatting, links or mentions; `code_block` does not truncate, so callers truncate
before calling it.
"""

import unicodedata

BACKTICK = "`"
BACKTICK_STAND_IN = "ˋ"
BAD_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})


def code_block(text: str) -> str:
    return "```\n" + text.replace(BACKTICK, BACKTICK_STAND_IN) + "\n```"


def is_plain(value: object, limit: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= limit
        and not any(unicodedata.category(character) in BAD_CATEGORIES for character in value)
    )
