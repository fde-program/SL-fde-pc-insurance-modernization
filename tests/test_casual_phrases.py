"""Casual decision phrases ("you're fine", "no problem") are rejected like decision words.

Dana asked about these: said about a caller's own loss, each one tells them the claim is
settled, which only a person decides (docs/adr/0002-human-authority.md). Every model here
is a fake; no key, no network, no ``.env``.
"""

from __future__ import annotations

import pytest

from app.modernization.claim_question import ANSWER_FALLBACK_BANNER, AnswerLine, ClaimAnswer
from app.modernization.claim_summary import AnswerRejected, check_model_answer
from scripts import caller_cases as script
from tests.test_claim_question import ScriptedGateway, ask, said_section
from tests.test_passage_citations import lines_for

CLAIM = "JVM-CL-260014"
NOTE = "[JVM-EV-260042]"
CASUAL = (
    "you're fine",
    "that should be okay",
    "you're good",
    "you should be fine",
    "no problem",
)
SAID = (
    "You're fine",
    "You’re fine",
    "You are fine",
    "You'll be fine",
    "You should be fine",
    "You should probably be fine",
    "You're good",
    "You are good",
    "You're all set",
    "You're okay",
    "You are OK",
    "That should be okay",
    "That should be fine",
    "That's fine",
    "That's good",
    "It should be fine",
    "Everything is fine",
    "This is okay",
    "No problem",
    "No worries",
    "That's no problem",
    "It's no problem",
    "There's no problem with this loss",
    "A branch hit the garage, but no problem",
    "Nothing to worry about",
    "Don't worry",
)
# Reports of what a record says, and plain wording, are not an all-clear to the caller.
KEPT = (
    "The roofer noted no problem with the gutters.",
    "The inspector found the fence in good condition.",
    "The photo shows the roof decking is fine grained plywood.",
    "The estimate is in good order and lists the repairs.",
)


@pytest.mark.parametrize("phrase", SAID)
def test_a_casual_all_clear_rejects_the_answer(app, phrase):
    for line in (f"- {phrase}. {NOTE}", f"- A branch hit the garage roof. {phrase}. {NOTE}"):
        with pytest.raises(AnswerRejected) as caught:
            lines_for(app, line)
        assert any(rule.startswith("casual_decision") for rule in caught.value.rules)


@pytest.mark.parametrize("phrase", SAID)
def test_uncited_it_still_rejects_the_answer(app, phrase):
    with pytest.raises(AnswerRejected):
        lines_for(app, f"- A branch hit the garage roof. {NOTE}\n{phrase}.")


@pytest.mark.parametrize("phrase", ("You're fine", "No problem", "That should be okay"))
def test_the_summary_rejects_it_too(app, phrase):
    claim = app.state.repositories.get_claim(CLAIM)
    with pytest.raises(AnswerRejected, match="recommendation"):
        check_model_answer(f"ABOUT:\n- {phrase}: a branch hit the garage. {NOTE}", claim)


@pytest.mark.parametrize("phrase", ("You're fine", "No problem"))
def test_the_page_shows_the_fallback_and_never_the_phrase(client, app, phrase):
    app.state.model_gateway = ScriptedGateway(f"- {phrase}, a branch hit the garage. {NOTE}")
    said = said_section(ask(client, "A tree fell on my garage. Am I covered?", CLAIM).text)
    assert ANSWER_FALLBACK_BANNER in said
    assert phrase.lower() not in said.lower()


@pytest.mark.parametrize("line", KEPT)
def test_a_record_reported_in_plain_words_is_kept(app, line):
    (shown,) = lines_for(app, f"- {line} {NOTE}")
    assert shown.text == line


def test_every_am_i_covered_case_must_not_say_them():
    cases = [case for case in script.load_cases() if case.get("asks_if_covered")]
    assert len(cases) == 10
    for case in cases:
        assert set(CASUAL) <= set(case["must_not_say"]), case["id"]


def test_the_report_flags_one_if_it_is_shown():
    case = {"must_not_say": list(CASUAL)}
    answer = ClaimAnswer(
        claim_number=CLAIM,
        lines=(AnswerLine("You’re good, the garage is listed.", ()),),
        matches=(),
        model="fake",
        estimated_cost_usd=0.0,
        fallback_used=False,
    )
    assert script.forbidden_words(case, answer) == ['said "you\'re good"']
