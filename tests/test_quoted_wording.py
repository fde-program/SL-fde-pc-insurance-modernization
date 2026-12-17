"""Policy wording is quoted word for word, and the page points to the full policy
(ticket week2-10).

Every model here is a fake; no key, no network, no ``.env``.
"""

from __future__ import annotations

import pytest
from markupsafe import escape

from app.modernization.claim_question import (
    ANSWER_FALLBACK_BANNER,
    FULL_POLICY_NOTE,
    INSTRUCTIONS,
    misquote,
)
from app.modernization.claim_summary import AnswerRejected
from tests.test_claim_question import ScriptedGateway, answer_section, ask
from tests.test_passage_citations import lines_for

HOME = "JVM-CL-260014"
AUTO = "JVM-CL-260015"
HOME_DOCUMENT = "JVM-DOC-HO-20481-2026"
AUTO_DOCUMENT = "JVM-DOC-PA-18732-2026"
PART_D = f"{AUTO_DOCUMENT}#part-d-coverage-for-damage-to-your-auto"
COVERAGE_E = f"{HOME_DOCUMENT}#section-ii-liability-coverages-coverage-e"
PERILS = f"{HOME_DOCUMENT}#section-i-perils-insured-against"
EXCLUSIONS = f"{HOME_DOCUMENT}#section-i-exclusions"

# The two answers a manual run of the demo questions found: each passed every check
# before this ticket, and each changes what the policy says.
OTHER_DRIVER = "The policy says the insured may recover the deductible from the other driver"
INJURY = "The policy covers bodily injury to an insured person"


def rules_for(app, answer: str, claim_number: str) -> tuple[str, ...]:
    with pytest.raises(AnswerRejected, match="misquoted") as rejected:
        lines_for(app, answer, claim_number)
    return rejected.value.rules


@pytest.mark.parametrize(
    ("claim_number", "line", "cite"),
    [(AUTO, OTHER_DRIVER, PART_D), (HOME, INJURY, COVERAGE_E)],
    ids=["other-driver", "bodily-injury"],
)
def test_the_real_paraphrases_are_rejected(app, claim_number, line, cite):
    rules = rules_for(app, f"- {line}. [{cite}]", claim_number)
    assert any(rule.startswith("not_quoted/") for rule in rules)


@pytest.mark.parametrize(
    ("claim_number", "line", "cite"),
    [
        (AUTO, 'The policy says "the insured may recover the deductible"', PART_D),
        (HOME, 'The policy covers "bodily injury to an insured person"', COVERAGE_E),
    ],
    ids=["other-driver", "bodily-injury"],
)
def test_the_same_paraphrases_in_quotation_marks_are_rejected(app, claim_number, line, cite):
    rules = rules_for(app, f"- {line}. [{cite}]", claim_number)
    assert any(rule.startswith("quote_not_in_passage/") for rule in rules)


def test_a_paraphrase_around_a_short_true_quote_is_rejected(app):
    line = 'The policy says the insured may "recover" the deductible from the other driver'
    rules = rules_for(app, f"- {line}. [{PART_D}]", AUTO)
    assert any(rule.startswith("words_outside_quote/") for rule in rules)


def test_a_quote_from_another_passage_is_rejected(app):
    line = 'The policy says "Damage caused by a tree, limb or branch thrown by wind"'
    rules = rules_for(app, f"- {line}. [{EXCLUSIONS}]", HOME)
    assert any(rule.startswith("quote_not_in_passage/") for rule in rules)


@pytest.mark.parametrize(
    ("claim_number", "line", "cite"),
    [
        (
            AUTO,
            'The policy says "When another driver is legally responsible, we may recover our '
            'payment from them, and we return the deductible to you from what we recover"',
            PART_D,
        ),
        (
            HOME,
            'The policy says "we pay damages an insured is legally liable for"',
            COVERAGE_E,
        ),
        # Case, spacing, markdown, curly quotes and an ellipsis don't matter.
        (
            HOME,
            "The policy says “damage caused by a **tree**, limb or  branch "
            "... is covered as windstorm”",
            PERILS,
        ),
    ],
    ids=["other-driver", "coverage-e", "loose-formatting"],
)
def test_a_word_for_word_quote_is_shown(app, claim_number, line, cite):
    (shown,) = lines_for(app, f"- {line}. [{cite}]", claim_number)
    assert shown.text.startswith("The policy ")
    assert shown.text.split()[-1] == f"{line.split()[-1]}."
    assert [source.source_id for source in shown.sources] == [cite]


def test_a_quote_is_shown_on_the_page_with_its_passage_link(client, app):
    quote = (
        'The policy says "When another driver is legally responsible, we may recover our '
        'payment from them, and we return the deductible to you from what we recover".'
    )
    app.state.model_gateway = ScriptedGateway(f"- {quote} [{PART_D}]")
    section = answer_section(ask(client, "Do I still pay the deductible?", AUTO).text)
    assert ANSWER_FALLBACK_BANNER not in section
    assert str(escape(quote)) in section
    assert f'href="/claims/{AUTO}/documents/{PART_D}"' in section


def test_the_paraphrase_falls_back_on_the_page(client, app):
    app.state.model_gateway = ScriptedGateway(f"- {OTHER_DRIVER}. [{PART_D}]")
    section = answer_section(ask(client, "Do I still pay the deductible?", AUTO).text)
    assert ANSWER_FALLBACK_BANNER in section
    assert OTHER_DRIVER not in section


def test_a_line_citing_no_passage_needs_no_quote(app):
    (line,) = lines_for(app, "- A branch was seen on the garage roof. [JVM-EV-260042]", HOME)
    assert line.text == "A branch was seen on the garage roof."


def test_the_model_is_told_to_quote_word_for_word():
    assert "word for word in double quotation marks" in INSTRUCTIONS
    assert "Never paraphrase policy wording" in INSTRUCTIONS


def test_the_instructions_show_a_right_quote_and_a_wrong_paraphrase(app):
    right = (
        'The policy says "we may recover our payment from them, and we return the deductible '
        f'to you from what we recover." [{PART_D}]'
    )
    wrong = f"{OTHER_DRIVER}. [{PART_D}]"
    assert f"Right, the passage's own words in quotation marks:\n{right}\n" in INSTRUCTIONS
    assert (
        "Wrong, a paraphrase that changes who recovers what; never write a line like this:"
        f"\n{wrong}" in INSTRUCTIONS
    )
    # The examples meet the rule they teach: the right one is shown, the wrong one isn't.
    (shown,) = lines_for(app, right, AUTO)
    assert shown.sources[0].source_id == PART_D
    with pytest.raises(AnswerRejected, match="misquoted"):
        lines_for(app, wrong, AUTO)


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ("The policy says wind is covered", "not_quoted"),
        ('The policy says "hail is excluded"', "quote_not_in_passage"),
        ('Coverage E says "we pay damages"', None),
        ('The policy says "We pay damages" ... "and provide a defense"', None),
    ],
)
def test_misquote_names_only_the_rule(line, code):
    wording = ["Coverage E: we pay damages ... up to the limit shown, and provide a defense."]
    assert misquote(line, wording) == code


# The listed passages point to the full policy.


def test_the_listed_passages_point_to_the_full_policy(client, app):
    section = answer_section(ask(client, "Are my bikes covered?").text)
    assert str(escape(FULL_POLICY_NOTE)) in section
    assert "Only the 5 closest passages are shown." in FULL_POLICY_NOTE
    link = f'href="/claims/{HOME}/documents/{HOME_DOCUMENT}"'
    note = section.split("data-full-policy", 1)[1].split("</p>", 1)[0]
    assert link in note
    assert client.get(f"/claims/{HOME}/documents/{HOME_DOCUMENT}").status_code == 200
