"""Embedding claim records ahead of time, with a fake model and no real waiting."""

import urllib.error

import pytest

from app.modernization.bedrock import (
    BASE_URL_ENV,
    KEY_ENV,
    BedrockUnavailable,
    TitanEmbedder,
)
from app.modernization.claim_search import RATE_LIMIT_RETRIES
from app.seed import CLAIMS
from scripts import embed_claims as script
from tests.test_claim_search import CountingEmbedder, FakeOpener, search_with


class LimitedEmbedder(CountingEmbedder):
    """Refuses the given call numbers as too fast."""

    def __init__(self, refuse):
        super().__init__()
        self.refuse = refuse
        self.calls = 0

    def embed(self, text):
        self.calls += 1
        if self.calls in self.refuse:
            raise BedrockUnavailable("x", reason="http_error", retry_after_seconds=47)
        return super().embed(text)


def run(app, embedder):
    waits = []
    finished = script.embed_claims(app.state.settings, embedder, wait=waits.append)
    return finished, waits


def test_every_claim_is_prepared_once_and_paced(app, capsys):
    embedder = CountingEmbedder()
    finished, waits = run(app, embedder)
    assert finished
    assert waits == [script.PAUSE_SECONDS] * len(embedder.texts)
    assert len(embedder.texts) == len(set(embedder.texts))  # Shared documents only once.
    out = capsys.readouterr().out
    for claim in CLAIMS:
        assert claim["claim_number"] in out
    assert "JVM-DOC" not in out
    assert "windstorm" not in out

    again = CountingEmbedder()
    assert run(app, again) == (True, [])
    assert again.texts == []


def test_a_prepared_claim_needs_only_the_question(app):
    run(app, CountingEmbedder())
    for claim in CLAIMS:
        embedder = CountingEmbedder()
        outcome = search_with(app, embedder).find(claim["claim_number"], "storm")
        assert outcome.mode == "meaning"
        assert embedder.texts == ["storm"]


def test_it_waits_as_long_as_the_gateway_asks_then_carries_on(app):
    embedder = LimitedEmbedder(refuse={3, 4})
    finished, waits = run(app, embedder)
    assert finished
    assert waits[:5] == [4.0, 4.0, 47, 47, 4.0]


def test_it_gives_up_after_repeated_refusals_and_keeps_what_was_done(app, capsys):
    embedder = LimitedEmbedder(refuse=set(range(6, 1000)))
    finished, waits = run(app, embedder)
    assert not finished
    assert waits.count(47) == RATE_LIMIT_RETRIES
    assert "reason=http_error. Run again to carry on." in capsys.readouterr().out

    resumed = CountingEmbedder()
    assert run(app, resumed)[0]
    assert not set(resumed.texts) & set(embedder.texts)
    assert len(embedder.texts) == 5


def test_other_failures_stop_at_once(app):
    finished, waits = run(app, CountingEmbedder(fail_on="Deductible"))
    assert not finished
    assert all(seconds == script.PAUSE_SECONDS for seconds in waits)


def test_without_a_key_it_says_so_and_calls_nothing(monkeypatch):
    monkeypatch.setattr(script, "load_env_file", lambda: None)
    monkeypatch.setattr("sys.argv", ["embed_claims"])
    with pytest.raises(SystemExit, match="No FDE gateway key"):
        script.main()


@pytest.mark.parametrize(
    ("status", "headers", "expected"),
    [
        (429, {"Retry-After": "47"}, 47),
        (429, {}, 60),
        (429, {"Retry-After": "soon"}, 60),
        (429, {"Retry-After": "999999"}, 300),
        (403, {"Retry-After": "47"}, None),
    ],
)
def test_only_a_rate_limit_carries_a_wait(monkeypatch, status, headers, expected):
    monkeypatch.setenv(KEY_ENV, "unit-test-placeholder")
    monkeypatch.setenv(BASE_URL_ENV, "https://gateway.invalid")
    error = urllib.error.HTTPError("https://x.invalid", status, "x", headers, None)
    with pytest.raises(BedrockUnavailable) as caught:
        TitanEmbedder(opener=FakeOpener(error=error)).embed("a tree fell")
    assert caught.value.reason == "http_error"
    assert caught.value.retry_after_seconds == expected
