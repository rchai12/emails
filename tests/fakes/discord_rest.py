"""Discord's REST API v10 Create Message, for httpx.MockTransport, checked against the docs."""

import json

import httpx


class FakeDiscord:
    """Discord's REST API v10 Create Message, for httpx.MockTransport, checked against the docs.

    `POST /api/v10/channels/<channel_id>/messages` with `Authorization: Bot <token>` and a
    `DiscordBot (...)` User-Agent. The body is checked against the documented limits: content 2000,
    nonce 25, 10 embeds with title 256, description 4096, 25 fields (name 256, value 1024), footer
    2048 and 6000 in all; at most 5 action rows of at most 5 buttons; a button's label at most 80;
    a non-link button needs a unique `custom_id` of 1 to 100 and no `url`; a link button (style 5)
    needs a `url` of at most 512 and no `custom_id`. A breach answers 400 with code 50035. With
    `enforce_nonce` and a nonce already used, the existing message is returned and nothing is made.

    Each entry of `failures` answers one request before any check: an exception is raised, a
    response is returned, and "lost-reply" creates the message and then raises `ReadTimeout`, as
    if the reply were lost. `messages` holds every message made; `requests` every request.

    Interactions: `press(custom_id)` and `submit(custom_id, value)` return the Gateway's
    INTERACTION_CREATE data for a button press (type 3) or a form submission (type 5, a Label
    holding a Text Input), from `owner_id` in `channel_id` unless told otherwise. `POST
    /api/v10/interactions/<id>/<token>/callback` needs the User-Agent but no Authorization. It
    answers 204, or 404 (code 10062) for an unknown interaction and 400 (code 40060) for a second
    response. It also answers 400 (code 50035) for a type the interaction can't take: 4, 6, 7 or 9
    for a press, 4, 6 or 7 for a submission, and 4, 5 or 9 for a slash command. Messages (4, 7) are
    checked like a new message, with only flag 64 allowed. A form (9) needs a `custom_id` of 1 to
    100, a title of 1 to 45, and 1 to 5 Labels (type 18, label 1 to 45), each holding a Text Input
    (type 4) with a `custom_id` of 1 to 100, style 1 or 2, lengths within 0 to 4000 and a value of
    at most 4000. `callbacks` holds every accepted (interaction id, body).

    Commands: `GET /api/v10/applications/@me` returns the application's `id`. `PUT
    /api/v10/applications/<id>/guilds/<guild_id>/commands` replaces `commands` and returns them
    with ids, or 404 (code 10004) for another application or server. It also answers 400 (code
    50035) for a command breaking the documented rules:
      - type 1, a lower-case `name` of 1 to 32 letters, digits, `-` or `_`
      - a `description` of 1 to 100
      - at most 25 options, each type 3 with a lower-case name of 1 to 32 and a description of
        1 to 100, and lengths within 0 to 6000
      - `default_member_permissions` a string of digits
      - names unique
    More than 200 commands created in a day answers 429. Both need the bot's Authorization.
    `command(name, address)` builds a slash-command interaction (type 2) like `press`.
    """

    API = "https://discord.com/api/v10"

    def __init__(self) -> None:
        self.token = "discord-token-test"
        self.channel_id = "111111111111111111"
        self.messages: list[dict] = []
        self.requests: list[httpx.Request] = []
        self.failures: list[object] = []
        self.owner_id = "444444444444444444"
        self.application_id = "222222222222222222"
        self.guild_id = "333333333333333333"
        self.commands: list[dict] = []
        self.created = 0
        self.callbacks: list[tuple[str, dict]] = []
        self._interactions: dict[str, dict] = {}

    def press(
        self,
        custom_id: str,
        *,
        user_id: str | None = None,
        channel_id: str | None = None,
        message_id: str = "1300000000000000001",
    ) -> dict:
        data = {"custom_id": custom_id, "component_type": 2}
        return self._interaction(3, data, user_id, channel_id, message_id)

    def submit(
        self,
        custom_id: str,
        value: str,
        *,
        user_id: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> dict:
        """A form submission. Discord sends every text input, an empty one with value ""."""
        values = {"title": value, **(fields or {})}
        labels = [
            {
                "type": 18,
                "id": 1 + 2 * n,
                "component": {"type": 4, "id": 2 + 2 * n, "custom_id": key, "value": text},
            }
            for n, (key, text) in enumerate(values.items())
        ]
        data = {"custom_id": custom_id, "components": labels}
        return self._interaction(5, data, user_id, None, "1300000000000000001")

    def command(
        self,
        name: str,
        address: str | None = None,
        *,
        user_id: str | None = None,
        channel_id: str | None = None,
    ) -> dict:
        data: dict = {"id": "1500000000000000001", "name": name, "type": 1}
        if address is not None:
            data["options"] = [{"type": 3, "name": "address", "value": address}]
        return self._interaction(2, data, user_id, channel_id, "")

    def _interaction(
        self, kind: int, data: dict, user_id: str | None, channel_id: str | None, message_id: str
    ) -> dict:
        number = len(self._interactions) + 1
        interaction_id = str(1400000000000000000 + number)
        channel = channel_id or self.channel_id
        event = {
            "id": interaction_id,
            "application_id": "222222222222222222",
            "type": kind,
            "token": f"interaction-token-{number}",
            "version": 1,
            "guild_id": "333333333333333333",
            "channel_id": channel,
            "member": {
                "user": {"id": user_id or self.owner_id, "username": "someone"},
                "roles": [],
            },
            "data": data,
            "message": {"id": message_id, "channel_id": channel},
        }
        self._interactions[interaction_id] = {"event": event, "answered": False}
        return event

    def _callback(self, request: httpx.Request) -> httpx.Response:
        if not request.headers.get("user-agent", "").startswith("DiscordBot ("):
            return httpx.Response(403, text="error code: 1010")
        parts = request.url.path.split("/")
        known = self._interactions.get(parts[4]) if len(parts) == 7 else None
        if request.method != "POST" or known is None or known["event"]["token"] != parts[5]:
            return httpx.Response(404, json={"message": "Unknown interaction", "code": 10062})
        if known["answered"]:
            return httpx.Response(
                400, json={"message": "Interaction has already been acknowledged.", "code": 40060}
            )
        body = json.loads(request.content)
        allowed = {2: (4, 5, 9), 3: (4, 6, 7, 9), 5: (4, 6, 7)}[known["event"]["type"]]
        kind = body.get("type")
        data = body.get("data", {})
        if kind not in allowed:
            problem = "response type"
        elif kind in (4, 7):
            problem = self._problem(data) or (
                "flags" if data.get("flags", 0) not in (0, 64) else ""
            )
        elif kind == 9:
            problem = self._form_problem(data)
        else:
            problem = "data" if data else ""
        if problem:
            return httpx.Response(
                400, json={"message": "Invalid Form Body", "code": 50035, "errors": problem}
            )
        known["answered"] = True
        self.callbacks.append((parts[4], body))
        return httpx.Response(204)

    def _applications(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/api/v10/applications/@me":
            return httpx.Response(200, json={"id": self.application_id, "name": "mailroom"})
        path = f"/api/v10/applications/{self.application_id}/guilds/{self.guild_id}/commands"
        if request.method != "PUT" or request.url.path != path:
            return httpx.Response(404, json={"message": "Unknown Guild", "code": 10004})
        body = json.loads(request.content)
        problem = self._commands_problem(body)
        if problem:
            return httpx.Response(
                400, json={"message": "Invalid Form Body", "code": 50035, "errors": problem}
            )
        known = {command["name"] for command in self.commands}
        self.created += sum(1 for command in body if command["name"] not in known)
        if self.created > 200:
            return httpx.Response(429, json={"message": "Max daily application command creates"})
        self.commands = [
            {
                **command,
                "id": str(1500000000000000001 + index),
                "application_id": self.application_id,
            }
            for index, command in enumerate(body)
        ]
        return httpx.Response(200, json=self.commands)

    @staticmethod
    def _commands_problem(body: object) -> str:
        if not isinstance(body, list) or len(body) > 100:
            return "commands"
        names = [command.get("name", "") for command in body]
        if len(set(names)) != len(names):
            return "duplicate name"

        def good_name(name: object) -> bool:
            allowed = set("abcdefghijklmnopqrstuvwxyz0123456789-_")
            return isinstance(name, str) and 0 < len(name) <= 32 and set(name) <= allowed

        for command in body:
            description = command.get("description", "")
            if command.get("type") != 1 or not good_name(command.get("name")):
                return "command name"
            if not 0 < len(description) <= 100:
                return "command description"
            permissions = command.get("default_member_permissions", "")
            if permissions is not None and not str(permissions).isdigit():
                return "default_member_permissions"
            options = command.get("options", [])
            if len(options) > 25:
                return "options"
            for option in options:
                low, high = option.get("min_length", 0), option.get("max_length", 6000)
                if option.get("type") != 3 or not good_name(option.get("name")):
                    return "option name"
                if not 0 < len(option.get("description", "")) <= 100:
                    return "option description"
                if not (0 <= low <= 6000 and 1 <= high <= 6000 and low <= high):
                    return "option lengths"
        return ""

    @staticmethod
    def _form_problem(data: dict) -> str:
        if (
            not 0 < len(data.get("custom_id", "")) <= 100
            or not 0 < len(data.get("title", "")) <= 45
        ):
            return "form"
        labels = data.get("components", [])
        if not 0 < len(labels) <= 5:
            return "form components"
        for label in labels:
            field = label.get("component", {})
            if label.get("type") != 18 or not 0 < len(label.get("label", "")) <= 45:
                return "label"
            if field.get("type") != 4 or field.get("style") not in (1, 2):
                return "text input"
            if not 0 < len(field.get("custom_id", "")) <= 100:
                return "text input custom_id"
            low, high = field.get("min_length", 0), field.get("max_length", 4000)
            if not (0 <= low <= 4000 and 1 <= high <= 4000 and low <= high):
                return "text input lengths"
            if len(field.get("value", "")) > 4000:
                return "text input value"
        return ""

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        lost = False
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            if isinstance(failure, httpx.Response):
                return failure
            lost = failure == "lost-reply"
        if request.url.path.startswith("/api/v10/interactions/"):
            return self._callback(request)
        if request.headers.get("authorization") != f"Bot {self.token}":
            return httpx.Response(401, json={"message": "401: Unauthorized", "code": 0})
        if not request.headers.get("user-agent", "").startswith("DiscordBot ("):
            return httpx.Response(403, text="error code: 1010")
        if request.url.path.startswith("/api/v10/applications/"):
            return self._applications(request)
        path = f"/api/v10/channels/{self.channel_id}/messages"
        if request.method != "POST" or request.url.path != path:
            return httpx.Response(404, json={"message": "Unknown Channel", "code": 10003})
        body = json.loads(request.content)
        problem = self._problem(body)
        if problem:
            return httpx.Response(
                400, json={"message": "Invalid Form Body", "code": 50035, "errors": problem}
            )
        if body.get("enforce_nonce") and body.get("nonce") is not None:
            for message in self.messages:
                if message["nonce"] == body["nonce"]:
                    return httpx.Response(200, json=message)
        message = {
            "id": str(1300000000000000001 + len(self.messages)),
            "channel_id": self.channel_id,
            "type": 0,
            "content": body.get("content", ""),
            "embeds": body.get("embeds", []),
            "components": body.get("components", []),
            "nonce": body.get("nonce"),
            "timestamp": "2026-11-12T09:00:00.000000+00:00",
        }
        self.messages.append(message)
        if lost:
            raise httpx.ReadTimeout("reply lost")
        return httpx.Response(200, json=message)

    @staticmethod
    def _problem(body: dict) -> str:
        if not (body.get("content") or body.get("embeds") or body.get("components")):
            return "empty message"
        if len(body.get("content", "")) > 2000:
            return "content"
        nonce = body.get("nonce")
        if nonce is not None and (not isinstance(nonce, str | int) or len(str(nonce)) > 25):
            return "nonce"
        mentions = body.get("allowed_mentions", {"parse": []})
        if not set(mentions.get("parse", [])) <= {"roles", "users", "everyone"}:
            return "allowed_mentions"
        embeds = body.get("embeds", [])
        total = 0
        if len(embeds) > 10:
            return "embeds"
        for embed in embeds:
            limits = [("title", 256), ("description", 4096)]
            for key, limit in limits:
                if len(embed.get(key, "")) > limit:
                    return f"embed {key}"
                total += len(embed.get(key, ""))
            fields = embed.get("fields", [])
            if len(fields) > 25:
                return "embed fields"
            for field in fields:
                if not 0 < len(field["name"]) <= 256 or not 0 < len(field["value"]) <= 1024:
                    return "embed field"
                total += len(field["name"]) + len(field["value"])
            footer = embed.get("footer", {}).get("text", "")
            if len(footer) > 2048:
                return "embed footer"
            total += len(footer)
        if total > 6000:
            return "embeds total"
        rows = body.get("components", [])
        if len(rows) > 5:
            return "components"
        seen: set[str] = set()
        for row in rows:
            buttons = row.get("components", [])
            if row.get("type") != 1 or not 0 < len(buttons) <= 5:
                return "action row"
            for button in buttons:
                if button.get("type") != 2 or button.get("style") not in (1, 2, 3, 4, 5):
                    return "button"
                if len(button.get("label", "")) > 80:
                    return "button label"
                if button["style"] == 5:
                    url = button.get("url", "")
                    if "custom_id" in button or not 0 < len(url) <= 512:
                        return "link button"
                else:
                    custom_id = button.get("custom_id", "")
                    if "url" in button or not 0 < len(custom_id) <= 100 or custom_id in seen:
                        return "button custom_id"
                    seen.add(custom_id)
        return ""
