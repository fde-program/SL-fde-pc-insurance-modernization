from __future__ import annotations

import logging
import re

import pytest

from app.db import connect
from app.legacy.coverage import coverage_view
from app.modernization.claim_summary import (
    COVERAGE_SOURCE_ID,
    FALLBACK_BANNER,
    RECOMMENDATION_RE,
    REGISTER_SOURCE_ID,
    build_claim_summary,
    redact,
)
from app.modernization.contracts import ModelRequest, ModelResult
from tests.conftest import choose_role, csrf_from

VIEW_CLAIM_ACTORS = ("maya.chen", "eli.brooks", "priya.nair", "theo.martin")
SENTINEL_CLAIM = "JVM-CL-250902"
AMOUNT_RE = re.compile(r"\$\s?[\d,]+(?:\.\d+)?")


NOTE_RE = re.compile(r"^\[(JVM-EV-\d+)\]", re.MULTILINE)


class RecordingGateway:
    """Stands in for a real model and records what it is sent.

    With no scripted answer it replies with one plain, cited line per evidence note.
    """

    def __init__(self, answer: str | None = None) -> None:
        self.answer = answer
        self.requests: list[ModelRequest] = []

    def complete(self, request: ModelRequest) -> ModelResult:
        self.requests.append(request)
        answer = self.answer
        if answer is None:
            notes = NOTE_RE.findall(request.input_text)
            answer = "ABOUT:\n" + "\n".join(f"- A note is on file. [{n}]" for n in notes)
        return ModelResult(
            provider="fake",
            model="fake-model",
            output_text=answer,
            input_units=1,
            output_units=1,
            estimated_cost_usd=0.001,
            fallback_used=False,
        )


class FailingGateway:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def complete(self, request: ModelRequest) -> ModelResult:
        raise self.error


def seeded_claim_numbers(app) -> list[str]:
    with connect(app.state.repositories.database_path) as connection:
        rows = connection.execute("SELECT claim_number FROM claims ORDER BY claim_number")
        return [row["claim_number"] for row in rows]


def summary_section(html: str) -> str:
    start = html.index("data-claim-summary")
    return html[start : html.index("</section>", start)]


def summary_for(app, claim_number: str, gateway):
    claim = app.state.repositories.get_claim(claim_number)
    return claim, build_claim_summary(claim, coverage_view(claim["coverage_snapshot"]), gateway)


@pytest.mark.parametrize("actor_id", VIEW_CLAIM_ACTORS)
def test_every_view_claim_role_sees_the_summary(client, actor_id):
    choose_role(client, actor_id)
    page = client.get("/claims/JVM-CL-260014")
    assert page.status_code == 200
    section = summary_section(page.text)
    assert "What the claim is about and what the evidence says" in section
    assert "Coverage and limits" in section
    assert "What is missing or unclear" in section


def test_local_baseline_shows_the_fallback_banner(client):
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-260014")
    assert FALLBACK_BANNER in summary_section(page.text)


@pytest.mark.parametrize(
    "error", [RuntimeError("upstream failure"), TimeoutError("timed out")], ids=["error", "timeout"]
)
def test_gateway_failure_falls_back_with_banner(client, app, error):
    app.state.model_gateway = FailingGateway(error)
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-260014")
    assert page.status_code == 200
    section = summary_section(page.text)
    assert FALLBACK_BANNER in section
    assert 'href="#JVM-EV-260041"' in section


def test_model_summary_has_no_fallback_banner(client, app):
    app.state.model_gateway = RecordingGateway()
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-260014")
    assert FALLBACK_BANNER not in page.text


def test_summary_build_failure_never_breaks_the_page(client, monkeypatch):
    def broken(*args, **kwargs):
        raise ValueError("unexpected")

    monkeypatch.setattr("app.routes.web.build_claim_summary", broken)
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-260014")
    assert page.status_code == 200
    assert FALLBACK_BANNER in page.text
    assert "Evidence register" in page.text


def test_gateway_never_receives_name_address_or_case_reference(app):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    holder, address = claim["holder_name"], claim["property_address"]
    street = address.split(",", 1)[0]
    claim["evidence"].append(
        {
            "evidence_number": "JVM-EV-999999",
            "title": f"Call with {holder}",
            "body": f"{holder.upper()} at {street} quoted case AS400-771203 and "
            f"as400-884233; mailing address {address}.",
            "status": "RECEIVED",
            "sha256": "0" * 64,
        }
    )
    gateway = RecordingGateway()
    summary = build_claim_summary(claim, coverage_view(claim["coverage_snapshot"]), gateway)

    sent = " ".join(request.input_text for request in gateway.requests)
    shown = " ".join(line.text for line in (*summary.about, *summary.coverage, *summary.gaps))
    for text in (sent, shown):
        assert holder.lower() not in text.lower()
        assert street.lower() not in text.lower()
        assert "as400-" not in text.lower()
    assert "Call with [policyholder]" in sent


REDACT_CLAIM = {
    "holder_name": "Avery J. Holloway",
    "property_address": "418 Lantern Pine Road, Alder Fork, OR",
}


@pytest.mark.parametrize(
    ("text", "redacted"),
    [
        ("Avery called back.", "[policyholder] called back."),
        ("Spoke with Ms. Holloway today.", "Spoke with Ms. [policyholder] today."),
        ("HOLLOWAY'S roof; avery agreed.", "[policyholder]'S roof; [policyholder] agreed."),
        ("Holloway, Avery signed.", "[policyholder], [policyholder] signed."),
        ("Avery J. Holloway signed.", "[policyholder] signed."),
    ],
)
def test_any_part_of_the_name_is_masked_as_a_whole_word(text, redacted):
    assert redact(text, REDACT_CLAIM) == redacted


@pytest.mark.parametrize(
    "text",
    [
        "Averyville hardware supplied the tarp.",  # a name part inside a longer word
        "Section J. of the estimate.",  # an initial
        "Al and Jo inspected the roof.",  # parts of one or two letters
    ],
)
def test_initials_short_parts_and_longer_words_are_left_alone(text):
    claim = {**REDACT_CLAIM, "holder_name": "Al Jo Avery J. Holloway"}
    assert redact(text, claim) == text


def test_a_name_part_never_mangles_an_earlier_mask():
    claim = {"holder_name": "Avery Case", "property_address": "12 Address Lane, Alder Fork, OR"}
    text = "Case AS400-771203 for Avery at 12 Address Lane, Alder Fork, OR."
    assert redact(text, claim) == (
        "[policyholder] [case reference removed] for [policyholder] at [address]."
    )


def test_gateway_never_receives_a_part_of_the_name(app):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    first, *_, last = claim["holder_name"].split()
    claim["evidence"].append(
        {
            "evidence_number": "JVM-EV-999999",
            "title": f"Call with {first}",
            "body": f"Ms. {last} said {first.upper()} would send photos.",
            "status": "RECEIVED",
            "sha256": "0" * 64,
        }
    )
    gateway = RecordingGateway()
    build_claim_summary(claim, coverage_view(claim["coverage_snapshot"]), gateway)
    sent = " ".join(request.input_text for request in gateway.requests)
    for part in (first, last):
        assert not re.search(rf"\b{re.escape(part)}\b", sent, re.IGNORECASE)
    assert "Call with [policyholder]" in sent
    assert "Ms. [policyholder] said [policyholder] would send photos." in sent


class BrokenGateway:
    """A gateway that fails with a fault of this code, not a model failure."""

    def __init__(self, message: str) -> None:
        self.message = message

    def complete(self, request: ModelRequest) -> ModelResult:
        raise KeyError(self.message)


def test_unexpected_fault_falls_back_as_internal_error_and_warns_by_type_only(app, caplog):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    gateway = BrokenGateway(f"{claim['holder_name']} AS400-771203")
    with caplog.at_level(logging.INFO, logger="app.claim_summary"):
        summary = build_claim_summary(claim, coverage_view(claim["coverage_snapshot"]), gateway)
    assert summary.fallback_used is True
    assert summary.fallback_reason == "internal_error"
    records = [r for r in caplog.records if r.name == "app.claim_summary"]
    (warning,) = [r for r in records if r.levelno == logging.WARNING]
    assert warning.getMessage() == "model answer fell back on an unexpected KeyError"
    assert warning.exc_info is None
    assert records[-1].getMessage().endswith("fallback=True reason=internal_error")
    assert claim["holder_name"].lower() not in caplog.text.lower()
    assert "as400-" not in caplog.text.lower()


def test_page_never_sends_or_logs_personal_details_from_evidence(client, app, caplog):
    claim_number = "JVM-CL-260014"
    claim = app.state.repositories.get_claim(claim_number)
    holder, address = claim["holder_name"], claim["property_address"]
    street = address.split(",", 1)[0]

    # Add the note through the real evidence form, as a service rep would.
    choose_role(client, "maya.chen")
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    added = client.post(
        f"/claims/{claim_number}/evidence",
        data={
            "csrf": token,
            "title": f"Call with {holder}",
            "category": "statement",
            "source": "Recorded call transcript simulation",
            "body": f"{holder} confirmed the loss at {address}; the old file is case AS400-123456.",
        },
        follow_redirects=False,
    )
    assert added.status_code == 303
    assert "error=" not in added.headers["location"]
    planted_number = next(
        item["evidence_number"]
        for item in app.state.repositories.get_claim(claim_number)["evidence"]
        if item["title"] == f"Call with {holder}"
    )

    gateway = RecordingGateway()
    app.state.model_gateway = gateway
    choose_role(client, "eli.brooks")
    with caplog.at_level(logging.DEBUG):
        page = client.get(f"/claims/{claim_number}")
    assert page.status_code == 200

    planted = [r for r in gateway.requests if f"[{planted_number}]" in r.input_text]
    assert planted, "The planted note never reached the summary builder."
    sent = " ".join(request.input_text for request in gateway.requests).lower()
    shown = summary_section(page.text).lower()
    logged = caplog.text.lower()
    for text in (sent, shown, logged):
        assert holder.lower() not in text
        assert street.lower() not in text
        assert "as400-123456" not in text
        assert "as400-" not in text


def test_logs_hold_only_claim_model_cost_and_fallback(client, app, caplog):
    claim = app.state.repositories.get_claim(SENTINEL_CLAIM)
    choose_role(client, "eli.brooks")
    with caplog.at_level(logging.INFO, logger="app.claim_summary"):
        client.get(f"/claims/{SENTINEL_CLAIM}")
    messages = [r.getMessage() for r in caplog.records if r.name == "app.claim_summary"]
    assert messages == [
        f"claim_summary claim={SENTINEL_CLAIM} model=extractive-v1 cost_usd=0.000000 fallback=True"
        " reason=no_key"
    ]
    logged = caplog.text.lower()
    assert "as400-" not in logged
    assert claim["holder_name"].lower() not in logged
    assert claim["property_address"].split(",", 1)[0].lower() not in logged


def test_unmigrated_limit_is_a_records_gap_never_a_number(client):
    choose_role(client, "eli.brooks")
    section = summary_section(client.get(f"/claims/{SENTINEL_CLAIM}").text)
    assert "Dwelling: the limit was not migrated from Polaris" in section
    assert "archived Polaris form" in section
    assert "do not hold it" in section
    assert "$" not in section
    assert not re.search(r"\b0\b", section)


def test_every_summary_line_cites_a_record_on_this_claim(client, app):
    choose_role(client, "eli.brooks")
    for claim_number in seeded_claim_numbers(app):
        page = client.get(f"/claims/{claim_number}").text
        section = summary_section(page)
        items = re.findall(r"<li>(.*?)</li>", section, re.DOTALL)
        assert items, claim_number
        evidence = {
            item["evidence_number"]
            for item in app.state.repositories.get_claim(claim_number)["evidence"]
        }
        allowed = evidence | {COVERAGE_SOURCE_ID, REGISTER_SOURCE_ID}
        for item in items:
            cites = re.findall(r'class="summary-cite" href="#([^"]+)"', item)
            assert len(cites) == 1, item
            assert cites[0] in allowed, item
            assert f'id="{cites[0]}"' in page, f"{cites[0]} has no anchor on the page"


def test_every_evidence_note_is_summarized_and_cited(app):
    claim, summary = summary_for(app, "JVM-CL-260014", RecordingGateway())
    assert {line.source_id for line in summary.about} == {
        item["evidence_number"] for item in claim["evidence"]
    }


def test_amounts_appear_only_when_the_cited_note_holds_them(app):
    for claim_number in seeded_claim_numbers(app):
        claim, summary = summary_for(app, claim_number, RecordingGateway())
        bodies = {item["evidence_number"]: item["body"] for item in claim["evidence"]}
        for line in (*summary.about, *summary.gaps):
            for amount in AMOUNT_RE.findall(line.text):
                assert amount in bodies.get(line.source_id, ""), line


def test_summary_never_recommends_a_decision_or_amount(client, app):
    choose_role(client, "eli.brooks")
    for claim_number in seeded_claim_numbers(app):
        section = summary_section(client.get(f"/claims/{claim_number}").text)
        body = section.split("</p>", 1)[1]  # Skip the fixed disclaimer paragraph.
        assert not RECOMMENDATION_RE.search(body), claim_number


def test_recommendation_check_allows_factual_status():
    assert not RECOMMENDATION_RE.search("This claim was denied on 2026-01-04.")
    assert RECOMMENDATION_RE.search("The adjuster should approve this claim.")
    assert RECOMMENDATION_RE.search("We recommend denial.")
    assert RECOMMENDATION_RE.search("Pay $4,800 now.")


def test_summary_lines_drop_leading_migration_tags(client, app):
    choose_role(client, "eli.brooks")
    section = summary_section(client.get(f"/claims/{SENTINEL_CLAIM}").text)
    assert "[AS400 DMS migration" not in section
    assert "Renovation discovery statement: Statement: contractor found dark staining" in section

    for claim_number in seeded_claim_numbers(app):
        gateway = RecordingGateway()
        _, summary = summary_for(app, claim_number, gateway)
        for line in summary.about:
            assert "migration 2026-01-15]" not in line.text, line
        for request in gateway.requests:
            assert "migration 2026-01-15]" not in request.input_text, claim_number


def test_only_a_leading_migration_tag_is_stripped():
    from app.modernization.claim_summary import strip_migration_tag

    assert strip_migration_tag("[AS400 DMS migration 2026-01-15] Estimate: replace skylight.") == (
        "Estimate: replace skylight."
    )
    assert strip_migration_tag("  [as400 dms MIGRATION 2025-12-01]  Statement: x") == "Statement: x"
    # A tag later in the text, or a bracket that is not a migration tag, stays.
    assert strip_migration_tag("Note [AS400 DMS migration 2026-01-15] kept.") == (
        "Note [AS400 DMS migration 2026-01-15] kept."
    )
    assert strip_migration_tag("[Photo 3] Hail spatter.") == "[Photo 3] Hail spatter."
