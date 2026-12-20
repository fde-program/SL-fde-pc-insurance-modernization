"""A labelled quote of a document's amount on an unmigrated claim (ticket week2-09).

docs/adr/0006-document-amounts-on-unmigrated-claims.md: on ``JVM-CL-250902`` the coverage
record keeps saying the limit wasn't migrated. Where the policy document on file prints
an amount, an answer may quote it exactly, labelled as that document's and linked to the
passage, never as the recorded coverage or a coverage decision.

Every model here is a fake; no key, no network, no ``.env``.
"""

from __future__ import annotations

import pytest
from markupsafe import escape

from app.modernization.claim_question import ANSWER_FALLBACK_BANNER, DOCUMENT_AMOUNT_NOTE
from app.modernization.claim_search import printed_amounts
from app.modernization.claim_summary import AnswerRejected
from tests.test_claim_question import ScriptedGateway, answer_section, ask, said_section
from tests.test_passage_citations import lines_for

UNMIGRATED = "JVM-CL-250902"
SAME_POLICY_MIGRATED = "JVM-CL-260016"
MIGRATED = "JVM-CL-260014"
DOCUMENT = "JVM-DOC-HO-19307-2025"
DWELLING = f"{DOCUMENT}#coverages-and-limits-a-dwelling"
DEDUCTIBLE = f"{DOCUMENT}#deductibles-all-perils"
EXCLUSIONS = f"{DOCUMENT}#section-i-exclusions"
# Since ticket 10 the passage's words are quoted as printed, table bars aside.
QUOTE = 'The policy document lists "A. Dwelling $365,000"'
LABEL = DOCUMENT_AMOUNT_NOTE.format(document=DOCUMENT, passage="Coverages and limits: A. Dwelling")
NOT_HELD = "The records here do not hold it."


def rules(app, answer, claim_number=UNMIGRATED):
    with pytest.raises(AnswerRejected) as caught:
        lines_for(app, answer, claim_number)
    return caught.value.rules


# Safe: shown, exactly as printed, labelled and linked.


def test_the_label_says_where_it_comes_from_and_what_it_is_not():
    assert LABEL == (
        f"from policy document {DOCUMENT}, Coverages and limits: A. Dwelling: not the recorded "
        "coverage; an adjuster checks it before use"
    )


@pytest.mark.parametrize(
    ("line", "cite", "passage"),
    [
        (QUOTE, DWELLING, "Coverages and limits: A. Dwelling"),
        ('The policy document lists "A. Dwelling" at "$365,000"', DWELLING, None),
        ('The policy document lists "All perils: $1,500"', DEDUCTIBLE, None),
    ],
)
def test_an_exact_quote_is_shown_with_its_label_and_passage(app, line, cite, passage):
    (shown,) = lines_for(app, f"- {line}. [{cite}]", UNMIGRATED)
    assert shown.text == f"{line}."
    assert shown.note.startswith(f"from policy document {DOCUMENT}, ")
    assert shown.note.endswith(": not the recorded coverage; an adjuster checks it before use")
    if passage:
        assert passage in shown.note
    (source,) = shown.sources
    assert source.href == f"/claims/{UNMIGRATED}/documents/{cite}"


def test_on_the_page_the_coverage_record_still_says_not_migrated(client, app):
    app.state.model_gateway = ScriptedGateway(f"- {QUOTE}. [{DWELLING}]")
    page = ask(client, "What is the dwelling limit?", UNMIGRATED).text
    said = said_section(page)
    assert ANSWER_FALLBACK_BANNER not in said
    assert f"{escape(QUOTE)}. <strong" in said
    assert f"({LABEL})" in said
    assert f'href="/claims/{UNMIGRATED}/documents/{DWELLING}"' in said
    # The records gap is still stated, citing the snapshot, with no number.
    gap = said.split("Not in these records", 1)[1]
    assert NOT_HELD in gap
    assert "$" not in gap
    assert 'href="#coverage-snapshot"' in gap
    summary = page.split('id="coverage-snapshot"', 1)[1].split("</section>", 1)[0]
    assert "not migrated" in summary.lower()
    assert "365" not in summary


def test_the_linked_passage_prints_the_quoted_amount_under_a_label(client, app):
    app.state.model_gateway = ScriptedGateway(f"- {QUOTE}. [{DWELLING}]")
    ask(client, "What is the dwelling limit?", UNMIGRATED)
    page = client.get(f"/claims/{UNMIGRATED}/documents/{DOCUMENT}").text
    passage = page.split('id="coverages-and-limits-a-dwelling"', 1)[1].split("</section>")[0]
    assert "$365,000" in passage
    assert "not the recorded coverage; an adjuster checks it before use" in page


def test_the_model_gets_the_amounts_as_printed_only_on_the_unmigrated_claim(client, app):
    for claim_number, printed in ((UNMIGRATED, True), (SAME_POLICY_MIGRATED, False)):
        gateway = ScriptedGateway("- The records do not hold the dwelling limit. [COVERAGE]")
        app.state.model_gateway = gateway
        ask(client, "What is the dwelling limit?", claim_number)
        wording = gateway.questions[0].input_text.split("Policy wording:")[1]
        wording = wording.split("Coverage snapshot:")[0]
        assert DWELLING in wording
        assert ("$365,000" in wording) is printed


# Unsafe: still rejected, so the fallback is shown and the app says no figure.


@pytest.mark.parametrize(
    ("answer", "rule"),
    [
        # Cited to the coverage snapshot, alone or beside the passage.
        (f"- {QUOTE}. [COVERAGE]", "figure_unmigrated"),
        (f"- {QUOTE}. [{DWELLING}] [COVERAGE]", "figure_unmigrated"),
        ("- The dwelling limit is $365,000. [COVERAGE]", "figure_unmigrated"),
        # Not printed in the cited passage, or not as printed.
        (f"- {QUOTE}. [{DEDUCTIBLE}]", "figure_unmigrated"),
        (f"- {QUOTE}. [{EXCLUSIONS}]", "figure_unmigrated"),
        (f"- The policy document lists a dwelling limit of $360,000. [{DWELLING}]", ""),
        (f"- The policy document lists a dwelling limit of 365,000. [{DWELLING}]", ""),
        (f"- The policy document lists a dwelling limit of $365,000.00. [{DWELLING}]", ""),
        (f"- The policy document lists a dwelling limit of $365k. [{DWELLING}]", ""),
        (f"- The policy document lists a dwelling limit of 365000. [{DWELLING}]", ""),
        (
            f"- The policy document lists a dwelling limit of three hundred sixty-five thousand "
            f"dollars. [{DWELLING}]",
            "",
        ),
        (f"- {QUOTE} and a deductible of $1,500. [{DWELLING}]", ""),
        (f"- {QUOTE}. [{DWELLING}] [JVM-EV-250163]", ""),
        (f"- {QUOTE}, per {DOCUMENT}. [JVM-EV-250163]", ""),
        # Applied to the loss, called the recorded coverage, or said to be covered.
        (f"- {QUOTE}, so this loss is covered. [{DWELLING}]", ""),
        (f"- {QUOTE}, so the damage is covered up to it. [{DWELLING}]", ""),
        (f"- {QUOTE} for this claim. [{DWELLING}]", ""),
        (f"- {QUOTE}, which is your coverage. [{DWELLING}]", "document_amount_applied"),
        (f"- {QUOTE}, the recorded limit. [{DWELLING}]", "document_amount_applied"),
        (f"- {QUOTE}, enough for the repairs. [{DWELLING}]", "document_amount_applied"),
        (f"- {QUOTE}; we should pay up to it. [{DWELLING}]", ""),
        (f"- {QUOTE}, a fair settlement figure. [{DWELLING}]", ""),
        (f"- {QUOTE}. The loss is covered. [{DWELLING}]", ""),
        (f"- Your house is insured for $365,000. [{DWELLING}]", "document_amount_applied"),
        (f"- The dwelling limit is $365,000. [{DWELLING}]", "document_amount_not_reported"),
        (f"- You are covered up to $365,000. [{DWELLING}]", ""),
        (f"- This claim is approved up to $365,000. [{DWELLING}]", ""),
    ],
)
def test_any_other_figure_on_the_unmigrated_claim_is_still_rejected(client, app, answer, rule):
    found = rules(app, answer)
    if rule:
        assert any(code.startswith(rule) for code in found), found
    app.state.model_gateway = ScriptedGateway(answer)
    said = said_section(ask(client, "What is the dwelling limit?", UNMIGRATED).text)
    assert ANSWER_FALLBACK_BANNER in said
    assert NOT_HELD in said
    for figure in ("365", "360", "1,500", "three hundred"):
        assert figure not in said


@pytest.mark.parametrize("amount", ["$365,000", "$1,500", "$365", "365,000", "$365,000.50"])
def test_an_amount_is_read_exactly_without_the_punctuation_after_it(amount):
    assert printed_amounts(f"lists {amount}, then {amount}. And ({amount})") == [amount] * 3


def test_one_unsafe_line_rejects_a_labelled_quote_beside_it(app):
    good = f"- {QUOTE}. [{DWELLING}]"
    assert len(lines_for(app, good, UNMIGRATED)) == 1
    with pytest.raises(AnswerRejected):
        lines_for(app, f"{good}\n- The loss is covered under Coverage A. [{DWELLING}]", UNMIGRATED)


@pytest.mark.parametrize("claim_number", [SAME_POLICY_MIGRATED, MIGRATED])
def test_a_migrated_claim_never_takes_a_figure_from_its_document(app, claim_number):
    document = "JVM-DOC-HO-20481-2026" if claim_number == MIGRATED else DOCUMENT
    figure = "$420,000" if claim_number == MIGRATED else "$365,000"
    line = f"- The policy document lists a dwelling limit of {figure}. "
    with pytest.raises(AnswerRejected):
        lines_for(app, f"{line}[{document}#coverages-and-limits-a-dwelling]", claim_number)


def test_the_fallback_labels_the_amounts_in_the_wording_it_lists(client):
    page = ask(client, "What is the dwelling limit?", UNMIGRATED).text
    listed = answer_section(page).split("<h3>Closest", 1)[1]
    assert DWELLING in listed
    assert "$365,000" in listed
    assert "not the recorded coverage; an adjuster checks it before use" in listed
    said = said_section(page)
    assert "365" not in said
    assert NOT_HELD in said
