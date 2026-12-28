"""Fakes for the outside systems mailroom talks to. Nothing here imports mailroom."""

from tests.fakes.discord_gateway import FakeGateway, FakeGatewayConnection
from tests.fakes.discord_rest import FakeDiscord
from tests.fakes.gmail import FakeGmail
from tests.fakes.graph import FakeGraph
from tests.fakes.keychain import FakeKeychain
from tests.fakes.model import FakeOllama
from tests.fakes.tasks import FakeTasksApp
from tests.fakes.yahoo import FakeImap

__all__ = [
    "FakeDiscord",
    "FakeGateway",
    "FakeGatewayConnection",
    "FakeGmail",
    "FakeGraph",
    "FakeImap",
    "FakeKeychain",
    "FakeOllama",
    "FakeTasksApp",
]
