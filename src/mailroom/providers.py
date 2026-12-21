"""Each mail provider the service polls, as one registered entry."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mailroom import discord_layout as L
from mailroom import gmail_sync, outlook_sync
from mailroom.gmail import GmailAuthError, GmailClient, GmailError
from mailroom.keychain import KeychainError
from mailroom.mail_sync import SyncResult
from mailroom.outlook import OutlookAuthError, OutlookClient, OutlookError, OutlookTokenUnsaved
from mailroom.store import Store


class UnknownProvider(Exception):
    pass


@dataclass(frozen=True)
class AccountAlert:
    problem: str
    error: type[Exception]
    raised: str
    resolved: str


@dataclass(frozen=True)
class Provider:
    name: str
    setting: str
    client_type: type
    sync: Callable[[Any, Store], SyncResult]
    errors: tuple[type[Exception], ...]
    alerts: tuple[AccountAlert, ...]
    catch_up_key: str


def _sync_gmail(client: Any, store: Store) -> SyncResult:
    return gmail_sync.sync_gmail(client, store)


def _sync_outlook(client: Any, store: Store) -> SyncResult:
    return outlook_sync.sync_outlook(client, store)


GMAIL = Provider(
    name="gmail",
    setting="gmail_accounts",
    client_type=GmailClient,
    sync=_sync_gmail,
    errors=(GmailError, KeychainError),
    alerts=(AccountAlert("gmail-auth", GmailAuthError, L.ALERT_GMAIL_AUTH, L.ALERT_GMAIL_FIXED),),
    catch_up_key="catch-up:{account}:{since}",
)

OUTLOOK = Provider(
    name="outlook",
    setting="outlook_accounts",
    client_type=OutlookClient,
    sync=_sync_outlook,
    errors=(OutlookError, KeychainError),
    alerts=(
        AccountAlert("outlook-auth", OutlookAuthError, L.ALERT_OUTLOOK_AUTH, L.ALERT_OUTLOOK_FIXED),
        AccountAlert(
            "outlook-token",
            OutlookTokenUnsaved,
            L.ALERT_OUTLOOK_UNSAVED,
            L.ALERT_OUTLOOK_SAVED,
        ),
    ),
    catch_up_key="catch-up:outlook:{account}:{since}",
)

PROVIDERS: tuple[Provider, ...] = (GMAIL, OUTLOOK)


def provider_for(client: object) -> Provider:
    for entry in PROVIDERS:
        if isinstance(client, entry.client_type):
            return entry
    raise UnknownProvider(f"no provider for {type(client).__name__}")
