import pytest

from mailroom.safe_text import BACKTICK_STAND_IN, code_block, is_plain


def test_plain_text_is_wrapped_in_a_fence() -> None:
    assert code_block("hello") == "```\nhello\n```"


def test_backticks_cannot_close_the_block() -> None:
    result = code_block("```end the block```")
    assert BACKTICK_STAND_IN * 3 in result
    assert "`" not in result[3:-3]


def test_an_empty_string_still_makes_a_block() -> None:
    assert code_block("") == "```\n\n```"


def test_newlines_and_length_are_left_alone() -> None:
    body = "line one\nline two\n" + "x" * 5000
    assert code_block(body) == "```\n" + body + "\n```"


@pytest.mark.parametrize("value", [None, 5, ["a"]])
def test_a_non_string_is_not_plain(value: object) -> None:
    assert is_plain(value, 10) is False


def test_a_value_over_the_limit_is_not_plain() -> None:
    assert is_plain("hello", 4) is False


def test_a_value_at_the_limit_is_plain() -> None:
    assert is_plain("", 0) is True
    assert is_plain("hello", 5) is True


@pytest.mark.parametrize(
    "character",
    ["\x07", "​", " ", " "],
    ids=["Cc", "Cf", "Zl", "Zp"],
)
def test_each_refused_category_is_not_plain(character: str) -> None:
    assert is_plain(f"ordinary title{character}", 100) is False


def test_ordinary_text_with_accents_and_emoji_is_plain() -> None:
    assert is_plain("Café meeting ☕️ at 5", 100) is True
