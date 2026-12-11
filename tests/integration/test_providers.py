"""Phase 4n: the service polls each mail client through its registered provider entry."""

import importlib
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from types import ModuleType

import httpx
import pytest

from mailroom import alerts, gmail_sync, outlook_sync, service
from mailroom import discord_layout as L
from mailroom.config import Settings, get_settings
from mailroom.gmail import GmailAuthError, GmailClient, GmailError
from mailroom.keychain import KeychainError
from mailroom.mail_sync import SyncResult
from mailroom.outlook import OutlookAuthError, OutlookClient, OutlookError, OutlookTokenUnsaved
from mailroom.store import Store
from tests.fakes import FakeKeychain
from tests.integration.test_service import NOW, Rounds
from tests.integration.test_service_outlook import OWNER, BothWorld, posted
from tests.integration.test_service_outlook import moment as moment
from tests.integration.test_service_outlook import settings as settings
from tests.integration.test_service_outlook import store as store

assert moment and settings and store


@pytest.fixture
def providers() -> ModuleType:
    return importlib.import_module("mailroom.providers")


class FakeClient:
    def __init__(self, account: str) -> None:
        self.account = account
        self.http = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))


class FakeFailure(Exception):
    pass


class FakeSignedOut(Exception):
    pass


class FakeUnsaved(Exception):
    pass


class Script:
    """What the fake provider's sync does for each account, one step per round."""

    def __init__(self) -> None:
        self.steps: dict[str, list[Exception | SyncResult]] = {}
        self.calls: list[tuple[str, Store]] = []

    def sync(self, client: FakeClient, store: Store) -> SyncResult:
        self.calls.append((client.account, store))
        steps = self.steps.get(client.account, [])
        step = steps.pop(0) if steps else first(client.account)
        if isinstance(step, Exception):
            raise step
        return step


def first(account: str) -> SyncResult:
    return SyncResult(account, "first", (), None, False)


@pytest.fixture
def script(providers: ModuleType, monkeypatch: pytest.MonkeyPatch) -> Script:
    found = Script()
    fake = providers.Provider(
        name="fake",
        setting="gmail_accounts",
        client_type=FakeClient,
        sync=found.sync,
        errors=(FakeFailure,),
        alerts=(
            providers.AccountAlert(
                "fake-auth",
                FakeSignedOut,
                "Fake sign-in needed for {account}.",
                "Fake {account} ok.",
            ),
            providers.AccountAlert(
                "fake-token", FakeUnsaved, "Fake {account} not saved.", "Fake {account} saved."
            ),
        ),
        catch_up_key="catch-up:fake:{account}:{since}",
    )
    monkeypatch.setattr(providers, "PROVIDERS", (*providers.PROVIDERS, fake))
    monkeypatch.setitem(L.PROVIDER_NAMES, "fake", "Fake")
    return found


def fake_round(
    world: BothWorld, store: Store, settings: Settings, clients: list[object]
) -> list[str]:
    before = len(world.lines)
    service.run_round(
        store,
        settings,
        clients,  # type: ignore[arg-type]
        world.model_http(),
        world.discord_http(),
        world.tasks_http(),
        world.health,
    )
    return world.lines[before:]


# The registry


def test_gmail_and_outlook_are_registered_in_poll_order(providers: ModuleType) -> None:
    assert providers.PROVIDERS == (providers.GMAIL, providers.OUTLOOK)
    assert [entry.name for entry in providers.PROVIDERS] == ["gmail", "outlook"]
    assert [entry.setting for entry in providers.PROVIDERS] == [
        "gmail_accounts",
        "outlook_accounts",
    ]


def test_gmail_s_entry_keeps_its_errors_alert_and_catch_up_key(providers: ModuleType) -> None:
    entry = providers.GMAIL
    assert entry.client_type is GmailClient
    assert entry.errors == (GmailError, KeychainError)
    assert entry.alerts == (
        providers.AccountAlert(
            "gmail-auth", GmailAuthError, L.ALERT_GMAIL_AUTH, L.ALERT_GMAIL_FIXED
        ),
    )
    assert entry.catch_up_key == "catch-up:{account}:{since}"


def test_outlook_s_entry_keeps_its_errors_alerts_and_catch_up_key(providers: ModuleType) -> None:
    entry = providers.OUTLOOK
    assert entry.client_type is OutlookClient
    assert entry.errors == (OutlookError, KeychainError)
    assert entry.alerts == (
        providers.AccountAlert(
            "outlook-auth", OutlookAuthError, L.ALERT_OUTLOOK_AUTH, L.ALERT_OUTLOOK_FIXED
        ),
        providers.AccountAlert(
            "outlook-token", OutlookTokenUnsaved, L.ALERT_OUTLOOK_UNSAVED, L.ALERT_OUTLOOK_SAVED
        ),
    )
    assert entry.catch_up_key == "catch-up:outlook:{account}:{since}"


def test_each_client_is_matched_to_its_entry(
    providers: ModuleType, fake_keychain: FakeKeychain
) -> None:
    world = BothWorld(fake_keychain)
    assert providers.provider_for(world.client("personal")) is providers.GMAIL
    assert providers.provider_for(world.outlook()) is providers.OUTLOOK


def test_an_unregistered_client_is_refused_by_its_type_name(
    providers: ModuleType, store: Store, settings: Settings, fake_keychain: FakeKeychain
) -> None:
    with pytest.raises(providers.UnknownProvider) as caught:
        providers.provider_for(FakeClient("one"))
    assert str(caught.value) == "no provider for FakeClient"
    with pytest.raises(providers.UnknownProvider):
        fake_round(BothWorld(fake_keychain), store, settings, [FakeClient("one")])


@pytest.mark.parametrize(
    ("entry", "module", "name"),
    [("GMAIL", gmail_sync, "sync_gmail"), ("OUTLOOK", outlook_sync, "sync_outlook")],
)
def test_each_entry_syncs_through_its_module_at_call_time(
    providers: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    store: Store,
    entry: str,
    module: ModuleType,
    name: str,
) -> None:
    seen: list[object] = []

    def spy(client: object, found: Store) -> SyncResult:
        seen.append((client, found))
        return first("one")

    monkeypatch.setattr(module, name, spy)
    client = FakeClient("one")
    assert getattr(providers, entry).sync(client, store) == first("one")
    assert seen == [(client, store)]


def test_the_service_opens_and_polls_accounts_in_registry_order(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, fake_keychain: FakeKeychain
) -> None:
    monkeypatch.setenv("MAILROOM_GMAIL_ACCOUNTS", "work,personal")
    world = BothWorld(fake_keychain, ("work", "personal"))
    opened: list[str] = []

    def open_gmail(account: str) -> GmailClient:
        opened.append(f"gmail {account}")
        return world.client(account)

    def open_outlook(account: str) -> OutlookClient:
        opened.append(f"outlook {account}")
        return world.outlook(account)

    def gateway(store: Store, gateway_settings: Settings, http: httpx.Client, *, stop) -> None:
        while not stop():
            threading.Event().wait(0.001)

    service.run_service(
        get_settings(),
        say=world.lines.append,
        stop=Rounds(1),
        open_gmail=open_gmail,
        open_outlook=open_outlook,
        open_model_http=world.model_http,
        open_discord_http=world.discord_http,
        open_tasks_http=world.tasks_http,
        gateway=gateway,
    )
    assert opened == ["gmail work", "gmail personal", "outlook live"]
    polled = [line for line in world.lines if line.startswith(("gmail ", "outlook "))]
    assert polled == ["gmail work: ok", "gmail personal: ok", "outlook live: ok"]


# A registered provider in the service's round


def test_a_registered_provider_is_polled_without_a_service_branch(
    script: Script, store: Store, settings: Settings, fake_keychain: FakeKeychain
) -> None:
    world = BothWorld(fake_keychain)
    lines = fake_round(world, store, settings, [world.client("personal"), FakeClient("one")])
    assert lines[:3] == ["gmail personal: ok", "fake one: ok", "triage: ok"]
    assert script.calls == [("one", store)]
    assert posted(world) == []


def test_a_listed_failure_is_reported_and_the_next_account_still_polls(
    script: Script, store: Store, settings: Settings, fake_keychain: FakeKeychain
) -> None:
    world = BothWorld(fake_keychain)
    script.steps["one"] = [FakeFailure("fake unavailable: one (503)")]
    lines = fake_round(world, store, settings, [FakeClient("one"), FakeClient("two")])
    assert lines[:2] == ["fake one: fake unavailable: one (503)", "fake two: ok"]
    assert [account for account, _ in script.calls] == ["one", "two"]
    assert posted(world) == []


def test_an_unlisted_error_is_not_swallowed(
    script: Script, store: Store, settings: Settings, fake_keychain: FakeKeychain
) -> None:
    world = BothWorld(fake_keychain)
    script.steps["one"] = [RuntimeError("private subject")]
    with pytest.raises(RuntimeError, match="private subject"):
        fake_round(world, store, settings, [FakeClient("one")])


def test_an_alert_error_pings_with_its_account_and_its_fix_is_announced(
    script: Script,
    store: Store,
    settings: Settings,
    fake_keychain: FakeKeychain,
    moment: list[datetime],
) -> None:
    world = BothWorld(fake_keychain)
    script.steps["one"] = [FakeSignedOut("fake sign-in needed: one")]
    lines = fake_round(world, store, settings, [FakeClient("one")])
    assert lines[0] == "fake one: fake sign-in needed: one"
    assert posted(world) == [f"<@{OWNER}> Fake sign-in needed for one."]
    moment[0] = NOW + timedelta(minutes=1)
    fake_round(world, store, settings, [FakeClient("one")])
    assert posted(world)[1:] == ["Fake one ok."]


def test_one_alert_s_error_leaves_the_other_alert_open_until_a_success(
    script: Script,
    store: Store,
    settings: Settings,
    fake_keychain: FakeKeychain,
    moment: list[datetime],
) -> None:
    world = BothWorld(fake_keychain)
    script.steps["one"] = [FakeUnsaved("fake not saved: one"), FakeSignedOut("fake signed out")]
    fake_round(world, store, settings, [FakeClient("one")])
    moment[0] = NOW + timedelta(minutes=1)
    fake_round(world, store, settings, [FakeClient("one")])
    assert posted(world) == [
        f"<@{OWNER}> Fake one not saved.",
        f"<@{OWNER}> Fake sign-in needed for one.",
    ]
    moment[0] = NOW + timedelta(minutes=2)
    fake_round(world, store, settings, [FakeClient("one")])
    assert posted(world)[2:] == ["Fake one ok.", "Fake one saved."]


def test_a_catch_up_is_announced_under_the_entry_s_key(
    script: Script,
    store: Store,
    settings: Settings,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = BothWorld(fake_keychain)
    since = NOW - timedelta(hours=3)
    script.steps["one"] = [SyncResult("one", "catch_up", ("one/a",), since, False)]
    notices: list[str] = []
    real: Callable[[Store, str, str], None] = alerts.notice

    def notice(found: Store, key: str, text: str) -> None:
        notices.append(key)
        real(found, key, text)

    monkeypatch.setattr(alerts, "notice", notice)
    fake_round(world, store, settings, [FakeClient("one")])
    assert notices == [f"catch-up:fake:one:{since.isoformat()}"]
    assert posted(world) == ["Fake one caught up after 3 hours offline: 1 new email."]
