from mailroom import discord_layout as L
from mailroom import interaction_second as S


def test_every_second_action_is_registered_for_a_press() -> None:
    assert S.SECOND_ACTIONS == frozenset({"approve", "change", "nodeadline", "drop"})
    for action in S.SECOND_ACTIONS:
        assert L.ACTIONS.get(action) == 3
