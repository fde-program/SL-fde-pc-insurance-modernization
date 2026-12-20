"""No search path returns another policy's or another claim's records.

See docs/tickets/week2-06-no-cross-policy.md. Every check runs once per entry in
``SEARCH_MODES``, through the search itself, the retrieval endpoint and the "Ask about this
claim" fallback view.

Adding a search (ticket 3): add it to ``SEARCH_MODES``, one entry per way it can run (with
embeddings, and its local fallback). Build the embedding entry on a fake embedder that
scores another policy's records highest, so no key is needed and only the filter can keep
them out. ``test_every_search_in_the_app_is_covered_here`` fails until that is done.
A hit must name its record in ``evidence_number`` or ``passage_id``
(``<document ID>#<section>``); a hit that names neither fails.
"""

import hashlib
import html
import importlib
import inspect
import logging
import math
import pkgutil
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

import app as app_package
from app.config import Settings
from app.db import connect, transaction
from app.main import create_app
from app.modernization.bedrock import Embedding
from app.modernization.claim_document import document_for_claim
from app.modernization.claim_question import FEATURE
from app.modernization.claim_search import ClaimSearch
from app.modernization.claim_summary import redact
from app.modernization.contracts import EvidenceRetriever, ModelResult, RetrievalHit
from app.modernization.local_baseline import KeywordEvidenceRetriever
from app.modernization.policy_documents import (
    POLICY_DOCUMENTS_DIR,
    load_policy_documents,
    policy_documents,
)
from app.seed import CLAIMS, EVIDENCE, POLICIES, seed_database
from tests.conftest import choose_role, csrf_from

OTHER_POLICY = "JVM-HO-34968"


class OtherPolicyFirstEmbedder:
    """A fake model, no key needed, that always ranks other claims' records highest.

    Closest to every question: the passages of JVM-HO-34968, then the notes on the claims
    this file adds. Every other record lands further away, at a fixed spot of its own.
    """

    model_id = "fake-embedder"
    dimensions = 2

    def embed(self, text):
        if not text.startswith("JVM-DOC-") and ": " not in text[:40]:
            angle = 0.0  # A question.
        elif text.startswith(f"JVM-DOC-{OTHER_POLICY[4:]}"):
            angle = 0.01
        elif "Statement for JVM-CL-9" in text:
            angle = 0.02
        else:
            angle = 0.5 + int(hashlib.sha256(text.encode()).hexdigest()[:6], 16) / 0xFFFFFF
        return Embedding((math.cos(angle), math.sin(angle)), 0.0)


def build_claim_search(app, embedder=None):
    cache_path = app.state.settings.database_path.with_name("embeddings.db")
    return ClaimSearch(app.state.repositories, cache_path=cache_path, embedder=embedder)


# Name -> (search class, how to build one for an app).
SEARCH_MODES = {
    "keyword": (
        KeywordEvidenceRetriever,
        lambda app: KeywordEvidenceRetriever(app.state.repositories),
    ),
    "words": (ClaimSearch, build_claim_search),
    "meaning": (ClaimSearch, lambda app: build_claim_search(app, OtherPolicyFirstEmbedder())),
}

TODAY = date(2026, 12, 15)
SEEDED = [claim["claim_number"] for claim in CLAIMS]
# Word for word in all 164 homeowners documents (checked below).
SHARED_WORDING = "Damage caused by a tree, limb or branch thrown by wind is covered as windstorm."
OTHER_POLICY_QUESTION = "What's the deductible on JVM-HO-34968?"
GENERIC = "What does the statement say about the damage and the roof?"
OTHER_INSURED = next(policy[1] for policy in POLICIES if policy[0] == "JVM-HO-17254")
QUESTIONS = {
    "shared-wording": SHARED_WORDING,
    "other-policy-number": OTHER_POLICY_QUESTION,
    "other-insured": f"What does the statement from {OTHER_INSURED} say about the roof?",
    "other-claim-and-note": "Show the statement JVM-EV-260043 on claim JVM-CL-260015",
    "other-claims-own-words": "Was the vehicle stationary at the sign when contact occurred?",
    "other-unmigrated-claim": "dark staining and soft framing behind the laundry wall",
    "generic": GENERIC,
}
RECORD_RE = re.compile(r"JVM-(?:DOC-[A-Z]{2}-\d+-\d{4}(?:-A\d+)?|[A-Z]{2}-\d+)")


# A crowded database: the seed, plus one claim on every policy in the document sample.


@pytest.fixture(scope="module")
def crowded_app(tmp_path_factory):
    """Every added note says the same thing, so another claim's note always ties or wins."""
    path = tmp_path_factory.mktemp("crowded") / "loss-desk.db"
    seed_database(path)
    first_documents = {}
    for document in sorted(policy_documents(), key=lambda d: d.effective_date):
        first_documents.setdefault(document.policy_number, document)
    with transaction(path) as connection:
        known = {row["policy_number"] for row in connection.execute("SELECT * FROM policies")}
        for index, (policy_number, document) in enumerate(sorted(first_documents.items())):
            if policy_number not in known:
                connection.execute(
                    """
                    INSERT INTO policies(policy_number, holder_name, property_address,
                        effective_date, expiry_date, status, coverage_json, mirror_updated_at)
                    VALUES (?, 'Sample Holder', '1 Sample Street, Testford, OR', ?, ?, 'ACTIVE',
                        '{"schema_version": 2, "deductible": 1500}', '2026-12-01T00:00:00Z')
                    """,
                    (policy_number, f"{document.term_start}", f"{document.term_end}"),
                )
            number = 900000 + index
            connection.execute(
                """
                INSERT INTO claims(claim_number, policy_id, incident_date, loss_type, summary,
                    location, coverage_snapshot_json, status, created_by, created_at,
                    legacy_case_ref)
                SELECT ?, id, ?, 'Wind', 'A sample loss.', 'Sample location', coverage_json,
                    'SUBMITTED', 'maya.chen', '2026-12-01T00:00:00Z', 'AS400-000000'
                FROM policies WHERE policy_number = ?
                """,
                (f"JVM-CL-{number}", f"{document.effective_date}", policy_number),
            )
            add_note(connection, f"JVM-CL-{number}", f"JVM-EV-{number}")
        # JVM-CL-260016 shares a policy with JVM-CL-250902 but has no note in the seed.
        add_note(connection, "JVM-CL-260016", "JVM-EV-899999")
    return create_app(Settings(database_path=path, session_secret="test", seed_on_start=False))  # noqa: S106


def add_note(connection, claim_number, evidence_number):
    """The note names its own claim, so a leaked text gives itself away too."""
    body = f"Statement for {claim_number}: {SHARED_WORDING} " + " ".join(
        item["body"] for item in EVIDENCE
    )
    connection.execute(
        """
        INSERT INTO evidence(claim_id, evidence_number, title, category, body, source, status,
            added_by, created_at, sha256)
        SELECT id, ?, 'Loss statement', 'statement', ?, 'Test', 'RECEIVED', 'maya.chen',
            '2026-12-01T00:00:00Z', ''
        FROM claims WHERE claim_number = ?
        """,
        (evidence_number, body, claim_number),
    )


def claims_by_policy(app):
    numbers = [row["claim_number"] for row in app.state.repositories.list_claims("", "")]
    claims = [app.state.repositories.get_claim(number) for number in numbers]
    return {c["policy_number"]: c for c in claims if c["claim_number"] >= "JVM-CL-9"}


@pytest.fixture(params=sorted(SEARCH_MODES))
def mode(request):
    return request.param


@pytest.fixture
def searching_app(crowded_app, mode, monkeypatch):
    """The crowded app with one search mode wired in exactly where the app keeps its search."""
    monkeypatch.setattr(crowded_app.state, "retriever", SEARCH_MODES[mode][1](crowded_app))
    return crowded_app


@pytest.fixture
def searching_client(searching_app):
    with TestClient(searching_app) as client:
        choose_role(client, "eli.brooks")
        yield client


# The check.


def allowed_records(claim):
    """Everything an answer on this claim may name: its own records and its one document."""
    choice = document_for_claim(claim, policy_documents(), today=TODAY)
    allowed = {claim["claim_number"], claim["policy_number"]}
    allowed |= {item["evidence_number"] for item in claim["evidence"]}
    if choice.document is not None:
        allowed.add(choice.document.document_id)
    return allowed


def assert_names_only_own_records(text, claim):
    foreign = set(RECORD_RE.findall(text)) - allowed_records(claim)
    assert not foreign, f"{claim['claim_number']} was shown {sorted(foreign)}"


def assert_own_hits(hits, claim):
    """``hits`` as objects from a search or as JSON from the endpoint."""
    evidence = {item["evidence_number"]: item for item in claim["evidence"]}
    document = document_for_claim(claim, policy_documents(), today=TODAY).document
    passages = {p.passage_id: p for p in document.passages} if document else {}
    for hit in hits:
        fields = (
            hit
            if isinstance(hit, dict)
            else {
                name: getattr(hit, name, None)
                for name in ("evidence_number", "passage_id", "title", "excerpt")
            }
        )
        record_id = fields.get("evidence_number") or fields.get("passage_id")
        assert record_id, "A hit must name its record in evidence_number or passage_id."
        assert record_id in evidence or record_id in passages, (
            f"{claim['claim_number']} was given {record_id}"
        )
        shown = f"{fields.get('title') or ''}\n{fields.get('excerpt') or ''}"
        assert_names_only_own_records(shown, claim)
        if record_id in evidence:  # The text is this record's own, not only its number.
            assert (fields.get("excerpt") or "") in evidence[record_id]["body"]


# The search itself.


@pytest.mark.parametrize("question", QUESTIONS.values(), ids=QUESTIONS)
@pytest.mark.parametrize("claim_number", SEEDED)
def test_search_returns_only_the_claims_own_records(searching_app, claim_number, question):
    claim = searching_app.state.repositories.get_claim(claim_number)
    for limit in (1, 5, 10_000):
        hits = searching_app.state.retriever.search(claim_number, question, limit=limit)
        assert len(hits) <= limit
        assert_own_hits(hits, claim)


def test_a_claim_on_each_of_the_182_policies_gets_only_its_own_records(searching_app):
    claims = claims_by_policy(searching_app)
    assert len(claims) == 182
    for claim in claims.values():
        for question in (GENERIC, SHARED_WORDING, OTHER_POLICY_QUESTION):
            hits = searching_app.state.retriever.search(claim["claim_number"], question)
            assert_own_hits(hits, claim)
        # Not empty-handed: its own note matches this wording as well as anyone's.
        assert searching_app.state.retriever.search(claim["claim_number"], SHARED_WORDING)


@pytest.mark.parametrize("question", QUESTIONS.values(), ids=QUESTIONS)
def test_other_claims_records_do_not_change_the_results(app, searching_app, mode, question):
    """The filter comes before ranking: trimming a ranked list would lose the claim's own hits."""
    alone = SEARCH_MODES[mode][1](app)
    for claim_number in SEEDED:
        if claim_number == "JVM-CL-260016":  # Given a note of its own in the crowded database.
            continue
        crowded = searching_app.state.retriever.search(claim_number, question)
        assert crowded == alone.search(claim_number, question)


def test_claims_on_one_policy_never_share_evidence_notes(searching_app):
    older, newer = "JVM-CL-250902", "JVM-CL-260016"
    get_claim = searching_app.state.repositories.get_claim
    assert get_claim(older)["policy_number"] == get_claim(newer)["policy_number"]
    for question in QUESTIONS.values():
        found = {
            number: {
                getattr(hit, "evidence_number", None)
                for hit in searching_app.state.retriever.search(number, question, limit=10_000)
            }
            for number in (older, newer)
        }
        assert "JVM-EV-899999" not in found[older]
        assert "JVM-EV-250163" not in found[newer]


def test_an_unknown_claim_gets_nothing(searching_app):
    for question in QUESTIONS.values():
        assert searching_app.state.retriever.search("JVM-CL-000000", question) == []


# The endpoint and the page.


@pytest.mark.parametrize("question", QUESTIONS.values(), ids=QUESTIONS)
def test_retrieval_endpoint_returns_only_the_claims_own_records(
    searching_client, searching_app, question
):
    for claim_number in SEEDED:
        claim = searching_app.state.repositories.get_claim(claim_number)
        response = searching_client.get(
            f"/api/claims/{claim_number}/retrieval", params={"q": question}
        )
        assert response.status_code == 200
        assert_own_hits(response.json()["hits"], claim)
        assert_names_only_own_records(response.text, claim)


def test_retrieval_endpoint_on_each_of_the_182_policies(searching_client, searching_app):
    for claim in claims_by_policy(searching_app).values():
        response = searching_client.get(
            f"/api/claims/{claim['claim_number']}/retrieval", params={"q": SHARED_WORDING}
        )
        assert response.json()["hits"]
        assert_own_hits(response.json()["hits"], claim)


def ask(client, claim_number, question):
    """The "Ask about this claim" section, without the two places that repeat the question."""
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    page = client.post(
        f"/claims/{claim_number}/question", data={"csrf": token, "question": question}
    )
    assert page.status_code == 200
    start = page.text.index("data-claim-question")
    section = html.unescape(page.text[start : page.text.index("</section>", start)])
    assert section.count(question) >= 2
    return section.replace(question, "", 2)


@pytest.mark.parametrize("question", QUESTIONS.values(), ids=QUESTIONS)
@pytest.mark.parametrize("claim_number", SEEDED)
def test_ask_fallback_view_shows_only_the_claims_own_records(
    searching_client, searching_app, claim_number, question
):
    section = ask(searching_client, claim_number, question)
    assert "not AI" in section  # The fallback view, not a model answer.
    assert_names_only_own_records(section, searching_app.state.repositories.get_claim(claim_number))


# No other policyholder goes to a gateway or a log (PR #13 review).

OTHER_HOLDER = next(policy for policy in POLICIES if policy[0] == "JVM-HO-17254")
OTHER_SURNAME = OTHER_HOLDER[1].split()[-1]
OTHER_ADDRESS = OTHER_HOLDER[2]
OTHER_PERSON_QUESTIONS = {
    "other-insured": QUESTIONS["other-insured"],
    "other-surname": f"Did Ms. {OTHER_SURNAME} report roof damage too?",
    "other-address": f"Is {OTHER_ADDRESS} covered by this policy?",
    "other-street-line": f"Was the tree at {OTHER_ADDRESS.split(',')[0].lower()} the same one?",
    "crowded-holder": "What did Sample Holder at 1 Sample Street say?",
}
NAME_PART_RE = re.compile(r"[\s,\-]+")


def every_policyholder(app):
    """Read straight from the database, not through the code under test."""
    with connect(app.state.settings.database_path) as connection:
        rows = connection.execute("SELECT holder_name, property_address FROM policies")
        return [(row["holder_name"], row["property_address"]) for row in rows]


def policyholder_leaks(text, people, *, name_parts=True):
    """Every policyholder's name, name part (three letters or more) or address in ``text``."""
    lowered = text.lower()
    found = set()
    for name, address in people:
        for value in (name, address, address.split(",", 1)[0]):
            if len(value.strip()) >= 4 and value.strip().lower() in lowered:
                found.add(value.strip())
        for part in (p.strip(".'") for p in NAME_PART_RE.split(name)) if name_parts else ():
            if len(part) >= 3 and re.search(rf"(?<!\w){re.escape(part)}(?!\w)", text, re.I):
                found.add(part)
    return sorted(found)


class RecordingEmbedder(OtherPolicyFirstEmbedder):
    def __init__(self):
        self.texts = []

    def embed(self, text):
        self.texts.append(text)
        return super().embed(text)


@pytest.mark.parametrize("question", OTHER_PERSON_QUESTIONS.values(), ids=OTHER_PERSON_QUESTIONS)
def test_the_embedding_service_is_given_no_policyholder(crowded_app, question, caplog):
    people = every_policyholder(crowded_app)
    assert policyholder_leaks(question, people)  # The question does name someone.
    embedder = RecordingEmbedder()
    search = build_claim_search(crowded_app, embedder)
    caplog.set_level(logging.DEBUG)
    for claim_number in SEEDED:
        embedder.texts.clear()
        assert search.find(claim_number, question).mode == "meaning"
        sent_question = embedder.texts[0]  # The question is embedded first.
        assert not policyholder_leaks(sent_question, people), claim_number
        # The other records embedded carry no full name or address of anyone either.
        for text in embedder.texts[1:]:
            assert not policyholder_leaks(text, people, name_parts=False), claim_number
    assert not policyholder_leaks(caplog.text, people)


@pytest.mark.parametrize("question", OTHER_PERSON_QUESTIONS.values(), ids=OTHER_PERSON_QUESTIONS)
def test_the_model_is_given_no_policyholder(
    searching_client, searching_app, monkeypatch, question, caplog
):
    class Recorder:
        def __init__(self):
            self.inputs = []

        def complete(self, request):
            if request.feature == FEATURE:
                self.inputs.append(request.input_text)
            return ModelResult("fake", "fake", "", 1, 1, 0.0, False)

    people = every_policyholder(searching_app)
    recorder = Recorder()
    monkeypatch.setattr(searching_app.state, "model_gateway", recorder)
    caplog.set_level(logging.DEBUG)
    for claim_number in SEEDED:
        ask(searching_client, claim_number, question)
        sent = recorder.inputs.pop()
        (asked,) = [line for line in sent.splitlines() if line.startswith("Question: ")]
        assert not policyholder_leaks(asked, people), claim_number
        assert not policyholder_leaks(sent, people, name_parts=False), claim_number
    assert not policyholder_leaks(caplog.text, people)


def test_masking_only_this_claims_holder_would_be_caught(crowded_app):
    """The check bites: the redaction before the fix leaves the other insured in place."""
    people = every_policyholder(crowded_app)
    claim = crowded_app.state.repositories.get_claim("JVM-CL-260014")
    for question in OTHER_PERSON_QUESTIONS.values():
        assert policyholder_leaks(redact(question, claim), people)
        assert not policyholder_leaks(
            redact(question, claim, crowded_app.state.repositories.policyholders()), people
        )


def test_the_model_is_given_only_the_claims_own_records(
    searching_client, searching_app, monkeypatch
):
    class Recorder:
        def __init__(self):
            self.inputs = []

        def complete(self, request):
            if request.feature == FEATURE:
                self.inputs.append(request.input_text)
            return ModelResult("fake", "fake", "", 1, 1, 0.0, False)

    recorder = Recorder()
    monkeypatch.setattr(searching_app.state, "model_gateway", recorder)
    for claim_number in SEEDED:
        ask(searching_client, claim_number, OTHER_POLICY_QUESTION)
        sent = recorder.inputs.pop()
        assert OTHER_POLICY_QUESTION in sent
        claim = searching_app.state.repositories.get_claim(claim_number)
        assert_names_only_own_records(sent.replace(OTHER_POLICY_QUESTION, ""), claim)


# The document choice (ticket 2).


def test_document_choice_never_crosses_policies(crowded_app):
    claims = claims_by_policy(crowded_app)
    seeded = [crowded_app.state.repositories.get_claim(number) for number in SEEDED]
    for claim in [*claims.values(), *seeded]:
        document = document_for_claim(claim, policy_documents(), today=TODAY).document
        assert document is not None
        assert document.policy_number == claim["policy_number"]
        for passage in document.passages:
            assert passage.policy_number == claim["policy_number"]
            assert_names_only_own_records(passage.text, claim)


def test_a_misnamed_file_stays_with_the_policy_in_its_declarations(tmp_path):
    source = POLICY_DOCUMENTS_DIR / "corpus" / "JVM-DOC-HO-34968-2026.md"
    (tmp_path / "JVM-DOC-HO-20481-2026.md").write_bytes(source.read_bytes())
    (document,) = load_policy_documents(tmp_path).documents

    def choose(policy_number):
        claim = {"policy_number": policy_number, "incident_date": "2026-03-01"}
        return document_for_claim(claim, [document], today=TODAY).document

    assert choose("JVM-HO-34968") is document
    assert choose("JVM-HO-20481") is None


# Guards: the questions are as hard as they claim, every search is covered, and the checks bite.


def test_the_shared_wording_is_in_every_homeowners_document():
    homeowners = [d for d in policy_documents() if d.policy_type == "Homeowners"]
    assert len(homeowners) == 164
    for document in homeowners:
        assert any(SHARED_WORDING in passage.text for passage in document.passages)


def search_classes():
    """Every class in the app with a ``search`` method, except the Protocol itself."""
    found = set()
    for module_info in pkgutil.walk_packages(app_package.__path__, "app."):
        module = importlib.import_module(module_info.name)
        for _, item in inspect.getmembers(module, inspect.isclass):
            if item.__module__ == module.__name__ and callable(getattr(item, "search", None)):
                if not getattr(item, "_is_protocol", False):
                    found.add(item)
    return found


def test_every_search_in_the_app_is_covered_here(app):
    covered = {search_class for search_class, _ in SEARCH_MODES.values()}
    assert search_classes() == covered, "Add the new search to SEARCH_MODES (see the module note)."
    assert type(app.state.retriever) in covered


class LeakySearch(EvidenceRetriever):
    """Ranks every claim's notes together, as an unfiltered index would."""

    def __init__(self, app, *, trim):
        self.repositories = app.state.repositories
        self.trim = trim

    def search(self, claim_number, query, *, limit=5):
        hits = []
        for row in self.repositories.list_claims("", ""):
            keyword = KeywordEvidenceRetriever(self.repositories)
            hits += keyword.search(row["claim_number"], query, limit=10_000)
        hits = sorted(hits, key=lambda hit: -hit.score)[:limit]
        if self.trim:  # Filtering after ranking: no leak, but the claim's own hits are lost.
            claim = self.repositories.get_claim(claim_number)
            own = {item["evidence_number"] for item in claim["evidence"]}
            hits = [hit for hit in hits if hit.evidence_number in own]
        return hits


def test_the_meaning_mode_runs_and_its_fake_model_favours_another_policy(crowded_app):
    embedder = OtherPolicyFirstEmbedder()
    search = build_claim_search(crowded_app, embedder)
    assert search.find("JVM-CL-260014", GENERIC).mode == "meaning"
    question = embedder.embed(OTHER_POLICY_QUESTION).vector

    def closeness(document_id):
        (document,) = [d for d in policy_documents() if d.document_id == document_id]
        vectors = [embedder.embed(passage.text).vector for passage in document.passages]
        return [sum(a * b for a, b in zip(question, v, strict=True)) for v in vectors]

    assert min(closeness("JVM-DOC-HO-34968-2026")) > max(closeness("JVM-DOC-HO-20481-2026"))


def test_the_checks_catch_a_search_that_leaks(crowded_app, monkeypatch):
    claim = crowded_app.state.repositories.get_claim("JVM-CL-260014")
    leaky = LeakySearch(crowded_app, trim=False)
    with pytest.raises(AssertionError, match="was given"):
        assert_own_hits(leaky.search("JVM-CL-260014", SHARED_WORDING), claim)

    monkeypatch.setattr(crowded_app.state, "retriever", leaky)
    with TestClient(crowded_app) as client:
        choose_role(client, "eli.brooks")
        section = ask(client, "JVM-CL-260014", SHARED_WORDING)
    with pytest.raises(AssertionError, match="was shown"):
        assert_names_only_own_records(section, claim)


def test_the_checks_catch_a_search_that_filters_after_ranking(app, crowded_app):
    question = QUESTIONS["generic"]
    alone = LeakySearch(app, trim=True).search("JVM-CL-260014", question)
    crowded = LeakySearch(crowded_app, trim=True).search("JVM-CL-260014", question)
    assert alone
    assert crowded != alone


@pytest.mark.parametrize(
    "hit",
    [
        {"title": "A note", "excerpt": "No record named."},
        {"passage_id": "JVM-DOC-HO-34968-2026#deductibles-all-perils"},
        {
            "passage_id": "JVM-DOC-HO-20481-2026-A1#deductibles-all-perils"
        },  # right policy, wrong version
        RetrievalHit("JVM-EV-260041", "Repair estimate", "Statement for JVM-CL-260015", 1.0),
    ],
    ids=["no-record", "other-policy", "other-version", "own-number-other-text"],
)
def test_the_checks_refuse_a_bad_hit(crowded_app, hit):
    claim = crowded_app.state.repositories.get_claim("JVM-CL-260014")
    with pytest.raises(AssertionError):
        assert_own_hits([hit], claim)


def test_the_checks_accept_a_passage_from_the_claims_own_document(crowded_app):
    claim = crowded_app.state.repositories.get_claim("JVM-CL-260014")
    passage = {"passage_id": "JVM-DOC-HO-20481-2026#section-i-exclusions", "title": "Exclusions"}
    assert_own_hits([passage], claim)
