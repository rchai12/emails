"""The CLI surface: the command inventory, and the `run` command driven into one real round."""

from datetime import UTC, datetime

import httpx
import pytest
import typer

from mailroom import clock, service
from mailroom.cli import app
from mailroom.gmail import GmailClient
from tests.fakes import FakeDiscord, FakeGmail, FakeKeychain, FakeOllama, FakeTasksApp
from tests.support import run

NOW = datetime(2026, 11, 11, 14, 0, tzinfo=UTC)


def test_the_registered_commands_are_the_expected_five() -> None:
    result = run("--help")
    assert result.exit_code == 0
    assert set(typer.main.get_command(app).commands) == {
        "version",
        "gmail-login",
        "outlook-login",
        "discord-commands",
        "run",
    }


def test_the_run_command_polls_one_full_round_and_stops(
    monkeypatch: pytest.MonkeyPatch, fake_keychain: FakeKeychain
) -> None:
    """Drives the real `run` command through one real round, fakes at every outside seam.

    Two monkeypatches, both on names `cli.run` resolves late (D13): `service.run_service` is
    replaced by a wrapper that forwards to the real `run_service` plus the fake openers, and
    `service.run_round` is replaced by a wrapper that calls the real `run_round` and then sets
    the stop event the first wrapper was handed. `run_service`'s defaults at `service.py:108-113`
    are not what this test proves; `tests/unit/test_cli_run.py:18-27` covers that at the
    argument level.
    """
    monkeypatch.setattr(clock, "now", lambda: NOW)
    for name, value in (
        ("MAILROOM_GMAIL_ACCOUNTS", "personal"),
        ("MAILROOM_EXTRACTOR_MODEL", "qwen-test:27b"),
        ("MAILROOM_TIME_ZONE", "America/New_York"),
        ("MAILROOM_DISCORD_CHANNEL_ID", "111111111111111111"),
        ("MAILROOM_DISCORD_OWNER_ID", "444444444444444444"),
        ("MAILROOM_TASKS_URL", FakeTasksApp.URL),
    ):
        monkeypatch.setenv(name, value)
    for name, value in (
        ("client-id", "client-id-1"),
        ("client-secret", "client-secret-1"),
        ("refresh-token", "refresh-token-1"),
    ):
        fake_keychain.secrets[("mailroom", f"gmail.personal.{name}")] = value
    gmail = FakeGmail()
    model = FakeOllama()
    discord = FakeDiscord()
    fake_keychain.secrets[("mailroom", "discord.bot-token")] = discord.token
    tasks = FakeTasksApp()
    gmail.add_message(
        "m1",
        (
            b"From: Sam <sam@example.test>\r\n"
            b"Subject: Send the Q3 report\r\n"
            b"Date: Wed, 11 Nov 2026 08:00:00 +0000\r\n"
            b"\r\nCan you send the Q3 report when you get a chance?\r\n"
        ),
        internal_ms=round(datetime(2026, 11, 11, 13, 0, tzinfo=UTC).timestamp() * 1000),
    )
    model.replies.append(
        {
            "summary": "Sam asks for the Q3 report.",
            "actionable": True,
            "urgent": False,
            "title": "Send the Q3 report",
            "has_deadline": False,
            "deadline_date": "",
            "deadline_time": "",
            "deadline_explicit": False,
            "deadline_quote": "",
            "suspicious": False,
            "suspicion_reason": "",
            "confidence": "high",
        }
    )

    real_run_service = service.run_service
    real_run_round = service.run_round
    captured: dict[str, object] = {}

    def open_gmail(account: str) -> GmailClient:
        return GmailClient(account, httpx.Client(transport=httpx.MockTransport(gmail.handler)))

    def open_outlook(account: str) -> None:
        raise AssertionError("no Outlook account is configured")

    def fake_run_service(settings: object, *, say: object, stop: object, **_: object) -> None:
        captured["stop"] = stop
        return real_run_service(
            settings,
            say=say,
            stop=stop,
            open_gmail=open_gmail,
            open_outlook=open_outlook,
            open_model_http=lambda: httpx.Client(transport=httpx.MockTransport(model.handler)),
            open_discord_http=lambda: httpx.Client(transport=httpx.MockTransport(discord.handler)),
            open_tasks_http=lambda: httpx.Client(transport=httpx.MockTransport(tasks.handler)),
            gateway=lambda *args, **kwargs: None,
        )

    def fake_run_round(*args: object, **kwargs: object) -> object:
        result = real_run_round(*args, **kwargs)
        captured["stop"].set()
        return result

    monkeypatch.setattr(service, "run_service", fake_run_service)
    monkeypatch.setattr(service, "run_round", fake_run_round)

    result = run("run")
    assert result.exit_code == 0, result.output
    assert len(discord.messages) == 1, result.output
    assert tasks.requests == []
