"""Phase 4n: both login commands run through one shared helper and keep their text."""

import webbrowser
from collections.abc import Callable
from types import ModuleType

import httpx
import pytest
from typer.testing import CliRunner

from mailroom import cli, gmail_login, oauth, outlook_login
from mailroom.cli import app
from mailroom.gmail import GmailError
from mailroom.keychain import KeychainError
from mailroom.outlook import OutlookError

runner = CliRunner()
ADDRESS = "https://sign-in.example.test/consent?state=s1"
COMMANDS = [
    ("gmail-login", "personal", gmail_login, "Google", GmailError, OutlookError),
    ("outlook-login", "live", outlook_login, "Microsoft", OutlookError, GmailError),
]
IDS = ["gmail", "outlook"]


class Flow:
    """Stands in for a login module's login(): asks once, opens the browser, then answers."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, bool]] = []

    def login(
        self,
        account: str,
        http: httpx.Client,
        *,
        ask: Callable[[str], str],
        open_browser: Callable[[str], object],
        new_client: bool = False,
    ) -> str:
        self.calls.append((account, new_client))
        ask("Client secret")
        open_browser(ADDRESS)
        if self.error is not None:
            raise self.error
        return "owner@example.test"


def patched(monkeypatch: pytest.MonkeyPatch, module: ModuleType, flow: Flow) -> list[str]:
    opened: list[str] = []
    monkeypatch.setattr(
        module,
        "new_http",
        lambda: httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500))),
    )
    monkeypatch.setattr(module, "login", flow.login)
    monkeypatch.setattr(webbrowser, "open", opened.append)
    return opened


def test_both_commands_call_the_one_helper(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []

    def helper(account: str, new_client: bool, **options: object) -> None:
        calls.append((account, new_client, options["flow"], options["sign_in"], options["error"]))

    monkeypatch.setattr(cli, "_login_command", helper)
    assert runner.invoke(app, ["gmail-login", "personal"]).exit_code == 0
    assert runner.invoke(app, ["outlook-login", "live", "--new-client"]).exit_code == 0
    assert calls == [
        ("personal", False, gmail_login, "Google", GmailError),
        ("live", True, outlook_login, "Microsoft", OutlookError),
    ]


@pytest.mark.parametrize(
    ("name", "account", "module", "sign_in", "error", "other"), COMMANDS, ids=IDS
)
def test_a_login_opens_the_browser_and_names_the_account(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    account: str,
    module: ModuleType,
    sign_in: str,
    error: type[Exception],
    other: type[Exception],
) -> None:
    flow = Flow()
    opened = patched(monkeypatch, module, flow)
    result = runner.invoke(app, [name, account, "--new-client"], input="typed-secret-1\n")
    assert result.exit_code == 0
    assert result.output.splitlines()[-3:] == [
        f"Opening {sign_in} sign-in. If no browser opens, visit:",
        ADDRESS,
        f"Signed in: {account} (owner@example.test)",
    ]
    assert "typed-secret-1" not in result.output
    assert opened == [ADDRESS]
    assert flow.calls == [(account, True)]


@pytest.mark.parametrize(
    ("name", "account", "module", "sign_in", "error", "other"), COMMANDS, ids=IDS
)
@pytest.mark.parametrize(
    "kind",
    ["login", "provider", "keychain", "value"],
    ids=["login", "provider", "keychain", "value"],
)
def test_each_reported_error_prints_its_text_and_exits_1(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    account: str,
    module: ModuleType,
    sign_in: str,
    error: type[Exception],
    other: type[Exception],
    kind: str,
) -> None:
    raised = {
        "login": oauth.LoginError(f"login cancelled: {account}"),
        "provider": error(f"unavailable: {account}"),
        "keychain": KeychainError("keychain unavailable"),
        "value": ValueError("invalid account name"),
    }[kind]
    patched(monkeypatch, module, Flow(raised))
    result = runner.invoke(app, [name, account], input="typed-secret-1\n")
    assert result.exit_code == 1
    assert result.output.splitlines()[-1] == str(raised)
    assert "Signed in" not in result.output


@pytest.mark.parametrize(
    ("name", "account", "module", "sign_in", "error", "other"), COMMANDS, ids=IDS
)
def test_the_other_provider_s_error_is_not_reported_as_this_one_s(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    account: str,
    module: ModuleType,
    sign_in: str,
    error: type[Exception],
    other: type[Exception],
) -> None:
    patched(monkeypatch, module, Flow(other("wrong provider")))
    result = runner.invoke(app, [name, account], input="typed-secret-1\n")
    assert isinstance(result.exception, other)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("gmail-login", "Sign in to one Gmail account and store its refresh token."),
        ("outlook-login", "Sign in to one live.com account and store its refresh token."),
    ],
    ids=IDS,
)
def test_each_command_keeps_its_help_text(name: str, text: str) -> None:
    result = runner.invoke(app, [name, "--help"])
    assert result.exit_code == 0
    assert text in " ".join(result.output.split())
