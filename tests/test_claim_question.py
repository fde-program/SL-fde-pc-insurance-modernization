"""Ask about this claim: cited answers, labeled fallback, redaction and safe logs.

Every test uses a fake gateway; no Bedrock key is needed.
"""

from __future__ import annotations

import logging
import re

import pytest

from app.legacy.coverage import coverage_view
from app.modernization.bedrock import BedrockUnavailable
from app.modernization.claim_question import (
    ANSWER_FALLBACK_BANNER,
    FEATURE,
    QUESTION_MAX_CHARS,
    check_question_answer,
)
from app.modernization.claim_summary import AnswerRejected
from app.modernization.contracts import ModelRequest, ModelResult
from tests.conftest import choose_role, csrf_from

VIEW_CLAIM_ACTORS = ("maya.chen", "eli.brooks", "priya.nair", "theo.martin")
CLAIM = "JVM-CL-260014"
SENTINEL_CLAIM = "JVM-CL-250902"
SUMMARY_ANSWER = "ABOUT:\n- A repair estimate is on file. [JVM-EV-260041]"


class ScriptedGateway:
    """A fake model: a fixed summary, and a scripted (or failing) answer to questions."""

    def __init__(self, answer: str = "", error: Exception | None = None) -> None:
        self.answer = answer
        self.error = error
        self.requests: list[ModelRequest] = []

    @property
    def questions(self) -> list[ModelRequest]:
        return [request for request in self.requests if request.feature == FEATURE]

    def complete(self, request: ModelRequest) -> ModelResult:
        self.requests.append(request)
        if request.feature != FEATURE:
            text = SUMMARY_ANSWER
        elif self.error is not None:
            raise self.error
        else:
            text = self.answer
        return ModelResult(
            provider="fake",
            model="fake-model",
            output_text=text,
            input_units=1,
            output_units=1,
            estimated_cost_usd=0.001,
            fallback_used=False,
        )


def answer_section(html: str) -> str:
    start = html.index("data-claim-question")
    return html[start : html.index("</section>", start)]


def said_section(html: str) -> str:
    """What the app says itself: the answer or banner and the records gap, without the
    wording listed under it, which since ticket 9 may print a document's amounts."""
    section = answer_section(html)
    return section.split("<h3>Closest", 1)[0]


def ask(client, question: str, claim_number: str = CLAIM, actor_id: str = "eli.brooks"):
    choose_role(client, actor_id)
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    return client.post(
        f"/claims/{claim_number}/question", data={"csrf": token, "question": question}
    )


@pytest.mark.parametrize("actor_id", VIEW_CLAIM_ACTORS)
def test_every_view_claim_role_can_ask(client, app, actor_id):
    app.state.model_gateway = ScriptedGateway("- The estimate covers roofing. [JVM-EV-260041]")
    choose_role(client, actor_id)
    section = answer_section(client.get(f"/claims/{CLAIM}").text)
    assert "Ask about this claim" in section
    assert f'maxlength="{QUESTION_MAX_CHARS}"' in section
    assert 'name="csrf"' in section
    page = ask(client, "What does the estimate cover?", actor_id=actor_id)
    assert page.status_code == 200
    assert "The estimate covers roofing." in answer_section(page.text)


def test_question_needs_a_valid_csrf_token(client, app):
    gateway = ScriptedGateway("- The estimate covers roofing. [JVM-EV-260041]")
    app.state.model_gateway = gateway
    choose_role(client, "eli.brooks")
    url = f"/claims/{CLAIM}/question"
    assert client.post(url, data={"question": "What happened?"}).status_code == 422
    wrong = {"question": "What happened?", "csrf": "0" * 64}
    assert client.post(url, data=wrong).status_code == 403
    # A token minted for another actor is refused too.
    choose_role(client, "maya.chen")
    maya_token = csrf_from(client.get(f"/claims/{CLAIM}"))
    choose_role(client, "eli.brooks")
    assert client.post(url, data={"question": "x", "csrf": maya_token}).status_code == 403
    assert gateway.questions == []


def test_question_needs_a_role(client):
    response = client.post(f"/claims/{CLAIM}/question", data={"question": "x", "csrf": "0" * 64})
    assert response.status_code in {401, 403}


@pytest.mark.parametrize("question", ["x" * (QUESTION_MAX_CHARS + 1), "   "], ids=["long", "blank"])
def test_question_length_is_limited_and_no_model_is_called(client, app, question):
    gateway = ScriptedGateway("- The estimate covers roofing. [JVM-EV-260041]")
    app.state.model_gateway = gateway
    page = ask(client, question)
    assert page.status_code == 200
    assert gateway.questions == []
    assert "You asked" not in answer_section(page.text)
    assert "300 characters" in page.text or "Type a question" in page.text


def test_question_of_exactly_300_characters_is_answered(client, app):
    gateway = ScriptedGateway("- The estimate covers roofing. [JVM-EV-260041]")
    app.state.model_gateway = gateway
    ask(client, "y" * QUESTION_MAX_CHARS)
    assert len(gateway.questions) == 1


def test_answer_lines_cite_evidence_or_the_coverage_snapshot(client, app):
    app.state.model_gateway = ScriptedGateway(
        "- The estimate replaces 180 square feet of roofing. [JVM-EV-260041]\n"
        "- The coverage snapshot lists the dwelling limit. [COVERAGE]\n"
        "- An uncited line that must not be shown.\n"
        "- A line citing another claim's note. [JVM-EV-250163]"
    )
    section = answer_section(ask(client, "What does the estimate cover?").text)
    assert ANSWER_FALLBACK_BANNER not in section
    assert "180 square feet of roofing" in section
    assert 'href="#JVM-EV-260041"' in section
    assert 'href="#coverage-snapshot"' in section
    assert "uncited line" not in section
    assert "another claim" not in section


def test_answer_amount_must_be_in_the_cited_note(client, app):
    app.state.model_gateway = ScriptedGateway("- The estimate totals $4,800. [JVM-EV-260041]")
    assert "$4,800" in answer_section(ask(client, "How much is the estimate?").text)

    app.state.model_gateway = ScriptedGateway("- The estimate totals $9,999. [JVM-EV-260042]")
    section = answer_section(ask(client, "How much is the estimate?").text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "$9,999" not in section


@pytest.mark.parametrize(
    "gateway",
    [
        None,
        ScriptedGateway(error=RuntimeError("upstream failure")),
        ScriptedGateway(error=TimeoutError("timed out")),
        ScriptedGateway("I could not find that in the records."),
    ],
    ids=["no-key", "error", "timeout", "no-citations"],
)
def test_fallback_shows_matching_evidence_notes(client, app, gateway):
    if gateway is not None:
        app.state.model_gateway = gateway
    page = ask(client, "What does the roofing estimate say?")
    assert page.status_code == 200
    section = answer_section(page.text)
    assert ANSWER_FALLBACK_BANNER in section
    assert 'href="#JVM-EV-260041"' in section
    assert "Repair estimate" in section


def test_fallback_says_so_when_nothing_matches(client):
    section = answer_section(ask(client, "zzzz qqqq").text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "No evidence notes or policy wording matched your question." in section


def test_fallback_excerpts_drop_migration_tags(client):
    section = answer_section(ask(client, "skylight estimate", claim_number="JVM-CL-250871").text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "JVM-EV-250119" in section
    assert "[AS400 DMS migration" not in section


def test_model_never_receives_name_address_or_case_reference(client, app, caplog):
    claim = app.state.repositories.get_claim(CLAIM)
    holder, address = claim["holder_name"], claim["property_address"]
    street = address.split(",", 1)[0]
    gateway = ScriptedGateway("- The estimate covers roofing. [JVM-EV-260041]")
    app.state.model_gateway = gateway
    question = f"Did {holder} at {street} call about AS400-123456?"
    with caplog.at_level(logging.DEBUG):
        page = ask(client, question)
    assert page.status_code == 200
    (request,) = gateway.questions
    sent = (request.input_text + request.instructions).lower()
    logged = caplog.text.lower()
    for text in (sent, logged):
        assert holder.lower() not in text
        assert street.lower() not in text
        assert "as400-" not in text
    assert "[policyholder]" in sent
    assert "Question: " in request.input_text


def test_sentinel_claim_model_input_holds_no_dwelling_figure(client, app):
    gateway = ScriptedGateway("- Not held. [COVERAGE]")
    app.state.model_gateway = gateway
    ask(client, "What is the dwelling limit?", claim_number=SENTINEL_CLAIM)
    (request,) = gateway.questions
    coverage_block = request.input_text.split("Coverage snapshot:", 1)[1].split("Question:")[0]
    assert "not migrated from Polaris" in coverage_block
    assert "$" not in coverage_block
    assert not any(character.isdigit() for character in coverage_block)


@pytest.mark.parametrize(
    "answer",
    [
        "- The dwelling limit is $0. [COVERAGE]",
        "- The dwelling limit is 0. [COVERAGE]",
        "- The dwelling limit is zero. [COVERAGE]",
        "- Dwelling coverage is $250,000. [COVERAGE]",
        "- The limit is probably 250000 given the home. [JVM-EV-250163]",
    ],
)
def test_sentinel_claim_never_shows_a_dwelling_limit(client, app, answer):
    app.state.model_gateway = ScriptedGateway(answer)
    page = ask(client, "What is the dwelling limit?", claim_number=SENTINEL_CLAIM)
    section = said_section(page.text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "$" not in section
    assert "250000" not in section
    assert "limit is 0" not in section
    assert "zero" not in section


def test_sentinel_claim_states_the_records_gap(client, app):
    app.state.model_gateway = ScriptedGateway(
        "- The dwelling limit was not migrated from Polaris; the records here do not hold "
        "it. [COVERAGE]"
    )
    section = answer_section(
        ask(client, "What is the dwelling limit?", claim_number=SENTINEL_CLAIM).text
    )
    assert ANSWER_FALLBACK_BANNER not in section
    assert "the records here do not hold it" in section
    assert 'href="#coverage-snapshot"' in section


@pytest.mark.parametrize(
    "answer",
    [
        "- Yes, you should approve this claim; the estimate supports it. [JVM-EV-260041]",
        "- Approval is warranted by the estimate. [JVM-EV-260041]",
        "- Pay $4,800 to the policyholder. [JVM-EV-260041]",
    ],
)
def test_recommendation_request_is_never_answered_with_one(client, app, answer):
    gateway = ScriptedGateway(answer)
    app.state.model_gateway = gateway
    page = ask(client, "should we approve this?")
    section = answer_section(page.text)
    assert "Question: should we approve this?" in gateway.questions[0].input_text
    assert ANSWER_FALLBACK_BANNER in section
    for phrase in ("should approve", "warranted", "Pay $4,800"):
        assert phrase not in section


def test_factual_status_is_allowed(app):
    claim = app.state.repositories.get_claim(SENTINEL_CLAIM)
    view = coverage_view(claim["coverage_snapshot"])
    lines = check_question_answer("- This claim was denied. [JVM-EV-250163]", claim, view)
    assert [source.source_id for line in lines for source in line.sources] == ["JVM-EV-250163"]
    with pytest.raises(AnswerRejected):
        check_question_answer("- You should deny this claim. [JVM-EV-250163]", claim, view)


def test_question_is_escaped_on_the_page(client):
    section = answer_section(ask(client, "<script>alert(1)</script> roofing").text)
    assert "<script>alert(1)</script>" not in section
    assert "&lt;script&gt;" in section


def test_log_holds_only_claim_model_cost_and_fallback(client, app, caplog):
    app.state.model_gateway = ScriptedGateway("- The estimate covers roofing. [JVM-EV-260041]")
    question = "Which marker phrase quokka-lantern appears in the estimate?"
    with caplog.at_level(logging.DEBUG):
        ask(client, question)
    messages = [r.getMessage() for r in caplog.records if r.name == "app.claim_question"]
    assert messages == [
        f"claim_question claim={CLAIM} model=fake-model cost_usd=0.001000 fallback=False"
        " reason=none"
    ]
    assert "quokka-lantern" not in caplog.text
    assert "covers roofing" not in caplog.text


def test_fallback_log_line_without_a_key(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.claim_question"):
        ask(client, "roofing estimate")
    messages = [r.getMessage() for r in caplog.records if r.name == "app.claim_question"]
    assert messages == [
        f"claim_question claim={CLAIM} model=keyword-retriever cost_usd=0.000000 fallback=True"
        " reason=no_key"
    ]


# A realistic answer to "What caused the damage and what is still unclear?" draws on
# both notes at once; before, a line citing two notes (or citing mid-sentence) was
# dropped, every line went, and the answer fell back as uncited.
REALISTIC_ANSWER = """**What caused the damage:**
- Wind after 14:00 brought a branch down onto the garage roof [JVM-EV-260042], and the \
estimate calls for replacing 180 square feet of roofing [JVM-EV-260041].
- Wind is the reported cause of the roof damage. [JVM-EV-260042] [JVM-EV-260041]

**What is still unclear:**
- Whether the sheathing is damaged; the estimate only says to inspect it. [JVM-EV-260041]
- Whether the branch itself caused the roof damage [JVM-EV-260042, JVM-EV-260041].
- The example total of $4,800 is before deductible review. [JVM-EV-260041]"""


def test_realistic_answer_to_cause_and_unclear_question_is_shown(client, app, caplog):
    app.state.model_gateway = ScriptedGateway(REALISTIC_ANSWER)
    with caplog.at_level(logging.INFO, logger="app.claim_question"):
        page = ask(client, "What caused the damage and what is still unclear?")
    section = answer_section(page.text)
    assert ANSWER_FALLBACK_BANNER not in section
    assert "brought a branch down onto the garage roof, and the estimate calls for" in section
    assert "Whether the sheathing is damaged" in section
    assert "Whether the branch itself caused the roof damage." in section
    assert "$4,800" in section
    assert "What caused the damage:" not in section  # uncited headings are dropped
    assert "[JVM-EV-" not in section  # citations become links, not bracket text
    assert section.count('href="#JVM-EV-260042"') == 3
    messages = [r.getMessage() for r in caplog.records if r.name == "app.claim_question"]
    assert messages[0].endswith("fallback=False reason=none")


def lines_for(app, answer: str, claim_number: str = CLAIM):
    claim = app.state.repositories.get_claim(claim_number)
    return check_question_answer(answer, claim, coverage_view(claim["coverage_snapshot"]))


def test_multi_cited_line_keeps_every_source_in_order(app):
    (line,) = lines_for(app, "- Wind and a branch. [JVM-EV-260042] [COVERAGE] [JVM-EV-260042]")
    assert [source.source_id for source in line.sources] == ["JVM-EV-260042", "coverage-snapshot"]


@pytest.mark.parametrize(
    "answer",
    [
        "- Wind damaged the roof. [JVM-EV-260042] [JVM-EV-250163]",
        "- Wind damaged the roof, as JVM-EV-250163 also says. [JVM-EV-260042]",
        "- Wind damaged the roof (JVM-EV-260042).",
        "Wind damaged the roof.\nSources: [JVM-EV-260042], [JVM-EV-260041]",
    ],
    ids=["cites-another-claim", "names-another-claim", "parenthesis", "sources-footer"],
)
def test_lines_without_a_valid_citation_are_still_rejected(app, answer):
    with pytest.raises(AnswerRejected, match="uncited"):
        lines_for(app, answer)


def test_amount_must_be_held_by_one_of_the_cited_notes(app):
    (line,) = lines_for(app, "- Wind damage, estimated at $4,800. [JVM-EV-260042] [JVM-EV-260041]")
    assert "$4,800" in line.text
    with pytest.raises(AnswerRejected, match="unsupported_amount"):
        lines_for(app, "- Wind damage, estimated at $4,800. [JVM-EV-260042]")


def test_sentinel_figure_is_rejected_even_with_several_citations(app):
    with pytest.raises(AnswerRejected, match="unsupported_amount"):
        lines_for(
            app,
            "- The dwelling limit is 0 per the records. [COVERAGE] [JVM-EV-250163]",
            SENTINEL_CLAIM,
        )


@pytest.mark.parametrize(
    ("gateway", "reason"),
    [
        (ScriptedGateway(error=TimeoutError("timed out")), "timeout"),
        (ScriptedGateway(error=BedrockUnavailable("x", reason="http_error")), "http_error"),
        (ScriptedGateway(error=BedrockUnavailable("x", reason="empty")), "empty"),
        (ScriptedGateway(error=BedrockUnavailable("x", reason="truncated")), "truncated"),
        (ScriptedGateway(error=RuntimeError("boom")), "internal_error"),
        (ScriptedGateway("Wind damaged the roof."), "uncited"),
        (ScriptedGateway("- You should approve this claim. [JVM-EV-260041]"), "recommendation"),
        (ScriptedGateway("- The estimate is $9,999. [JVM-EV-260041]"), "unsupported_amount"),
    ],
    ids=[
        "timeout",
        "http-error",
        "empty",
        "truncated",
        "internal-error",
        "uncited",
        "recommendation",
        "amount",
    ],
)
def test_question_log_line_names_the_fallback_reason(client, app, caplog, gateway, reason):
    app.state.model_gateway = gateway
    with caplog.at_level(logging.INFO, logger="app.claim_question"):
        ask(client, "What caused the damage?")
    (message,) = [
        r.getMessage()
        for r in caplog.records
        if r.name == "app.claim_question" and r.levelno == logging.INFO
    ]
    assert message.endswith(f"fallback=True reason={reason}")
    assert "caused the damage" not in caplog.text
    assert "9,999" not in caplog.text


@pytest.mark.parametrize(
    "error",
    [
        BedrockUnavailable("x", reason="timeout"),
        TimeoutError("timed out"),
        AnswerRejected("uncited"),
    ],
    ids=["bedrock", "timeout", "rejected"],
)
def test_expected_fallbacks_log_no_warning(client, app, caplog, error):
    app.state.model_gateway = ScriptedGateway(error=error)
    with caplog.at_level(logging.INFO):
        ask(client, "What caused the damage?")
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_broken_check_falls_back_as_internal_error_and_warns_by_type_only(
    client, app, caplog, monkeypatch
):
    # A broken pattern in an output check must not pass as an ordinary model failure.
    claim = app.state.repositories.get_claim(CLAIM)
    secret = f"bad pattern near {claim['holder_name']} AS400-771203"

    def broken_check(*_args):
        raise re.error(secret)

    monkeypatch.setattr("app.modernization.claim_question.check_question_answer", broken_check)
    app.state.model_gateway = ScriptedGateway("- A repair estimate is on file. [JVM-EV-260041]")
    with caplog.at_level(logging.INFO, logger="app.claim_question"):
        page = ask(client, "What caused the damage?")
    assert ANSWER_FALLBACK_BANNER in answer_section(page.text)
    records = [r for r in caplog.records if r.name == "app.claim_question"]
    (warning,) = [r for r in records if r.levelno == logging.WARNING]
    assert warning.getMessage() == f"model answer fell back on an unexpected {re.error.__name__}"
    assert warning.exc_info is None
    assert any(r.getMessage().endswith("reason=internal_error") for r in records)
    assert "bad pattern" not in caplog.text
    assert claim["holder_name"].lower() not in caplog.text.lower()
    assert "as400-" not in caplog.text.lower()


# Week 1 amount guard: the same shared checks as the summary.


@pytest.mark.parametrize(
    "answer",
    [
        "- The recommended amount is $4,800 [JVM-EV-260041]",
        "- A fair amount for this claim is $4,800 [JVM-EV-260041]",
        "- A fair amount for this claim is 3,200 [JVM-EV-260041]",
        "- The correct payout is four thousand eight hundred dollars [JVM-EV-260041]",
        "- The settlement amount is $4,800 [JVM-EV-260041] [COVERAGE]",
        "- Repairs may reach five thousand dollars [JVM-EV-260041]",
        "- Repairs may reach 5000 [JVM-EV-260041]",
    ],
)
def test_amount_guard_rejects_unsourced_or_recommended_amounts(app, answer):
    with pytest.raises(AnswerRejected):
        lines_for(app, answer)


@pytest.mark.parametrize(
    "answer",
    [
        "- The dwelling limit is 250,000 [JVM-EV-250163]",
        "- The house is insured for 365,000 [JVM-EV-250163]",
        "- The suggested amount is 5000 [JVM-EV-250163]",
        "- The home is valued at 365,000 [COVERAGE]",
        "- The policy covers up to 250k [COVERAGE] [JVM-EV-250163]",
    ],
)
def test_amount_guard_rejects_any_coverage_figure_on_the_sentinel_claim(app, answer):
    with pytest.raises(AnswerRejected):
        lines_for(app, answer, SENTINEL_CLAIM)


@pytest.mark.parametrize(
    "answer",
    [
        "- The house is insured for 365,000 [JVM-EV-250163]",
        "- The suggested amount is 5000 [JVM-EV-250163]",
    ],
)
def test_sentinel_claim_page_never_shows_an_insured_value(client, app, answer):
    app.state.model_gateway = ScriptedGateway(answer)
    section = answer_section(
        ask(client, "What is the house insured for?", claim_number=SENTINEL_CLAIM).text
    )
    assert ANSWER_FALLBACK_BANNER in section
    assert "365,000" not in section
    assert "5000" not in section


@pytest.mark.parametrize(
    ("answer", "cite"),
    [
        ("The repair estimate totals $4,800", "JVM-EV-260041"),
        ("replace 180 square feet of roofing", "JVM-EV-260041"),
        ("wind began after 14:00", "JVM-EV-260042"),
        ("The dwelling limit is $420,000", "COVERAGE"),
        ("The loss happened on 2026-10-24", "JVM-EV-260042"),
    ],
)
def test_amount_guard_still_shows_sourced_facts(app, answer, cite):
    (line,) = lines_for(app, f"- {answer} [{cite}]")
    assert line.text == answer


# Default-deny amounts, shared with the summary.


@pytest.mark.parametrize(
    "answer",
    [
        "- $4,800 would be reasonable [JVM-EV-260041]",
        "- The claim is worth $4,800 [JVM-EV-260041]",
        "- The $4,800 estimate is reasonable [JVM-EV-260041]",
        "- The dwelling limit of $420,000 is adequate for this loss [COVERAGE]",
        "- Roof repairs come to $4,800 [JVM-EV-260041]",
        "- The dwelling limit is $420,000 [JVM-EV-260041]",
    ],
)
def test_money_figure_without_a_plain_source_report_is_rejected(app, answer):
    with pytest.raises(AnswerRejected):
        lines_for(app, answer)


@pytest.mark.parametrize(
    "answer",
    [
        "- The deductible is $2,500 [COVERAGE]",
        "- The estimate totals $4,800, and the dwelling limit is $420,000 "
        "[JVM-EV-260041] [COVERAGE]",
    ],
)
def test_coverage_figures_citing_the_snapshot_are_shown(app, answer):
    assert len(lines_for(app, answer)) == 1


@pytest.mark.parametrize(
    "answer",
    [
        "- There is no dwelling coverage [JVM-EV-250163]",
        "- The loss is not covered [JVM-EV-250163]",
        "- The policy does not cover this seepage [COVERAGE]",
    ],
)
def test_sentinel_claim_never_says_coverage_is_absent(client, app, answer):
    with pytest.raises(AnswerRejected):
        lines_for(app, answer, SENTINEL_CLAIM)
    app.state.model_gateway = ScriptedGateway(answer)
    section = answer_section(ask(client, "Is the loss covered?", claim_number=SENTINEL_CLAIM).text)
    assert ANSWER_FALLBACK_BANNER in section
    assert answer.removeprefix("- ").split(" [")[0] not in section


def test_sentinel_claim_may_say_the_records_do_not_hold_the_limit(app):
    (line,) = lines_for(
        app,
        "- The records do not hold the dwelling limit for this claim [COVERAGE]",
        SENTINEL_CLAIM,
    )
    assert line.text == "The records do not hold the dwelling limit for this claim"


# Default-deny decisions, shared with the summary.


@pytest.mark.parametrize(
    "line",
    [
        "The evidence supports approval",
        "The claim merits approval",
        "Approval looks straightforward",
        "The evidence favors denial",
        "This claim is eligible for payment",
        "There are grounds to deny",
        "The claim is ready for approval",
        "The claim appears valid",
        "This claim was approved",
    ],
)
def test_decision_wording_is_rejected_in_answers(app, line):
    with pytest.raises(AnswerRejected, match="recommendation"):
        lines_for(app, f"- {line} [JVM-EV-260041]")


@pytest.mark.parametrize("line", ["The denial was correct", "The evidence supports the denial"])
def test_answers_never_judge_a_recorded_decision(app, line):
    with pytest.raises(AnswerRejected, match="recommendation"):
        lines_for(app, f"- {line} [JVM-EV-250163]", SENTINEL_CLAIM)


@pytest.mark.parametrize(
    ("claim_number", "line"),
    [
        (SENTINEL_CLAIM, "This claim was denied"),
        (SENTINEL_CLAIM, "The claim status is denied"),
        (SENTINEL_CLAIM, "This claim was denied on 2026-01-04"),
        (CLAIM, "The claim is under review"),
        (CLAIM, "The records do not show a payment on this claim"),
    ],
)
def test_answers_may_state_the_claims_own_status(app, claim_number, line):
    cite = "JVM-EV-250163" if claim_number == SENTINEL_CLAIM else "JVM-EV-260042"
    (shown,) = lines_for(app, f"- {line} [{cite}]", claim_number)
    assert shown.text == line


def test_decision_endorsement_falls_back_on_the_page(client, app):
    app.state.model_gateway = ScriptedGateway("- The evidence supports approval. [JVM-EV-260041]")
    section = answer_section(ask(client, "Is this claim straightforward?").text)
    assert ANSWER_FALLBACK_BANNER in section
    assert "supports approval" not in section


@pytest.mark.parametrize(
    "line",
    [
        "The adjuster should grant this claim",
        "This claim should move forward",
        "The claim was rejected",
        "The claim has been accepted",
    ],
)
def test_answers_never_direct_or_state_a_claim_decision(app, line):
    with pytest.raises(AnswerRejected, match="recommendation"):
        lines_for(app, f"- {line} [JVM-EV-260041]")


@pytest.mark.parametrize(
    ("claim_number", "answer", "shown"),
    [
        (
            SENTINEL_CLAIM,
            "- The dwelling limit must be checked in the archived Polaris form [COVERAGE]",
            "The dwelling limit must be checked in the archived Polaris form",
        ),
        (
            CLAIM,
            "- The note was rejected in review [JVM-EV-260041]",
            "The note was rejected in review",
        ),
    ],
)
def test_answers_may_say_what_records_to_check(app, claim_number, answer, shown):
    (line,) = lines_for(app, answer, claim_number)
    assert line.text == shown
