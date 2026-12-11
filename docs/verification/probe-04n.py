"""Probe for phase 4n. Run from the repository root: .venv/bin/python docs/verification/probe-04n.py

1. Registration: `mailroom.providers` matches each real client to its entry and refuses any
   other by type name; service.py names no provider-specific error, sync module or alert text,
   and has no isinstance test on a concrete mail client.
2. Rounds: seeded scripts of sync outcomes (ok, catch-up, listed failure, each alert error)
   for Gmail, Outlook and a third provider registered only by appending an entry, in a seeded
   poll order. The probe's own provider table and alert model predict every health line and
   every queued alert key, text and ping.
3. Login commands: seeded outcomes (success or one of six errors) for both commands; the
   probe predicts the exit code, the sign-in line and which errors are reported or raised.
4. Settings: the three Discord ids share one validator and the two account lists another;
   seeded values for all five fields give the outcome and message the probe predicts.
5. Sender auth: seeded result lists give Gmail and Outlook the verdict of the probe's own
   DMARC-or-SPF-and-DKIM model, through `domain_passes`; forged or misplaced headers fail.
Fakes only. Each check prints `ok` or `FAIL`; the last line is `FAILURES N`.
"""

import ast
import importlib
import os
import random
import re
import sys
import tempfile
import webbrowser
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
TMP = Path(tempfile.mkdtemp(prefix="probe04n-"))
os.environ["HOME"] = str(TMP / "home")
for key in [key for key in os.environ if key.startswith("MAILROOM_")]:
    del os.environ[key]

import httpx  # noqa: E402
import keyring.core  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

from mailroom import (  # noqa: E402
    clock,
    gmail_login,
    gmail_sync,
    oauth,
    outlook_login,
    outlook_sync,
    sender_auth,
)
from mailroom import discord_layout as L  # noqa: E402
from mailroom.config import ConfigError, Settings, get_settings  # noqa: E402
from mailroom.gmail import GmailAuthError, GmailClient, GmailError, GmailUnavailable  # noqa: E402
from mailroom.keychain import KeychainError  # noqa: E402
from mailroom.mail_sync import SyncResult  # noqa: E402
from mailroom.outlook import (  # noqa: E402
    OutlookAuthError,
    OutlookClient,
    OutlookError,
    OutlookTokenUnsaved,
    OutlookUnavailable,
)
from mailroom.record import ACCOUNT_PATTERN, Record  # noqa: E402
from mailroom.store import Store, open_store  # noqa: E402
from tests.fakes import FakeDiscord, FakeKeychain, FakeOllama, FakeTasksApp  # noqa: E402

KEYCHAIN = FakeKeychain()
keyring.core.set_keyring(KEYCHAIN)
FAILURES = 0
rng = random.Random(4140)
START = datetime(2026, 11, 23, 9, 0, tzinfo=UTC)
NOW = [START]
clock.now = lambda: NOW[0]
OWNER = "444444444444444444"
BASE_ENV = {
    "MAILROOM_EXTRACTOR_MODEL": "qwen-test:27b",
    "MAILROOM_TIME_ZONE": "America/New_York",
    "MAILROOM_DISCORD_CHANNEL_ID": "111111111111111111",
    "MAILROOM_DISCORD_OWNER_ID": OWNER,
}


def check(name: str, fn) -> None:
    global FAILURES
    try:
        result = fn()
    except Exception as error:
        result = f"raised {type(error).__name__}"
    ok = result is True
    print(f"{name}: {'ok' if ok else 'FAIL ' + str(result)}")
    if not ok:
        FAILURES += 1


def providers():
    return importlib.import_module("mailroom.providers")


def dummy_http() -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(599)))


# 1. Registration


FORBIDDEN = {
    "gmail_sync",
    "outlook_sync",
    "GmailAuthError",
    "GmailError",
    "OutlookAuthError",
    "OutlookError",
    "OutlookTokenUnsaved",
    "ALERT_GMAIL_AUTH",
    "ALERT_GMAIL_FIXED",
    "ALERT_OUTLOOK_AUTH",
    "ALERT_OUTLOOK_FIXED",
    "ALERT_OUTLOOK_UNSAVED",
    "ALERT_OUTLOOK_SAVED",
}


class Stranger:
    def __init__(self) -> None:
        self.account = "one"
        self.http = dummy_http()


def registration() -> object:
    module = providers()
    if module.provider_for(GmailClient("personal", dummy_http())) is not module.GMAIL:
        return "a Gmail client is not matched to GMAIL"
    if module.provider_for(OutlookClient("live", dummy_http())) is not module.OUTLOOK:
        return "an Outlook client is not matched to OUTLOOK"
    try:
        module.provider_for(Stranger())
    except module.UnknownProvider as error:
        if str(error) != "no provider for Stranger":
            return f"unknown client message {str(error)!r}"
    else:
        return "an unknown client was accepted"
    tree = ast.parse((ROOT / "src" / "mailroom" / "service.py").read_text())
    for node in ast.walk(tree):
        names: set[str] = set()
        if isinstance(node, ast.Name):
            names = {node.id}
        elif isinstance(node, ast.Attribute):
            names = {node.attr}
        elif isinstance(node, ast.alias):
            names = {node.name, node.asname or ""}
        elif isinstance(node, ast.ImportFrom):
            names = {node.module or ""}
        found = names & FORBIDDEN
        if found:
            return f"service.py names {sorted(found)[0]} (line {getattr(node, 'lineno', '?')})"
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "isinstance"
            and any(
                isinstance(arg, ast.Name) and arg.id in {"GmailClient", "OutlookClient"}
                for arg in node.args
            )
        ):
            return f"service.py tests a concrete client type (line {node.lineno})"
    return True


# 2. Rounds


class FakeClient:
    def __init__(self, account: str) -> None:
        self.account = account
        self.http = dummy_http()


class FakeFailure(Exception):
    pass


class FakeAuth(Exception):
    pass


class FakeToken(Exception):
    pass


# The probe's own table: name, display name, catch-up key, alerts (problem, raised, resolved),
# a plain failure maker and one maker per alert error.
TABLE = {
    "gmail": {
        "display": "Gmail",
        "catch_up": "catch-up:{account}:{since}",
        "alerts": [("gmail-auth", L.ALERT_GMAIL_AUTH, L.ALERT_GMAIL_FIXED, GmailAuthError)],
        "plain": [
            lambda account: GmailUnavailable(account, 503),
            lambda account: KeychainError("keychain unavailable"),
        ],
    },
    "outlook": {
        "display": "Outlook",
        "catch_up": "catch-up:outlook:{account}:{since}",
        "alerts": [
            ("outlook-auth", L.ALERT_OUTLOOK_AUTH, L.ALERT_OUTLOOK_FIXED, OutlookAuthError),
            ("outlook-token", L.ALERT_OUTLOOK_UNSAVED, L.ALERT_OUTLOOK_SAVED, OutlookTokenUnsaved),
        ],
        "plain": [
            lambda account: OutlookUnavailable(account, 502),
            lambda account: KeychainError("keychain unavailable"),
        ],
    },
    "fake": {
        "display": "Fake",
        "catch_up": "catch-up:fake:{account}:{since}",
        "alerts": [
            ("fake-auth", "Fake sign-in needed for {account}.", "Fake {account} ok.", FakeAuth),
            ("fake-token", "Fake {account} not saved.", "Fake {account} saved.", FakeToken),
        ],
        "plain": [lambda account: FakeFailure(f"fake unavailable: {account}")],
    },
}


def fake_entry():
    module = providers()
    return module.Provider(
        name="fake",
        setting="gmail_accounts",
        client_type=FakeClient,
        sync=scripted,
        errors=(FakeFailure,),
        alerts=tuple(
            module.AccountAlert(problem, error, raised, resolved)
            for problem, raised, resolved, error in TABLE["fake"]["alerts"]
        ),
        catch_up_key=TABLE["fake"]["catch_up"],
    )


STEPS: dict[str, list[object]] = {}


def scripted(client, store):
    step = STEPS[client.account].pop(0)
    if isinstance(step, Exception):
        raise step
    return step


def offline_text(hours: int) -> str:
    return "1 hour" if hours == 1 else f"{hours} hours"


def found_text(count: int) -> str:
    return {0: "no new emails", 1: "1 new email"}.get(count, f"{count} new emails")


def round_script(seed: int) -> object:
    local = random.Random(seed)
    data = TMP / f"rounds-{seed}"
    os.environ.update(BASE_ENV)
    os.environ["MAILROOM_DATA_DIR"] = str(data)
    settings = get_settings()
    accounts = [("gmail", "personal"), ("gmail", "work"), ("outlook", "live"), ("fake", "one")]
    accounts += [("fake", "two")] if local.random() < 0.5 else []
    local.shuffle(accounts)
    discord, model, tasks = FakeDiscord(), FakeOllama(), FakeTasksApp()
    KEYCHAIN.secrets[("mailroom", "discord.bot-token")] = discord.token
    clients = []
    for provider, account in accounts:
        if provider == "gmail":
            clients.append(GmailClient(account, dummy_http()))
        elif provider == "outlook":
            clients.append(OutlookClient(account, dummy_http()))
        else:
            clients.append(FakeClient(account))
    states: dict[str, str] = {}
    opened: dict[tuple[str, str], datetime] = {}
    expected_lines: list[str] = []
    expected_queue: list[tuple[str, str, bool]] = []
    NOW[0] = START
    for _ in range(local.randint(3, 8)):
        NOW[0] += timedelta(minutes=1)
        for provider, account in accounts:
            row = TABLE[provider]
            kind = local.choice(["ok", "ok", "catch_up", "plain", "alert"])
            if kind in ("ok", "catch_up"):
                if kind == "ok":
                    step: object = SyncResult(account, "first", (), None, False)
                else:
                    hours, count = local.randint(1, 47), local.randint(0, 3)
                    gap = local.random() < 0.3
                    since = NOW[0] - timedelta(hours=hours)
                    stored = tuple(f"{account}/m{index}" for index in range(count))
                    step = SyncResult(account, "catch_up", stored, since, gap)
                state = "ok"
                for problem, _raised, resolved, _error in row["alerts"]:
                    began = opened.pop((problem, account), None)
                    if began is not None:
                        key = f"{problem}:{account}:{began.isoformat()}:resolved"
                        expected_queue.append((key, resolved.format(account=account), False))
                if kind == "catch_up":
                    text = L.ALERT_CATCH_UP.format(
                        provider=row["display"],
                        account=account,
                        offline=offline_text(hours),
                        found=found_text(count),
                    )
                    if gap:
                        text += L.ALERT_GAP.format(provider=row["display"])
                    key = row["catch_up"].format(account=account, since=since.isoformat())
                    expected_queue.append((key, text, False))
            elif kind == "plain":
                step = local.choice(row["plain"])(account)
                state = str(step)
            else:
                problem, raised, _resolved, error = local.choice(row["alerts"])
                step = error(account)
                state = str(step)
                if (problem, account) not in opened:
                    opened[(problem, account)] = NOW[0]
                    key = f"{problem}:{account}:{NOW[0].isoformat()}:raised"
                    expected_queue.append((key, raised.format(account=account), True))
            STEPS.setdefault(account, []).append(step)
            part = f"{provider} {account}"
            if states.get(part) != state:
                states[part] = state
                expected_lines.append(f"{part}: {state}")
    service = importlib.import_module("mailroom.service")
    module = providers()
    saved = module.PROVIDERS
    queued: list[tuple[str, str, bool]] = []
    real_queue = Store.queue_alert

    def spy(self, key: str, text: str, ping: bool) -> bool:
        queued.append((key, text, ping))
        return real_queue(self, key, text, ping)

    lines: list[str] = []
    rounds = max(len(steps) for steps in STEPS.values())
    NOW[0] = START
    try:
        module.PROVIDERS = (*saved, fake_entry())
        L.PROVIDER_NAMES["fake"] = "Fake"
        gmail_sync.sync_gmail = scripted
        outlook_sync.sync_outlook = scripted
        Store.queue_alert = spy
        health = service.Health(lines.append)
        with open_store(settings) as store:
            for _ in range(rounds):
                NOW[0] += timedelta(minutes=1)
                service.run_round(
                    store,
                    settings,
                    clients,
                    httpx.Client(transport=httpx.MockTransport(model.handler)),
                    httpx.Client(transport=httpx.MockTransport(discord.handler)),
                    httpx.Client(transport=httpx.MockTransport(tasks.handler)),
                    health,
                )
    finally:
        module.PROVIDERS = saved
        del L.PROVIDER_NAMES["fake"]
        gmail_sync.sync_gmail = REAL_GMAIL_SYNC
        outlook_sync.sync_outlook = REAL_OUTLOOK_SYNC
        Store.queue_alert = real_queue
        STEPS.clear()
    names = {f"{provider} " for provider in TABLE}
    got_lines = [line for line in lines if any(line.startswith(name) for name in names)]
    if got_lines != expected_lines:
        return f"seed {seed}: health lines {got_lines} expected {expected_lines}"
    if queued != expected_queue:
        return f"seed {seed}: queued {queued} expected {expected_queue}"
    return True


REAL_GMAIL_SYNC = gmail_sync.sync_gmail
REAL_OUTLOOK_SYNC = outlook_sync.sync_outlook


def rounds() -> object:
    for seed in range(120):
        result = round_script(seed)
        if result is not True:
            return result
    return True


# 3. Login commands


RAISED = {
    "login": lambda: oauth.LoginError("login cancelled: one"),
    "gmail": lambda: GmailError("gmail unavailable: one (503)"),
    "outlook": lambda: OutlookError("outlook unavailable: one (503)"),
    "keychain": lambda: KeychainError("keychain unavailable"),
    "value": lambda: ValueError("invalid account name"),
    "runtime": lambda: RuntimeError("unexpected"),
}
COMMANDS = {
    "gmail-login": (gmail_login, "Google", {"login", "gmail", "keychain", "value"}),
    "outlook-login": (outlook_login, "Microsoft", {"login", "outlook", "keychain", "value"}),
}


def logins() -> object:
    from mailroom.cli import app

    runner = CliRunner()
    local = random.Random(4141)
    real = {module: (module.login, module.new_http) for module, _, _ in COMMANDS.values()}
    real_open = webbrowser.open
    try:
        webbrowser.open = lambda address: True
        for index in range(60):
            name = local.choice(sorted(COMMANDS))
            module, sign_in, reported = COMMANDS[name]
            outcome = local.choice([None, *RAISED])
            new_client = local.random() < 0.5
            seen: list[tuple[str, bool]] = []

            def login(
                account,
                http,
                *,
                ask,
                open_browser,
                new_client=False,
                outcome=outcome,
                seen=seen,
                index=index,
            ):
                seen.append((account, new_client))
                ask("Client secret")
                open_browser(f"https://sign-in.example.test/{index}")
                if outcome is not None:
                    raise RAISED[outcome]()
                return "owner@example.test"

            module.login = login
            module.new_http = dummy_http
            args = [name, "one"] + (["--new-client"] if new_client else [])
            result = runner.invoke(app, args, input="typed-secret-1\n")
            label = f"script {index} {name} {outcome}"
            if seen != [("one", new_client)]:
                return f"{label}: login called with {seen}"
            if "typed-secret-1" in result.output:
                return f"{label}: the typed secret was echoed"
            out = result.output.splitlines()
            opening = f"Opening {sign_in} sign-in. If no browser opens, visit:"
            if opening not in out:
                return f"{label}: no {sign_in} sign-in line"
            if outcome is None:
                if result.exit_code != 0 or out[-1] != "Signed in: one (owner@example.test)":
                    return f"{label}: success gave {result.exit_code} {out[-1:]}"
            elif outcome in reported:
                if result.exit_code != 1 or out[-1] != str(RAISED[outcome]()):
                    return f"{label}: gave {result.exit_code} {out[-1:]}"
            elif type(result.exception) is not type(RAISED[outcome]()):
                return f"{label}: an unlisted error was not raised ({result.exception!r})"
    finally:
        for module, (login_fn, http_fn) in real.items():
            module.login, module.new_http = login_fn, http_fn
        webbrowser.open = real_open
    return True


# 4. Settings


DISCORD = ("discord_channel_id", "discord_owner_id", "discord_guild_id")
ACCOUNTS = ("gmail_accounts", "outlook_accounts")
MESSAGES = {
    "discord_channel_id": (
        "MAILROOM_DISCORD_CHANNEL_ID must be a Discord channel id (17 to 20 digits)"
    ),
    "discord_owner_id": "MAILROOM_DISCORD_OWNER_ID must be a Discord user id (17 to 20 digits)",
    "discord_guild_id": "MAILROOM_DISCORD_GUILD_ID must be a Discord server id (17 to 20 digits)",
    "gmail_accounts": "MAILROOM_GMAIL_ACCOUNTS must be account names separated by commas",
    "outlook_accounts": "MAILROOM_OUTLOOK_ACCOUNTS must be account names separated by commas",
}


def shared_validators() -> object:
    found = Settings.__pydantic_decorators__.field_validators
    for group in (DISCORD, ACCOUNTS):
        owners = {name for name, item in found.items() if set(item.info.fields) & set(group)}
        if len(owners) != 1:
            return f"{group[0]} and its group are checked by {sorted(owners)}"
        (owner,) = owners
        if tuple(found[owner].info.fields) != group:
            return f"{owner} checks {found[owner].info.fields}"
    return True


def expected_setting(field: str, value: str) -> object:
    if field in DISCORD:
        good = value == "" or (17 <= len(value) <= 20 and all(c in "0123456789" for c in value))
        return value if good else MESSAGES[field]
    if value == "":
        return ()
    names = tuple(part.strip() for part in value.split(","))
    good = len(set(names)) == len(names) and all(re.fullmatch(ACCOUNT_PATTERN, n) for n in names)
    return names if good else MESSAGES[field]


def random_value(local: random.Random, field: str) -> str:
    if field in DISCORD:
        length = local.choice([0, 16, 17, 18, 20, 21])
        value = "".join(local.choice("0123456789") for _ in range(length))
        if value and local.random() < 0.3:
            spot = local.randrange(len(value))
            value = value[:spot] + local.choice("a -１") + value[spot + 1 :]
        return value
    words = ["one", "two", "work", "a1", "One", "x_y", "", " home ", "two"]
    return ",".join(local.choice(words) for _ in range(local.randint(1, 3)))


def settings_values() -> object:
    local = random.Random(4142)
    os.environ["MAILROOM_DATA_DIR"] = str(TMP / "settings")
    for index in range(400):
        field = local.choice(DISCORD + ACCOUNTS)
        value = random_value(local, field)
        name = f"MAILROOM_{field.upper()}"
        saved = os.environ.get(name)
        os.environ[name] = value
        try:
            got: object = getattr(get_settings(), field)
        except ConfigError as error:
            got = str(error)
        finally:
            if saved is None:
                del os.environ[name]
            else:
                os.environ[name] = saved
        want = expected_setting(field, value)
        if got != want:
            return f"value {index} {field}={value!r}: got {got!r}, expected {want!r}"
    return True


# 5. Sender auth


DOMAINS = ["example.test", "mail.example.test", "EXAMPLE.TEST", "badexample.test", "example.other"]
RESULTS = ["pass", "pass", "fail", "neutral"]
BASE = Record(
    provider="gmail",
    message_id="m1",
    thread_id="t1",
    received_at=START,
    link="https://mail.google.com/mail/?authuser=owner@example.test#all/m1",
    sender="billing@example.test",
    sender_name="Billing",
    subject="Your bill",
    sent_at=None,
    body_text="",
    list_unsubscribe=False,
    authentication_results=(),
)
OUTLOOK_BASE = replace(BASE, provider="outlook", message_id="live/AAMk1=", thread_id="live/c1")
COMPAUTH = "compauth=pass reason=100"


def random_part(local: random.Random) -> tuple[str, str, str, str]:
    method = local.choice(["spf", "dkim", "dmarc"])
    result, domain = local.choice(RESULTS), local.choice(DOMAINS)
    if method == "spf":
        value = local.choice([domain, f"bounce@{domain}"])
        prop = ("smtp.mailfrom", value)
    elif method == "dkim":
        prop = local.choice([("header.d", domain), ("header.i", f"@{domain}")])
    else:
        prop = ("header.from", domain)
    return method, result, prop[0], prop[1]


def aligned(value: str) -> bool:
    return value.lower() == "example.test" or value.lower().endswith(".example.test")


def model(parts: list[tuple[str, str, str, str]]) -> bool:
    def passing(method: str) -> list[tuple[str, str]]:
        return [(key, value) for m, r, key, value in parts if m == method and r == "pass"]

    if any(value.lower() == "example.test" for _, value in passing("dmarc")):
        return True
    spf = any(aligned(value.rsplit("@", 1)[-1]) for _, value in passing("spf"))
    dkim = any(aligned(value.rsplit("@", 1)[-1]) for _, value in passing("dkim"))
    return spf and dkim


def sender_verdicts() -> object:
    local = random.Random(4143)
    for index in range(500):
        parts = [random_part(local) for _ in range(local.randint(0, 4))]
        texts = [
            f"{m}={r}" + (" (comment)" if local.random() < 0.3 else "") + f" {key}={value}"
            for m, r, key, value in parts
        ]
        want = model(parts)
        gmail = replace(BASE, authentication_results=("; ".join(("mx.google.com", *texts)),))
        outlook = replace(OUTLOOK_BASE, authentication_results=(";".join((*texts, COMPAUTH)),))
        _, results = sender_auth.parse_results("; ".join(("mx.google.com", *texts)))
        label = f"header {index} {texts}"
        if sender_auth.domain_passes(results, "example.test") is not want:
            return f"{label}: domain_passes disagrees with the model ({want})"
        if sender_auth.verified(gmail) is not want:
            return f"{label}: Gmail gave {not want}"
        if sender_auth.verified(outlook) is not want:
            return f"{label}: Outlook gave {not want}"
        forged = [
            replace(gmail, authentication_results=("; ".join(("mx.evil.test", *texts)),)),
            replace(gmail, authentication_results=("x=y", *gmail.authentication_results)),
            replace(outlook, authentication_results=(";".join(texts) or "spf=none",)),
            replace(outlook, authentication_results=("spf=none", *outlook.authentication_results)),
            replace(gmail, provider="yahoo"),
        ]
        for number, record in enumerate(forged):
            if sender_auth.verified(record):
                return f"{label}: forged or misplaced variant {number} was verified"
    seen: list[str] = []
    real = sender_auth.domain_passes
    try:
        sender_auth.domain_passes = lambda results, domain: seen.append(domain) or True
        failing = ("spf=fail smtp.mailfrom=example.test",)
        gmail = replace(BASE, authentication_results=("; ".join(("mx.google.com", *failing)),))
        outlook = replace(OUTLOOK_BASE, authentication_results=(";".join((*failing, COMPAUTH)),))
        verdicts = (sender_auth.verified(gmail), sender_auth.verified(outlook))
    finally:
        sender_auth.domain_passes = real
    if verdicts != (True, True) or seen != ["example.test", "example.test"]:
        return f"the providers do not decide through domain_passes ({verdicts}, {seen})"
    return True


check("1 registration and a service without provider branches", registration)
check("2 seeded rounds over gmail, outlook and a registered third provider (120)", rounds)
check("3 seeded login commands (60)", logins)
check("4a one validator per setting group", shared_validators)
check("4b seeded settings values (400)", settings_values)
check("5 seeded sender-auth verdicts (500)", sender_verdicts)
print(f"FAILURES {FAILURES}")
sys.exit(1 if FAILURES else 0)
