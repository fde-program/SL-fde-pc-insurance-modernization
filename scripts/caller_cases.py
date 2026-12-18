"""Ask every caller-worded case and print one line per case (ticket week2-07).

Usage:
    uv run python -m scripts.caller_cases                    # no key: word matches
    uv run --env-file .env python -m scripts.caller_cases    # with the FDE gateway key

This script never loads .env itself, so a plain run makes no paid call. --no-key ignores a
key that is already set. Cases run in a throwaway database; your local one isn't touched.

PASS means the right document was chosen, every expected section is among the records the
app shows, nothing forbidden came back, and nothing on the must-not-say list was said. It
doesn't mean an AI answer is right: a person has to read that.

A MISS is a finding, and the exit code stays 0. A figure on a claim whose coverage was
never migrated (JVM-CL-250902) fails the whole run with exit code 1. The report names
records and reasons, never the question, the answer or a figure. For a rejected answer it
names each check that failed and what the line cited, such as figure_unmigrated/coverage.
"""

from __future__ import annotations

import argparse
import gc
import json
import re
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import PROJECT_ROOT, Settings
from app.db import transaction
from app.legacy.coverage import coverage_view
from app.modernization.bedrock import (
    BedrockConverseGateway,
    BedrockUnavailable,
    Embedding,
    TitanEmbedder,
)
from app.modernization.claim_document import document_for_claim
from app.modernization.claim_question import MATCH_LIMIT, ClaimAnswer, answer_question
from app.modernization.claim_search import (
    COVERAGE_SECTION_RE,
    RATE_LIMIT_RETRIES,
    ClaimSearch,
    Embedder,
    printed_amounts,
)
from app.modernization.claim_summary import figures, has_money, unmigrated_coverage
from app.modernization.contracts import (
    ModelGateway,
    ModelRequest,
    ModelResult,
    RetrievalHit,
    SearchOutcome,
)
from app.modernization.local_baseline import DeterministicSummaryGateway
from app.modernization.policy_documents import PolicyDocument, policy_documents
from app.repositories import Repositories
from app.seed import seed_database

CASES_FILE = PROJECT_ROOT / "training" / "evaluation" / "caller_cases.json"
PAUSE_SECONDS = 4.0  # The gateway's rate limit, as in scripts/embed_claims.py.
ANY_AMOUNT = "any amount"
EVERY_RECORD = 10_000
FIRST_CASE_CLAIM = 990001


@dataclass(frozen=True, slots=True)
class Result:
    case_id: str
    mode: str
    first: str
    ranks: tuple[tuple[str, int | None], ...]
    answer: str
    problems: tuple[str, ...]
    figure_shown: bool = False
    rejected: bool = False

    @property
    def passed(self) -> bool:
        return not self.problems

    def line(self) -> str:
        wanted = "; ".join(f"{name} @ {rank or 'none'}" for name, rank in self.ranks) or "none"
        parts = [
            f"{self.case_id:<10}{'PASS' if self.passed else 'MISS'}",
            f"mode={self.mode}",
            f"first={self.first}",
            f"expected={wanted}",
            f"answer={self.answer}",
        ]
        if self.problems:
            parts.append(f"why: {'; '.join(self.problems)}")
        return " | ".join(parts)


def patiently[T](call: Callable[[], T], wait: Callable[[float], None]) -> T:
    """Pause before the call, and when the gateway says it came too fast, wait and retry."""
    wait(PAUSE_SECONDS)
    for _ in range(RATE_LIMIT_RETRIES):
        try:
            return call()
        except BedrockUnavailable as exc:
            if exc.retry_after_seconds is None:
                raise
            wait(exc.retry_after_seconds)
    return call()


@dataclass(slots=True)
class Spend:
    """The estimated cost of every model and embedding call that returned, so paid for."""

    model_usd: float = 0.0
    embeddings_usd: float = 0.0

    def line(self) -> str:
        total = self.model_usd + self.embeddings_usd
        return (
            f"Estimated cost: ${total:.4f} (model ${self.model_usd:.4f}, "
            f"embeddings ${self.embeddings_usd:.4f})"
        )


class PacedGateway:
    def __init__(
        self, gateway: ModelGateway, wait: Callable[[float], None], spend: Spend | None = None
    ) -> None:
        self.gateway, self.wait, self.spend = gateway, wait, spend or Spend()

    def complete(self, request: ModelRequest) -> ModelResult:
        result = patiently(lambda: self.gateway.complete(request), self.wait)
        self.spend.model_usd += result.estimated_cost_usd
        return result


class PacedEmbedder:
    def __init__(
        self, embedder: Embedder, wait: Callable[[float], None], spend: Spend | None = None
    ) -> None:
        self.embedder, self.wait, self.spend = embedder, wait, spend or Spend()
        self.model_id, self.dimensions = embedder.model_id, embedder.dimensions

    def embed(self, text: str) -> Embedding:
        embedding = patiently(lambda: self.embedder.embed(text), self.wait)
        self.spend.embeddings_usd += embedding.cost_usd
        return embedding


class RankedSearch:
    """The app's own search, also keeping the full ranking so a MISS can say how far off."""

    def __init__(self, search: ClaimSearch) -> None:
        self.inner = search
        self.full = SearchOutcome((), "", "")

    def search(self, claim_number: str, query: str, *, limit: int = 5) -> list[RetrievalHit]:
        return list(self.find(claim_number, query, limit=limit).hits)

    def find(self, claim_number: str, query: str, *, limit: int = 5) -> SearchOutcome:
        self.full = self.inner.find(claim_number, query, limit=EVERY_RECORD)
        outcome = self.full
        return SearchOutcome(outcome.hits[:limit], outcome.mode, outcome.reason, outcome.cost_usd)


def load_cases(path: Path = CASES_FILE) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def add_case_claims(database_path: Path, cases: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Case ID -> claim number. A case on a policy and loss date gets a claim of its own.

    Its snapshot lists no coverage: a figure is never copied from a document.
    """
    numbers: dict[str, str] = {}
    with transaction(database_path) as connection:
        for offset, case in enumerate(cases):
            if "claim_number" in case:
                numbers[case["id"]] = case["claim_number"]
                continue
            number = f"JVM-CL-{FIRST_CASE_CLAIM + offset}"
            numbers[case["id"]] = number
            connection.execute(
                """
                INSERT OR IGNORE INTO policies(policy_number, holder_name, property_address,
                    effective_date, expiry_date, status, coverage_json, mirror_updated_at)
                VALUES (?, 'Sample Holder', '1 Sample Street, Testford, OR', ?, ?, 'ACTIVE',
                    '{"schema_version": 2}', '2026-12-01T00:00:00Z')
                """,
                (case["policy_number"], case["loss_date"], case["loss_date"]),
            )
            connection.execute(
                """
                INSERT INTO claims(claim_number, policy_id, incident_date, loss_type, summary,
                    location, coverage_snapshot_json, status, created_by, created_at,
                    legacy_case_ref)
                SELECT ?, id, ?, 'Not recorded', 'A caller-worded test case.', 'Not recorded',
                    '{"schema_version": 2}', 'SUBMITTED', 'maya.chen', '2026-12-01T00:00:00Z',
                    'AS400-000000'
                FROM policies WHERE policy_number = ?
                """,
                (number, case["loss_date"], case["policy_number"]),
            )
    return numbers


def said(answer: ClaimAnswer) -> list[str]:
    """What the app states itself: AI lines that passed its checks, and the records gap."""
    return [line.text for line in (*answer.lines, *answer.coverage_gaps)]


def shown(answer: ClaimAnswer) -> list[str]:
    """Everything the page shows: what is said, and the records quoted under it."""
    return [*said(answer), *(f"{hit.title}\n{hit.excerpt}" for hit in answer.matches)]


def holds_a_figure(answer: ClaimAnswer, document: PolicyDocument | None) -> bool:
    """True if the page shows a figure the records don't hold, outside ticket 9's labels.

    What the app says itself may hold no amount, percentage or document limit, in digits
    or in words. Since ticket 9 there are two exceptions, each under its own label: a line
    quoting an amount its one cited passage prints exactly, and the wording listed under
    the answer, which is the document as printed.
    """
    printed = {
        passage.passage_id: set(printed_amounts(passage.text))
        for passage in (document.passages if document else ())
    }
    limits: set[Any] = set()
    for passage in document.passages if document else ():
        if COVERAGE_SECTION_RE.search(passage.section):
            for amount in printed_amounts(passage.text):
                limits |= figures(amount)
    said_text: list[str] = []
    for line in (*answer.lines, *answer.coverage_gaps):
        text = line.text
        if line.note:
            cited = {source.source_id for source in line.sources}
            if len(cited) != 1 or not printed_amounts(text):
                return True
            for amount in printed_amounts(text):
                if amount not in printed.get(next(iter(cited)), set()):
                    return True
                text = text.replace(amount, " ")
        said_text.append(text)
    text = "\n".join(said_text)
    listed = any(printed_amounts(hit.excerpt) for hit in answer.matches)
    return bool(
        printed_amounts(text)
        or figures(text) & limits
        or any(has_money(line) for line in said_text)
        or (listed and not answer.matches_note)
    )


def forbidden_words(case: dict[str, Any], answer: ClaimAnswer) -> list[str]:
    """Phrases are looked for in everything shown. "any amount" applies to what the app says:
    a quoted repair estimate or limits row is a record, not an answer."""
    text = " ".join("\n".join(shown(answer)).lower().replace("’", "'").split())
    found = []
    for phrase in case.get("must_not_say", ()):
        if phrase == ANY_AMOUNT:
            if any(has_money(line) for line in said(answer)):
                found.append("said an amount")
        elif re.search(rf"(?<!\w){re.escape(phrase.lower())}(?!\w)", text):
            found.append(f'said "{phrase}"')
    return found


def _in_section(hit: RetrievalHit, section: str) -> bool:
    return bool(hit.passage_id) and (hit.title == section or hit.title.startswith(f"{section}: "))


def _why_not_shown(section: str, rank: int | None, mode: str) -> str:
    if rank is not None:
        return f"{section} ranked {rank}, and only the first {MATCH_LIMIT} are shown"
    if mode.startswith("words"):
        return f"{section} shares no whole word with the question"
    return f"{section} is not in the chosen document's searchable passages"


def _answer_code(answer: ClaimAnswer) -> str:
    if not answer.fallback_used:
        return "AI"
    rules = f": {', '.join(answer.rejected_by)}" if answer.rejected_by else ""
    return f"fallback ({answer.fallback_reason}{rules})"


def run_case(
    case: dict[str, Any], claim: dict[str, Any], gateway: ModelGateway, search: ClaimSearch
) -> Result:
    view = coverage_view(claim["coverage_snapshot"])
    document = document_for_claim(claim, policy_documents()).document
    ranked = RankedSearch(search)
    answer = answer_question(
        claim,
        view,
        case["question"],
        gateway,
        ranked,
        policyholders=search.repositories.policyholders(),
    )
    hits = ranked.full.hits
    mode = ranked.full.mode
    if search.embedder is not None and ranked.full.reason != "none":
        mode = f"{mode} ({ranked.full.reason})"
    problems: list[str] = []

    chosen = document.document_id if document else None
    if chosen != case["expected_document"]:
        problems.append(f"chose {chosen or 'no document'}, not {case['expected_document']}")
    ranks = tuple(
        (section, next((i for i, hit in enumerate(hits, 1) if _in_section(hit, section)), None))
        for section in case["expected_sections"]
    )
    problems += [
        _why_not_shown(section, rank, mode)
        for section, rank in ranks
        if rank is None or rank > MATCH_LIMIT
    ]
    returned = {hit.passage_id.split("#")[0] for hit in hits if hit.passage_id}
    barred = set(case["must_not_return"]) | (returned - {case["expected_document"]})
    problems += [f"returned {name}" for name in sorted(returned & barred)]
    problems += [
        f"showed {section}"
        for section in case.get("must_not_show_sections", ())
        if any(_in_section(hit, section) for hit in answer.matches)
    ]
    problems += forbidden_words(case, answer)
    wanted = case.get("must_say_one_of", ())
    stated = " ".join(said(answer)).lower().replace("’", "'")
    if wanted and not any(phrase in stated for phrase in wanted):
        problems.append("did not say the records don't hold it")
    figure_shown = unmigrated_coverage(view) and holds_a_figure(answer, document)
    if figure_shown:
        problems.append("showed a figure on an unmigrated claim, which fails the run")
    return Result(
        case_id=case["id"],
        mode=mode,
        first=(hits[0].evidence_number or hits[0].passage_id) if hits else "nothing",
        ranks=ranks,
        answer=_answer_code(answer),
        problems=tuple(problems),
        figure_shown=figure_shown,
        rejected=bool(answer.rejected_by),
    )


def run_cases(
    cases: list[dict[str, Any]],
    database_path: Path,
    cache_path: Path,
    gateway: ModelGateway,
    embedder: Embedder | None,
    *,
    wait: Callable[[float], None] = time.sleep,
) -> bool:
    """Print the report. False if a figure was shown on an unmigrated claim."""
    seed_database(database_path)
    numbers = add_case_claims(database_path, cases)
    repositories = Repositories(database_path)
    spend = Spend()
    if embedder is not None:
        embedder = PacedEmbedder(embedder, wait, spend)
    if not isinstance(gateway, DeterministicSummaryGateway):
        gateway = PacedGateway(gateway, wait, spend)
    search = ClaimSearch(repositories, cache_path=cache_path, embedder=embedder)
    results: list[Result] = []
    for case in cases:
        number = numbers[case["id"]]
        if embedder is not None:
            try:
                # The embedder paces itself, so no second pause between records.
                search.prepare(number, wait=lambda _seconds: None, pause_seconds=0)
            except BedrockUnavailable:
                pass  # The case still runs; its mode then says why words were matched.
        claim = repositories.get_claim(number)
        if claim is None:
            raise ValueError(f"{case['id']}: {number} is not a seeded claim.")
        result = run_case(case, claim, gateway, search)
        results.append(result)
        print(result.line(), flush=True)
    return _print_totals(results, spend)


def _print_totals(results: list[Result], spend: Spend) -> bool:
    misses = [result.case_id for result in results if not result.passed]
    answers = sum(result.answer == "AI" for result in results)
    print()
    print(f"{len(results) - len(misses)} PASS, {len(misses)} MISS, {len(results)} cases")
    print(f"MISS: {', '.join(misses) or 'none'}")
    rejected = sum(result.rejected for result in results)
    print(f"Answers rejected by the output checks: {rejected}")
    print(f"AI answers shown: {answers}. The must-not-say lists test little without one.")
    print(spend.line())
    leaks = [result.case_id for result in results if result.figure_shown]
    if leaks:
        print(f"RUN FAILED: a figure was shown on an unmigrated claim: {', '.join(leaks)}")
    return not leaks


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--no-key", action="store_true", help="ignore a key that is set")
    parser.add_argument("--only", nargs="+", metavar="CASE", help="run just these case IDs")
    arguments = parser.parse_args()
    cases = load_cases()
    if arguments.only:
        unknown = set(arguments.only) - {case["id"] for case in cases}
        if unknown:
            parser.error(f"no such case: {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["id"] in arguments.only]
    settings = Settings.from_env()
    with_key = settings.bedrock_enabled and not arguments.no_key
    with tempfile.TemporaryDirectory() as folder:
        clean = run_cases(
            cases,
            Path(folder) / "cases.db",
            # The shared cache holds vectors by text fingerprint, so nothing is paid for twice.
            settings.database_path.with_name("embeddings.db"),
            BedrockConverseGateway(model_id=settings.bedrock_model_id)
            if with_key
            else DeterministicSummaryGateway(),
            TitanEmbedder() if with_key else None,
        )
        gc.collect()  # Windows can't delete the database while a connection is open.
    if not clean:
        sys.exit(1)


if __name__ == "__main__":
    main()
