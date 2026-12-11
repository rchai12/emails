"""Phase 4n: Gmail and Outlook pick their own header, then decide with one shared predicate."""

import itertools
from dataclasses import replace

import pytest

from mailroom import sender_auth
from mailroom.sender_auth import parse_results, verified
from tests.unit.test_sender_auth import BASE
from tests.unit.test_sender_auth_outlook import COMPAUTH, OUTLOOK

SPF = [
    "",
    "spf=pass smtp.mailfrom=bounce@mail.example.test",
    "spf=pass smtp.mailfrom=bounce@example.other",
    "spf=fail smtp.mailfrom=example.test",
]
DKIM = [
    "",
    "dkim=pass header.d=example.test",
    "dkim=pass header.i=@mail.example.test",
    "dkim=pass header.d=example.other",
    "dkim=fail header.d=example.test",
]
DMARC = [
    "",
    "dmarc=pass header.from=example.test",
    "dmarc=pass header.from=mail.example.test",
    "dmarc=fail header.from=example.test",
]
DMARC_PASS = "dmarc=pass header.from=example.test"
COMBINATIONS = [
    tuple(part for part in parts if part) for parts in itertools.product(SPF, DKIM, DMARC)
]


def gmail_record(parts: tuple[str, ...], authserv: str = "mx.google.com") -> object:
    return replace(BASE, authentication_results=("; ".join((authserv, *parts)),))


def outlook_record(parts: tuple[str, ...]) -> object:
    return replace(OUTLOOK, authentication_results=(";".join((*parts, COMPAUTH)),))


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        (("dmarc=pass header.from=example.test",), True),
        (("dmarc=pass header.from=EXAMPLE.test",), True),
        (("dmarc=pass header.from=mail.example.test",), False),
        (("spf=pass smtp.mailfrom=a@mail.example.test", "dkim=pass header.d=example.test"), True),
        (("spf=pass smtp.mailfrom=a@mail.example.test",), False),
        (("dkim=pass header.d=example.test",), False),
        (("spf=pass smtp.mailfrom=a@example.test", "dkim=pass header.d=badexample.test"), False),
        (("spf=pass smtp.mailfrom=a@example.test", "dkim=pass header.i=x@example.test"), True),
        (("spf=neutral smtp.mailfrom=a@example.test", "dkim=pass header.d=example.test"), False),
        ((), False),
    ],
)
def test_the_shared_predicate_is_dmarc_or_both_spf_and_dkim(
    parts: tuple[str, ...], expected: bool
) -> None:
    _, results = parse_results("; ".join(("mx.google.com", *parts)))
    assert sender_auth.domain_passes(results, "example.test") is expected


@pytest.mark.parametrize("parts", COMBINATIONS)
def test_identical_results_get_one_verdict_from_both_providers(parts: tuple[str, ...]) -> None:
    _, results = parse_results("; ".join(("mx.google.com", *parts)))
    expected = sender_auth.domain_passes(results, "example.test")
    assert verified(gmail_record(parts)) is expected
    assert verified(outlook_record(parts)) is expected


def test_both_providers_decide_through_the_shared_predicate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[tuple[str, ...], str]] = []

    def predicate(results: tuple[sender_auth.AuthResult, ...], domain: str) -> bool:
        seen.append((tuple(result.method for result in results), domain))
        return True

    monkeypatch.setattr(sender_auth, "domain_passes", predicate)
    parts = ("spf=fail smtp.mailfrom=example.test",)
    assert verified(gmail_record(parts)) is True
    assert verified(outlook_record(parts)) is True
    assert seen == [(("spf",), "example.test"), (("spf", "compauth"), "example.test")]


@pytest.mark.parametrize(
    "record",
    [
        replace(BASE, authentication_results=(f"mx.evil.test; {DMARC_PASS}",)),
        replace(BASE, authentication_results=()),
        replace(
            BASE,
            authentication_results=("mx.evil.test; dmarc=fail", "mx.google.com; dmarc=pass"),
        ),
        replace(BASE, sender="no-domain"),
        replace(OUTLOOK, authentication_results=(DMARC_PASS,)),
        replace(
            OUTLOOK,
            authentication_results=(
                "spf=none",
                f"{DMARC_PASS};{COMPAUTH}",
            ),
        ),
        replace(
            OUTLOOK,
            authentication_results=(f"mx.evil.test; {DMARC_PASS};{COMPAUTH}",),
        ),
        replace(BASE, provider="yahoo", authentication_results=(f"mx.google.com; {DMARC_PASS}",)),
    ],
    ids=[
        "gmail-forged-server",
        "gmail-no-header",
        "gmail-good-header-second",
        "gmail-no-domain",
        "outlook-no-compauth",
        "outlook-good-header-second",
        "outlook-server-name-first",
        "unregistered-provider",
    ],
)
def test_forged_or_misplaced_headers_never_reach_the_predicate(
    monkeypatch: pytest.MonkeyPatch, record: object
) -> None:
    calls: list[str] = []

    def predicate(results: tuple[sender_auth.AuthResult, ...], domain: str) -> bool:
        calls.append(domain)
        return True

    monkeypatch.setattr(sender_auth, "domain_passes", predicate)
    assert verified(record) is False  # type: ignore[arg-type]
    assert calls == []
