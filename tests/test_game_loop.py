from fastapi.testclient import TestClient

from swarm.api import app
from swarm.census import load_census
from swarm.db import save_people
from swarm.hatch import hatch
import swarm.db as dbmod
import swarm.llm as llm


def _client(tmp_path, monkeypatch, n=80):
    path = tmp_path / "s.sqlite"
    snaps = tmp_path / "snaps"
    snaps.mkdir()
    monkeypatch.setattr(dbmod, "DEFAULT_DB", path)
    monkeypatch.setattr(dbmod, "SNAPSHOT_DIR", snaps)
    monkeypatch.setattr(llm, "_key", lambda: "")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("SWARM_LLM", raising=False)
    monkeypatch.delenv("SWARM_MULTI_SESSION", raising=False)
    save_people(hatch(load_census(), seed=1, n=n), seed=1, path=path)
    return TestClient(app)


def test_one_shot_move_locks_after_use_but_try_it_still_works(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=60)
    first = client.post("/move", json={"target": "ai.mcp", "remember": True})
    assert first.status_code == 200
    moves = {m["target"]: m for m in first.json()["moves"]}
    assert moves["ai.mcp"]["locked"] is True

    second = client.post("/move", json={"target": "ai.mcp", "remember": True})
    assert second.status_code == 409
    assert "Already executed" in second.json()["detail"]

    rehearsal = client.post("/move", json={"target": "ai.mcp", "remember": False})
    assert rehearsal.status_code == 200


def test_repeatable_move_cools_down_then_unlocks(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=60)
    first = client.post("/move", json={"target": "quota.reset", "remember": True})
    assert first.status_code == 200
    blocked = client.post("/move", json={"target": "quota.reset", "remember": True})
    assert blocked.status_code == 409
    assert "Cooling down" in blocked.json()["detail"]

    client.post("/jump", json={"days": 60})
    again = client.post("/move", json={"target": "quota.reset", "remember": True})
    assert again.status_code == 200


def test_full_24_month_run_fires_shocks_and_builds_report_card(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=80)
    shocks = []
    last = None
    for _ in range(24):
        res = client.post("/jump", json={"days": 30})
        assert res.status_code == 200
        body = res.json()
        if body.get("shock"):
            shocks.append(body["shock"])
        last = body
        if body.get("game_over"):
            break
    assert last is not None
    assert last["game"]["over"] is True
    assert len(shocks) == 3
    assert len(last["history"]) >= 20
    report = last["game"]["report"]
    assert report["grade"] in ("S", "A", "B", "C", "D", "F")
    assert report["verdict"]
    assert report["shocks_survived"] == 3
    assert "Swarm 24-Month Report Card" in report["summary_text"]


def test_per_request_byok_header_powers_vin_without_server_key(tmp_path, monkeypatch):
    path = tmp_path / "byok.sqlite"
    snaps = tmp_path / "byok_snaps"
    snaps.mkdir()
    monkeypatch.setattr(dbmod, "DEFAULT_DB", path)
    monkeypatch.setattr(dbmod, "SNAPSHOT_DIR", snaps)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("SWARM_LLM", raising=False)
    monkeypatch.delenv("SWARM_MULTI_SESSION", raising=False)
    save_people(hatch(load_census(), seed=1, n=60), seed=1, path=path)
    client = TestClient(app)

    no_key = client.post("/ask", json={"message": "Will you stay?"})
    assert no_key.status_code == 200
    assert no_key.json()["asked"]["voice"] == "missing key"

    seen = {}

    def fake_complete(system, user, **kwargs):
        import json

        seen["route"] = llm._route()
        payload = json.loads(user)
        return json.dumps([{"id": c["id"], "text": "Using my own key here."} for c in payload["people"]])

    monkeypatch.setattr(llm, "complete", fake_complete)
    with_key = client.post(
        "/ask",
        json={"message": "Will you stay?"},
        headers={"x-swarm-api-key": "sk-or-v1-user-test-key"},
    )
    assert with_key.status_code == 200
    assert with_key.json()["asked"]["voice"] == "model"
    assert seen["route"][0] == "openrouter"
    assert seen["route"][1] == "sk-or-v1-user-test-key"


def test_multi_session_mode_isolates_visitors(tmp_path, monkeypatch):
    monkeypatch.setenv("SWARM_MULTI_SESSION", "1")
    monkeypatch.setattr("swarm.api.SESSION_ROOT", tmp_path / "sessions")
    c1 = TestClient(app)
    c2 = TestClient(app)

    r1 = c1.post("/setup/quickstart", json={"seed": 1, "n": 40})
    assert r1.status_code == 200
    r2 = c2.post("/setup/quickstart", json={"seed": 2, "n": 40})
    assert r2.status_code == 200

    c1.post("/jump", json={"days": 30})
    assert c1.get("/swarm").json()["day"] == 30
    assert c2.get("/swarm").json()["day"] == 0
