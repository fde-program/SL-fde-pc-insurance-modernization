"""Amazon Bedrock Converse gateway, standard library only.

The key is read from the environment on every call and is never stored on the
gateway, put in an exception message, or logged. Any failure raises
``BedrockUnavailable`` so the caller can fall back to the labeled local summary.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from app.modernization.contracts import ModelRequest, ModelResult

KEY_ENV = "AWS_BEARER_TOKEN_BEDROCK"
REGION_ENV = "AWS_REGION"
DEFAULT_REGION = "us-east-1"
DEFAULT_MODEL_ID = "us.amazon.nova-lite-v1:0"
DEFAULT_TIMEOUT_SECONDS = 8.0
# Nova Lite on-demand price in USD per 1,000 tokens. Confirm against the live
# Amazon Bedrock pricing page for the region before relying on reported costs.
INPUT_USD_PER_1K = 0.00006
OUTPUT_USD_PER_1K = 0.00024
# Only a finished answer is read. One cut off at the token limit may end mid-line or
# mid-citation; any other stop (a guardrail, a content filter) is not an answer.
FINISHED_STOP_REASONS = frozenset({"end_turn", "stop_sequence"})
TRUNCATED_STOP_REASON = "max_tokens"

Opener = Callable[..., Any]


class BedrockUnavailable(RuntimeError):
    """The model could not answer. The message never carries the key or response body.

    ``reason`` is a short code safe to log: no_key, http_error, timeout, truncated,
    stopped, empty or error.
    """

    def __init__(self, message: str, *, reason: str = "error") -> None:
        super().__init__(message)
        self.reason = reason


def bedrock_key_present() -> bool:
    return bool(os.environ.get(KEY_ENV, "").strip())


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return input_tokens / 1000 * INPUT_USD_PER_1K + output_tokens / 1000 * OUTPUT_USD_PER_1K


class BedrockConverseGateway:
    def __init__(
        self,
        *,
        region: str = DEFAULT_REGION,
        model_id: str = DEFAULT_MODEL_ID,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        opener: Opener | None = None,
    ) -> None:
        self.region = region
        self.model_id = model_id
        self.timeout_seconds = timeout_seconds
        self._opener = opener or urllib.request.urlopen

    def __repr__(self) -> str:
        return f"BedrockConverseGateway(region={self.region!r}, model_id={self.model_id!r})"

    @property
    def endpoint(self) -> str:
        model = quote(self.model_id, safe="")
        return f"https://bedrock-runtime.{self.region}.amazonaws.com/model/{model}/converse"

    def _body(self, request: ModelRequest) -> bytes:
        payload: dict[str, Any] = {
            "messages": [{"role": "user", "content": [{"text": request.input_text}]}],
            "inferenceConfig": {"maxTokens": request.max_output_units, "temperature": 0},
        }
        if request.instructions:
            payload["system"] = [{"text": request.instructions}]
        return json.dumps(payload).encode("utf-8")

    def complete(self, request: ModelRequest) -> ModelResult:
        key = os.environ.get(KEY_ENV, "").strip()
        if not key:
            raise BedrockUnavailable("No Bedrock key is configured.", reason="no_key")
        http_request = urllib.request.Request(  # noqa: S310 - fixed https endpoint
            self.endpoint,
            data=self._body(request),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {key}",
            },
        )
        try:
            with self._opener(http_request, timeout=self.timeout_seconds) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise BedrockUnavailable(
                f"Bedrock returned HTTP {exc.code}.", reason="http_error"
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
