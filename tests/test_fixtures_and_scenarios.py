from __future__ import annotations

import json

from app.config import TRAINING_DIR
from app.db import connect
from app.seed import ACTORS, CLAIMS, EVIDENCE, POLICIES, seed_database
from tests.conftest import choose_role


def test_seed_is_deterministic_after_mutation(app, client):
    with connect(app.state.settings.database_path) as connection:
        connection.execute(
            "UPDATE claims SET summary = 'changed locally' WHERE claim_number = 'JVM-CL-260014'"
        )
        connection.commit()
    seed_database(app.state.settings.database_path, force=True)
    with connect(app.state.settings.database_path) as connection:
        counts = {
            "actors": connection.execute("SELECT COUNT(*) FROM actors").fetchone()[0],
            "policies": connection.execute("SELECT COUNT(*) FROM policies").fetchone()[0],
            "claims": connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0],
            "evidence": connection.execute("SELECT COUNT(*) FROM evidence").fetchone()[0],
        }
        summary = connection.execute(
            "SELECT summary FROM claims WHERE claim_number = 'JVM-CL-260014'"
        ).fetchone()[0]
    assert counts == {
        "actors": len(ACTORS),
        "policies": len(POLICIES),
        "claims": len(CLAIMS),
        "evidence": len(EVIDENCE),
    }
    assert summary.startswith("A wind-thrown branch")


def test_change_desk_holds_client_asks_not_tickets():
    payload = json.loads((TRAINING_DIR / "change_requests.json").read_text())
    requests = payload["requests"]
    assert payload["fictional"] is True
    assert [item["week"] for item in requests] == [1]
    for item in requests:
        assert set(item) == {"id", "week", "from", "title", "request"}
        assert item["id"] == f"Week {item['week']}"
    raw = (TRAINING_DIR / "change_requests.json").read_text()
    raw += (TRAINING_DIR / "stakeholder_threads.json").read_text()
    giveaways = ("JVM-1", "JVM-2", "JVM-3", "JVM-4", "JVM-5", "JVM-CL-")
    for giveaway in (*giveaways, "acceptance_boundaries", "service_seam"):
        assert giveaway not in raw, giveaway


def test_change_desk_page_shows_the_ask_in_the_clients_words(client):
    choose_role(client, "theo.martin")
    page = client.get("/change-desk")
    assert page.status_code == 200
    assert "Show me something quick" in page.text
    assert "Dana Whitfield" in page.text
    assert "Acceptance boundaries" not in page.text
    assert "coaching prompts" not in page.text


def test_delayed_threads_are_bounded_and_formative():
    payload = json.loads((TRAINING_DIR / "stakeholder_threads.json").read_text())
    assert payload["fictional"] is True
    for thread in payload["threads"]:
        delays = [message["available_after_minutes"] for message in thread["messages"]]
        assert delays == sorted(delays)
        assert delays[0] == 0
        assert len(thread["messages"]) >= 3
