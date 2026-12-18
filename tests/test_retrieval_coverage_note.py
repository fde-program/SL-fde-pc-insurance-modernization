"""The retrieval API labels the amounts a policy document prints, as the document page
does (docs/adr/0006, Codex review of week2-policy-retrieval).

Passages stay as printed: masking is only for what goes to the model. The API's
``coverage_note`` is the document page's note, from the same constants. No key is needed.
"""

from __future__ import annotations

import re

import pytest
from markupsafe import escape

from app.modernization.claim_document import (
    SNAPSHOT_COVERAGE_NOTE,
    UNMIGRATED_COVERAGE_NOTE,
    coverage_note,
)
from tests.conftest import choose_role
from tests.test_claim_question import ScriptedGateway, ask

MIGRATED = "JVM-CL-260014"
MIGRATED_DOCUMENT = "JVM-DOC-HO-20481-2026"
UNMIGRATED = "JVM-CL-250902"
UNMIGRATED_DOCUMENT = "JVM-DOC-HO-19307-2025"
QUESTION = "What is the deductible and the dwelling limit?"


def retrieval(client, claim_number: str, question: str = QUESTION) -> dict:
    choose_role(client, "eli.brooks")
    response = client.get(f"/api/claims/{claim_number}/retrieval", params={"q": question})
    assert response.status_code == 200
    return response.json()


def printed_amounts(body: dict) -> list[str]:
    return [hit["excerpt"] for hit in body["hits"] if hit["passage_id"] and "$" in hit["excerpt"]]


def test_the_wording_is_the_document_pages():
    assert UNMIGRATED_COVERAGE_NOTE == (
        "This claim's limit or deductible was not migrated, and its coverage record holds no "
        "figure for it. Any amount below is as this document prints it: not the recorded "
        "coverage; an adjuster checks it before use."
    )
    assert SNAPSHOT_COVERAGE_NOTE == (
        "Coverage figures for this claim come only from its frozen coverage snapshot, not "
        "from this document."
    )
    assert coverage_note(True) == UNMIGRATED_COVERAGE_NOTE
    assert coverage_note(False) == SNAPSHOT_COVERAGE_NOTE


@pytest.mark.parametrize(
    ("claim_number", "document", "note"),
    [
        (MIGRATED, MIGRATED_DOCUMENT, SNAPSHOT_COVERAGE_NOTE),
        (UNMIGRATED, UNMIGRATED_DOCUMENT, UNMIGRATED_COVERAGE_NOTE),
    ],
    ids=["migrated", "unmigrated"],
)
def test_the_api_labels_printed_amounts_as_the_document_page_does(
    client, claim_number, document, note
):
    body = retrieval(client, claim_number)
    assert body["coverage_note"] == note
    # The passages are as printed, not masked: the note says what their amounts are not.
    assert printed_amounts(body)
    page = client.get(f"/claims/{claim_number}/documents/{document}").text
    shown = re.search(r'<p class="constraint-note">(.*?)</p>', page, re.DOTALL)[1]
    assert shown.startswith(f"{escape(note)} ")


def test_the_migrated_claim_never_gets_the_unmigrated_note(client):
    body = retrieval(client, MIGRATED)
    assert "not migrated" not in body["coverage_note"]
    assert "an adjuster checks it before use" not in body["coverage_note"]


def test_an_unknown_claim_gets_no_note(client):
    body = retrieval(client, "JVM-CL-000000")
    assert body["hits"] == []
    assert body["coverage_note"] is None


# The "Closest" list under "Ask about this claim" carries the same notes (page only).

BRANCH = "- A branch was seen on the garage roof. [JVM-EV-260042]"


def closest_list(page: str) -> str:
    return page.split("<h3>Closest", 1)[1].split("</section>", 1)[0]


@pytest.mark.parametrize("answer", [None, BRANCH], ids=["no-key", "scripted-answer"])
def test_the_closest_list_on_a_migrated_claim_carries_the_snapshot_note(client, app, answer):
    gateway = ScriptedGateway(answer) if answer else None
    if gateway:
        app.state.model_gateway = gateway
    page = ask(client, QUESTION, MIGRATED).text
    listed = closest_list(page)
    assert f"{MIGRATED_DOCUMENT}#" in listed
    assert "$" in listed  # Still as printed: the note labels the amounts, it doesn't hide them.
    assert f'<p class="constraint-note">{escape(SNAPSHOT_COVERAGE_NOTE)}</p>' in listed
    assert "Any amount in this wording is as policy document" not in listed
    if gateway:  # The note is for the page only: the model never gets it.
        (request,) = gateway.questions
        assert SNAPSHOT_COVERAGE_NOTE not in request.input_text


def test_the_closest_list_on_the_unmigrated_claim_is_unchanged(client):
    listed = closest_list(ask(client, QUESTION, UNMIGRATED).text)
    assert f"{UNMIGRATED_DOCUMENT}#" in listed
    assert (
        f"Any amount in this wording is as policy document {UNMIGRATED_DOCUMENT} prints it: "
        "not the recorded coverage; an adjuster checks it before use."
    ) in listed
    assert str(escape(SNAPSHOT_COVERAGE_NOTE)) not in listed
