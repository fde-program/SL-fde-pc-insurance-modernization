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
COVERAGE_B = f"{HOME_DOCUMENT}#section-i-property-coverages-coverage-b-other-structures"
DUTIES = f"{HOME_DOCUMENT}#section-i-conditions-duties-after-loss"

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


def test_the_model_is_told_to_quote_first_word_for_word():
    flat = " ".join(INSTRUCTIONS.split())
    assert "write the quoted words first: copy them word for word" in flat
    assert "Then add only (the policy says) and the passage citation" in flat
    assert "Never paraphrase policy wording" in flat


def test_the_instructions_show_two_homeowners_quotes_and_a_wrong_paraphrase(app):
    right = [
        '"structures on the residence premises set apart from the dwelling by clear space, '
        f'such as a detached garage or shed" (the policy says) [{COVERAGE_B}]',
        f'"give us notice within 60 days after the loss" (the policy says) [{DUTIES}]',
    ]
    wrong = f"The policy says any garage on the property is covered. [{COVERAGE_B}]"
    assert f"{right[0]}\n{right[1]}\n" in INSTRUCTIONS
    assert f"never write a line like this:\n{wrong}\n" in INSTRUCTIONS
    assert "PA-18732" not in INSTRUCTIONS  # The auto example is gone.
    # The examples meet the rule they teach: both right lines are shown, the wrong isn't.
    for line in right:
        (shown,) = lines_for(app, line, HOME)
        assert shown.text.startswith('The policy says "')
    with pytest.raises(AnswerRejected):
        lines_for(app, wrong, HOME)


def test_a_quote_first_line_meets_the_same_rule(app):
    misquoted = '"the insured may recover the deductible" (the policy says)'
    rules = rules_for(app, f"- {misquoted}. [{PART_D}]", AUTO)
    assert any(rule.startswith("quote_not_in_passage/") for rule in rules)
    added = (
        '"we may recover our payment from them" (the policy says) and you get the '
        "deductible back right away"
    )
    with pytest.raises(AnswerRejected):
        lines_for(app, f"- {added}. [{PART_D}]", AUTO)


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


UNMIGRATED = "JVM-CL-250902"
UNMIGRATED_DOCUMENT = "JVM-DOC-HO-19307-2025"
DOCUMENTS = (HOME_DOCUMENT, AUTO_DOCUMENT, UNMIGRATED_DOCUMENT)
TREE_QUOTE = 'The policy says "damage caused by a tree, limb or branch ... is covered as windstorm"'
BRANCH = "- A branch was seen on the garage roof. [JVM-EV-260042]"
PART_D_QUOTE = (
    'The policy says "When another driver is legally responsible, we may recover our '
    'payment from them, and we return the deductible to you from what we recover"'
)


@pytest.mark.parametrize(
    ("claim_number", "document", "question", "answer"),
    [
        (HOME, HOME_DOCUMENT, "Are my bikes covered?", BRANCH),
        (HOME, HOME_DOCUMENT, "Is the tree damage covered?", f"- {TREE_QUOTE}. [{PERILS}]"),
        (HOME, HOME_DOCUMENT, "Do I still pay the deductible?", BRANCH),
        (AUTO, AUTO_DOCUMENT, "Do I still pay the deductible?", f"- {PART_D_QUOTE}. [{PART_D}]"),
        (
            UNMIGRATED,
            UNMIGRATED_DOCUMENT,
            "What is the dwelling limit?",
            "- The records do not hold the dwelling limit. [COVERAGE]",
        ),
        (HOME, HOME_DOCUMENT, "Are my bikes covered?", None),
    ],
    ids=["home-bikes", "home-tree", "home-deductible", "auto-other-driver", "unmigrated", "no-key"],
)
def test_the_listed_passages_point_to_the_full_policy(
    client, app, claim_number, document, question, answer
):
    if answer is not None:
        app.state.model_gateway = ScriptedGateway(answer)
    section = answer_section(ask(client, question, claim_number).text)
    # A scripted answer is shown; with no key the labeled local fallback runs.
    assert (ANSWER_FALLBACK_BANNER in section) == (answer is None)
    assert str(escape(FULL_POLICY_NOTE)) in section
    assert "Only the 5 closest passages are shown." in FULL_POLICY_NOTE
    note = section.split("data-full-policy", 1)[1].split("</p>", 1)[0]
    assert f'href="/claims/{claim_number}/documents/{document}"' in note
    for other in DOCUMENTS:
        if other != document:
            assert other not in note
    assert client.get(f"/claims/{claim_number}/documents/{document}").status_code == 200
