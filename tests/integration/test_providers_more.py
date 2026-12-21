"""Phase 4n: Outlook's two alerts, a Gmail subclass, and the first bad Discord id."""

from datetime import datetime, timedelta

import httpx
import pytest

from mailroom import discord_layout as L
from mailroom import outlook_sync, providers
from mailroom.config import ConfigError, Settings, get_settings
from mailroom.gmail import GmailClient
from mailroom.mail_sync import SyncResult
from mailroom.outlook import OutlookAuthError, OutlookTokenUnsaved
from mailroom.service import run_round
from mailroom.store import Store
from tests.fakes import FakeKeychain
from tests.integration.test_service import NOW
from tests.integration.test_service_outlook import OWNER, BothWorld, posted
from tests.integration.test_service_outlook import moment as moment
from tests.integration.test_service_outlook import settings as settings
from tests.integration.test_service_outlook import store as store

assert moment and settings and store


class WorkClient(GmailClient):
    pass


def test_outlook_token_and_sign_in_alerts_resolve_only_after_a_success(
    monkeypatch: pytest.MonkeyPatch,
    store: Store,
    settings: Settings,
    fake_keychain: FakeKeychain,
    moment: list[datetime],
) -> None:
    world = BothWorld(fake_keychain)
    steps: list[Exception | SyncResult] = [
        OutlookTokenUnsaved("live"),
        OutlookAuthError("live"),
        SyncResult("live", "delta", (), None, False),
    ]

    def sync(client: object, found: Store) -> SyncResult:
        step = steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    monkeypatch.setattr(outlook_sync, "sync_outlook", sync)
    clients = [world.outlook()]

    def round_() -> None:
        run_round(
            store,
            settings,
            clients,
            world.model_http(),
            world.discord_http(),
            world.tasks_http(),
            world.health,
        )

    round_()
    assert posted(world) == [f"<@{OWNER}> {L.ALERT_OUTLOOK_UNSAVED.format(account='live')}"]
    moment[0] = NOW + timedelta(minutes=1)
    round_()
    assert posted(world)[1:] == [f"<@{OWNER}> {L.ALERT_OUTLOOK_AUTH.format(account='live')}"]
    assert L.ALERT_OUTLOOK_SAVED.format(account="live") not in posted(world)
    moment[0] = NOW + timedelta(minutes=2)
    round_()
    assert posted(world)[2:] == [
        L.ALERT_OUTLOOK_FIXED.format(account="live"),
        L.ALERT_OUTLOOK_SAVED.format(account="live"),
    ]


def test_a_gmail_client_subclass_uses_the_gmail_entry() -> None:
    client = WorkClient(
        "personal", httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    )
    assert providers.provider_for(client) is providers.GMAIL


def test_the_first_bad_discord_id_is_the_channel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAILROOM_DISCORD_CHANNEL_ID", "1" * 16)
    monkeypatch.setenv("MAILROOM_DISCORD_GUILD_ID", "1" * 16)
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == (
        "MAILROOM_DISCORD_CHANNEL_ID must be a Discord channel id (17 to 20 digits)"
    )
