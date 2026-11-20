from fastapi.testclient import TestClient

from swarm.api import app
from swarm.census import load_census
from swarm.db import save_people
from swarm.hatch import hatch
import swarm.db as dbmod
import swarm.llm as llm


def _client(tmp_path, monkeypatch, n=60):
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
    save_people(hatch(load_census(), seed=1, n=n), seed=1, path=path)
    return TestClient(app)


def test_floor_page_has_jump(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=40)
    page = client.get("/")
    assert page.status_code == 200
    assert "Jump a month" in page.text
    assert "Save now" in page.text
    assert "Rewind" in page.text
    assert "Start over" in page.text
    assert "Clear saves" in page.text
    assert "btn-clock" in page.text
    assert "The champions*" in page.text
    assert "Twitter assholes" not in page.text
    assert "learn more" in page.text
    assert "Talk to one" not in page.text
    assert "Put them back" in page.text
    assert "square's title" not in page.text
    assert "Ask Vin to talk to the room" in page.text
    assert "Clear copies" not in page.text
    assert "btn-census" in page.text
    assert "this morning" in page.text
    assert "Pick a hat" not in page.text
    assert "Cheat the mix" not in page.text
    assert 'value="product" selected' in page.text
    assert 'value="all" selected' not in page.text
    assert "IC Eng" in page.text
    assert "Ask Vin" in page.text
    assert "Operator" in page.text
    assert "desk-in" in page.text
    assert "What's common about who just left?" in page.text
    assert "Who's on the floor this morning?" in page.text
    assert 'id="here"' in page.text
    assert "renderHere" in page.text
    assert "Pick a move" in page.text
    assert 'id="move"' in page.text
    assert 'id="btn-go"' in page.text
    assert "desk-hints" in page.text
    assert 'class="vin"' not in page.text
    assert "They're already in the thread." in page.text
    assert "A month of production." in page.text
    assert "They're processing the news." not in page.text
    assert "India corporate" not in page.text
    assert "tweet-tip" in page.text
    assert "data-full" in page.text
    assert "ask-go" in page.text
    assert "skipToEnd" in page.text
    assert 'id="day"' in page.text
    assert "clockBuf" in page.text
    assert "easter" not in page.text.lower()
    assert "click the year" not in page.text.lower()
    assert "Hatch-with-arrow" not in page.text
    assert page.text.count('id="btn-setup"') == 1
    assert "/favicon.svg" in page.text
    icon = client.get("/favicon.svg")
    assert icon.status_code == 200
    assert 'id="tally"' in page.text
    assert ">users<" not in page.text
    assert "tallyLabels.customers" in page.text
    assert ">arr<" in page.text
    assert "<span>Who's here</span>" in page.text
    assert "<span>Time</span>" in page.text
    assert "<title>Swarm</title>" in page.text
    assert "<h1>Swarm</h1>" in page.text
    assert "REVIEW_SHAPES" in page.text
    assert ">Today<" in page.text
    assert "The Colony" not in page.text
    assert "colony" not in page.text
    assert "move-tip" in page.text
    assert "deck-cards" in page.text
    assert "btn-try" in page.text
    assert "move-hint" not in page.text
    assert "Month 24. The floor is at rest." in page.text
    assert "Two years" not in page.text
    assert "Bring your own key" in page.text
    assert "No keys are hosted or subsidized" in page.text
    assert "trying, in, pissed, gone" in page.text
    assert "m.title" in page.text
    assert "startReview" in page.text
    assert "packReview" in page.text
    assert "Control+R" in page.text
    assert "These are their stories." in page.text
    assert "3 a.m. bug that ruins the weekend" in page.text
    assert "click for ta da" in page.text
    assert "Except when they're not. (fake)" not in page.text
    assert 'id="cold"' in page.text
    assert "COLD_ID" in page.text
    assert page.text.index("const COLD_ID") < page.text.rindex("showCold();")
    assert page.text.index("let reviewTimer") < page.text.rindex("showCold();")


def test_move_and_jump_endpoints(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=60)
    swarm = client.get("/swarm")
    assert swarm.status_code == 200
    assert swarm.json()["mode"] == "life"
    assert len(swarm.json()["swarm"]) == 60
    assert swarm.json()["mix"]["n"] == 60
    assert swarm.json()["tally"]["customers"] <= 60
    assert swarm.json()["tally"]["arr"] >= 0
    assert swarm.json()["game"]["months"] == 24
    assert swarm.json()["game"]["over"] is False
    wf = swarm.json()["mix"]["waterfall"]
    assert wf["n"] == 60
    assert wf["source"] == "hatch"
    assert wf["geo"][0]["key"] == "us"
    assert sum(g["n"] for g in wf["geo"]) == 60
    assert wf["geo"][0]["seat"]
    assert wf["geo"][0]["host"]
    assert wf["geo"][0]["plan"]
    assert swarm.json()["mix"]["census"]["file"] == "packs/demo/census.yaml"
    assert "builders-in-production" in swarm.json()["mix"]["census"]["line"]
    assert "briefs" in swarm.json()
    assert swarm.json()["briefs"]["context"]["cs"]
    assert "forecast" not in swarm.json()["briefs"]
    assert swarm.json()["title"] == "Grouped by Today"
    assert "Colony" not in swarm.json()["title"]
    catalog = {m["target"]: m for m in swarm.json()["moves"]}
    assert {"ai.autofix", "saas.down", "quota.email", "sdk.break", "logs.pack", "ai.mcp", "quota.reset", "session.take"} <= set(catalog)
    for m in catalog.values():
        assert m["title"] and m["blurb"]
        assert m["title"] != m["blurb"]
        assert m.get("hint")
    moved = client.post("/move", json={"target": "ai.autofix"})
    assert moved.status_code == 200
    body = moved.json()
    assert body["mode"] == "move"
    assert body["quotes"]
    assert len(body["quotes"]) <= 60
    assert body["day"] == 30
    pid = body["swarm"][0]["id"]
    card = client.get(f"/builder/{pid}")
    assert card.status_code == 200
    assert card.json()["name"]
    alias = client.get(f"/person/{pid}")
    assert alias.status_code == 200
    assert alias.json()["name"] == card.json()["name"]
    missing = client.get("/builder/no-such-builder")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "no such builder"
    talked = client.post("/talk", json={"person_id": pid, "message": "why did you install this?"})
    assert talked.status_code == 200
    assert talked.json()["reply"]
    assert talked.json()["reply"] != "Missing key."
    assert talked.json()["voice_source"] == "template"
    jumped = client.post("/jump", json={"days": 30})
    assert jumped.status_code == 200
    assert jumped.json()["day"] == 60
    assert jumped.json()["mode"] == "life"
    life = client.post("/life")
    assert life.status_code == 200
    assert life.json()["mode"] == "life"
    down = client.post("/move", json={"target": "saas.down", "remember": True})
    assert down.status_code == 200
    assert down.json()["target"] == "saas.down"
    assert down.json()["mode"] == "move"
    quota = client.post("/move", json={"target": "quota.email"})
    assert quota.status_code == 200
    asked = client.post("/ask", json={"message": "Would you stay?"})
    assert asked.status_code == 200
    assert asked.json()["asked"]["message"] == "Would you stay?"
    assert asked.json()["asked"]["voice"] == "missing key"
    assert asked.json()["asked"]["replies"] == []
    assert asked.json().get("swarm") != []
    floor = client.get("/swarm").json()["swarm"]
    assert floor
    desked = client.post("/desk", json={"message": "What's common about who just left?"})
    assert desked.status_code == 200
    assert desked.json()["desk"]["text"]
    assert desked.json()["desk"]["text"] != "Missing key."
    assert desked.json()["desk"]["voice"] == "template"
    assert desked.json()["last_walk"] is None or "left" in desked.json()["last_walk"]
    copied = client.post("/copy", json={"copy_id": "t1"})
    assert copied.status_code == 200
    assert copied.json()["copy_id"] == "t1"
    restored = client.post("/restore", json={"copy_id": "t1"})
    assert restored.status_code == 200
    assert restored.json()["copy_id"] == "t1"
    grouped = client.post("/group", json={"by": "plan"})
    assert grouped.status_code == 200
    assert grouped.json()["group_by"] == "plan"
    assert "enterprise" in grouped.json()["labels"]
    reset = client.post("/reset")
    assert reset.status_code == 200
    client.post("/copy", json={"copy_id": "t2"})
    cleared = client.post("/copies/clear")
    assert cleared.status_code == 200
    assert cleared.json()["cleared"] >= 1
    assert cleared.json()["copies"] == []


def test_ask_after_champion_does_not_empty_the_floor(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=60)
    moved = client.post("/move", json={"target": "campaign.champion", "remember": True})
    assert moved.status_code == 200
    before = len(moved.json()["swarm"])
    assert before >= 60
    asked = client.post("/ask", json={"message": "champions"})
    assert asked.status_code == 200
    body = asked.json()
    assert body["asked"]["message"] == "champions"
    assert "camps" not in body or body["camps"]
    assert body.get("swarm") != []
    if "swarm" in body:
        assert len(body["swarm"]) == before
    still = client.get("/swarm")
    assert still.status_code == 200
    assert len(still.json()["swarm"]) == before
    html = client.get("/").text
    assert "data.swarm || []" not in html
    assert "hasDots" in html
    assert "tally" not in body and "mix" not in body and "copies" not in body
    assert "if (data.tally || data.mix) renderTally(data)" in html
    assert "if (data.copies) renderCopies(data.copies)" in html
    assert "const w = walked || {}" in html


def test_no_key_keeps_every_mouth_talking(tmp_path, monkeypatch):
    from swarm.db import get_person
    from swarm.room import talk_reply

    client = _client(tmp_path, monkeypatch, n=60)

    def boom(*a, **k):
        raise AssertionError("no model call without a key")

    monkeypatch.setattr(llm, "complete", boom)
    floor = client.get("/swarm").json()
    assert floor["llm"] is False
    assert floor["pack"]["nouns"] == "builders"
    assert floor["pack"]["scoreboard"]["customers"] == "builders"
    desked = client.post("/desk", json={"message": "Who's on the floor this morning?"}).json()["desk"]
    assert desked["voice"] == "template"
    assert desked["text"].startswith("No moves yet this morning.")
    pid = floor["swarm"][0]["id"]
    p = get_person(pid)
    talked = client.post("/talk", json={"person_id": pid, "message": "Would you leave Autofix on?"}).json()
    assert talked["voice_source"] == "template"
    assert talked["reply"] == talk_reply(p, "Would you leave Autofix on?")
    assert talked["life"]["memory"][-1]["quote"] == talked["reply"]
    asked = client.post("/ask", json={"message": "Would you stay?"}).json()["asked"]
    assert asked["voice"] == "missing key"
    assert asked["replies"] == []
    assert all(r["text"] and r["voice"] == "template" for r in asked["replies"])


def test_saves_carry_their_month(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=40)
    client.post("/copy", json={"copy_id": "m0"})
    client.post("/jump", json={"days": 90})
    saved = client.post("/copy", json={"copy_id": "m3"}).json()["copies"]
    months = {c["copy_id"]: c["month"] for c in saved}
    assert months["m0"] == 0
    assert months["m3"] == 3
    assert {c["copy_id"]: c["day"] for c in saved}["m3"] == 90
    assert client.get("/swarm").json()["copies"][0]["month"] == 3


def test_reaction_shows_the_last_go_without_walking_again(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=60)
    none_yet = client.post("/reaction")
    assert none_yet.status_code == 409
    moved = client.post("/move", json={"target": "ai.autofix", "remember": True}).json()
    camps = {p["id"]: p["camp"] for p in moved["swarm"]}
    day = moved["day"]
    client.post("/move", json={"target": "saas.down", "remember": False})
    client.post("/group", json={"by": "plan"})
    back = client.post("/reaction")
    assert back.status_code == 200
    body = back.json()
    assert body["mode"] == "move"
    assert body["target"] == "ai.autofix"
    assert body["day"] == day
    assert {p["id"]: p["camp"] for p in body["swarm"] if p["id"] in camps} == camps
    assert set(body["camps"]) >= {p["camp"] for p in body["swarm"]}


def test_try_it_note_talks_about_try_it_and_go(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=40)
    tried = client.post("/move", json={"target": "ai.autofix", "remember": False}).json()
    assert "Try it" in tried["note"] and "GO" in tried["note"]
    assert "rehearsal" not in tried["note"].lower()


def test_jump_can_reach_month_24(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=40)
    too_far = client.post("/jump", json={"days": 721})
    assert too_far.status_code == 422
    jumped = client.post("/jump", json={"days": 720})
    assert jumped.status_code == 200
    game = jumped.json()["game"]
    assert game["month"] == 24
    assert game["over"] is True
    assert jumped.json()["day"] == 720

