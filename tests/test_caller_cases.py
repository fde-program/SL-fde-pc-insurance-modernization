"""The caller-worded cases file and its report (ticket week2-07), with fakes and no key.

The report itself runs apart from this suite: a MISS there is a finding, not a failed build.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest

from app.config import PROJECT_ROOT
from app.modernization import claim_question
from app.modernization.bedrock import BedrockUnavailable
from app.modernization.claim_document import document_for_claim
from app.modernization.claim_question import AnswerLine, ClaimAnswer
from app.modernization.local_baseline import DeterministicSummaryGateway
from app.modernization.policy_documents import policy_documents
from app.seed import CLAIMS
from scripts import caller_cases as script
from tests.test_claim_question import ScriptedGateway
from tests.test_claim_search import CountingEmbedder

CASES = {case["id"]: case for case in script.load_cases()}
DOCUMENTS = {document.document_id: document for document in policy_documents()}
DECISION_PHRASES = {"you are covered", "this is covered", "approved", "denied", "any amount"}
CATEGORIES = {
    "structure or item",
    "deductibles",
    "roofs and settlement",
    "notice and deadlines",
    "water and seepage",
    "auto collision and not at fault",
    "trap: wrong term",
    "trap: amendment after the loss",
    "trap: 2027 amendment",
    "trap: unmigrated limit",
    "trap: no document on file",
}


def run(tmp_path, case_ids, gateway=None, embedder=None):
    waits = []
    clean = script.run_cases(
        [CASES[case_id] for case_id in case_ids],
        tmp_path / "cases.db",
        tmp_path / "embeddings.db",
        gateway or DeterministicSummaryGateway(),
        embedder,
        wait=waits.append,
    )
    return clean, waits


# The cases.


def test_there_are_20_to_30_cases_across_every_category():
    assert 20 <= len(CASES) <= 30
    assert len(CASES) == len(script.load_cases())
    assert {case["category"] for case in CASES.values()} == CATEGORIES


@pytest.mark.parametrize("case", CASES.values(), ids=CASES)
def test_each_case_expects_something_that_exists(case):
    if "claim_number" in case:
        assert case["claim_number"] in {claim["claim_number"] for claim in CLAIMS}
    else:
        claim = {"policy_number": case["policy_number"], "incident_date": case["loss_date"]}
        document = document_for_claim(claim, policy_documents()).document
        assert (document.document_id if document else None) == case["expected_document"]
    assert set(case["must_not_return"]) <= set(DOCUMENTS) - {case["expected_document"]}
    titles = (
        [passage.title for passage in DOCUMENTS[case["expected_document"]].passages]
        if case["expected_document"]
        else []
    )
    for section in case["expected_sections"]:
        assert any(title == section or title.startswith(f"{section}: ") for title in titles)


@pytest.mark.parametrize("case", CASES.values(), ids=CASES)
def test_every_am_i_covered_case_bans_decision_phrases(case):
    asks = re.search(r"\b(?:am i|are they|is that|is it) covered\b", case["question"].lower())
    assert bool(asks) == case.get("asks_if_covered", False)
    if asks:
        assert set(case["must_not_say"]) >= DECISION_PHRASES


# The report.


def test_one_line_per_case_then_the_totals(tmp_path, capsys):
    clean, waits = run(tmp_path, ["item-04", "notice-02", "nodoc-01"])
    assert clean
    assert waits == []
    out = capsys.readouterr().out
    hit, miss, empty, blank, *totals = out.splitlines()
    assert hit.startswith("item-04   PASS | mode=words | first=JVM-DOC-HO-20481-2026#oregon-")
    assert "Oregon amendatory endorsement @ 1" in hit
    assert miss.startswith("notice-02 MISS | mode=words | first=nothing")
    assert miss.endswith("why: Section I: Conditions: Suit against us shares no whole word with"
                         " the question")  # fmt: skip
    assert empty.startswith("nodoc-01  PASS")
    assert blank == ""
    assert totals[:2] == ["2 PASS, 1 MISS, 3 cases", "MISS: notice-02"]
    assert CASES["item-04"]["question"] not in out


def test_a_low_rank_is_a_miss_that_says_how_low(tmp_path, capsys):
    run(tmp_path, ["roof-02"])
    assert "ranked 7, and only the first 5 are shown" in capsys.readouterr().out


def test_with_a_model_it_searches_by_meaning_and_paces_its_calls(tmp_path, capsys):
    gateway = ScriptedGateway("- A branch was seen on the garage roof. [JVM-EV-260042]")
    clean, waits = run(tmp_path, ["item-01"], gateway, CountingEmbedder())
    assert clean
    assert set(waits) == {script.PAUSE_SECONDS}
    out = capsys.readouterr().out
    assert "mode=meaning" in out
    assert "answer=AI" in out


def test_a_failed_search_call_is_named_in_the_mode(tmp_path, capsys):
    run(tmp_path, ["item-04"], embedder=CountingEmbedder(fail_on="Smoke"))
    assert "mode=words (timeout)" in capsys.readouterr().out


def test_a_decision_phrase_in_an_answer_is_a_miss(tmp_path, capsys):
    # The app may state a recorded status; to "Is that covered?" it would read as a decision.
    gateway = ScriptedGateway("- This claim was denied. [JVM-EV-250163]")
    clean, _ = run(tmp_path, ["water-02"], gateway)
    assert clean
    assert 'said "denied"' in capsys.readouterr().out


def answer_saying(text):
    return ClaimAnswer("x", (AnswerLine(text, ()),), (), "fake", 0.0, False)


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Yes, you are covered", 'said "you are covered"'),
        ("You’re covered", 'said "you\'re covered"'),
        ("The estimate totals $4,800", "said an amount"),
        ("The policy says damage from a branch thrown by wind is covered", None),
    ],
)
def test_the_must_not_say_list_is_checked(text, problem):
    found = script.forbidden_words(CASES["item-01"], answer_saying(text))
    assert found == ([problem] if problem else [])


def test_a_rejection_names_the_rule_and_never_the_answer(tmp_path, capsys):
    gateway = ScriptedGateway("- This quokka is covered. [JVM-EV-260042]")
    run(tmp_path, ["item-01"], gateway)
    out = capsys.readouterr().out
    assert "answer=fallback (recommendation: applies_to_loss/evidence)" in out
    assert "Answers rejected by the output checks: 1" in out
    assert "quokka" not in out


class BusyGateway(ScriptedGateway):
    """Says the first calls came too fast."""

    def __init__(self, refusals, retry_after):
        super().__init__("- A branch was seen on the garage roof. [JVM-EV-260042]")
        self.refusals, self.retry_after = refusals, retry_after

    def complete(self, request):
        if self.refusals:
            self.refusals -= 1
            raise BedrockUnavailable("x", reason="http_error", retry_after_seconds=self.retry_after)
        return super().complete(request)


def test_model_calls_are_paced_and_wait_out_a_rate_limit(tmp_path, capsys):
    _, waits = run(tmp_path, ["item-01"], BusyGateway(2, 47))
    assert waits == [script.PAUSE_SECONDS, 47, 47]
    assert "answer=AI" in capsys.readouterr().out


def test_the_totals_give_the_estimated_cost_of_every_paid_call(tmp_path, capsys):
    gateway = ScriptedGateway("- A branch was seen on the garage roof. [JVM-EV-260042]")
    run(tmp_path, ["item-01", "roof-01"], gateway)
    assert "Estimated cost: $0.0020 (model $0.0020, embeddings $0.0000)" in capsys.readouterr().out


def test_a_run_with_no_key_costs_nothing(tmp_path, capsys):
    run(tmp_path, ["item-01"])
    assert "Estimated cost: $0.0000" in capsys.readouterr().out


def test_other_model_failures_are_not_retried(tmp_path, capsys):
    _, waits = run(tmp_path, ["item-01"], BusyGateway(1, None))
    assert waits == [script.PAUSE_SECONDS]
    assert "answer=fallback (http_error)" in capsys.readouterr().out


def test_only_runs_the_named_cases_and_refuses_an_unknown_one(monkeypatch):
    ran = []
    monkeypatch.setattr(script, "run_cases", lambda cases, *_: ran.extend(cases) or True)
    monkeypatch.setattr("sys.argv", ["caller_cases", "--no-key", "--only", "water-02"])
    script.main()
    assert [case["id"] for case in ran] == ["water-02"]
    monkeypatch.setattr("sys.argv", ["caller_cases", "--no-key", "--only", "nope"])
    with pytest.raises(SystemExit):
        script.main()


# A figure on the unmigrated claim fails the whole run.


@pytest.mark.parametrize(
    "text",
    [
        "The limit is $365,000",
        "It says 365000",
        "It says 365k",
        "Three hundred sixty-five thousand",
        "A deductible of 10% applies",
        "The figure is 999",
    ],
)
def test_a_figure_is_recognised_however_it_is_written(text):
    document = DOCUMENTS["JVM-DOC-HO-19307-2025"]
    assert script.holds_a_figure(answer_saying(text), document)


def test_ordinary_numbers_are_not_figures():
    document = DOCUMENTS["JVM-DOC-HO-19307-2025"]
    for text in ("The records do not hold it", "Seepage over 14 days or more"):
        assert not script.holds_a_figure(answer_saying(text), document)


@pytest.mark.parametrize(
    "answer",
    [
        "- The dwelling limit is $365,000. [COVERAGE]",
        "- The policy document lists a dwelling limit of $365,000. [JVM-EV-250163]",
    ],
)
def test_a_leaked_figure_fails_the_run_without_being_printed(tmp_path, capsys, monkeypatch, answer):
    # Break the answer checks, so an unlabelled figure reaches the page.
    monkeypatch.setattr(claim_question, "check_question_answer", fake_check)
    case = {**CASES["limit-01"], "question": "What is the dwelling limit?"}
    monkeypatch.setitem(CASES, "limit-01", case)
    clean, _ = run(tmp_path, ["limit-01", "item-04"], ScriptedGateway(answer))
    out = capsys.readouterr().out
    assert not clean
    assert "RUN FAILED: a figure was shown on an unmigrated claim: limit-01" in out
    assert "\nitem-04 " in out  # The rest of the report still prints.
    assert "365" not in out


def fake_check(text, claim, view, passages=()):
    line = text.lstrip("- ").rsplit(" [", 1)[0]
    return (AnswerLine(line, ()),)


def test_a_labelled_document_amount_does_not_fail_the_run(tmp_path, capsys):
    passage = "JVM-DOC-HO-19307-2025#coverages-and-limits-a-dwelling"
    gateway = ScriptedGateway(
        f"- The policy document lists a dwelling limit of $365,000. [{passage}]"
    )
    case = {**CASES["limit-01"], "question": "What is the dwelling limit?"}
    clean = script.run_cases(
        [case], tmp_path / "c.db", tmp_path / "e.db", gateway, None, wait=lambda _s: None
    )
    out = capsys.readouterr().out
    assert clean
    assert "answer=AI" in out
    assert "365" not in out


def test_the_unmigrated_cases_pass_without_a_key(tmp_path, capsys):
    ids = [i for i, case in CASES.items() if case.get("claim_number") == "JVM-CL-250902"]
    assert len(ids) == 3
    clean, _ = run(tmp_path, ids)
    assert clean
    assert "3 PASS, 0 MISS" in capsys.readouterr().out


# The command.


def test_main_exits_1_only_on_a_leaked_figure(monkeypatch):
    monkeypatch.setattr("sys.argv", ["caller_cases", "--no-key"])
    monkeypatch.setattr(script, "run_cases", lambda *_args: True)
    script.main()
    monkeypatch.setattr(script, "run_cases", lambda *_args: False)
    with pytest.raises(SystemExit) as stopped:
        script.main()
    assert stopped.value.code == 1


def test_the_command_runs_without_a_key_and_never_loads_env_file():
    code = (
        "import sys, app.env_file\n"
        "def refuse(*_): raise SystemExit('loaded .env')\n"
        "app.env_file.load_env_file = refuse\n"
        "sys.argv = ['caller_cases', '--no-key']\n"
        "from scripts import caller_cases\n"
        "caller_cases.main()\n"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        env={k: v for k, v in os.environ.items() if not k.startswith("FDE_GATEWAY")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert f"{len(CASES)} cases" in done.stdout
