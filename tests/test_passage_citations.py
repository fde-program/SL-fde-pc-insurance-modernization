"""Answers cite the exact policy passage and never apply it (ticket week2-04).

Every model here is a fake; no key, no network, no ``.env``.
"""

from __future__ import annotations

import html
import re

import pytest
from markupsafe import escape

from app.domain import ROLE_PERMISSIONS, Permission, Role
from app.legacy.coverage import coverage_view
from app.modernization.claim_document import document_for_claim
from app.modernization.claim_question import (
    ANSWER_FALLBACK_BANNER,
    check_question_answer,
)
from app.modernization.claim_search import shown_passages
from app.modernization.claim_summary import AnswerRejected
from app.modernization.policy_documents import policy_documents
from tests.conftest import choose_role
from tests.test_claim_question import ScriptedGateway, answer_section, ask

CLAIM = "JVM-CL-260014"
UNMIGRATED = "JVM-CL-250902"
SAME_POLICY_MIGRATED = "JVM-CL-260016"
DOCUMENT = "JVM-DOC-HO-20481-2026"
PERILS = f"{DOCUMENT}#section-i-perils-insured-against"
COVERAGE_B = f"{DOCUMENT}#section-i-property-coverages-coverage-b-other-structures"
EXCLUSIONS = f"{DOCUMENT}#section-i-exclusions"
SETTLEMENT = f"{DOCUMENT}#section-i-conditions-loss-settlement"
DUTIES = f"{DOCUMENT}#section-i-conditions-duties-after-loss"
SMOKE = f"{DOCUMENT}#oregon-amendatory-endorsement"
DWELLING_LIMIT = f"{DOCUMENT}#coverages-and-limits-a-dwelling"
PAGE = f"/claims/{CLAIM}/documents/{DOCUMENT}"
QUESTION = "Is damage from a branch thrown by wind covered?"
BRANCH = (
    'The policy says "Damage caused by a tree, limb or branch thrown by wind is covered as '
    'windstorm"'
)
NOTE = "- A branch was seen on the garage roof. [JVM-EV-260042]"


def lines_for(app, answer: str, claim_number: str = CLAIM):
    """The checks, with every passage of the claim's document given to the model."""
    claim = app.state.repositories.get_claim(claim_number)
    document = document_for_claim(claim, policy_documents()).document
    return check_question_answer(
        answer,
        claim,
        coverage_view(claim["coverage_snapshot"]),
        shown_passages(document),
    )


def document_links(section: str) -> list[str]:
    return [html.unescape(link) for link in re.findall(r'href="(/claims/[^"]*#[^"]*)"', section)]


def assert_lands_on_its_passage(client, link: str) -> None:
    path, anchor = link.split("#")
    page = client.get(path)
    assert page.status_code == 200
    (passage,) = [
        p for d in policy_documents() for p in d.passages if link.endswith(f"/{p.passage_id}")
    ]
    target = page.text.split(f'id="{anchor}"')
    assert len(target) == 2, "The anchor must be on the page exactly once."
    shown = html.unescape(target[1].split("</section>")[0])
    assert passage.title in shown
    assert passage.text.splitlines()[-1] in shown


# The answer and its links.


def test_policy_lines_link_to_the_exact_passage(client, app):
    gateway = ScriptedGateway(f"- {BRANCH}. [{PERILS}]\n{NOTE}")
    app.state.model_gateway = gateway
    section = answer_section(ask(client, QUESTION).text)
    assert ANSWER_FALLBACK_BANNER not in section
    (line,) = re.findall(rf"<li>{re.escape(str(escape(BRANCH)))}\..*?</li>", section)
    assert f'href="/claims/{CLAIM}/documents/{PERILS}"' in line
    assert f"{DOCUMENT}, Section I: Perils insured against" in line
    assert 'href="#JVM-EV-260042"' in section
    for link in document_links(section):
        assert_lands_on_its_passage(client, link)
    (request,) = gateway.questions
    assert f"[{PERILS}] Section I: Perils insured against:" in request.input_text


def test_policy_wording_without_a_passage_is_not_shown(app):
    for cite in ("JVM-EV-260042", "COVERAGE", DOCUMENT):
        for text in (
            BRANCH,
            "Coverage B includes a detached garage",
            "The policy says you pay only the part over the deductible",
        ):
            (line,) = lines_for(app, f"- {text}. [{cite}]\n{NOTE}")
            assert line.text == "A branch was seen on the garage roof."


@pytest.mark.parametrize(
    "cite",
    [
        "JVM-DOC-HO-20481-2026-A1#section-i-perils-insured-against",
        "JVM-DOC-HO-34968-2026#section-i-perils-insured-against",
        f"{DOCUMENT}#no-such-passage",
        f"{PERILS}] [JVM-DOC-HO-34968-2026#section-i-perils-insured-against",
    ],
    ids=["amendment", "other-policy", "unknown-passage", "one-good-one-bad"],
)
def test_a_line_citing_another_document_is_lost(client, app, cite):
    settled = "The policy says older roofs are settled at actual cash value"
    app.state.model_gateway = ScriptedGateway(
        f"- {BRANCH}. [{cite}]\n- {settled}. [{cite}]\n{NOTE}"
    )
    section = answer_section(ask(client, QUESTION).text)
    assert ANSWER_FALLBACK_BANNER not in section
    assert "A branch was seen on the garage roof." in section
    assert BRANCH not in section
    assert settled not in section
    assert "2026-A1" not in section
    assert "34968" not in section


def test_a_line_naming_another_document_in_its_text_is_lost(app):
    named = f"- The policy says wind is a peril, as in JVM-DOC-HO-34968-2026. [{PERILS}]"
    assert len(lines_for(app, f"{named}\n{NOTE}")) == 1


def test_a_passage_the_model_was_not_given_cannot_be_cited(app):
    claim = app.state.repositories.get_claim(CLAIM)
    view = coverage_view(claim["coverage_snapshot"])
    with pytest.raises(AnswerRejected, match="uncited"):
        check_question_answer(f"- {BRANCH}. [{PERILS}]", claim, view, ())


# Reporting is shown; applying rejects the whole answer.


@pytest.mark.parametrize(
    ("line", "cite"),
    [
        (BRANCH, PERILS),
        (
            'The policy says that "a tree, limb or branch thrown by wind is covered as windstorm"',
            PERILS,
        ),
        (
            'The policy says "We do not insure loss caused by: ... Flood, surface water, waves '
            'or tidal water"',
            EXCLUSIONS,
        ),
        (
            'The policy covers "structures on the residence premises set apart from the '
            'dwelling by clear space, such as a detached garage or shed"',
            COVERAGE_B,
        ),
        ('The policy says to "give us notice within 60 days after the loss"', DUTIES),
        (
            'The policy says "Roof surfaces more than 15 years old on the date of loss are '
            'settled at actual cash value"',
            SETTLEMENT,
        ),
        (
            'The policy says "Wildfire smoke damage to the dwelling is covered under Coverage A"',
            SMOKE,
        ),
    ],
)
def test_lines_that_report_the_wording_are_shown(app, line, cite):
    (shown,) = lines_for(app, f"- {line}. [{cite}]")
    assert shown.text == f"{line}."
    assert [source.source_id for source in shown.sources] == [cite]


@pytest.mark.parametrize(
    "line",
    [
        "This loss is covered under Coverage B",
        "This is excluded",
        "The garage qualifies",
        "The garage falls under Coverage B",
        "The garage is a Coverage B structure",
        "The damage is likely covered",
        "The policy covers this loss",
        "The policy covers the garage",
        "The policy would cover the branch damage",
        "The policy says this loss is covered",
        "The policy says the garage is covered",
        "The policy says the loss is covered",
        "The policy says damage to the garage is covered",
        "The policy says your garage is covered",
        "The policy says wind damage is covered, so the claim qualifies",
        "The policy says damage on October 24, 2026 is covered",
        "The policy says [policyholder]'s garage is covered",
        f"{BRANCH}. This loss is covered",
    ],
)
@pytest.mark.parametrize("cite", [f" [{PERILS}]", " [JVM-EV-260042]", ""])
def test_lines_that_apply_the_wording_reject_the_whole_answer(app, line, cite):
    with pytest.raises(AnswerRejected, match="recommendation"):
        lines_for(app, f"{NOTE}\n- {line}.{cite}")


def test_an_applied_answer_falls_back_on_the_page(client, app):
    app.state.model_gateway = ScriptedGateway(
        f"- {BRANCH}. [{PERILS}]\n- This loss is covered under Coverage B. [{COVERAGE_B}]"
    )
    section = answer_section(ask(client, QUESTION).text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "This loss is covered" not in section


@pytest.mark.parametrize(
    "line",
    [
        "The policy says the adjuster must approve the repair",
        "The policy says the claim merits a payout",
        "The policy says to pay $4,800",
    ],
)
def test_a_report_cannot_carry_a_decision_the_passage_does_not_hold(app, line):
    with pytest.raises(AnswerRejected):
        lines_for(app, f"- {line}. [{PERILS}]")


@pytest.mark.parametrize(
    "line",
    [
        "The estimate covers roofing [JVM-EV-260041]",
        "The roof is covered with a tarp [JVM-EV-260042]",
        "The records do not say whether the loss is covered [COVERAGE]",
    ],
)
def test_ordinary_uses_of_cover_are_still_shown(app, line):
    assert len(lines_for(app, f"- {line}")) == 1


def test_a_heading_that_repeats_the_question_does_not_reject_the_answer(app):
    assert len(lines_for(app, f"**Is the garage covered?**\n{NOTE}")) == 1


def test_a_passage_never_backs_a_coverage_figure(app):
    for text in ("The policy lists $420,000", "The listed total is $420,000"):
        with pytest.raises(AnswerRejected):
            lines_for(app, f"- {text}. [{DWELLING_LIMIT}]")
    (line,) = lines_for(app, "- The policy lists a dwelling limit of $420,000. [COVERAGE]")
    assert line.sources[0].href == "#coverage-snapshot"


# The fallback view.


@pytest.mark.parametrize("question", [QUESTION, "detached garage", "roof deductible notice"])
def test_fallback_passages_link_the_same_way(client, question):
    section = answer_section(ask(client, question).text)
    assert ANSWER_FALLBACK_BANNER in section
    links = document_links(section)
    assert len(links) == section.count('class="passage-text"') > 0
    for link in links:
        assert link.startswith(f"{PAGE}#")
        assert_lands_on_its_passage(client, link)


# The document page.


def test_document_page_shows_its_details_and_no_name_or_address(client, app):
    choose_role(client, "eli.brooks")
    page = client.get(PAGE).text
    for detail in (DOCUMENT, "2026-01-01 to 2026-12-31", "JV-HO 3 (01/24)"):
        assert detail in page
    assert "<dt>Effective</dt><dd>2026-01-01</dd>" in page
    claim = app.state.repositories.get_claim(CLAIM)
    street = claim["property_address"].split(",")[0]
    for private in (*claim["holder_name"].split(), street, "AS400-"):
        assert private.lower() not in page.lower()


@pytest.mark.parametrize("missing", [Permission.VIEW_POLICY, Permission.VIEW_CLAIM])
def test_document_page_is_refused_without_the_permission(client, monkeypatch, missing):
    choose_role(client, "eli.brooks")
    assert client.get(PAGE).status_code == 200
    kept = ROLE_PERMISSIONS[Role.ADJUSTER] - {missing}
    monkeypatch.setitem(ROLE_PERMISSIONS, Role.ADJUSTER, kept)
    refused = client.get(PAGE)
    assert refused.status_code == 403
    assert "Perils insured against" not in refused.text


def test_document_page_is_refused_without_a_role(client):
    refused = client.get(PAGE)
    assert refused.status_code == 401
    assert "Perils insured against" not in refused.text


@pytest.mark.parametrize(
    "path",
    [
        f"/claims/{CLAIM}/documents/{DOCUMENT}-A1",
        f"/claims/{CLAIM}/documents/JVM-DOC-HO-34968-2026",
        f"/claims/JVM-CL-000000/documents/{DOCUMENT}",
    ],
    ids=["amendment", "other-policy", "unknown-claim"],
)
def test_only_the_claims_own_document_opens(client, path):
    choose_role(client, "eli.brooks")
    assert client.get(path).status_code == 404


def test_document_page_labels_amounts_by_claim_not_by_policy(client):
    choose_role(client, "eli.brooks")
    document = "JVM-DOC-HO-19307-2025"
    label = "Any amount below is as this document prints it: not the recorded coverage"
    unmigrated = client.get(f"/claims/{UNMIGRATED}/documents/{document}").text
    assert "$365,000" in unmigrated  # Ticket 9: the passage an answer links to.
    assert label in unmigrated
    shown = client.get(f"/claims/{SAME_POLICY_MIGRATED}/documents/{document}").text
    assert "$365,000" in shown
    assert label not in shown
    assert "come only from its frozen coverage snapshot" in shown
