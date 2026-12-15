from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class ModelRequest:
    feature: str
    prompt_version: str
    input_text: str
    max_output_units: int = 300
    metadata: dict[str, str] = field(default_factory=dict)
    # System instructions for a real model; the local baseline ignores them.
    instructions: str = ""


@dataclass(frozen=True, slots=True)
class ModelResult:
    provider: str
    model: str
    output_text: str
    input_units: int
    output_units: int
    estimated_cost_usd: float
    fallback_used: bool
    citations: tuple[str, ...] = ()


class ModelGateway(Protocol):
    def complete(self, request: ModelRequest) -> ModelResult: ...


@dataclass(frozen=True, slots=True)
class SummaryLine:
    """One summary statement and the on-page record it cites.

    ``source_id`` is the page anchor of the cited record: an evidence number such as
    ``JVM-EV-260041``, or a fixed anchor for the coverage snapshot or evidence register.
    """

    text: str
    source_id: str
    source_label: str


@dataclass(frozen=True, slots=True)
class ClaimSummary:
    claim_number: str
    about: tuple[SummaryLine, ...]
    coverage: tuple[SummaryLine, ...]
    gaps: tuple[SummaryLine, ...]
    model: str
    estimated_cost_usd: float
    fallback_used: bool
    # Short loggable code for why the fallback ran; "none" when it did not.
    fallback_reason: str = "none"


@dataclass(frozen=True, slots=True)
class RetrievalHit:
    evidence_number: str
    title: str
    excerpt: str
    score: float
    # Set instead of evidence_number when the record is a policy passage.
    passage_id: str = ""


MEANING_MODE = "meaning"
WORDS_MODE = "words"


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    hits: tuple[RetrievalHit, ...]
    mode: str
    # Short loggable code for why words were matched instead of meaning, or "none".
    reason: str
    cost_usd: float = 0.0


class EvidenceRetriever(Protocol):
    """Searches one claim's own records. Filter to the claim first, then rank.

    Every implementation must be listed in, and pass, tests/test_no_cross_policy.py.
    """

    def search(self, claim_number: str, query: str, *, limit: int = 5) -> list[RetrievalHit]: ...

    def find(self, claim_number: str, query: str, *, limit: int = 5) -> SearchOutcome:
        """``search`` plus how it ran. A search without a model is always a word match."""
        hits = self.search(claim_number, query, limit=limit)
        return SearchOutcome(tuple(hits), WORDS_MODE, "no_key")


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    permission: str


class WorkflowCheckpointStore(Protocol):
    """Checkpoint store for long-running claim workflows; no orchestration runtime is wired in."""

    def save(self, run_id: str, state: dict[str, Any]) -> None: ...

    def load(self, run_id: str) -> dict[str, Any] | None: ...
