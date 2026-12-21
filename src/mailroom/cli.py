import signal
import threading
import webbrowser
from collections.abc import Callable
from typing import Protocol

import httpx
import typer

from mailroom import __version__, commands, discord_post, gmail_login, oauth, outlook_login, service
from mailroom import discord_layout as L
from mailroom.config import ConfigError, get_settings
from mailroom.discord_post import DiscordUnavailable
from mailroom.gmail import GmailError
from mailroom.keychain import KeychainError
from mailroom.outlook import OutlookError

app = typer.Typer()


@app.callback()
def _main() -> None:
    """Reads mail, triages it, and asks before anything becomes a task."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(f"mailroom {__version__}")


class _LoginFlow(Protocol):
    def new_http(self) -> httpx.Client: ...

    def login(
        self,
        account: str,
        http: httpx.Client,
        *,
        ask: Callable[[str], str],
        open_browser: Callable[[str], object],
        new_client: bool = False,
    ) -> str: ...


def _login_command(
    account: str,
    new_client: bool,
    *,
    flow: _LoginFlow,
    sign_in: str,
    error: type[Exception],
) -> None:
    def open_browser(address: str) -> None:
        typer.echo(f"Opening {sign_in} sign-in. If no browser opens, visit:")
        typer.echo(address)
        webbrowser.open(address)

    try:
        with flow.new_http() as http:
            signed_in = flow.login(
                account,
                http,
                ask=lambda label: typer.prompt(label, hide_input=True),
                open_browser=open_browser,
                new_client=new_client,
            )
    except (oauth.LoginError, error, KeychainError, ValueError) as caught:
        typer.echo(str(caught), err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Signed in: {account} ({signed_in})")


@app.command("gmail-login")
def gmail_login_command(account: str, new_client: bool = False) -> None:
    """Sign in to one Gmail account and store its refresh token."""
    _login_command(account, new_client, flow=gmail_login, sign_in="Google", error=GmailError)


@app.command("outlook-login")
def outlook_login_command(account: str, new_client: bool = False) -> None:
    """Sign in to one live.com account and store its refresh token."""
    _login_command(account, new_client, flow=outlook_login, sign_in="Microsoft", error=OutlookError)


@app.command("discord-commands")
def discord_commands() -> None:
    """Register the slash commands in your server."""
    try:
        count = _registered()
    except (DiscordUnavailable, KeychainError, ConfigError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    typer.echo(L.REGISTERED_TEXT.format(count=count))


def _registered() -> int:
    settings = get_settings()
    http = discord_post.open_discord_http()
    try:
        return commands.register_commands(settings, http)
    finally:
        http.close()


@app.command()
def run() -> None:
    """Run the mail service until it is stopped."""
    try:
        settings = get_settings()
    except ConfigError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    stop = threading.Event()

    def _stop(_number: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        service.run_service(settings, say=lambda line: typer.echo(line, err=True), stop=stop)
    except (service.ServiceError, ConfigError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
