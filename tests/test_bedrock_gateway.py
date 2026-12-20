"""Bedrock gateway tests. No network and no real key: HTTP answers are faked."""

from __future__ import annotations

import io
import json
import logging
import ssl
import urllib.error
import urllib.request

import pytest

from app.config import Settings
from app.main import create_app
from app.modernization.bedrock import (
    BASE_URL_ENV,
    KEY_ENV,
    BedrockConverseGateway,
    BedrockUnavailable,
    _default_opener,
    _NoRedirect,
    _tls_context,
    estimate_cost_usd,
)
from app.modernization.claim_summary import FALLBACK_BANNER
from app.modernization.contracts import ModelRequest
from app.modernization.local_baseline import DeterministicSummaryGateway
from tests.conftest import choose_role

PLACEHOLDER = "unit-test-placeholder"
BASE_URL = "https://gateway.invalid/team"
MODEL_ID = "us.amazon.nova-lite-v1:0"
CLAIM = "JVM-CL-260014"


@pytest.fixture(autouse=True)
def _fake_gateway_address(monkeypatch):
    monkeypatch.setenv(BASE_URL_ENV, BASE_URL)


def converse_body(
    text: str,
    input_tokens: int = 1200,
    output_tokens: int = 150,
    *,
    stop_reason: str | None = "end_turn",
) -> bytes:
    body = {
        "output": {"message": {"role": "assistant", "content": [{"text": text}]}},
        "usage": {
            "inputTokens": input_tokens,
            "outputTokens": output_tokens,
            "totalTokens": input_tokens + output_tokens,
        },
    }
    if stop_reason is not None:
        body["stopReason"] = stop_reason
    return json.dumps(body).encode()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FakeOpener:
    """Records each request and returns a scripted answer or raises a scripted error."""

    def __init__(self, body: bytes | None = None, error: Exception | None = None) -> None:
        self.body = body
        self.error = error
        self.calls: list[tuple[object, float]] = []

    def __call__(self, request, timeout):
        self.calls.append((request, timeout))
        if self.error is not None:
            raise self.error
        return FakeResponse(self.body)


def request(**overrides) -> ModelRequest:
    values = {
        "feature": "claim-summary",
        "prompt_version": "test",
        "input_text": "Evidence notes: ...",
        "max_output_units": 600,
        "instructions": "Summarize the evidence.",
    }
    values.update(overrides)
    return ModelRequest(**values)


def test_request_is_a_converse_call_with_bearer_key_and_timeout(monkeypatch):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    opener = FakeOpener(converse_body("ABOUT:\n- A line. [JVM-EV-260041]"))
    BedrockConverseGateway(opener=opener).complete(request())

    sent, timeout = opener.calls[0]
    assert sent.full_url == (
        "https://gateway.invalid/team/bedrock/model/us.amazon.nova-lite-v1%3A0/converse"
    )
    assert sent.get_method() == "POST"
    assert sent.get_header("Authorization") == f"Bearer {PLACEHOLDER}"
    assert sent.get_header("Content-type") == "application/json"
    assert sent.get_header("User-agent") == "claims-app-model-client/1.0"
    assert timeout == pytest.approx(8.0)
    body = json.loads(sent.data)
    assert body["system"] == [{"text": "Summarize the evidence."}]
    assert body["messages"] == [{"role": "user", "content": [{"text": "Evidence notes: ..."}]}]
    assert body["inferenceConfig"]["maxTokens"] == 600


def test_answer_text_tokens_and_cost_come_from_the_response(monkeypatch):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    opener = FakeOpener(converse_body("ABOUT:\n- A line. [JVM-EV-260041]", 1200, 150))
    result = BedrockConverseGateway(opener=opener).complete(request())
    assert result.provider == "amazon-bedrock"
    assert result.model == MODEL_ID
    assert result.output_text == "ABOUT:\n- A line. [JVM-EV-260041]"
    assert (result.input_units, result.output_units) == (1200, 150)
    assert result.fallback_used is False
    assert result.estimated_cost_usd == pytest.approx(0.000108)
    assert estimate_cost_usd(1000, 1000) == pytest.approx(0.0003)


def test_a_trailing_slash_on_the_gateway_address_is_fine(monkeypatch):
    monkeypatch.setenv(BASE_URL_ENV, f" {BASE_URL}/ ")
    assert BedrockConverseGateway().endpoint.startswith(f"{BASE_URL}/bedrock/model/")


@pytest.mark.parametrize(
    "address", ["", "http://gateway.invalid", "gateway.invalid", "https://", "https://[bad"]
)
def test_without_a_usable_https_address_nothing_is_sent(monkeypatch, address):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    monkeypatch.setenv(BASE_URL_ENV, address)
    opener = FakeOpener(converse_body("unused"))
    with pytest.raises(BedrockUnavailable) as caught:
        BedrockConverseGateway(opener=opener).complete(request())
    assert caught.value.reason == "no_gateway"
    assert opener.calls == []


def test_an_old_aws_key_is_never_used_or_sent(monkeypatch):
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", PLACEHOLDER)
    assert Settings.from_env().bedrock_enabled is False
    opener = FakeOpener(converse_body("unused"))
    with pytest.raises(BedrockUnavailable) as caught:
        BedrockConverseGateway(opener=opener).complete(request())
    assert caught.value.reason == "no_key"
    assert opener.calls == []


def test_the_real_connection_checks_certificates_and_refuses_redirects():
    context = _tls_context()
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    handlers = _default_opener().__self__.handlers
    redirects = [h for h in handlers if isinstance(h, urllib.request.HTTPRedirectHandler)]
    assert [type(h) for h in redirects] == [_NoRedirect]
    assert redirects[0].redirect_request(None, None, 302, "Found", {}, "https://x.invalid") is None


def test_app_uses_bedrock_only_when_the_key_is_set(monkeypatch, tmp_path):
    assert Settings.from_env().bedrock_enabled is False
    plain = create_app(Settings(database_path=tmp_path / "a.db", seed_on_start=False))
    assert isinstance(plain.state.model_gateway, DeterministicSummaryGateway)

    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    settings = Settings.from_env()
    assert settings.bedrock_enabled is True
    assert PLACEHOLDER not in repr(settings)
    enabled = create_app(
        Settings(database_path=tmp_path / "b.db", seed_on_start=False, bedrock_enabled=True)
    )
    assert isinstance(enabled.state.model_gateway, BedrockConverseGateway)
    assert enabled.state.model_gateway.model_id == MODEL_ID


def test_missing_key_raises_without_calling_the_network():
    opener = FakeOpener(converse_body("unused"))
    with pytest.raises(BedrockUnavailable):
        BedrockConverseGateway(opener=opener).complete(request())
    assert opener.calls == []


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        urllib.error.URLError("no route"),
        urllib.error.HTTPError("https://example.invalid", 403, "Forbidden", {}, None),
    ],
    ids=["timeout", "unreachable", "http-403"],
)
def test_failures_raise_without_the_key_in_the_error(monkeypatch, error):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    gateway = BedrockConverseGateway(opener=FakeOpener(error=error))
    with pytest.raises(BedrockUnavailable) as caught:
        gateway.complete(request())
    for text in (str(caught.value), repr(caught.value), repr(gateway)):
        assert PLACEHOLDER not in text
        assert KEY_ENV not in text
        assert BASE_URL not in text
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("body", [b"not json", b"{}", converse_body("   ")])
def test_unreadable_or_empty_answers_raise(monkeypatch, body):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    with pytest.raises(BedrockUnavailable):
        BedrockConverseGateway(opener=FakeOpener(body)).complete(request())


# Claim page, end to end, with the real gateway class and a fake HTTP response.

GOOD_ANSWER = """ABOUT:
- The estimate covers 180 square feet of roofing, example total $4,800. [JVM-EV-260041]
- The statement says wind began after 14:00 and a branch was on the garage roof. [JVM-EV-260042]
UNCLEAR:
- The statement does not say whether the branch caused the roof damage. [JVM-EV-260042]"""


def use_bedrock(app, monkeypatch, opener, *, with_key: bool = True):
    if with_key:
        monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    app.state.model_gateway = BedrockConverseGateway(opener=opener)


def summary_section(html: str) -> str:
    start = html.index("data-claim-summary")
    return html[start : html.index("</section>", start)]


def test_good_model_answer_is_shown_without_the_banner(client, app, monkeypatch, caplog):
    opener = FakeOpener(converse_body(GOOD_ANSWER))
    use_bedrock(app, monkeypatch, opener)
    choose_role(client, "eli.brooks")
    with caplog.at_level(logging.DEBUG):
        page = client.get(f"/claims/{CLAIM}")
    section = summary_section(page.text)
    assert FALLBACK_BANNER not in section
    assert "example total $4,800." in section
    assert "does not say whether the branch caused the roof damage" in section
    assert opener.calls, "The fake HTTP opener was never called."

    messages = [r.getMessage() for r in caplog.records if r.name == "app.claim_summary"]
    assert messages == [
        f"claim_summary claim={CLAIM} model={MODEL_ID} cost_usd=0.000108 fallback=False reason=none"
    ]
    assert PLACEHOLDER not in caplog.text
    assert KEY_ENV not in caplog.text
    assert BASE_URL not in caplog.text
    assert PLACEHOLDER not in page.text


def test_enabled_gateway_without_a_key_shows_the_banner(client, app, monkeypatch):
    opener = FakeOpener(converse_body(GOOD_ANSWER))
    use_bedrock(app, monkeypatch, opener, with_key=False)
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{CLAIM}")
    assert page.status_code == 200
    assert FALLBACK_BANNER in summary_section(page.text)
    assert opener.calls == []


@pytest.mark.parametrize(
    "opener",
    [
        FakeOpener(error=TimeoutError("timed out")),
        FakeOpener(error=urllib.error.HTTPError("https://example.invalid", 500, "Err", {}, None)),
        FakeOpener(converse_body("not a summary at all")),
    ],
    ids=["timeout", "http-500", "no-citations"],
)
def test_model_failures_fall_back_with_the_banner(client, app, monkeypatch, opener):
    use_bedrock(app, monkeypatch, opener)
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{CLAIM}")
    assert page.status_code == 200
    section = summary_section(page.text)
    assert FALLBACK_BANNER in section
    assert 'href="#JVM-EV-260041"' in section


def test_rejected_answer_logs_the_paid_model_call_as_a_fallback(client, app, monkeypatch, caplog):
    answer = "ABOUT:\n- The adjuster should approve this claim. [JVM-EV-260041]"
    use_bedrock(app, monkeypatch, FakeOpener(converse_body(answer)))
    choose_role(client, "eli.brooks")
    with caplog.at_level(logging.INFO, logger="app.claim_summary"):
        page = client.get(f"/claims/{CLAIM}")
    assert FALLBACK_BANNER in page.text
    assert "should approve" not in page.text
    messages = [r.getMessage() for r in caplog.records if r.name == "app.claim_summary"]
    assert messages == [
        f"claim_summary claim={CLAIM} model={MODEL_ID} cost_usd=0.000108 fallback=True"
        " reason=recommendation"
    ]


def test_model_cannot_put_a_number_on_the_unmigrated_limit(client, app, monkeypatch):
    answer = "ABOUT:\n- The dwelling limit is $0. [JVM-EV-250163]"
    use_bedrock(app, monkeypatch, FakeOpener(converse_body(answer)))
    choose_role(client, "eli.brooks")
    section = summary_section(client.get("/claims/JVM-CL-250902").text)
    assert FALLBACK_BANNER in section
    assert "$" not in section
    assert "was not migrated from Polaris" in section


# Fallback reasons: each failure is logged as a short code, never as answer text.

TIMEOUT_IN_URLERROR = urllib.error.URLError(TimeoutError("timed out"))
HTTP_403 = urllib.error.HTTPError("https://example.invalid", 403, "Forbidden", {}, None)


@pytest.mark.parametrize(
    ("opener_kwargs", "reason"),
    [
        ({"error": TimeoutError("timed out")}, "timeout"),
        ({"error": TIMEOUT_IN_URLERROR}, "timeout"),
        ({"error": urllib.error.URLError("no route")}, "http_error"),
        ({"error": HTTP_403}, "http_error"),
        ({"body": converse_body("   ")}, "empty"),
        ({"body": b"not json"}, "error"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason=None)}, "error"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason="max_tokens")}, "truncated"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason="guardrail_intervened")}, "stopped"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason="content_filtered")}, "stopped"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason="tool_use")}, "stopped"),
    ],
    ids=[
        "timeout",
        "connect-timeout",
        "unreachable",
        "http-403",
        "empty",
        "unreadable",
        "no-stop-reason",
        "max-tokens",
        "guardrail",
        "content-filter",
        "tool-use",
    ],
)
def test_gateway_failures_carry_a_reason(monkeypatch, opener_kwargs, reason):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    with pytest.raises(BedrockUnavailable) as caught:
        BedrockConverseGateway(opener=FakeOpener(**opener_kwargs)).complete(request())
    assert caught.value.reason == reason


@pytest.mark.parametrize("stop_reason", ["end_turn", "stop_sequence"])
def test_only_a_finished_answer_is_read(monkeypatch, stop_reason):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    body = converse_body(GOOD_ANSWER, stop_reason=stop_reason)
    result = BedrockConverseGateway(opener=FakeOpener(body)).complete(request())
    assert result.output_text == GOOD_ANSWER


def test_cut_off_answer_is_never_read(monkeypatch):
    # A truncated body can be readable JSON with a plausible, cited first line.
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    body = converse_body("ABOUT:\n- The estimate covers 180 [JVM-EV-26", stop_reason="max_tokens")
    with pytest.raises(BedrockUnavailable) as caught:
        BedrockConverseGateway(opener=FakeOpener(body)).complete(request())
    assert caught.value.reason == "truncated"
    assert "180" not in str(caught.value)


def test_missing_key_reason_is_no_key():
    with pytest.raises(BedrockUnavailable) as caught:
        BedrockConverseGateway(opener=FakeOpener(converse_body("unused"))).complete(request())
    assert caught.value.reason == "no_key"


@pytest.mark.parametrize(
    ("opener_kwargs", "with_key", "reason"),
    [
        ({"body": converse_body(GOOD_ANSWER, 1200, 150)}, True, "none"),
        ({"body": converse_body("unused")}, False, "no_key"),
        ({"error": TimeoutError("timed out")}, True, "timeout"),
        ({"error": HTTP_403}, True, "http_error"),
        ({"body": converse_body("   ")}, True, "empty"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason="max_tokens")}, True, "truncated"),
        ({"body": converse_body(GOOD_ANSWER, stop_reason="content_filtered")}, True, "stopped"),
        ({"body": converse_body("ABOUT:\n- Wind damaged the roof.")}, True, "uncited"),
        (
            {"body": converse_body("ABOUT:\n- The estimate is $9,999. [JVM-EV-260041]")},
            True,
            "unsupported_amount",
        ),
    ],
    ids=[
        "none",
        "no-key",
        "timeout",
        "http-error",
        "empty",
        "truncated",
        "stopped",
        "uncited",
        "unsupported-amount",
    ],
)
def test_summary_log_line_names_the_fallback_reason(
    client, app, monkeypatch, caplog, opener_kwargs, with_key, reason
):
    use_bedrock(app, monkeypatch, FakeOpener(**opener_kwargs), with_key=with_key)
    choose_role(client, "eli.brooks")
    with caplog.at_level(logging.INFO, logger="app.claim_summary"):
        client.get(f"/claims/{CLAIM}")
    (message,) = [r.getMessage() for r in caplog.records if r.name == "app.claim_summary"]
    assert message.endswith(f"fallback={reason != 'none'} reason={reason}")
    assert "Wind damaged" not in caplog.text
    assert "9,999" not in caplog.text
