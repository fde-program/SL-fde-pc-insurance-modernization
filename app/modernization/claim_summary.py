"""Claim summary for the claim page: what the evidence says, coverage, and open gaps.

Rules this module enforces (CLAUDE.md, docs/adr/0002-human-authority.md):

* Policyholder name, address and AS400-* case references never reach a model or a log.
* Coverage is read only through ``app.legacy.coverage`` and never by a model; an
  unmigrated generation-1 limit is reported as a records gap, never as a number.
* Every line cites the record it came from.
* Logs carry only claim number, model, cost and whether the fallback was used.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.legacy.coverage import CoverageLine, CoverageView
from app.modernization.contracts import ClaimSummary, ModelGateway, ModelRequest, SummaryLine
from app.modernization.local_baseline import DeterministicSummaryGateway

logger = logging.getLogger("app.claim_summary")

FALLBACK_BANNER = "AI summary unavailable. Showing the basic summary (not AI)."
FEATURE = "claim-summary"
PROMPT_VERSION = "evidence-line-v1"
MAX_LINE_WORDS = 40
LOCAL_PREFIX = "Deterministic local summary: "

COVERAGE_SOURCE_ID = "coverage-snapshot"
COVERAGE_SOURCE_LABEL = "Coverage snapshot"
REGISTER_SOURCE_ID = "evidence-title"
REGISTER_SOURCE_LABEL = "Evidence register"

CASE_REF_RE = re.compile(r"AS400-[A-Za-z0-9-]+", re.IGNORECASE)
CASE_REF_MASK = "[case reference removed]"
NAME_MASK = "[policyholder]"
ADDRESS_MASK = "[address]"
# Only a tag at the very start of the evidence text, e.g. "[AS400 DMS migration 2026-01-15]".
MIGRATION_TAG_RE = re.compile(r"\A\s*\[[^\]\n]*\bmigration\b[^\]\n]*\]\s*", re.IGNORECASE)


def redact(text: str, claim: dict[str, Any]) -> str:
    """Remove the policyholder's name, address and AS400-* case references."""
    cleaned = CASE_REF_RE.sub(CASE_REF_MASK, text)
    address = (claim.get("property_address") or "").strip()
    # The street line alone (before the first comma) is also an address.
    for value in (address, address.split(",", 1)[0].strip()):
        if len(value) >= 4:
            cleaned = re.sub(re.escape(value), ADDRESS_MASK, cleaned, flags=re.IGNORECASE)
    name = (claim.get("holder_name") or "").strip()
    if len(name) >= 4:
        cleaned = re.sub(re.escape(name), NAME_MASK, cleaned, flags=re.IGNORECASE)
    return cleaned


def strip_migration_tag(body: str) -> str:
    """Drop a leading tag such as "[AS400 DMS migration 2026-01-15]"; keep the rest."""
    return MIGRATION_TAG_RE.sub("", body, count=1)


def evidence_input(evidence: dict[str, Any], claim: dict[str, Any]) -> str:
    """The only text about one evidence record that a gateway receives."""
    return redact(f"{evidence['title']}: {strip_migration_tag(evidence['body'])}", claim)


def _coverage_text(line: CoverageLine, kind: str) -> str:
    if line.amount_usd is None:
        return (
            f"{line.label}: the {kind} was not migrated from Polaris and must be checked "
            "in the archived Polaris form. The records here do not hold it."
        )
    return f"{line.label} {kind}: ${line.amount_usd:,} in the frozen snapshot."


def coverage_lines(view: CoverageView) -> tuple[SummaryLine, ...]:
    lines = [_coverage_text(line, "limit") for line in view.lines]
    lines += [_coverage_text(line, "amount") for line in view.deductibles]
    if not lines:
        lines = ["The frozen coverage snapshot lists no coverage lines."]
    return tuple(SummaryLine(text, COVERAGE_SOURCE_ID, COVERAGE_SOURCE_LABEL) for text in lines)


def gap_lines(claim: dict[str, Any], view: CoverageView) -> tuple[SummaryLine, ...]:
    gaps: list[SummaryLine] = []
    for item in claim["evidence"]:
        number = item["evidence_number"]
        if item["status"] == "RECEIVED":
            gaps.append(SummaryLine(f"{number} has not been reviewed yet.", number, number))
        elif item["status"] == "REJECTED":
            gaps.append(
                SummaryLine(
                    f"{number} was rejected in review; what it says is not confirmed.",
                    number,
                    number,
                )
            )
        if not item.get("sha256"):
            gaps.append(
                SummaryLine(
                    f"{number} has no checksum yet (awaiting backfill), so its integrity "
                    "is unconfirmed.",
                    number,
                    number,
                )
            )
    for line in (*view.lines, *view.deductibles):
        if line.amount_usd is None:
            gaps.append(
                SummaryLine(
                    f"{line.label} is unknown here: it was not migrated from Polaris.",
                    COVERAGE_SOURCE_ID,
                    COVERAGE_SOURCE_LABEL,
                )
            )
    if not claim["evidence"]:
        gaps.append(
            SummaryLine(
                "No evidence has been recorded, so nothing about the loss is confirmed.",
                REGISTER_SOURCE_ID,
                REGISTER_SOURCE_LABEL,
            )
        )
    elif not gaps:
        gaps.append(
            SummaryLine(
                "No unreviewed, rejected or unverified records were found.",
                REGISTER_SOURCE_ID,
                REGISTER_SOURCE_LABEL,
            )
        )
    return tuple(gaps)


def _evidence_lines(
    claim: dict[str, Any], gateway: ModelGateway
) -> tuple[tuple[SummaryLine, ...], str, float, bool]:
    lines: list[SummaryLine] = []
    model = "none"
    cost = 0.0
    fallback_used = False
    for item in claim["evidence"]:
        number = item["evidence_number"]
        result = gateway.complete(
            ModelRequest(
                feature=FEATURE,
                prompt_version=PROMPT_VERSION,
                input_text=evidence_input(item, claim),
                max_output_units=MAX_LINE_WORDS,
                metadata={"claim_number": claim["claim_number"], "evidence_number": number},
            )
        )
        model = result.model
        cost += result.estimated_cost_usd
        fallback_used = fallback_used or result.fallback_used
        text = result.output_text.removeprefix(LOCAL_PREFIX).strip()
        lines.append(SummaryLine(text, number, number))
    return tuple(lines), model, cost, fallback_used


def build_claim_summary(
    claim: dict[str, Any], view: CoverageView, gateway: ModelGateway
) -> ClaimSummary:
    """Build the three-part summary; any gateway failure falls back to the local baseline."""
    try:
        about, model, cost, fallback_used = _evidence_lines(claim, gateway)
    except Exception:  # Any gateway failure falls back; it must never break the page.
        about, model, cost, _ = _evidence_lines(claim, DeterministicSummaryGateway())
        fallback_used = True
    if not claim["evidence"]:
        # No gateway call was made, so nothing here came from a model.
        fallback_used = True
    summary = ClaimSummary(
        claim_number=claim["claim_number"],
        about=about,
        coverage=coverage_lines(view),
        gaps=gap_lines(claim, view),
        model=model,
        estimated_cost_usd=round(cost, 6),
        fallback_used=fallback_used,
    )
    log_summary(summary)
    return summary


def log_summary(summary: ClaimSummary) -> None:
    logger.info(
        "claim_summary claim=%s model=%s cost_usd=%.6f fallback=%s",
        summary.claim_number,
        summary.model,
        summary.estimated_cost_usd,
        summary.fallback_used,
    )
