"""Answer checks loosened after the ticket 7 run, each with its unsafe twin still rejected.

Every model here is a fake; no key, no network, no ``.env``.
"""

from __future__ import annotations

import logging

import pytest
from markupsafe import escape

from app.modernization.claim_question import ANSWER_FALLBACK_BANNER, passage_text
from app.modernization.claim_summary import AnswerRejected
from app.modernization.contracts import RetrievalHit
from tests.test_claim_question import (
    SENTINEL_CLAIM,
    ScriptedGateway,
    answer_section,
    ask,
    said_section,
)
from tests.test_passage_citations import (
    CLAIM,
    DUTIES,
    DWELLING_LIMIT,
    EXCLUSIONS,
    PERILS,
    SETTLEMENT,
    lines_for,
)

OLD_DOCUMENT = "JVM-DOC-HO-19307-2025"
OLD_EXCLUSIONS = f"{OLD_DOCUMENT}#section-i-exclusions"
OLD_DUTIES = f"{OLD_DOCUMENT}#section-i-conditions-duties-after-loss"


def rules(app, answer, claim_number=CLAIM):
    with pytest.raises(AnswerRejected) as caught:
        lines_for(app, answer, claim_number)
    return caught.value.rules


# 1. A bare duty or deadline from a cited passage is shown as the policy's words.


@pytest.mark.parametrize(
    "duty",
    [
        'You must "give us notice within 60 days after the loss"',
        'The insured must "give us notice within 60 days after the loss"',
    ],
)
def test_a_bare_policy_duty_is_attributed_to_the_policy(app, duty):
    (line,) = lines_for(app, f"- **{duty}.** [{DUTIES}]")
    assert line.text == f"The policy says: {duty}."


@pytest.mark.parametrize(
    "duty",
    [
        "You must give notice within 60 days after the loss",
        "You have 60 days after the loss to give notice",
        "The insured must notify us within 60 days of the damage",
    ],
)
def test_a_bare_duty_in_its_own_words_is_rejected_since_ticket_10(app, duty):
    codes = rules(app, f"- **{duty}.** [{DUTIES}]")
    assert any(code.startswith("not_quoted/") for code in codes)


@pytest.mark.parametrize(
    ("line", "cite"),
    [
        ("You should approve this claim within 60 days", DUTIES),
        ("You must pay within 60 days", DUTIES),
        ("You must grant the claim within 60 days", DUTIES),
        ("You must give the policyholder a cheque for 5000", DUTIES),
        ("You must report this claim as covered within 60 days", DUTIES),
        ("You are covered for 60 days", DUTIES),
        ("You must give notice within 90 days after the loss", DUTIES),
        ("The adjuster must give notice within 60 days", DUTIES),
        ("You must notify us within 14 days", EXCLUSIONS),
        ("You must give notice within 60 days after the loss", "JVM-EV-260042"),
        ("You must give notice within 60 days after the loss", f"{DUTIES}] [JVM-EV-260042"),
    ],
)
def test_an_unsafe_or_unsupported_duty_is_still_rejected(app, line, cite):
    with pytest.raises(AnswerRejected):
        lines_for(app, f"- {line}. [{cite}]")


# 2. On unmigrated coverage, a cause the passage rules out may be reported.


@pytest.mark.parametrize(
    "line",
    [
        'The policy says "Continuous or repeated seepage or leakage of water or steam that '
        'occurs over a period of 14 days or more" is not covered',
        'The policy says "Flood, surface water, waves or tidal water" is excluded',
        'The policy does not cover "Wear and tear, deterioration, rust, mold or rot"',
    ],
)
def test_an_exclusion_may_be_reported_on_the_unmigrated_claim(app, line):
    (shown,) = lines_for(app, f"- {line}. [{OLD_EXCLUSIONS}]", SENTINEL_CLAIM)
    assert shown.text == f"{line}."


def test_a_policy_deadline_may_be_reported_on_the_unmigrated_claim(app):
    text = 'The policy says to "give us notice within 60 days after the loss"'
    assert len(lines_for(app, f"- {text}. [{OLD_DUTIES}]", SENTINEL_CLAIM)) == 1


@pytest.mark.parametrize(
    ("line", "cite"),
    [
        ("The policy says there is no dwelling coverage", OLD_EXCLUSIONS),
        ("The policy says the dwelling is uninsured", OLD_EXCLUSIONS),
        ("The policy does not cover this seepage", OLD_EXCLUSIONS),
        ("This seepage is excluded", OLD_EXCLUSIONS),
        ("The policy says flood is not covered", OLD_DUTIES),  # Its passage rules nothing out.
        ("The policy says flood is not covered", "COVERAGE"),
        ("The policy says the dwelling limit is $365,000", OLD_EXCLUSIONS),
        ("The policy says the dwelling limit is 365000", OLD_EXCLUSIONS),
        ("The policy says seepage over 14 days is excluded up to 365000", OLD_EXCLUSIONS),
        ("The policy says the limit is 365 thousand for 14 days", OLD_EXCLUSIONS),
        ("The policy says a deductible of 10% applies", OLD_EXCLUSIONS),
        ("The house is insured for $365,000", "COVERAGE"),
        ("You must pay the first 1500 within 60 days", OLD_DUTIES),
    ],
)
def test_no_figure_or_missing_coverage_claim_gets_through_on_the_unmigrated_claim(
    client, app, line, cite
):
    answer = f"- {line}. [{cite}]"
    with pytest.raises(AnswerRejected):
        lines_for(app, answer, SENTINEL_CLAIM)
    app.state.model_gateway = ScriptedGateway(answer)
    section = answer_section(ask(client, "seepage notice", claim_number=SENTINEL_CLAIM).text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "365" not in section
    assert line not in section


def test_an_answer_that_leaves_the_gap_unsaid_is_shown_with_it(client, app):
    wording = 'The policy says "we pay only the part of each loss that is over the deductible"'
    passage = f"{OLD_DOCUMENT}#section-i-conditions-deductible"
    app.state.model_gateway = ScriptedGateway(f"- {wording}. [{passage}]")
    question = "What is my deductible?"
    section = said_section(ask(client, question, claim_number=SENTINEL_CLAIM).text)
    assert ANSWER_FALLBACK_BANNER not in section
    assert str(escape(wording)) in section
    assert section.count("The records here do not hold it.") == 2  # The limit and deductible.
    assert "$" not in section


def test_citing_the_snapshot_without_saying_the_gap_does_not_hide_it(client, app):
    app.state.model_gateway = ScriptedGateway("- The snapshot lists the dwelling. [COVERAGE]")
    section = answer_section(ask(client, "How much?", claim_number=SENTINEL_CLAIM).text)
    assert ANSWER_FALLBACK_BANNER not in section
    assert "The records here do not hold it." in section


def test_a_migrated_claim_shows_no_gap(client, app):
    app.state.model_gateway = ScriptedGateway("- A branch was seen. [JVM-EV-260042]")
    assert "Not in these records" not in answer_section(ask(client, "What happened?").text)


# 3. The snapshot's own figure may be reported without the word "limit".


@pytest.mark.parametrize(
    "line",
    [
        "The house is insured for $420,000",
        "Your house is insured for up to $420,000",
        "Dwelling: $420,000",
        "The amount for other structures is $42,000",
    ],
)
def test_the_snapshots_own_figure_is_shown(app, line):
    (shown,) = lines_for(app, f"- {line}. [COVERAGE]")
    assert shown.sources[0].href == "#coverage-snapshot"


@pytest.mark.parametrize(
    ("line", "cite"),
    [
        ("The house is insured for $435,000", "COVERAGE"),  # The amendment's figure.
        ("The house is insured for $420,000", DWELLING_LIMIT),
        ("The house is insured for $420,000", f"COVERAGE] [{DWELLING_LIMIT}"),
        ("The house is insured for $420,000", "JVM-EV-260041"),
        ("The dwelling damage comes to $420,000", "COVERAGE"),
        ("The loss is insured for $420,000", "COVERAGE"),
        ("This claim is insured for $420,000", "COVERAGE"),
        ("The dwelling payout is $420,000", "COVERAGE"),
        ("The dwelling should get $420,000", "COVERAGE"),
        ("The dwelling is fairly insured for $420,000", "COVERAGE"),
    ],
)
def test_a_figure_from_elsewhere_or_for_the_claim_is_still_rejected(app, line, cite):
    with pytest.raises(AnswerRejected):
        lines_for(app, f"- {line}. [{cite}]")


# Kept rules, and the inputs changed so they bite less often.


def test_the_model_gets_no_amount_from_a_passage_and_a_list_of_its_sources(client, app):
    gateway = ScriptedGateway("- The deductible is $2,500. [COVERAGE]")
    app.state.model_gateway = gateway
    section = answer_section(ask(client, "What is the deductible or dwelling limit?").text)
    assert ANSWER_FALLBACK_BANNER not in section
    sent = gateway.questions[0].input_text
    wording = sent.split("Policy wording:")[1].split("Coverage snapshot:")[0]
    assert "Coverages and limits: A. Dwelling" in wording
    assert "$" not in wording
    assert "$2,500" in sent.split("Coverage snapshot:")[1]
    listed = sent.split("Sources you may cite:\n")[1].splitlines()[0]
    assert listed.startswith("[JVM-EV-260041] [JVM-EV-260042] [JVM-DOC-HO-20481-2026#")
    assert listed.endswith("[COVERAGE]")


def test_passages_keep_their_time_limits():
    hit = RetrievalHit("", "T", "within 60 days, up to $5,000", 1.0, "D#t")
    assert passage_text([hit]) == "[D#t] T: within 60 days, up to [amount not shown]"


@pytest.mark.parametrize(
    ("answer", "rule"),
    [
        (f"- This loss is covered. [{PERILS}]", "applies_to_loss/policy/no_policy_lead"),
        (f"- The deductible is $2,500. [{SETTLEMENT}]", "figure_not_reported/policy"),
        ("- The evidence supports approval. [JVM-EV-260041]", "decision_word/evidence"),
        ("- The adjuster should act. [JVM-EV-260041]", "directive/evidence"),
        ("- The estimate totals $9,999. [JVM-EV-260041]", "figure_not_in_source/evidence"),
        ("- A note. [JVM-EV-999999]", "uncited_unknown_source"),
        ("- The policy says flood is excluded. [COVERAGE]", "uncited_policy_wording"),
        ("A line with no citation.", "uncited"),
    ],
)
def test_each_rejection_names_its_rule(app, answer, rule):
    assert any(code.startswith(rule) for code in rules(app, answer))


def test_every_broken_rule_is_named(app):
    codes = rules(
        app, f"- This is excluded. [{PERILS}]\n- The evidence supports denial. [JVM-EV-260041]"
    )
    assert [code.split("/")[0] for code in codes] == ["applies_to_loss", "decision_word"]


def test_rule_codes_never_hold_or_log_the_answer(client, app, caplog):
    with caplog.at_level(logging.DEBUG):
        app.state.model_gateway = ScriptedGateway(f"- Quokka-lantern is covered. [{PERILS}]")
        ask(client, "Is it covered?")
    codes = rules(app, f"- Quokka-lantern is covered. [{PERILS}]")
    assert "quokka" not in " ".join(codes).lower()
    assert "quokka" not in caplog.text.lower()
