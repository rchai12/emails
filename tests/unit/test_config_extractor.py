import pytest

from mailroom.config import EXTRACTOR_URL_MESSAGE, ConfigError, get_settings

URL_MESSAGE = (
    "MAILROOM_EXTRACTOR_URL must be http:// on 127.0.0.1, localhost or [::1], with no path"
)


def test_the_extractor_settings_default_to_a_local_ollama() -> None:
    settings = get_settings()
    assert settings.extractor_url == "http://127.0.0.1:11434"
    assert (settings.extractor_model, settings.time_zone) == ("", "")


def test_the_extractor_settings_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAILROOM_EXTRACTOR_URL", "http://localhost:8080")
    monkeypatch.setenv("MAILROOM_EXTRACTOR_MODEL", "qwen-test:27b")
    monkeypatch.setenv("MAILROOM_TIME_ZONE", "America/New_York")
    settings = get_settings()
    assert (settings.extractor_url, settings.extractor_model, settings.time_zone) == (
        "http://localhost:8080",
        "qwen-test:27b",
        "America/New_York",
    )


@pytest.mark.parametrize(
    "url",
    ["http://192.0.2.1:11434", "http://127.0.0.1:11434/api", "http://127.0.0.1:99999"],
    ids=["other-host", "path", "bad-port"],
)
def test_a_model_address_off_this_machine_is_refused(
    monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    monkeypatch.setenv("MAILROOM_EXTRACTOR_URL", url)
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == URL_MESSAGE


def test_an_unknown_time_zone_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAILROOM_TIME_ZONE", "Mars/Base")
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == "MAILROOM_TIME_ZONE must be an IANA time zone name"


@pytest.mark.parametrize(
    "url",
    ["http://[::1]", "http://[::1]:11434", "http://localhost"],
    ids=["ipv6", "ipv6-port", "localhost"],
)
def test_a_loopback_address_is_accepted(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("MAILROOM_EXTRACTOR_URL", url)
    assert get_settings().extractor_url == url


def test_a_user_name_in_the_address_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAILROOM_EXTRACTOR_URL", "http://reader@127.0.0.1:11434")
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == EXTRACTOR_URL_MESSAGE
    assert "reader" not in str(caught.value)


def test_https_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAILROOM_EXTRACTOR_URL", "https://127.0.0.1:11434")
    with pytest.raises(ConfigError) as caught:
        get_settings()
    assert str(caught.value) == EXTRACTOR_URL_MESSAGE
