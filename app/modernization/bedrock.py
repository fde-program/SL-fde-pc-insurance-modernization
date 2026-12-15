"""Amazon Bedrock calls through the FDE gateway, standard library only.

The gateway takes the normal Converse request at
``{FDE_GATEWAY_BASE_URL}/bedrock/model/{model ID}/converse`` with a Bearer key, and the
normal InvokeModel request for text embeddings at ``.../invoke``.

The key and the gateway address are read from the environment on every call. They are
never stored on this object, put in an exception message, or logged. Any failure raises
``BedrockUnavailable`` so the caller can fall back to the labeled local summary.
"""

from __future__ import annotations

import json
import math
import os
import ssl
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit

from app.modernization.contracts import ModelRequest, ModelResult

# Not AWS_BEARER_TOKEN_BEDROCK: a shell may still hold an old AWS key under that name,
# and an AWS key must never be sent to the gateway.
KEY_ENV = "FDE_GATEWAY_KEY"
BASE_URL_ENV = "FDE_GATEWAY_BASE_URL"
# The gateway refuses Python's default client name.
USER_AGENT = "claims-app-model-client/1.0"
DEFAULT_MODEL_ID = "us.amazon.nova-lite-v1:0"
DEFAULT_TIMEOUT_SECONDS = 8.0
MAX_RETRY_AFTER_SECONDS = 300
# Nova Lite on-demand price in USD per 1,000 tokens. Confirm against the live
# Amazon Bedrock pricing page for the region before relying on reported costs.
INPUT_USD_PER_1K = 0.00006
OUTPUT_USD_PER_1K = 0.00024
# Titan Text Embeddings V2 through the gateway's InvokeModel path. Price: us-east-1,
# on-demand, USD per 1,000 input tokens, checked 2026-12-15 in the AWS price list for
# Amazon Bedrock (published 2026-12-11, usage type USE1-TitanEmbeddingV2-Text-input-tokens).
EMBEDDING_MODEL_ID = "amazon.titan-embed-text-v2:0"
EMBEDDING_PRICE_REGION = "us-east-1"
EMBEDDING_PRICE_CHECKED = "2026-12-15"
EMBEDDING_USD_PER_1K = 0.00002
EMBEDDING_DIMENSIONS = 512
# Only a finished answer is read. One cut off at the token limit may end mid-line or
# mid-citation; any other stop (a guardrail, a content filter) is not an answer.
FINISHED_STOP_REASONS = frozenset({"end_turn", "stop_sequence"})
TRUNCATED_STOP_REASON = "max_tokens"

Opener = Callable[..., Any]


class BedrockUnavailable(RuntimeError):
    """The model could not answer. The message never carries the key or response body.

    ``reason`` is a short code safe to log: no_key, no_gateway, http_error, timeout,
    truncated, stopped, empty or error.
    """

    def __init__(
        self, message: str, *, reason: str = "error", retry_after_seconds: int | None = None
    ) -> None:
        super().__init__(message)
        self.reason = reason
        # Set only when the gateway said the calls came too fast.
        self.retry_after_seconds = retry_after_seconds


def bedrock_key_present() -> bool:
    return bool(os.environ.get(KEY_ENV, "").strip())


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return input_tokens / 1000 * INPUT_USD_PER_1K + output_tokens / 1000 * OUTPUT_USD_PER_1K


def _tls_context() -> ssl.SSLContext:
    """Full certificate and host name checks, against trusted roots.

    On Windows, Python also loads the store of intermediate certificates, where an
    expired copy can be picked over the valid chain the server sends and fail the check.
    """
    if sys.platform != "win32":
        return ssl.create_default_context()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.set_default_verify_paths()
    for certificate, encoding, trust in ssl.enum_certificates("ROOT"):
        if encoding == "x509_asn" and (trust is True or ssl.Purpose.SERVER_AUTH.oid in trust):
            try:
                context.load_verify_locations(cadata=certificate)
            except ssl.SSLError:
                continue  # One unreadable root is skipped; the others still apply.
    return context


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is an HTTP error: following one would send the key to another address."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _default_opener() -> Opener:
    return urllib.request.build_opener(
        _NoRedirect, urllib.request.HTTPSHandler(context=_tls_context())
    ).open


def _base_url() -> str:
    """The gateway address, or ``BedrockUnavailable``. Only HTTPS: the key travels with it."""
    base_url = os.environ.get(BASE_URL_ENV, "").strip().rstrip("/")
    try:
        parts = urlsplit(base_url)
        usable = parts.scheme == "https" and parts.hostname and not (parts.query or parts.fragment)
    except ValueError:
        usable = False
    if not usable:
        raise BedrockUnavailable("No usable gateway address is configured.", reason="no_gateway")
    return base_url


def _retry_after(error: urllib.error.HTTPError) -> int:
    """How long to wait after a 429; a minute if the gateway gives no usable number."""
    value = (error.headers.get("Retry-After") or "").strip()
    return min(max(int(value), 1), MAX_RETRY_AFTER_SECONDS) if value.isdecimal() else 60


def _model_url(model_id: str, action: str) -> str:
    return f"{_base_url()}/bedrock/model/{quote(model_id, safe='')}/{action}"


def _post(model_id: str, action: str, body: bytes, opener: Opener, timeout_seconds: float) -> bytes:
    """One authorized call; every failure is a ``BedrockUnavailable`` with a short reason."""
    key = os.environ.get(KEY_ENV, "").strip()
    if not key:
        raise BedrockUnavailable("No gateway key is configured.", reason="no_key")
    http_request = urllib.request.Request(  # noqa: S310 - _base_url allows https only
        _model_url(model_id, action),
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with opener(http_request, timeout=timeout_seconds) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise BedrockUnavailable(
            f"Bedrock returned HTTP {exc.code}.",
            reason="http_error",
            retry_after_seconds=_retry_after(exc) if exc.code == 429 else None,
        ) from None
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        # urllib wraps a connect timeout in URLError; anything else is a network failure.
        timed_out = isinstance(exc, TimeoutError) or isinstance(
            getattr(exc, "reason", None), TimeoutError
        )
        raise BedrockUnavailable(
            "Bedrock could not be reached in time.",
            reason="timeout" if timed_out else "http_error",
        ) from None


class BedrockConverseGateway:
    def __init__(
        self,
        *,
        model_id: str = DEFAULT_MODEL_ID,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        opener: Opener | None = None,
    ) -> None:
        self.model_id = model_id
        self.timeout_seconds = timeout_seconds
        self._opener = opener or _default_opener()

    def __repr__(self) -> str:
        return f"BedrockConverseGateway(model_id={self.model_id!r})"

    @property
    def endpoint(self) -> str:
        return _model_url(self.model_id, "converse")

    def _body(self, request: ModelRequest) -> bytes:
        payload: dict[str, Any] = {
            "messages": [{"role": "user", "content": [{"text": request.input_text}]}],
            "inferenceConfig": {"maxTokens": request.max_output_units, "temperature": 0},
        }
        if request.instructions:
            payload["system"] = [{"text": request.instructions}]
        return json.dumps(payload).encode("utf-8")

    def complete(self, request: ModelRequest) -> ModelResult:
        raw = _post(
            self.model_id, "converse", self._body(request), self._opener, self.timeout_seconds
        )
        unreadable = BedrockUnavailable("Bedrock returned an unreadable answer.", reason="error")
        try:
            data = json.loads(raw)
            stop_reason = data["stopReason"]
        except (ValueError, KeyError, TypeError):
            raise unreadable from None
        if not isinstance(stop_reason, str):
            raise unreadable
        # Check how the answer ended before reading any of it.
        if stop_reason == TRUNCATED_STOP_REASON:
            raise BedrockUnavailable(
                "Bedrock's answer was cut off at the token limit.", reason="truncated"
            )
        if stop_reason not in FINISHED_STOP_REASONS:
            raise BedrockUnavailable(
                "Bedrock stopped before finishing an answer.", reason="stopped"
            )
        try:
            text = "".join(
                part.get("text", "") for part in data["output"]["message"]["content"]
            ).strip()
            usage = data.get("usage", {})
            input_tokens = int(usage.get("inputTokens", 0))
            output_tokens = int(usage.get("outputTokens", 0))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise unreadable from None
        if not text:
            raise BedrockUnavailable("Bedrock returned an empty answer.", reason="empty")
        return ModelResult(
            provider="amazon-bedrock",
            model=self.model_id,
            output_text=text,
            input_units=input_tokens,
            output_units=output_tokens,
            estimated_cost_usd=estimate_cost_usd(input_tokens, output_tokens),
            fallback_used=False,
        )


@dataclass(frozen=True, slots=True)
class Embedding:
    vector: tuple[float, ...]
    cost_usd: float


class TitanEmbedder:
    """One text to one vector. The caller redacts the text first."""

    model_id = EMBEDDING_MODEL_ID
    dimensions = EMBEDDING_DIMENSIONS

    def __init__(
        self, *, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS, opener: Opener | None = None
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self._opener = opener or _default_opener()

    def embed(self, text: str) -> Embedding:
        body = {"inputText": text, "dimensions": self.dimensions, "normalize": True}
        raw = _post(
            self.model_id,
            "invoke",
            json.dumps(body).encode("utf-8"),
            self._opener,
            self.timeout_seconds,
        )
        try:
            data = json.loads(raw)
            vector = tuple(float(value) for value in data["embedding"])
            tokens = int(data["inputTextTokenCount"])
        except (ValueError, KeyError, TypeError):
            vector, tokens = (), 0
        if len(vector) != self.dimensions or not all(map(math.isfinite, vector)):
            raise BedrockUnavailable("Bedrock returned an unreadable vector.", reason="error")
        return Embedding(vector, tokens / 1000 * EMBEDDING_USD_PER_1K)
