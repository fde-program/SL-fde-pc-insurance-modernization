"""Search by meaning, its cache and its labeled word fallback (ticket week2-03).

Every embedding here comes from a fake or a scripted HTTP answer: no key, no network.
"""

import io
import json
import logging
import math
import re
import urllib.error
from dataclasses import replace

import pytest

from app.config import Settings
from app.main import create_app
from app.modernization import claim_search
from app.modernization.bedrock import (
    BASE_URL_ENV,
    EMBEDDING_DIMENSIONS,
    EMBEDDING_PRICE_CHECKED,
    EMBEDDING_PRICE_REGION,
    EMBEDDING_USD_PER_1K,
    KEY_ENV,
    BedrockUnavailable,
    Embedding,
    TitanEmbedder,
)
from app.modernization.claim_question import ANSWER_FALLBACK_BANNER
from app.modernization.claim_search import SEARCH_FALLBACK_BANNER, ClaimSearch, _candidates
from app.modernization.contracts import ModelResult
from app.modernization.local_baseline import search_terms, word_score
from app.modernization.policy_documents import policy_documents
from tests.conftest import choose_role, csrf_from

CLAIM = "JVM-CL-260014"
UNMIGRATED = "JVM-CL-250902"
SAME_POLICY_MIGRATED = "JVM-CL-260016"
PLACEHOLDER = "unit-test-placeholder"


class CountingEmbedder:
    """Puts each topic on its own axis, so tests decide what means the same thing."""

    model_id = "fake-embedder"
    topics = (("garage", "other structures"), ("pay myself", "deductible"), ("wind", "storm"))
    dimensions = len(topics) + 1

    def __init__(self, fail_on=None, error=None):
        self.texts = []
        self.fail_on = fail_on
        self.error = error or BedrockUnavailable("x", reason="timeout")

    def embed(self, text):
        self.texts.append(text)
        if self.fail_on is not None and self.fail_on in text:
            raise self.error
        low = text.lower()
        vector = [float(sum(low.count(word) for word in words)) for words in self.topics]
        return Embedding((*vector, 0.5), 0.000001)


def search_with(app, embedder=None, name="embeddings.db"):
    path = app.state.settings.database_path.with_name(name)
    return ClaimSearch(app.state.repositories, cache_path=path, embedder=embedder)


def record_ids(outcome):
    return [hit.evidence_number or hit.passage_id for hit in outcome.hits]


# Meaning search and its cache.


def test_meaning_finds_wording_the_question_does_not_use(app):
    outcome = search_with(app, CountingEmbedder()).find(CLAIM, "How much do I pay myself?")
    assert (outcome.mode, outcome.reason) == ("meaning", "none")
    wording = [hit for hit in outcome.hits if hit.passage_id]
    assert wording[0].title in {"Deductibles: All perils", "Section I: Conditions: Deductible"}
    assert "pay myself" not in wording[0].excerpt


def test_candidates_are_the_notes_and_the_chosen_documents_passages(app):
    outcome = search_with(app, CountingEmbedder()).find(CLAIM, "wind", limit=1000)
    (document,) = [d for d in policy_documents() if d.document_id == "JVM-DOC-HO-20481-2026"]
    expected = {p.passage_id for p in document.passages} | {"JVM-EV-260041", "JVM-EV-260042"}
    assert set(record_ids(outcome)) == expected


def test_a_second_start_makes_no_new_passage_calls(app):
    first = CountingEmbedder()
    before = search_with(app, first).find(CLAIM, "storm")
    assert len(first.texts) == 1 + 25  # the question, two notes and 23 passages

    second = CountingEmbedder()
    after = search_with(app, second).find(CLAIM, "storm")
    assert second.texts == ["storm"]
    assert after.hits == before.hits
    assert after.cost_usd == pytest.approx(0.000001)
    assert before.cost_usd == pytest.approx(0.000026)


def test_changing_one_passage_embeds_only_that_passage(app, monkeypatch):
    search_with(app, CountingEmbedder()).find(CLAIM, "storm")

    def edited():
        documents = []
        for document in policy_documents():
            passages = tuple(
                replace(p, text=p.text + "\nOne new sentence.")
                if p.passage_id == "JVM-DOC-HO-20481-2026#section-i-conditions-loss-settlement"
                else p
                for p in document.passages
            )
            documents.append(replace(document, passages=passages))
        return tuple(documents)

    monkeypatch.setattr(claim_search, "policy_documents", edited)
    embedder = CountingEmbedder()
    search_with(app, embedder).find(CLAIM, "storm")
    assert len(embedder.texts) == 2
    assert embedder.texts[1].endswith("One new sentence.")


def test_another_model_or_text_version_does_not_reuse_vectors(app, monkeypatch):
    search_with(app, CountingEmbedder()).find(CLAIM, "storm")
    other_model = CountingEmbedder()
    other_model.model_id = "another-fake"
    search_with(app, other_model).find(CLAIM, "storm")
    assert len(other_model.texts) == 26
    monkeypatch.setattr(claim_search, "EMBEDDING_TEXT_VERSION", "record-text-v2")
    other_version = CountingEmbedder()
    search_with(app, other_version).find(CLAIM, "storm")
    assert len(other_version.texts) == 26


def test_what_was_embedded_before_a_failure_is_kept(app):
    failing = CountingEmbedder(fail_on="Oregon amendatory endorsement")
    assert search_with(app, failing).find(CLAIM, "storm").reason == "timeout"
    embedder = CountingEmbedder()
    assert search_with(app, embedder).find(CLAIM, "storm").mode == "meaning"
    assert 1 < len(embedder.texts) < 26


def test_the_cache_sits_beside_the_database_and_holds_no_text(app):
    search_with(app, CountingEmbedder()).find(CLAIM, "storm")
    stored = app.state.settings.database_path.with_name("embeddings.db").read_bytes()
    assert app.state.retriever.cache.path.name == "embeddings.db"
    assert b"windstorm" not in stored
    assert b"JVM-DOC" not in stored
    assert Settings().database_path.parent.name == ".local"


def test_nothing_personal_is_embedded(app):
    claim = app.state.repositories.get_claim(CLAIM)
    name, address = claim["holder_name"], claim["property_address"]
    street = address.split(",")[0]
    embedder = CountingEmbedder()
    question = f"Did {name} at {address} mention AS400-884219? Ask {name.split()[0]}, {street}."
    search_with(app, embedder).find(CLAIM, question)
    sent = "\n".join(embedder.texts).lower()
    for private in (*name.lower().split(), street.lower(), address.lower(), "as400-"):
        assert not re.search(rf"(?<!\w){re.escape(private)}(?!\w)", sent)
    assert "as400-" not in sent
    assert "[policyholder] at [address]" in embedder.texts[0]


# The word fallback.


@pytest.mark.parametrize(
    ("question", "text"),
    [("the", "sheathing"), ("for", "before"), ("new", "renewal"), ("roof", "roofing")],
)
def test_word_fragments_never_match(question, text):
    assert word_score({question}, text) == 0.0
    assert word_score({question}, f"{text} {question}") == 1.0


@pytest.mark.parametrize(
    ("question", "text"),
    [
        ("deductible", "Deductibles"),
        ("deductibles", "the deductible"),
        ("policies", "this policy"),
        ("losses", "a loss"),
        ("branches", "a branch"),
        ("roof", "Roofs"),
    ],
)
def test_a_simple_plural_is_the_same_word(question, text):
    assert word_score(search_terms(question), text) == 1.0


@pytest.mark.parametrize(
    ("question", "text"),
    [("roofs", "roofing"), ("news", "renewals"), ("lass", "glass"), ("glas", "glass")],
)
def test_plurals_still_never_match_fragments(question, text):
    assert word_score(search_terms(question), text) == 0.0


def test_the_word_fallback_finds_the_deductibles_section(app):
    hits = search_with(app).find(CLAIM, "deductible").hits
    assert "JVM-DOC-HO-20481-2026#deductibles-all-perils" in {hit.passage_id for hit in hits}


def test_common_words_are_ignored(app):
    assert search_terms("What is the policy for you and me?") == {"policy"}
    assert search_with(app).find(CLAIM, "the for you").hits == ()


@pytest.mark.parametrize(
    ("embedder", "reason"),
    [
        (None, "no_key"),
        (CountingEmbedder(fail_on="garage"), "timeout"),
        (CountingEmbedder("garage", BedrockUnavailable("x", reason="http_error")), "http_error"),
        (CountingEmbedder("garage", RuntimeError("boom")), "internal_error"),
    ],
    ids=["no-key", "timeout", "http-error", "fault"],
)
def test_any_failure_falls_back_to_whole_words(app, embedder, reason):
    outcome = search_with(app, embedder).find(CLAIM, "detached garage")
    assert (outcome.mode, outcome.reason) == ("words", reason)
    assert (
        outcome.hits[0].passage_id
        == "JVM-DOC-HO-20481-2026#section-i-property-coverages-coverage-b-other-structures"
    )


def test_a_damaged_cache_falls_back_instead_of_failing(app):
    search = search_with(app, CountingEmbedder(), name="damaged.db")
    search.cache.path.write_bytes(b"not a database, at all" * 100)
    outcome = search.find(CLAIM, "detached garage")
    assert (outcome.mode, outcome.reason) == ("words", "internal_error")
    assert outcome.hits


# Unmigrated coverage: since ticket 9 the claim searches its document as printed.


@pytest.mark.parametrize("with_model", [True, False])
def test_an_unmigrated_claim_searches_its_document_as_printed(app, with_model):
    """The same passages, as printed, as any claim on that document; the answer check and
    its labels decide what may be quoted (tests/test_document_amounts.py)."""
    search = search_with(app, CountingEmbedder() if with_model else None)
    hits = search.find(UNMIGRATED, "What is the dwelling limit?", limit=1000).hits
    assert ("Coverages and limits: A. Dwelling", "| A. Dwelling | $365,000 |") in {
        (hit.title, hit.excerpt.splitlines()[-1]) for hit in hits if hit.passage_id
    }
    claims = [app.state.repositories.get_claim(n) for n in (UNMIGRATED, SAME_POLICY_MIGRATED)]
    searched = [
        {c.hit.passage_id: c.embed_text for c in _candidates(claim) if c.hit.passage_id}
        for claim in claims
    ]
    assert searched[0] == searched[1]


def test_the_rule_follows_the_claims_snapshot_not_the_policy(app):
    hits = (
        search_with(app)
        .find(SAME_POLICY_MIGRATED, "dwelling limit deductibles perils", limit=1000)
        .hits
    )
    assert {"Coverages and limits", "Deductibles"} <= {hit.title.split(":")[0] for hit in hits}


# Logs.


@pytest.mark.parametrize("with_model", [True, False])
def test_the_log_line_holds_only_claim_mode_cost_and_reason(app, caplog, with_model):
    caplog.set_level(logging.DEBUG)
    policy_documents()
    caplog.clear()
    search = search_with(app, CountingEmbedder() if with_model else None)
    search.find(CLAIM, "quokka-lantern garage")
    expected = (
        "mode=meaning cost_usd=0.00002600 reason=none"
        if with_model
        else "mode=words cost_usd=0.00000000 reason=no_key"
    )
    assert caplog.messages == [f"claim_search claim={CLAIM} {expected}"]


def test_an_unknown_claim_number_is_not_logged(app, caplog):
    caplog.set_level(logging.DEBUG)
    assert search_with(app).find("JVM-CL-typed by a person", "garage").hits == ()
    assert caplog.messages == []


# The page and the endpoint.


class AnsweringGateway:
    def complete(self, request):
        text = "ABOUT:\n- A repair estimate is on file. [JVM-EV-260041]"
        return ModelResult("fake", "fake", text, 1, 1, 0.0, False)


def ask(client, question, claim_number=CLAIM):
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    page = client.post(
        f"/claims/{claim_number}/question", data={"csrf": token, "question": question}
    )
    start = page.text.index("data-claim-question")
    return page.text[start : page.text.index("</section>", start)]


def test_page_without_a_key_shows_the_word_match_banner(client):
    section = ask(client, "Is a detached garage in the policy?")
    assert SEARCH_FALLBACK_BANNER in section
    assert SEARCH_FALLBACK_BANNER == (
        "Meaning-based search unavailable. Showing word matches (not AI)."
    )
    assert (
        "JVM-DOC-HO-20481-2026#section-i-property-coverages-coverage-b-other-structures" in section
    )


def test_page_with_meaning_search_has_no_word_match_banner(client, app):
    app.state.retriever = search_with(app, CountingEmbedder())
    section = ask(client, "garage")
    assert SEARCH_FALLBACK_BANNER not in section
    assert ANSWER_FALLBACK_BANNER in section  # The answer itself still had no model.


def test_an_ai_answer_is_shown_with_policy_wording_but_no_repeated_notes(client, app):
    app.state.model_gateway = AnsweringGateway()
    app.state.retriever = search_with(app, CountingEmbedder())
    section = ask(client, "garage")
    assert ANSWER_FALLBACK_BANNER not in section
    assert "Closest policy wording" in section
    assert "JVM-DOC-HO-20481-2026#" in section
    assert section.count("JVM-EV-260041") == 2  # the answer's own citation: link and label


def test_unmigrated_claim_page_says_no_figure_and_labels_the_wording(client):
    for question in ("What is the dwelling limit?", "How much is the house insured for?"):
        page = ask(client, question, UNMIGRATED)
        assert "$" not in page.split("<h3>Closest", 1)[0].split("data-claim-question", 1)[1]
        listed = page.split("<h3>Closest", 1)[1]
        if "$" in listed:
            assert "not the recorded coverage; an adjuster checks it before use" in listed


def test_endpoint_reports_the_mode_and_passage(client):
    choose_role(client, "eli.brooks")
    body = client.get(f"/api/claims/{CLAIM}/retrieval", params={"q": "detached garage"}).json()
    assert (body["mode"], body["reason"]) == ("words", "no_key")
    assert (
        body["hits"][0]["passage_id"]
        == "JVM-DOC-HO-20481-2026#section-i-property-coverages-coverage-b-other-structures"
    )


# The Titan call, with the HTTP answer faked.


class FakeOpener:
    def __init__(self, body=b"", error=None):
        self.body, self.error, self.requests = body, error, []

    def __call__(self, request, timeout):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return io.BytesIO(self.body)


def titan_body(vector=None, tokens=1000):
    vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) if vector is None else vector
    return json.dumps({"embedding": vector, "inputTextTokenCount": tokens}).encode()


@pytest.fixture
def gateway_env(monkeypatch):
    monkeypatch.setenv(KEY_ENV, PLACEHOLDER)
    monkeypatch.setenv(BASE_URL_ENV, "https://gateway.invalid/team")


def test_titan_request_vector_and_cost(gateway_env):
    opener = FakeOpener(titan_body())
    result = TitanEmbedder(opener=opener).embed("a tree fell")
    (sent,) = opener.requests
    assert sent.full_url == (
        "https://gateway.invalid/team/bedrock/model/amazon.titan-embed-text-v2%3A0/invoke"
    )
    assert json.loads(sent.data) == {
        "inputText": "a tree fell",
        "dimensions": EMBEDDING_DIMENSIONS,
        "normalize": True,
    }
    assert len(result.vector) == EMBEDDING_DIMENSIONS
    assert result.cost_usd == pytest.approx(EMBEDDING_USD_PER_1K)
    assert (EMBEDDING_PRICE_REGION, EMBEDDING_PRICE_CHECKED) == ("us-east-1", "2026-12-15")


@pytest.mark.parametrize(
    ("opener", "reason"),
    [
        (FakeOpener(error=TimeoutError("slow")), "timeout"),
        (
            FakeOpener(error=urllib.error.HTTPError("https://x", 429, "Busy", {}, None)),
            "http_error",
        ),
        (FakeOpener(b"not json"), "error"),
        (FakeOpener(titan_body([0.1, 0.2])), "error"),
        (FakeOpener(titan_body([math.nan] * EMBEDDING_DIMENSIONS)), "error"),
    ],
    ids=["timeout", "http-429", "unreadable", "wrong-size", "not-a-number"],
)
def test_titan_failures_carry_a_reason_and_no_key(gateway_env, opener, reason):
    with pytest.raises(BedrockUnavailable) as caught:
        TitanEmbedder(opener=opener).embed("a tree fell")
    assert caught.value.reason == reason
    assert PLACEHOLDER not in repr(caught.value)


def test_without_a_key_or_address_the_reason_is_no_key():
    opener = FakeOpener(titan_body())
    with pytest.raises(BedrockUnavailable) as caught:
        TitanEmbedder(opener=opener).embed("a tree fell")
    assert caught.value.reason == "no_key"
    assert opener.requests == []


def test_the_app_searches_by_meaning_only_with_a_key(tmp_path, app):
    assert app.state.retriever.embedder is None
    enabled = create_app(
        Settings(database_path=tmp_path / "b.db", seed_on_start=False, bedrock_enabled=True)
    )
    assert isinstance(enabled.state.retriever.embedder, TitanEmbedder)
