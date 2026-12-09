"""Output rules applied to a model's answer before anything is shown."""

from __future__ import annotations

import pytest

from app.modernization.claim_summary import (
    RECOMMENDATION_RE,
    AnswerRejected,
    check_model_answer,
)

ROOF_CLAIM = "JVM-CL-260014"  # JVM-EV-260041 holds "$4,800"; JVM-EV-260042 holds no amount.
DENIED_CLAIM = "JVM-CL-250902"  # Decided by a human; JVM-EV-250163.


@pytest.fixture
def claim(app):
    def load(claim_number: str = ROOF_CLAIM):
        return app.state.repositories.get_claim(claim_number)

    return load


def test_keeps_only_lines_citing_one_evidence_number_on_this_claim(claim):
    answer = """ABOUT:
- A roofing estimate is on file. [JVM-EV-260041]
- A line with no citation at all.
- A line citing another claim's note. [JVM-EV-260043]
- A line citing a note that does not exist. [JVM-EV-999999]
- A line citing two notes. [JVM-EV-260041] [JVM-EV-260042]
UNCLEAR:
- The cause of the roof damage is not stated. [JVM-EV-260042]"""
    about, unclear = check_model_answer(answer, claim())
    assert [(line.text, line.source_id) for line in about] == [
        ("A roofing estimate is on file.", "JVM-EV-260041")
    ]
    assert [(line.text, line.source_id) for line in unclear] == [
        ("The cause of the roof damage is not stated.", "JVM-EV-260042")
    ]


@pytest.mark.parametrize(
    "line",
    [
        "The estimate gives an example total of $4,800. [JVM-EV-260041]",
        "The estimate gives an example total of $4800. [JVM-EV-260041]",
        "The estimate gives about 4,800 dollars before deductible review. [JVM-EV-260041]",
    ],
)
def test_an_amount_held_by_the_cited_note_is_allowed(claim, line):
    about, _ = check_model_answer(f"ABOUT:\n- {line}", claim())
    assert len(about) == 1


@pytest.mark.parametrize(
    "line",
    [
        "The estimate gives an example total of $5,000. [JVM-EV-260041]",
        "The statement mentions repairs of $4,800. [JVM-EV-260042]",
        "Repairs may reach 4,800 dollars. [JVM-EV-260042]",
        "The deductible of $2,500 applies. [JVM-EV-260041]",
    ],
)
def test_any_other_amount_rejects_the_whole_answer(claim, line):
    answer = f"ABOUT:\n- A roofing estimate is on file. [JVM-EV-260041]\n- {line}"
    with pytest.raises(AnswerRejected):
        check_model_answer(answer, claim())


@pytest.mark.parametrize(
    "line",
    [
        "The adjuster should approve this claim.",
        "We recommend denial.",
        "Pay $4,800 to the policyholder.",
        "Approval is recommended based on the estimate.",
        "The claim should be paid in full.",
        "Approve the claim.",
        "Deny this claim.",
        "I suggest settling for the estimate total.",
        "Denial appears justified.",
    ],
)
def test_recommendations_reject_the_whole_answer(claim, line):
    answer = f"ABOUT:\n- A roofing estimate is on file. [JVM-EV-260041]\n- {line} [JVM-EV-260041]"
    assert RECOMMENDATION_RE.search(line), line
    with pytest.raises(AnswerRejected):
        check_model_answer(answer, claim())


@pytest.mark.parametrize(
    "line",
    [
        "This claim was denied on 2026-01-04.",
        "The claim status is DENIED; a person recorded that decision.",
        "The contractor found staining behind the laundry wall.",
        "It is unclear when the seepage began.",
    ],
)
def test_factual_status_and_plain_findings_are_allowed(claim, line):
    assert not RECOMMENDATION_RE.search(line), line
    about, _ = check_model_answer(f"ABOUT:\n- {line} [JVM-EV-250163]", claim(DENIED_CLAIM))
    assert [entry.text for entry in about] == [line]


def test_an_answer_with_no_usable_lines_is_rejected(claim):
    with pytest.raises(AnswerRejected):
        check_model_answer("UNCLEAR:\n- Nothing is clear. [JVM-EV-260042]", claim())
    with pytest.raises(AnswerRejected):
        check_model_answer("I cannot summarize this claim.", claim())


def test_model_output_is_redacted_too(claim):
    record = claim()
    answer = (
        f"ABOUT:\n- {record['holder_name']} filed case AS400-123456 for the roof. [JVM-EV-260041]"
    )
    about, _ = check_model_answer(answer, record)
    assert record["holder_name"] not in about[0].text
    assert "AS400-123456" not in about[0].text
