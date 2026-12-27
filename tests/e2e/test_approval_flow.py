"""The fake-only pipeline: fetch, triage, a posted card, a real button press, a task."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from mailroom import clock
from mailroom import discord_layout as L
from mailroom.config import Settings, get_settings
from mailroom.gmail import GmailClient
from mailroom.interactions import handle_interaction
from mailroom.service import Health, run_round
from mailroom.store import Store, open_store
from tests.fakes import FakeDiscord, FakeGmail, FakeKeychain, FakeOllama, FakeTasksApp
from tests.support import fixed_ids

NOW = datetime(2026, 11, 11, 14, 0, tzinfo=UTC)  # 09:00 on Wednesday Nov 11 in New York
SENT = "Wed, 11 Nov 2026 08:00:00 +0000"
ITEM1 = "1" * 25
ITEM2 = "2" * 25
ITEM3 = "3" * 25
ITEM4 = "4" * 25
ITEM5A = "5" * 25
ITEM5B = "6" * 25
ITEM6 = "7" * 25
ITEM7 = "8" * 25
ITEM8 = "9" * 25
LINK1 = "https://mail.google.com/mail/?authuser=owner@example.test#all/m1"


def extraction(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {
        "summary": "A summary.",
        "actionable": True,
        "urgent": False,
        "title": "A task",
        "has_deadline": False,
        "deadline_date": "",
        "deadline_time": "",
        "deadline_explicit": False,
        "deadline_quote": "",
        "suspicious": False,
        "suspicion_reason": "",
        "confidence": "high",
    }
    base.update(changes)
    return base


def email(number: int, subject: str, body: str, *, date: str = SENT) -> bytes:
    return (
        f"From: Sam {number} <sam{number}@example.test>\r\n"
        f"Subject: {subject}\r\n"
        f"Date: {date}\r\n"
        f"\r\n{body}\r\n"
    ).encode()


def find_button(card: dict[str, object], action: str) -> str:
    for row in card["components"]:
        for component in row["components"]:
            custom_id = component.get("custom_id")
            if custom_id is not None and custom_id.split(":")[1] == action:
                return custom_id
    raise AssertionError(f"no button for action {action!r}")


def custom_ids(card: dict[str, object]) -> set[str]:
    return {
        component["custom_id"]
        for row in card["components"]
        for component in row["components"]
        if "custom_id" in component
    }


def press(world: "World", card: dict[str, object], action: str, **kwargs: object) -> dict:
    return world.discord.press(find_button(card, action), **kwargs)


class World:
    """The fakes for one e2e test: Gmail accounts, the model, Discord and the tasks app."""

    def __init__(
        self,
        keychain: FakeKeychain,
        accounts: tuple[str, ...],
        *,
        tasks: FakeTasksApp | None = None,
    ) -> None:
        self.gmail = {account: FakeGmail() for account in accounts}
        for account in accounts:
            for name, value in (
                ("client-id", "client-id-1"),
                ("client-secret", "client-secret-1"),
                ("refresh-token", "refresh-token-1"),
            ):
                keychain.secrets[("mailroom", f"gmail.{account}.{name}")] = value
        self.model = FakeOllama()
        self.discord = FakeDiscord()
        keychain.secrets[("mailroom", "discord.bot-token")] = self.discord.token
        self.tasks = tasks if tasks is not None else FakeTasksApp()
        self.lines: list[str] = []

    def client(self, account: str) -> GmailClient:
        transport = httpx.MockTransport(self.gmail[account].handler)
        return GmailClient(account, httpx.Client(transport=transport))

    def model_http(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.model.handler))

    def discord_http(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.discord.handler))

    def tasks_http(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.tasks.handler))

    def round(self, store: Store, settings: Settings) -> list[str]:
        before = len(self.lines)
        run_round(
            store,
            settings,
            [self.client(account) for account in self.gmail],
            self.model_http(),
            self.discord_http(),
            self.tasks_http(),
            self.health,
        )
        return self.lines[before:]

    @property
    def health(self) -> Health:
        if not hasattr(self, "_health"):
            self._health = Health(self.lines.append)
        return self._health

    def deliver(
        self,
        account: str,
        number: int,
        raw: bytes,
        *,
        thread_id: str | None = None,
        at: datetime = NOW - timedelta(hours=1),
    ) -> None:
        self.gmail[account].add_message(
            f"m{number}", raw, thread_id=thread_id, internal_ms=round(at.timestamp() * 1000)
        )


@pytest.fixture
def moment(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    now = [NOW]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    return now


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch, moment: list[datetime]) -> Settings:
    for name, value in (
        ("MAILROOM_GMAIL_ACCOUNTS", "personal"),
        ("MAILROOM_EXTRACTOR_MODEL", "qwen-test:27b"),
        ("MAILROOM_TIME_ZONE", "America/New_York"),
        ("MAILROOM_DISCORD_CHANNEL_ID", "111111111111111111"),
        ("MAILROOM_DISCORD_OWNER_ID", "444444444444444444"),
        ("MAILROOM_TASKS_URL", FakeTasksApp.URL),
    ):
        monkeypatch.setenv(name, value)
    return get_settings()


@pytest.fixture
def store(settings: Settings) -> Iterator[Store]:
    with open_store(settings) as opened:
        yield opened


def test_an_email_reaches_a_card_and_a_rejection_leaves_no_task(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fetch through triage to the first card; `notask` leaves no task, asserted literally."""
    fixed_ids(monkeypatch, ITEM1)
    world = World(fake_keychain, ("personal",))
    world.deliver(
        "personal",
        1,
        email(1, "Send the Q3 report", "Can you send the Q3 report when you get a chance?"),
    )
    world.model.replies.append(
        extraction(summary="Sam asks for the Q3 report.", title="Send the Q3 report")
    )
    world.round(store, settings)
    (message,) = world.discord.messages
    assert message == {
        "id": "1300000000000000001",
        "channel_id": "111111111111111111",
        "type": 0,
        "content": "",
        "embeds": [
            {
                "title": "Is this a task?",
                "color": 0x5865F2,
                "fields": [
                    {"name": "From", "value": "```\nSam 1 <sam1@example.test>\n```"},
                    {"name": "Subject", "value": "```\nSend the Q3 report\n```"},
                    {"name": "Summary", "value": "```\nSam asks for the Q3 report.\n```"},
                    {"name": "Proposed task", "value": "```\nSend the Q3 report\n```"},
                ],
                "footer": {"text": "Gmail personal · Sender not verified"},
            }
        ],
        "components": [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 2,
                        "label": "Show full text",
                        "custom_id": f"mr:full:{ITEM1}",
                    },
                    {"type": 2, "style": 3, "label": "Yes", "custom_id": f"mr:yes:{ITEM1}"},
                    {
                        "type": 2,
                        "style": 1,
                        "label": "Edit title",
                        "custom_id": f"mr:edit:{ITEM1}",
                    },
                    {
                        "type": 2,
                        "style": 2,
                        "label": "Not a task",
                        "custom_id": f"mr:notask:{ITEM1}",
                    },
                ],
            },
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 4,
                        "label": "Mute sender",
                        "custom_id": f"mr:mute:{ITEM1}",
                    },
                    {
                        "type": 2,
                        "style": 2,
                        "label": "Trust sender",
                        "custom_id": f"mr:trust:{ITEM1}",
                    },
                    {"type": 2, "style": 5, "label": "Open email", "url": LINK1},
                ],
            },
        ],
        "nonce": ITEM1,
        "timestamp": "2026-11-12T09:00:00.000000+00:00",
    }
    http = world.discord_http()
    outcome = handle_interaction(press(world, message, "notask"), store, settings, http)
    assert outcome == "answered"
    world.round(store, settings)
    assert world.tasks.tasks == {}
    assert world.tasks.requests == []


def test_a_clearly_dated_email_is_approved_on_one_combined_card(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One press on the combined card writes the answer and the approval together."""
    fixed_ids(monkeypatch, ITEM2)
    world = World(fake_keychain, ("personal",))
    world.deliver(
        "personal",
        1,
        email(
            1,
            "Submit the November report",
            "Please submit the November report by November 20 at 5 pm. Thanks!",
        ),
    )
    world.model.replies.append(
        extraction(
            summary="Dana asks for the November report.",
            title="Submit the November report",
            has_deadline=True,
            deadline_date="2026-11-20",
            deadline_time="17:00",
            deadline_explicit=True,
            deadline_quote="by November 20 at 5 pm",
        )
    )
    world.round(store, settings)
    (message,) = world.discord.messages
    ids_on_card = custom_ids(message)
    assert f"mr:approve:{ITEM2}" in ids_on_card
    assert f"mr:yes:{ITEM2}" not in ids_on_card
    http = world.discord_http()
    outcome = handle_interaction(press(world, message, "approve"), store, settings, http)
    assert outcome == "approved"
    world.round(store, settings)
    assert world.tasks.tasks == {
        "gmail:personal/m1": (
            "task-1",
            {
                "source": "email",
                "title": "Submit the November report",
                "deadline": {
                    "date": "2026-11-20",
                    "time": "17:00",
                    "time_zone": "America/New_York",
                },
                "provider": "gmail",
                "message_id": "personal/m1",
                "link": LINK1,
            },
        )
    }


def test_a_deadline_the_evidence_does_not_support_still_asks_on_a_second_card(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deadline the body never names still reaches a second card that carries `approve`."""
    fixed_ids(monkeypatch, ITEM3)
    world = World(fake_keychain, ("personal",))
    world.deliver(
        "personal",
        1,
        email(
            1,
            "Submit the November report",
            "Please submit the November report soon. Let me know if there are problems.",
        ),
    )
    world.model.replies.append(
        extraction(
            summary="Dana asks for the November report.",
            title="Submit the November report",
            has_deadline=True,
            deadline_date="2026-11-20",
            deadline_time="17:00",
            deadline_explicit=True,
            deadline_quote="by November 20 at 5 pm",
        )
    )
    world.round(store, settings)
    (message,) = world.discord.messages
    assert f"mr:yes:{ITEM3}" in custom_ids(message)
    http = world.discord_http()
    outcome = handle_interaction(press(world, message, "yes"), store, settings, http)
    assert outcome == "answered"
    second_card = world.discord.callbacks[-1][1]["data"]
    assert f"mr:approve:{ITEM3}" in custom_ids(second_card)
    world.round(store, settings)
    assert world.tasks.tasks == {}
    outcome = handle_interaction(press(world, second_card, "approve"), store, settings, http)
    assert outcome == "approved"
    world.round(store, settings)
    assert world.tasks.tasks == {
        "gmail:personal/m1": (
            "task-1",
            {
                "source": "email",
                "title": "Submit the November report",
                "deadline": {
                    "date": "2026-11-20",
                    "time": "17:00",
                    "time_zone": "America/New_York",
                },
                "provider": "gmail",
                "message_id": "personal/m1",
                "link": LINK1,
            },
        )
    }


def test_an_undated_email_is_approved_without_a_deadline(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no deadline proposed, the second card never offers `approve`; `nodeadline` approves it.

    A press on `approve` here would be ignored (`interaction_second.py:140-142`), but this test
    never presses it, because the button is never on the card.
    """
    fixed_ids(monkeypatch, ITEM4)
    world = World(fake_keychain, ("personal",))
    world.deliver("personal", 1, email(1, "Reply to Dana", "Can you reply to Dana's question?"))
    world.model.replies.append(extraction(summary="Dana has a question.", title="Reply to Dana"))
    world.round(store, settings)
    (message,) = world.discord.messages
    http = world.discord_http()
    outcome = handle_interaction(press(world, message, "yes"), store, settings, http)
    assert outcome == "answered"
    second_card = world.discord.callbacks[-1][1]["data"]
    assert f"mr:approve:{ITEM4}" not in custom_ids(second_card)
    outcome = handle_interaction(press(world, second_card, "nodeadline"), store, settings, http)
    assert outcome == "approved"
    world.round(store, settings)
    assert world.tasks.tasks == {
        "gmail:personal/m1": (
            "task-1",
            {
                "source": "email",
                "title": "Reply to Dana",
                "deadline": None,
                "provider": "gmail",
                "message_id": "personal/m1",
                "link": LINK1,
            },
        )
    }


def test_a_follow_up_links_to_the_existing_task(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole chain, four rounds, no direct store write (D12)."""
    fixed_ids(monkeypatch, ITEM5A, ITEM5B)
    world = World(fake_keychain, ("personal",))
    world.deliver(
        "personal",
        1,
        email(1, "Status update", "Here is the status update you asked for."),
        thread_id="th1",
    )
    world.model.replies.append(
        extraction(summary="A status update.", title="Review the status update")
    )
    world.round(store, settings)
    (first_message,) = world.discord.messages
    http = world.discord_http()
    outcome = handle_interaction(press(world, first_message, "yes"), store, settings, http)
    assert outcome == "answered"
    second_card = world.discord.callbacks[-1][1]["data"]
    outcome = handle_interaction(press(world, second_card, "nodeadline"), store, settings, http)
    assert outcome == "approved"
    world.round(store, settings)
    assert list(world.tasks.tasks) == ["gmail:personal/m1"]

    world.deliver(
        "personal",
        2,
        email(2, "Status update, follow-up", "One more detail on the status update."),
        thread_id="th1",
        at=NOW + timedelta(hours=2),
    )
    world.model.replies.append(
        extraction(summary="More on the status update.", title="Review the follow-up")
    )
    world.round(store, settings)
    follow_message = world.discord.messages[1]
    outcome = handle_interaction(press(world, follow_message, "link"), store, settings, http)
    assert outcome == "answered"
    world.round(store, settings)
    assert list(world.tasks.tasks) == ["gmail:personal/m1"]
    assert world.tasks.links == {
        "gmail:personal/m2": (
            "link-1",
            "task-1",
            {
                "source": "email",
                "provider": "gmail",
                "message_id": "personal/m2",
                "link": "https://mail.google.com/mail/?authuser=owner@example.test#all/m2",
            },
        )
    }


def test_a_restarted_round_sends_the_approved_task_exactly_once(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lost reply never duplicates the task once the store is reopened (one `FakeTasksApp`)."""
    fixed_ids(monkeypatch, ITEM6)
    tasks = FakeTasksApp()
    world = World(fake_keychain, ("personal",), tasks=tasks)
    world.deliver("personal", 1, email(1, "Reply to Dana", "Can you reply to Dana's question?"))
    world.model.replies.append(extraction(summary="Dana has a question.", title="Reply to Dana"))
    world.round(store, settings)
    (message,) = world.discord.messages
    http = world.discord_http()
    handle_interaction(press(world, message, "yes"), store, settings, http)
    second_card = world.discord.callbacks[-1][1]["data"]
    handle_interaction(press(world, second_card, "nodeadline"), store, settings, http)
    tasks.failures.append("lost-reply")
    world.round(store, settings)
    assert store.task(ITEM6).task_id is None
    with open_store(settings) as restarted:
        world.round(restarted, settings)
    assert len(tasks.tasks) == 1
    assert len(tasks.requests) == 2
    keys = {request.headers["idempotency-key"] for request in tasks.requests}
    assert keys == {"gmail:personal/m1"}
    bodies = {request.content for request in tasks.requests}
    assert len(bodies) == 1


def test_show_full_text_is_refused_after_the_text_expires(
    store: Store,
    settings: Settings,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
    moment: list[datetime],
) -> None:
    """Full text is shown while it exists, and refused once cleared, both from the real card."""
    fixed_ids(monkeypatch, ITEM7)
    world = World(fake_keychain, ("personal",))
    body = "Can you send the Q3 report when you get a chance?"
    world.deliver("personal", 1, email(1, "Send the Q3 report", body))
    world.model.replies.append(
        extraction(summary="Sam asks for the Q3 report.", title="Send the Q3 report")
    )
    world.round(store, settings)
    (message,) = world.discord.messages
    http = world.discord_http()
    handle_interaction(press(world, message, "full"), store, settings, http)
    assert world.discord.callbacks[-1][1] == {
        "type": 4,
        "data": {
            "content": f"```\n{body}\n```",
            "flags": 64,
            "allowed_mentions": {"parse": []},
        },
    }
    moment[0] = NOW + timedelta(hours=24, minutes=1)
    world.round(store, settings)
    handle_interaction(press(world, message, "full"), store, settings, http)
    assert world.discord.callbacks[-1][1] == {
        "type": 4,
        "data": {
            "content": L.FULL_EXPIRED,
            "flags": 64,
            "allowed_mentions": {"parse": []},
        },
    }


def test_a_press_from_someone_else_is_quietly_ignored(
    store: Store, settings: Settings, fake_keychain: FakeKeychain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pins today's behaviour (D2): a non-owner press is deferred, recorded and sends no task.

    The asymmetry with the `_slash` command path (`interactions.py:104-106`) is open (see spec
    section 9); a later fix to it must edit this test.
    """
    fixed_ids(monkeypatch, ITEM8)
    world = World(fake_keychain, ("personal",))
    world.deliver("personal", 1, email(1, "Reply to Dana", "Can you reply to Dana's question?"))
    world.model.replies.append(extraction(summary="Dana has a question.", title="Reply to Dana"))
    world.round(store, settings)
    (message,) = world.discord.messages
    http = world.discord_http()
    event = press(world, message, "yes", user_id="555555555555555555")
    outcome = handle_interaction(event, store, settings, http)
    assert outcome == "ignored"
    assert world.discord.callbacks[-1][1] == {"type": 6}
    item_id = find_button(message, "yes").split(":")[2]
    assert store.answer(item_id) is None
    assert store.approval(item_id) is None
    world.round(store, settings)
    assert world.tasks.tasks == {}
    assert world.tasks.requests == []
