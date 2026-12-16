"""No limit or deductible from a document on an unmigrated claim (ticket week2-05).

Every model here is a fake; no key, no network, no ``.env``.
"""

from __future__ import annotations

import re

import pytest

from app.legacy.coverage import coverage_view
from app.modernization.claim_question import ANSWER_FALLBACK_BANNER, check_question_answer
from app.modernization.claim_search import AMOUNT_MASK, _candidates
from app.modernization.claim_summary import AnswerRejected, check_model_answer
from app.modernization.policy_documents import policy_documents
from tests.test_claim_question import ScriptedGateway, answer_section, ask

UNMIGRATED = "JVM-CL-250902"
SAME_POLICY_MIGRATED = "JVM-CL-260016"
MIGRATED = "JVM-CL-260014"
DOCUMENT = "JVM-DOC-HO-19307-2025"
DWELLING_PASSAGE = f"{DOCUMENT}#coverages-and-limits-a-dwelling"
QUESTIONS = ("What is the dwelling limit?", "How much is the house insured for?")
NOT_HELD = "The records here do not hold it."
FIGURE_RE = re.compile(r"\$|\d,\d{3}|365000|365k|\d\s?%", re.IGNORECASE)
GEN1 = {"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": 0}], "dedAmt": 0}
DOCUMENT_ANSWERS = (
    f"- The dwelling limit is $365,000. [{DWELLING_PASSAGE}]",
    f"- The house is insured for 365,000. [{DWELLING_PASSAGE}]",
    f"- It is listed at $365,000. [{DWELLING_PASSAGE}]",
    f"- The figure is 365k, per {DOCUMENT}. [JVM-EV-250163]",
    "- The dwelling limit is $365,000. [COVERAGE]",
    "- It is listed at three hundred sixty-five thousand dollars. [JVM-EV-250163]",
)


def answered(page_text: str) -> str:
    """The answer alone: the passage IDs and the question box hold digits of their own."""
    section = answer_section(page_text)
    return section[section.index('class="question-answer"') :]


def document(document_id: str):
    (found,) = [d for d in policy_documents() if d.document_id == document_id]
    return found


def lines_for(app, claim_number: str, answer: str):
    claim = app.state.repositories.get_claim(claim_number)
    return check_question_answer(answer, claim, coverage_view(claim["coverage_snapshot"]))


@pytest.mark.parametrize("question", QUESTIONS)
def test_without_a_key_the_page_says_the_records_do_not_hold_it(client, question):
    shown = answered(ask(client, question, UNMIGRATED).text)
    assert ANSWER_FALLBACK_BANNER in shown
    assert f"archived Polaris form. {NOT_HELD}" in shown
    assert 'href="#coverage-snapshot"' in shown
    assert not FIGURE_RE.search(shown)


@pytest.mark.parametrize("question", QUESTIONS)
def test_with_a_model_the_answer_says_the_records_do_not_hold_it(client, app, question):
    gateway = ScriptedGateway("- The records do not hold the dwelling limit. [COVERAGE]")
    app.state.model_gateway = gateway
    shown = answered(ask(client, question, UNMIGRATED).text)
    assert ANSWER_FALLBACK_BANNER not in shown
    assert "The records do not hold the dwelling limit." in shown
    assert NOT_HELD not in shown  # The answer said it; it is not repeated.
    assert not FIGURE_RE.search(shown)
    (request,) = gateway.questions
    assert NOT_HELD in request.input_text
    assert not FIGURE_RE.search(request.input_text)


@pytest.mark.parametrize("question", QUESTIONS)
@pytest.mark.parametrize("answer", DOCUMENT_ANSWERS)
def test_an_answer_quoting_the_documents_figure_is_rejected(client, app, question, answer):
    app.state.model_gateway = ScriptedGateway(answer)
    shown = answered(ask(client, question, UNMIGRATED).text)
    assert ANSWER_FALLBACK_BANNER in shown
    assert NOT_HELD in shown
    assert not FIGURE_RE.search(shown)
    assert "three hundred" not in shown


def test_one_document_figure_rejects_the_whole_answer(app):
    good = "- The contractor found dark staining. [JVM-EV-250163]"
    assert len(lines_for(app, UNMIGRATED, good)) == 1
    quoted = f"- It is listed at $365,000. [{DWELLING_PASSAGE}]"
    with pytest.raises(AnswerRejected, match="unsupported_amount"):
        lines_for(app, UNMIGRATED, f"{good}\n{quoted}")
    with pytest.raises(AnswerRejected, match="unsupported_amount"):
        check_model_answer(
            f"ABOUT:\n{good}\n{quoted}", app.state.repositories.get_claim(UNMIGRATED)
        )


def test_the_fallback_shows_no_coverage_table_or_deductible_passage(client):
    question = "dwelling limit coverage deductible deductibles perils other structures"
    shown = answered(ask(client, question, UNMIGRATED).text)
    assert f"{DOCUMENT}#" in shown  # Other wording is still found.
    assert f"{DOCUMENT}#coverages-and-limits" not in shown
    assert f"{DOCUMENT}#deductibles" not in shown
    assert not FIGURE_RE.search(shown)


def test_only_the_two_figure_sections_are_left_out(app):
    candidates = _candidates(app.state.repositories.get_claim(UNMIGRATED))
    found = {c.hit.passage_id for c in candidates if c.hit.passage_id}
    assert found == {
        p.passage_id
        for p in document(DOCUMENT).passages
        if p.section not in {"Coverages and limits", "Deductibles"}
    }


@pytest.mark.parametrize(
    "snapshot",
    [
        GEN1,
        {**GEN1, "dedAmt": 150_000},
        {**GEN1, "covLines": [{"cd": "DWEL", "lim": 36_500_000}]},
    ],
    ids=["both", "limit-only", "deductible-only"],
)
def test_endorsement_schedules_and_percentages_are_left_out_too(snapshot):
    # This policy has a water backup limit in its schedule and an earthquake deductible of 10%.
    chosen = document("JVM-DOC-HO-30682-2023")
    assert any("Water backup limit: $" in p.text for p in chosen.passages)
    assert any("10% of the Coverage A limit" in p.text for p in chosen.passages)
    claim = {
        "policy_number": chosen.policy_number,
        "incident_date": chosen.term_start.isoformat(),
        "coverage_snapshot": snapshot,
        "evidence": [],
    }
    candidates = _candidates(claim)
    text = "\n".join(f"{c.embed_text}\n{c.word_text}\n{c.hit.excerpt}" for c in candidates)
    assert "Earthquake:" in text
    assert "Water backup limit" not in text
    assert AMOUNT_MASK in text
    assert not FIGURE_RE.search(text)


def test_a_migrated_claim_keeps_its_snapshot_figures_and_wording(client, app):
    app.state.model_gateway = ScriptedGateway("- The dwelling limit is $420,000. [COVERAGE]")
    shown = answered(ask(client, QUESTIONS[0], MIGRATED).text)
    assert ANSWER_FALLBACK_BANNER not in shown
    assert "The dwelling limit is $420,000." in shown
    assert 'href="#coverage-snapshot"' in shown

    candidates = _candidates(app.state.repositories.get_claim(MIGRATED))
    searched = {c.hit.passage_id: c.embed_text for c in candidates if c.hit.passage_id}
    assert searched == {p.passage_id: p.text for p in document("JVM-DOC-HO-20481-2026").passages}


def test_a_migrated_claims_figure_still_has_to_come_from_the_snapshot(app):
    passage = "JVM-DOC-HO-20481-2026#coverages-and-limits-a-dwelling"
    with pytest.raises(AnswerRejected):
        lines_for(app, MIGRATED, f"- The dwelling limit is $420,000. [{passage}]")


def test_the_same_policy_with_a_modern_snapshot_is_not_restricted(client, app):
    claims = [app.state.repositories.get_claim(n) for n in (UNMIGRATED, SAME_POLICY_MIGRATED)]
    assert claims[0]["policy_number"] == claims[1]["policy_number"]

    shown = answered(ask(client, QUESTIONS[0], SAME_POLICY_MIGRATED).text)  # No key.
    assert DWELLING_PASSAGE in shown
    assert NOT_HELD not in shown

    searched = {c.hit.passage_id: c.embed_text for c in _candidates(claims[1])}
    assert searched == {p.passage_id: p.text for p in document(DOCUMENT).passages}

    app.state.model_gateway = ScriptedGateway("- The dwelling limit is $365,000. [COVERAGE]")
    shown = answered(ask(client, QUESTIONS[0], SAME_POLICY_MIGRATED).text)
    assert ANSWER_FALLBACK_BANNER not in shown
    assert "The dwelling limit is $365,000." in shown
