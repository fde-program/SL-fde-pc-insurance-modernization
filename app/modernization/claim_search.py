"""Search one claim's own records by meaning, or by whole words when that isn't possible.

See docs/tickets/week2-03-meaning-search.md. Rules this module keeps (CLAUDE.md):

* The candidates are picked before anything is ranked: the claim's evidence notes and the
  passages of the one policy document chosen for its loss date. Nothing else is scored.
* Only redacted text is embedded: no policyholder name, address or AS400-* reference.
* On a claim with unmigrated coverage, the document's limit and deductible sections are not
  candidates, endorsement schedule lines holding an amount are left out, and any amount or
  percentage left in its wording is masked, so a search can never show a figure the claim's
  records don't hold. This follows the claim's own snapshot, not its policy.
* With no key, an error or a timeout, whole-word matching runs and the result says so.
* The log line carries claim number, search mode, cost and a reason code only.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import sqlite3
from array import array
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.legacy.coverage import coverage_view
from app.modernization.bedrock import BedrockUnavailable, Embedding
from app.modernization.claim_document import document_for_claim
from app.modernization.claim_summary import (
    evidence_input,
    fallback_reason,
    redact,
    unmigrated_coverage,
)
from app.modernization.contracts import (
    MEANING_MODE,
    WORDS_MODE,
    EvidenceRetriever,
    RetrievalHit,
    SearchOutcome,
)
from app.modernization.local_baseline import search_terms, word_score
from app.modernization.policy_documents import Passage, PolicyDocument, policy_documents
from app.repositories import Repositories

logger = logging.getLogger("app.claim_search")

SEARCH_FALLBACK_BANNER = "Meaning-based search unavailable. Showing word matches (not AI)."
# Part of the cache key: change it when the text given to the model is built differently.
EMBEDDING_TEXT_VERSION = "record-text-v1"
EMBEDDING_WORKERS = 8
RATE_LIMIT_RETRIES = 3
EVIDENCE_EXCERPT_CHARS = 180

COVERAGE_SECTION_RE = re.compile(r"\b(?:limits?|deductibles?)\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?|\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b")
PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:%|percent\b)", re.IGNORECASE)
AMOUNT_MASK = "[amount not shown]"
# An endorsement's schedule is an indented bullet, such as "  - Water backup limit: $10,000".
SCHEDULE_LINE_RE = re.compile(r"^\s+[-*]\s")


class Embedder(Protocol):
    model_id: str
    dimensions: int

    def embed(self, text: str) -> Embedding: ...


@dataclass(frozen=True, slots=True)
class _Candidate:
    """One record that may be found. ``embed_text`` is redacted; ``word_text`` stays local."""

    hit: RetrievalHit
    embed_text: str
    word_text: str


@dataclass(frozen=True, slots=True)
class Prepared:
    embedded: int
    already_cached: int
    cost_usd: float


class EmbeddingCache:
    """Vectors on disk, keyed by text fingerprint, model and text version. Holds no text."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS embeddings (
                fingerprint TEXT NOT NULL, model TEXT NOT NULL, version TEXT NOT NULL,
                vector BLOB NOT NULL, PRIMARY KEY (fingerprint, model, version)
            )
            """
        )
        return connection

    def get(self, fingerprints: Iterable[str], model: str) -> dict[str, list[float]]:
        found: dict[str, list[float]] = {}
        with closing(self._connect()) as connection:
            for fingerprint in fingerprints:
                row = connection.execute(
                    "SELECT vector FROM embeddings"
                    " WHERE fingerprint = ? AND model = ? AND version = ?",
                    (fingerprint, model, EMBEDDING_TEXT_VERSION),
                ).fetchone()
                if row is not None:
                    found[fingerprint] = array("f", row[0]).tolist()
        return found

    def put(self, vectors: dict[str, tuple[float, ...]], model: str) -> None:
        with closing(self._connect()) as connection, connection:
            connection.executemany(
                "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?, ?)",
                [
                    (fingerprint, model, EMBEDDING_TEXT_VERSION, array("f", vector).tobytes())
                    for fingerprint, vector in vectors.items()
                ],
            )


class ClaimSearch(EvidenceRetriever):
    def __init__(
        self, repositories: Repositories, *, cache_path: Path, embedder: Embedder | None = None
    ) -> None:
        self.repositories = repositories
        self.cache = EmbeddingCache(cache_path)
        self.embedder = embedder

    def search(self, claim_number: str, query: str, *, limit: int = 5) -> list[RetrievalHit]:
        return list(self.find(claim_number, query, limit=limit).hits)

    def find(self, claim_number: str, query: str, *, limit: int = 5) -> SearchOutcome:
        claim = self.repositories.get_claim(claim_number)
        if claim is None:  # Not logged: the number is whatever the caller typed.
            return SearchOutcome((), WORDS_MODE, "no_claim")
        candidates = _candidates(claim)
        costs: list[float] = []
        mode, reason = WORDS_MODE, "no_key"
        ranked: list[RetrievalHit] = []
        if self.embedder is not None:
            try:
                ranked = self._by_meaning(candidates, redact(query, claim), self.embedder, costs)
                mode, reason = MEANING_MODE, "none"
            except Exception as exc:  # Any failure falls back to the labeled word match.
                reason = fallback_reason(exc, logger)
        if mode == WORDS_MODE:
            ranked = _by_words(candidates, query)
        outcome = SearchOutcome(tuple(ranked[:limit]), mode, reason, sum(costs))
        log_search(claim["claim_number"], outcome)
        return outcome

    def _by_meaning(
        self, candidates: list[_Candidate], question: str, embedder: Embedder, costs: list[float]
    ) -> list[RetrievalHit]:
        asked = embedder.embed(question)  # First, so a missing key or outage fails fast.
        costs.append(asked.cost_usd)
        texts = {
            _fingerprint(candidate.embed_text): candidate.embed_text for candidate in candidates
        }
        model = _cache_model(embedder)
        vectors: dict[str, Any] = self.cache.get(texts, model)
        missing = [fingerprint for fingerprint in texts if fingerprint not in vectors]
        if missing:
            vectors |= self._embed_new({key: texts[key] for key in missing}, embedder, model, costs)
        scored = [
            _with_score(
                candidate.hit,
                _similarity(asked.vector, vectors[_fingerprint(candidate.embed_text)]),
            )
            for candidate in candidates
        ]
        return sorted(scored, key=_rank)

    def prepare(
        self, claim_number: str, *, wait: Callable[[float], None], pause_seconds: float
    ) -> Prepared:
        """Embed this claim's records that aren't cached, one at a time, before anyone asks.

        Each is saved as soon as it is done, so a stopped run carries on where it left off.
        When the gateway says the calls come too fast, wait as long as it asks and retry.
        """
        claim = self.repositories.get_claim(claim_number)
        if claim is None or self.embedder is None:
            raise ValueError("Preparing a claim needs a known claim and an embedding model.")
        texts = {_fingerprint(item.embed_text): item.embed_text for item in _candidates(claim)}
        model = _cache_model(self.embedder)
        cached = self.cache.get(texts, model)
        cost = 0.0
        for fingerprint, text in texts.items():
            if fingerprint in cached:
                continue
            result = _embed_patiently(self.embedder, text, wait)
            self.cache.put({fingerprint: result.vector}, model)
            cost += result.cost_usd
            wait(pause_seconds)
        return Prepared(len(texts) - len(cached), len(cached), cost)

    def _embed_new(
        self, texts: dict[str, str], embedder: Embedder, model: str, costs: list[float]
    ) -> dict[str, tuple[float, ...]]:
        """Embed records not seen before. What succeeds is kept even if another call fails."""
        done: dict[str, tuple[float, ...]] = {}
        failure: Exception | None = None
        with ThreadPoolExecutor(max_workers=EMBEDDING_WORKERS) as pool:
            jobs = {key: pool.submit(embedder.embed, text) for key, text in texts.items()}
            for key, job in jobs.items():
                if job.cancelled():
                    continue
                try:
                    result = job.result()
                except Exception as exc:
                    if failure is None:
                        failure = exc
                        for other in jobs.values():
                            other.cancel()
                    continue
                costs.append(result.cost_usd)
                # Stored as 32-bit floats; used the same way now, so a rerun scores the same.
                done[key] = tuple(array("f", result.vector))
        if done:
            self.cache.put(done, model)
        if failure is not None:
            raise failure
        return done


def _cache_model(embedder: Embedder) -> str:
    return f"{embedder.model_id}/{embedder.dimensions}"


def _embed_patiently(embedder: Embedder, text: str, wait: Callable[[float], None]) -> Embedding:
    for _ in range(RATE_LIMIT_RETRIES):
        try:
            return embedder.embed(text)
        except BedrockUnavailable as exc:
            if exc.retry_after_seconds is None:
                raise
            wait(exc.retry_after_seconds)
    return embedder.embed(text)


def _candidates(claim: dict[str, Any]) -> list[_Candidate]:
    """The claim's evidence notes and its chosen document's passages, and nothing else."""
    candidates = [
        _Candidate(
            RetrievalHit(
                evidence_number=evidence["evidence_number"],
                title=evidence["title"],
                excerpt=evidence["body"][:EVIDENCE_EXCERPT_CHARS],
                score=0.0,
            ),
            embed_text=evidence_input(evidence, claim),
            word_text=f"{evidence['title']} {evidence['category']} {evidence['body']}",
        )
        for evidence in claim["evidence"]
    ]
    document = document_for_claim(claim, policy_documents()).document
    if document is None:
        return candidates
    for passage, text in _claim_passages(claim, document):
        hit = _passage_hit(passage, _wording(text))
        candidates.append(_Candidate(hit, embed_text=text, word_text=f"{hit.title} {hit.excerpt}"))
    return candidates


def _claim_passages(
    claim: dict[str, Any], document: PolicyDocument
) -> Iterable[tuple[Passage, str]]:
    """Each passage this claim may show, with its text as this claim may show it."""
    unmigrated = unmigrated_coverage(coverage_view(claim["coverage_snapshot"]))
    for passage in document.passages:
        if unmigrated and COVERAGE_SECTION_RE.search(passage.section):
            continue
        yield passage, _without_figures(passage.text) if unmigrated else passage.text


def shown_passages(claim: dict[str, Any], document: PolicyDocument) -> tuple[RetrievalHit, ...]:
    """The document as the passage page shows it: the same text a search or a model gets."""
    return tuple(
        _passage_hit(passage, _wording(text)) for passage, text in _claim_passages(claim, document)
    )


def without_amounts(text: str) -> str:
    return AMOUNT_RE.sub(AMOUNT_MASK, text)


def _without_figures(text: str) -> str:
    """Wording for an unmigrated claim: no schedule line with an amount, the rest masked."""
    kept = (
        line
        for line in text.splitlines()
        if not (SCHEDULE_LINE_RE.match(line) and AMOUNT_RE.search(line))
    )
    return PERCENT_RE.sub(AMOUNT_MASK, AMOUNT_RE.sub(AMOUNT_MASK, "\n".join(kept)))


def _passage_hit(passage: Passage, wording: str) -> RetrievalHit:
    return RetrievalHit(
        evidence_number="",
        title=passage.title,
        excerpt=wording,
        score=0.0,
        passage_id=passage.passage_id,
    )


def _wording(text: str) -> str:
    """A passage without its label line and headings."""
    lines = text.splitlines()[1:]
    return "\n".join(line for line in lines if not line.startswith("#")).strip()


def _by_words(candidates: list[_Candidate], query: str) -> list[RetrievalHit]:
    terms = search_terms(query)
    scored = [
        _with_score(candidate.hit, word_score(terms, candidate.word_text))
        for candidate in candidates
    ]
    return sorted((hit for hit in scored if hit.score > 0), key=_rank)


def _with_score(hit: RetrievalHit, score: float) -> RetrievalHit:
    return RetrievalHit(
        hit.evidence_number, hit.title, hit.excerpt, round(score, 3), hit.passage_id
    )


def _rank(hit: RetrievalHit) -> tuple[float, str]:
    return (-hit.score, hit.evidence_number or hit.passage_id)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _similarity(left: Iterable[float], right: Iterable[float]) -> float:
    a, b = list(left), list(right)
    length = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b, strict=True)) / length if length else 0.0


def log_search(claim_number: str, outcome: SearchOutcome) -> None:
    logger.info(
        "claim_search claim=%s mode=%s cost_usd=%.8f reason=%s",
        claim_number,
        outcome.mode,
        outcome.cost_usd,
        outcome.reason,
    )
