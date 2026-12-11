"""Phase 4n: one validator for the Discord ids, one for the account lists, each message kept."""

import pytest

from mailroom import config
from mailroom.config import ConfigError, Settings, get_settings

DISCORD = ("discord_channel_id", "discord_owner_id", "discord_guild_id")
ACCOUNTS = ("gmail_accounts", "outlook_accounts")
MESSAGES = {
    "discord_channel_id": config.DISCORD_CHANNEL_MESSAGE,
    "discord_owner_id": config.DISCORD_OWNER_MESSAGE,
    "discord_guild_id": config.DISCORD_GUILD_MESSAGE,
    "gmail_accounts": config.GMAIL_ACCOUNTS_MESSAGE,
    "outlook_accounts": config.OUTLOOK_ACCOUNTS_MESSAGE,
}


def validators_naming(field: str) -> list[tuple[str, tuple[str, ...], str]]:
    found = Settings.__pydantic_decorators__.field_validators
    return [
        (name, tuple(decorator.info.fields), decorator.info.mode)
        for name, decorator in found.items()
        if field in decorator.info.fields
    ]


@pytest.mark.parametrize("field", DISCORD)
def test_the_three_discord_ids_share_one_validator(field: str) -> None:
    assert validators_naming(field) == [("_check_discord_id", DISCORD, "after")]


@pytest.mark.parametrize("field", ACCOUNTS)
def test_the_two_account_lists_share_one_validator(field: str) -> None:
    assert validators_naming(field) == [("_check_account_list", ACCOUNTS, "before")]


@pytest.mark.parametrize("field", DISCORD)
@pytest.mark.parametrize(
    "value",
    ["1" * 16, "1" * 21, "1" * 17 + "a", " " + "1" * 18, "１" * 18],
    ids=["16-digits", "21-digits", "letter", "space", "fullwidth"],
)
def test_a_bad_discord_id_keeps_its_own_message(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    monkeypatch.setenv(f"MAILROOM_{field.upper()}", value)
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == MESSAGES[field]


@pytest.mark.parametrize("field", DISCORD)
@pytest.mark.parametrize("value", ["", "1" * 17, "9" * 20], ids=["empty", "17-digits", "20-digits"])
def test_a_good_or_empty_discord_id_is_kept(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    monkeypatch.setenv(f"MAILROOM_{field.upper()}", value)
    assert getattr(get_settings(), field) == value


@pytest.mark.parametrize("field", ACCOUNTS)
@pytest.mark.parametrize(
    "value", ["one,one", "One", "one,,two", "one two"], ids=["repeat", "upper", "blank", "space"]
)
def test_a_bad_account_list_keeps_its_own_message(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    monkeypatch.setenv(f"MAILROOM_{field.upper()}", value)
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == MESSAGES[field]


@pytest.mark.parametrize("field", ACCOUNTS)
@pytest.mark.parametrize(
    ("value", "expected"),
    [("", ()), (" one , two ", ("one", "two")), ("one", ("one",))],
    ids=["empty", "spaced", "single"],
)
def test_a_good_account_list_is_read_in_order(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str, expected: tuple[str, ...]
) -> None:
    monkeypatch.setenv(f"MAILROOM_{field.upper()}", value)
    assert getattr(get_settings(), field) == expected
