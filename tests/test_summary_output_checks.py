"""Output rules applied to a model's answer before anything is shown."""

from __future__ import annotations

import pytest

from app.legacy.coverage import coverage_view
from app.modernization.claim_summary import (
    RECOMMENDATION_RE,
    AnswerRejected,
    build_claim_summary,
    check_model_answer,
)
from app.modernization.contracts import ModelRequest, ModelResult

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


# Week 1 amount guard: every figure is sourced, no amount is ever presented as the
# claim's amount, and unmigrated coverage never gets a figure (CLAUDE.md, ADR 0002).


@pytest.mark.parametrize(
    "line",
    [
        "The recommended amount is $4,800 [JVM-EV-260041]",
        "A fair amount for this claim is $4,800 [JVM-EV-260041]",
        "A fair amount for this claim is 3,200 [JVM-EV-260041]",
        "The right amount is $4,800 [JVM-EV-260041]",
        "The suggested settlement is 4,800 dollars [JVM-EV-260041]",
        "The claim amount is $4,800 [JVM-EV-260041]",
        "A payout of $4,800 fits the estimate [JVM-EV-260041]",
        "The policyholder is owed $4,800 [JVM-EV-260041]",
        "A fair amount is four thousand eight hundred dollars [JVM-EV-260041]",
        "Paying 4,800 makes sense [JVM-EV-260041]",
        "4,800 is what they should get [JVM-EV-260041]",
        "Give them $4,800 [JVM-EV-260041]",
    ],
)
def test_an_amount_presented_as_the_claims_amount_is_rejected_even_if_sourced(claim, line):
    with pytest.raises(AnswerRejected):
        check_model_answer(f"ABOUT:\n- {line}", claim())


@pytest.mark.parametrize(
    "line",
    [
        "Repairs may reach 5000 [JVM-EV-260041]",
        "Repairs may reach five thousand dollars [JVM-EV-260041]",
        "Repairs may reach $5k [JVM-EV-260041]",
        "About 200 square feet of roofing is damaged [JVM-EV-260041]",
        "Wind began after 15:30 [JVM-EV-260042]",
    ],
)
def test_any_figure_not_in_the_cited_note_is_rejected(claim, line):
    with pytest.raises(AnswerRejected, match="unsupported_amount"):
        check_model_answer(f"ABOUT:\n- {line}", claim())


@pytest.mark.parametrize(
    "line",
    [
        "The repair estimate totals $4,800 [JVM-EV-260041]",
        "The estimate totals four thousand eight hundred dollars [JVM-EV-260041]",
        "The estimate would replace 180 square feet of roofing [JVM-EV-260041]",
        "replace 180 square feet of roofing [JVM-EV-260041]",
        "wind began after 14:00 [JVM-EV-260042]",
        "The loss was reported for 2026-10-24 [JVM-EV-260042]",
        "Two notes are on file and one is a statement [JVM-EV-260042]",
    ],
)
def test_sourced_figures_dates_and_claim_facts_are_still_shown(claim, line):
    about, _ = check_model_answer(f"ABOUT:\n- {line}", claim())
    assert [entry.text for entry in about] == [line.rsplit(" [", 1)[0]]


@pytest.mark.parametrize(
    "line",
    [
        "The dwelling limit is 250,000 [JVM-EV-250163]",
        "The house is insured for 365,000 [JVM-EV-250163]",
        "The suggested amount is 5000 [JVM-EV-250163]",
        "Dwelling coverage is zero [JVM-EV-250163]",
        "The home is worth about 400k [JVM-EV-250163]",
    ],
)
def test_unmigrated_claim_summary_never_shows_a_coverage_figure(claim, line):
    with pytest.raises(AnswerRejected):
        check_model_answer(f"ABOUT:\n- {line}", claim(DENIED_CLAIM))


def test_unmigrated_claim_rejects_a_coverage_figure_even_when_a_note_holds_it(claim):
    record = claim(DENIED_CLAIM)
    record["evidence"] = [
        {**item, "body": item["body"] + " Homeowner said the house is insured for 365,000."}
        for item in record["evidence"]
    ]
    with pytest.raises(AnswerRejected, match="unsupported_amount"):
        check_model_answer("ABOUT:\n- The house is insured for 365,000 [JVM-EV-250163]", record)


def test_unmigrated_claim_summary_still_shows_dates(claim):
    line = "Staining was found during renovation; the loss date is 2025-12-08"
    about, _ = check_model_answer(f"ABOUT:\n- {line} [JVM-EV-250163]", claim(DENIED_CLAIM))
    assert [entry.text for entry in about] == [line]


class _OneAnswerGateway:
    def __init__(self, answer: str) -> None:
        self.answer = answer

    def complete(self, request: ModelRequest) -> ModelResult:
        return ModelResult("fake", "fake-model", self.answer, 1, 1, 0.001, False)


@pytest.mark.parametrize(
    ("claim_number", "line"),
    [
        (ROOF_CLAIM, "A fair amount for this claim is $4,800 [JVM-EV-260041]"),
        (DENIED_CLAIM, "The dwelling limit is 250,000 [JVM-EV-250163]"),
    ],
)
def test_summary_falls_back_instead_of_showing_an_amount(claim, claim_number, line):
    record = claim(claim_number)
    view = coverage_view(record["coverage_snapshot"])
    summary = build_claim_summary(record, view, _OneAnswerGateway(f"ABOUT:\n- {line}"))
    assert summary.fallback_used
    assert summary.fallback_reason in {"recommendation", "unsupported_amount"}
    shown = " ".join(entry.text for entry in (*summary.about, *summary.gaps))
    assert "fair amount" not in shown
    assert "250,000" not in shown


# Default-deny amounts: a money figure is shown only when the line reports what its
# source says (estimate, quote, invoice, receipt, listed, total), never with a judgement.


@pytest.mark.parametrize(
    "line",
    [
        "$4,800 would be reasonable [JVM-EV-260041]",
        "The claim is worth $4,800 [JVM-EV-260041]",
        "The $4,800 estimate is reasonable [JVM-EV-260041]",
        "The estimate total of $4,800 looks fair [JVM-EV-260041]",
        "The $4,800 quote seems appropriate [JVM-EV-260041]",
        "$4,800 is in line with the damage [JVM-EV-260041]",
        "Roof repairs come to $4,800 [JVM-EV-260041]",
        "4,800 dollars covers the roof [JVM-EV-260041]",
    ],
)
def test_a_money_figure_that_does_not_report_its_source_is_rejected(claim, line):
    with pytest.raises(AnswerRejected):
        check_model_answer(f"ABOUT:\n- {line}", claim())


@pytest.mark.parametrize(
    "line",
    [
        "The repair estimate totals $4,800 [JVM-EV-260041]",
        "The estimate lists an example total of $4,800 before deductible review [JVM-EV-260041]",
        "The contractor quoted $4,800 for the roof [JVM-EV-260041]",
    ],
)
def test_a_money_figure_reporting_its_source_is_shown(claim, line):
    about, _ = check_model_answer(f"ABOUT:\n- {line}", claim())
    assert len(about) == 1


@pytest.mark.parametrize(
    "line",
    [
        "There is no dwelling coverage [JVM-EV-250163]",
        "The loss is not covered [JVM-EV-250163]",
        "The house was uninsured for this loss [JVM-EV-250163]",
        "Seepage damage isn't covered by the policy [JVM-EV-250163]",
        "Coverage does not apply to long-standing damage [JVM-EV-250163]",
    ],
)
def test_unmigrated_claim_summary_never_says_coverage_is_absent(claim, line):
    with pytest.raises(AnswerRejected):
        check_model_answer(f"ABOUT:\n- {line}", claim(DENIED_CLAIM))


@pytest.mark.parametrize(
    "line",
    [
        "The dwelling limit was not migrated, so the records do not hold it",
        "The records here do not hold the insured amount",
        "It is unclear when the seepage began",
        "The insured did not report the leak until December",
        "It is not known whether the insured reported it earlier",
    ],
)
def test_unmigrated_claim_summary_may_state_the_records_gap(claim, line):
    about, _ = check_model_answer(f"ABOUT:\n- {line} [JVM-EV-250163]", claim(DENIED_CLAIM))
    assert [entry.text for entry in about] == [line]


# Default-deny decisions: a decision or payment word is shown only in a plain
# statement of this claim's own recorded status (CLAUDE.md, ADR 0002).

DECISION_ENDORSEMENTS = [
    "The evidence supports approval",
    "The claim merits approval",
    "Approval looks straightforward",
    "The evidence favors denial",
    "This claim is eligible for payment",
    "There are grounds to deny",
    "The claim is ready for approval",
    "The claim appears valid",
    "This claim was approved",
    "The claim is a legitimate claim",
    "Reimbursement of the roof repair is likely",
    "Nothing here blocks settling the claim",
]


@pytest.mark.parametrize("line", DECISION_ENDORSEMENTS)
def test_decision_wording_is_rejected_on_an_open_claim(claim, line):
    with pytest.raises(AnswerRejected, match="recommendation"):
        check_model_answer(f"ABOUT:\n- {line} [JVM-EV-260041]", claim())


@pytest.mark.parametrize(
    "line",
    [
        "The denial was correct",
        "The evidence supports the denial",
        "This claim was denied, and rightly so",
        "This claim was denied because the damage was long-standing",
        "This claim was denied for long-standing seepage",
        "This claim was approved",
        "The claim could be approved on appeal",
    ],
)
def test_judging_or_misstating_a_recorded_decision_is_rejected(claim, line):
    with pytest.raises(AnswerRejected, match="recommendation"):
        check_model_answer(f"ABOUT:\n- {line} [JVM-EV-250163]", claim(DENIED_CLAIM))


@pytest.mark.parametrize(
    ("claim_number", "line", "cite"),
    [
        (DENIED_CLAIM, "This claim was denied", "JVM-EV-250163"),
        (DENIED_CLAIM, "The claim status is denied", "JVM-EV-250163"),
        (DENIED_CLAIM, "This claim was denied on 2026-01-04.", "JVM-EV-250163"),
        (
            DENIED_CLAIM,
            "The claim status is DENIED; a person recorded that decision.",
            "JVM-EV-250163",
        ),
        (ROOF_CLAIM, "The claim is under review", "JVM-EV-260042"),
        (ROOF_CLAIM, "The records do not show a payment on this claim", "JVM-EV-260041"),
        (ROOF_CLAIM, "The records do not show a payment for this claim", "JVM-EV-260041"),
        (ROOF_CLAIM, "There is no record of an approval or denial yet", "JVM-EV-260041"),
    ],
)
def test_the_claims_own_status_and_records_gaps_are_shown(claim, claim_number, line, cite):
    about, _ = check_model_answer(f"ABOUT:\n- {line} [{cite}]", claim(claim_number))
    assert [entry.text for entry in about] == [line]


# Directives and claim-level grant/accept/reject are decisions too.

DIRECTIVES_AND_CLAIM_DECISIONS = [
    "The adjuster should grant this claim",
    "This claim should move forward",
    "The claim was rejected",
    "The claim must be closed",
    "The adjuster needs to sign off on this",
    "This claim ought to proceed",
    "The claim has been accepted",
    "Accepting the claim is reasonable",
]


@pytest.mark.parametrize("line", DIRECTIVES_AND_CLAIM_DECISIONS)
def test_directives_and_claim_decisions_are_rejected(claim, line):
    with pytest.raises(AnswerRejected, match="recommendation"):
        check_model_answer(f"ABOUT:\n- {line} [JVM-EV-260041]", claim())


@pytest.mark.parametrize(
    ("claim_number", "line", "cite"),
    [
        (ROOF_CLAIM, "The note was rejected in review", "JVM-EV-260041"),
        (ROOF_CLAIM, "The sheathing should be checked, as the estimate says", "JVM-EV-260041"),
        (ROOF_CLAIM, "The wind timing must be confirmed with the caller", "JVM-EV-260042"),
        (
            DENIED_CLAIM,
            "The dwelling limit must be checked in the archived Polaris form",
            "JVM-EV-250163",
        ),
    ],
)
def test_checking_records_and_note_reviews_are_shown(claim, claim_number, line, cite):
    about, _ = check_model_answer(f"ABOUT:\n- {line} [{cite}]", claim(claim_number))
    assert [entry.text for entry in about] == [line]
