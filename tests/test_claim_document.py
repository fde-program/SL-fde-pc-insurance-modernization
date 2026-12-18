"""The right policy document for a loss date (docs/tickets/week2-02-document-for-claim.md)."""

import re
from dataclasses import replace
from datetime import date

import pytest

from app.db import connect
from app.modernization.claim_document import (
    HELD_DOCUMENT_IDS,
    NO_DOCUMENT_MESSAGE,
    UNCLEAR_MESSAGE,
    document_for_claim,
)
from app.modernization.policy_documents import policy_documents
from tests.conftest import choose_role

TODAY = date(2026, 12, 15)


def claim_on(policy_number, loss_date):
    return {"policy_number": policy_number, "incident_date": loss_date}


def chosen_id(policy_number, loss_date, *, today=TODAY, documents=None):
    documents = policy_documents() if documents is None else documents
    choice = document_for_claim(claim_on(policy_number, loss_date), documents, today=today)
    assert (choice.document is None) == bool(choice.message)
    return choice.document.document_id if choice.document else None


@pytest.fixture(scope="module")
def base():
    return next(d for d in policy_documents() if d.document_id == "JVM-DOC-HO-20481-2026")


def version(base, suffix, replaces, effective):
    return replace(
        base,
        document_id=f"{base.document_id}-{suffix}",
        replaces=replaces,
        effective_date=effective,
        issued_date=effective,
    )


@pytest.mark.parametrize(
    ("claim_number", "document_id"),
    [
        ("JVM-CL-260014", "JVM-DOC-HO-20481-2026"),
        ("JVM-CL-250871", "JVM-DOC-HO-17254-2024"),
        ("JVM-CL-250902", "JVM-DOC-HO-19307-2025"),
        ("JVM-CL-260016", "JVM-DOC-HO-19307-2025"),
        ("JVM-CL-260015", "JVM-DOC-PA-18732-2026"),
    ],
)
def test_seeded_claims_get_the_document_in_force_on_the_loss_date(app, claim_number, document_id):
    claim = app.state.repositories.get_claim(claim_number)
    choice = document_for_claim(claim, policy_documents(), today=TODAY)
    assert choice.document is not None
    assert choice.document.document_id == document_id


@pytest.mark.parametrize(
    ("loss_date", "document_id"),
    [
        ("2026-10-27", "JVM-DOC-HO-20481-2026"),
        ("2026-10-28", "JVM-DOC-HO-20481-2026-A1"),
        ("2026-12-31", "JVM-DOC-HO-20481-2026-A1"),
    ],
)
def test_the_amendment_applies_from_its_effective_date(loss_date, document_id):
    assert chosen_id("JVM-HO-20481", loss_date) == document_id


@pytest.mark.parametrize(
    ("loss_date", "document_id"),
    [
        ("2023-06-01", "JVM-DOC-HO-30682-2023"),
        ("2024-01-19", "JVM-DOC-HO-30682-2023"),
        ("2024-01-20", "JVM-DOC-HO-30682-2024"),
    ],
)
def test_a_loss_gets_its_own_term_not_the_renewal(loss_date, document_id):
    assert chosen_id("JVM-HO-30682", loss_date) == document_id


def test_a_2027_amendment_is_not_used_for_a_loss_today():
    assert chosen_id("JVM-HO-36699", TODAY.isoformat()) == "JVM-DOC-HO-36699-2026"


@pytest.mark.parametrize("held", sorted(HELD_DOCUMENT_IDS))
def test_the_2027_amendments_stay_held_after_their_dates_pass(held):
    amendment = next(d for d in policy_documents() if d.document_id == held)
    loss_date = amendment.effective_date.isoformat()
    picked = chosen_id(amendment.policy_number, loss_date, today=date(2027, 12, 31))
    assert picked == amendment.replaces


def test_a_document_issued_after_today_is_never_chosen(base):
    later = replace(
        version(base, "A1", base.document_id, date(2026, 3, 1)), issued_date=date(2026, 12, 16)
    )
    documents = [base, later]
    assert chosen_id("JVM-HO-20481", "2026-06-01", documents=documents) == base.document_id
    tomorrow = date(2026, 12, 16)
    assert (
        chosen_id("JVM-HO-20481", "2026-06-01", documents=documents, today=tomorrow)
        == later.document_id
    )


@pytest.mark.parametrize(
    ("policy_number", "loss_date"),
    [
        ("JVM-HO-30682", "2023-01-19"),  # the day before the first term
        ("JVM-HO-30682", "2025-01-20"),  # the day after the last
        ("JVM-HO-22118", "2026-06-01"),  # no document on file
        ("JVM-HO-20481", "last week"),  # an unreadable loss date
    ],
)
def test_no_qualifying_document_means_no_wording(policy_number, loss_date):
    choice = document_for_claim(claim_on(policy_number, loss_date), policy_documents(), today=TODAY)
    assert choice.document is None
    assert choice.message == NO_DOCUMENT_MESSAGE
    assert choice.message == "No policy document on file covers this claim's loss date."


def test_the_replaces_chain_decides_not_issue_date_or_order(base):
    first = version(base, "A1", base.document_id, date(2026, 3, 1))
    second = replace(
        version(base, "A2", first.document_id, date(2026, 5, 1)), issued_date=date(2026, 2, 1)
    )
    for documents in ([base, first, second], [second, first, base]):
        assert chosen_id("JVM-HO-20481", "2026-04-01", documents=documents) == first.document_id
        assert chosen_id("JVM-HO-20481", "2026-06-01", documents=documents) == second.document_id


def test_the_chain_runs_through_a_version_that_does_not_qualify(base):
    not_yet_issued = replace(
        version(base, "A1", base.document_id, date(2026, 3, 1)), issued_date=date(2027, 1, 5)
    )
    second = version(base, "A2", not_yet_issued.document_id, date(2026, 5, 1))
    documents = [base, not_yet_issued, second]
    assert chosen_id("JVM-HO-20481", "2026-06-01", documents=documents) == second.document_id


def test_two_versions_that_do_not_replace_each_other_are_not_guessed_between(base):
    fork = [
        base,
        version(base, "A1", base.document_id, date(2026, 3, 1)),
        version(base, "A2", base.document_id, date(2026, 5, 1)),
    ]
    choice = document_for_claim(claim_on("JVM-HO-20481", "2026-06-01"), fork, today=TODAY)
    assert choice.document is None
    assert choice.message == UNCLEAR_MESSAGE


def test_versions_that_replace_each_other_do_not_loop(base):
    first = version(base, "A1", f"{base.document_id}-A2", date(2026, 3, 1))
    second = version(base, "A2", first.document_id, date(2026, 5, 1))
    assert chosen_id("JVM-HO-20481", "2026-06-01", documents=[first, second]) is None


def test_every_policy_only_ever_gets_its_own_documents():
    for document in policy_documents():
        claim = claim_on(document.policy_number, document.effective_date.isoformat())
        choice = document_for_claim(claim, policy_documents(), today=TODAY)
        assert choice.document is not None
        assert choice.document.policy_number == document.policy_number
        assert all(p.policy_number == document.policy_number for p in choice.document.passages)


# Claim page.


def policy_section(client, claim_number):
    page = client.get(f"/claims/{claim_number}")
    assert page.status_code == 200
    return re.search(r"<section[^>]*data-claim-document.*?</section>", page.text, re.DOTALL)[0]


def test_claim_page_shows_the_document_used(client):
    choose_role(client, "eli.brooks")
    section = policy_section(client, "JVM-CL-260014")
    assert "<code>JVM-DOC-HO-20481-2026</code>" in section
    assert "JVM-DOC-HO-20481-2026-A1" not in section
    assert "2026-01-01 to 2026-12-31" in section
    assert "<dt>Effective</dt><dd>2026-01-01</dd>" in section
    assert NO_DOCUMENT_MESSAGE not in section


def test_claim_page_shows_no_figure_for_the_unmigrated_claim(client):
    choose_role(client, "eli.brooks")
    section = policy_section(client, "JVM-CL-250902")
    assert "<code>JVM-DOC-HO-19307-2025</code>" in section
    assert "$" not in section


def test_claim_page_says_so_when_no_document_covers_the_loss(client, app):
    with connect(app.state.settings.database_path) as connection:
        connection.execute(
            "UPDATE claims SET incident_date = '2025-06-01' WHERE claim_number = 'JVM-CL-260014'"
        )
        connection.commit()
    choose_role(client, "eli.brooks")
    section = policy_section(client, "JVM-CL-260014")
    assert "No policy document on file covers this claim&#39;s loss date." in section
    assert "JVM-DOC-" not in section


def test_claim_page_still_renders_when_documents_cannot_be_read(client, monkeypatch):
    def broken():
        raise OSError("disk")

    monkeypatch.setattr("app.routes.web.policy_documents", broken)
    choose_role(client, "eli.brooks")
    section = policy_section(client, "JVM-CL-260014")
    assert "could not be looked up" in section
    assert "JVM-DOC-" not in section
