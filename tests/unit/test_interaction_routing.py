import httpx
import pytest

from mailroom import discord_layout as L
from mailroom import interaction_routing as R
from mailroom.discord_post import DiscordUnavailable


def test_only_a_registered_action_for_its_kind_is_routed() -> None:
    assert R.routed(3, "yes") is True
    assert R.routed(5, "yes") is False
    assert R.routed(3, "title") is False
    assert R.routed(3, "") is False
    assert R.routed(3, "unknown") is False


@pytest.mark.parametrize("value", ["", None, 5], ids=["empty", "none", "int"])
def test_empty_and_non_string_values_are_not_text(value: object) -> None:
    assert R.is_text(value) is False


def test_a_non_empty_string_is_text() -> None:
    assert R.is_text("a") is True


def _event(identifier: object = "1400000000000000001", token: object = "tok") -> dict:
    return {"id": identifier, "token": token}


@pytest.mark.parametrize(
    "event",
    [
        _event(identifier=5),
        _event(identifier="1" * 21),
        _event(identifier=""),
        _event(identifier="１２３"),
        {"id": "1400000000000000001"},
    ],
    ids=["non-string", "too-long", "empty", "non-ascii-digit", "missing-token"],
)
def test_an_event_without_a_numeric_id_is_not_addressable(event: dict) -> None:
    assert R.addressable(event) is False


def test_an_ordinary_event_is_addressable() -> None:
    assert R.addressable(_event()) is True


def test_a_token_that_cannot_be_encoded_is_not_addressable() -> None:
    assert R.addressable(_event(token="\ud800")) is False


def _base_event() -> dict:
    return {
        "data": {"custom_id": "mr:yes:item-1"},
        "channel_id": "111",
        "member": {"user": {"id": "444"}},
    }


def _data_not_dict(event: dict) -> None:
    event["data"] = 5


def _empty_channel(event: dict) -> None:
    event["channel_id"] = ""


def _member_not_dict(event: dict) -> None:
    event["member"] = 5


def _member_user_not_dict(event: dict) -> None:
    event["member"]["user"] = 5


def _empty_user_id(event: dict) -> None:
    event["member"]["user"]["id"] = ""


def _missing_custom_id(event: dict) -> None:
    del event["data"]["custom_id"]


@pytest.mark.parametrize(
    "mutation",
    [
        _data_not_dict,
        _empty_channel,
        _member_not_dict,
        _member_user_not_dict,
        _empty_user_id,
        _missing_custom_id,
    ],
    ids=[
        "data-not-dict",
        "empty-channel",
        "member-not-dict",
        "member-user-not-dict",
        "empty-user-id",
        "missing-custom-id",
    ],
)
def test_a_malformed_event_is_not_well_formed(mutation) -> None:
    event = _base_event()
    mutation(event)
    assert R.well_formed(event, 3) is False


def test_a_well_formed_press_is_well_formed() -> None:
    assert R.well_formed(_base_event(), 3) is True


def test_a_command_shape_accepts_no_options_and_refuses_bad_ones() -> None:
    assert R.command_shape({"name": "trust"}) is True
    assert R.command_shape({"name": "trust", "options": None}) is True
    assert R.command_shape({"name": "trust", "options": "bad"}) is False
    assert R.command_shape({"name": "trust", "options": ["bad"]}) is False
    assert R.command_shape({"name": "trust", "options": [{"name": 5}]}) is False
    assert R.command_shape({"name": 5}) is False


def test_a_form_shape_needs_a_component_with_a_custom_id_and_value() -> None:
    good = {"type": 18, "component": {"custom_id": "title", "value": "x"}}
    assert R.form_shape({"components": [good]}) is True
    assert R.form_shape({"components": "bad"}) is False
    assert R.form_shape({"components": [5]}) is False
    assert R.form_shape({"components": [{"component": 5}]}) is False
    bad_id = {"component": {"custom_id": 5, "value": "x"}}
    assert R.form_shape({"components": [bad_id]}) is False
    bad_value = {"component": {"custom_id": "title", "value": 5}}
    assert R.form_shape({"components": [bad_value]}) is False


def test_the_presser_is_read_from_member_or_user() -> None:
    assert R.presser({"member": {"user": {"id": "444"}}}) == "444"
    assert R.presser({"user": {"id": "555"}}) == "555"


@pytest.mark.parametrize(
    "custom_id",
    ["mr:yes", "mr:yes:item:extra", "xx:yes:item-1"],
    ids=["too-few-parts", "too-many-parts", "wrong-prefix"],
)
def test_a_custom_id_that_is_not_ours_gives_no_action(custom_id: str) -> None:
    event = {"data": {"custom_id": custom_id}}
    assert R.pressed_action(event) == ("", "")


def test_a_custom_id_that_is_ours_is_split() -> None:
    event = {"data": {"custom_id": "mr:yes:item-1"}}
    assert R.pressed_action(event) == ("yes", "item-1")


def test_a_token_is_percent_encoded() -> None:
    assert R.segment("a/b:c") == "a%2Fb%3Ac"


def test_a_private_reply_is_ephemeral_and_silences_mentions() -> None:
    reply = R.private_reply("hi")
    assert reply["data"]["flags"] == L.EPHEMERAL
    assert reply["data"]["allowed_mentions"] == {"parse": []}
    assert reply["data"]["content"] == "hi"


def test_a_transport_error_and_a_bad_status_are_unavailable() -> None:
    event = {"id": "1400000000000000001", "token": "tok"}

    def raises(_: httpx.Request) -> httpx.Response:
        raise httpx.TransportError("boom")

    http = httpx.Client(transport=httpx.MockTransport(raises))
    with pytest.raises(DiscordUnavailable) as caught:
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
    assert str(caught.value) == "discord unavailable (network)"

    def bad_status(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="oops")

    http = httpx.Client(transport=httpx.MockTransport(bad_status))
    with pytest.raises(DiscordUnavailable) as caught:
        R.send_callback(http, event, {"type": L.DEFERRED_UPDATE})
    assert str(caught.value) == "discord unavailable (500)"

    def ok(_: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    http = httpx.Client(transport=httpx.MockTransport(ok))
    assert R.send_callback(http, event, {"type": L.DEFERRED_UPDATE}) is None
