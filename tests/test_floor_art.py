from pathlib import Path

from swarm.physics import MOVES, move_catalog
from tests.test_api import _client

ROOT = Path(__file__).resolve().parent.parent


def test_catalog_lists_each_moves_camps_in_order():
    by_target = {m["target"]: m for m in move_catalog()}
    auto = by_target["ai.autofix"]
    assert auto["camps"] == ["yes_leave_it", "yes_but_manual", "hell_no", "not_me", "leaving"]
    for target, spec in MOVES.items():
        assert by_target[target]["camps"] == list(spec["camps"])


def test_dots_carry_the_last_reaction_for_arms(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=60)
    before = client.get("/swarm").json()["swarm"]
    assert all(d["react_move"] in (None, "quotas") for d in before), "only hatch backstory before a move"
    out = client.post("/move", json={"target": "ai.autofix", "remember": True}).json()
    camps = set(out["labels"])
    moved = [d for d in out["swarm"] if d["react"]]
    assert moved
    assert all(d["react_move"] == "ai.autofix" and d["react"] in camps for d in moved)
    grouped = client.post("/group", json={"by": "plan"}).json()
    assert grouped["group_by"] == "plan"
    still = {d["id"]: d["react"] for d in grouped["swarm"]}
    assert all(still[d["id"]] == d["react"] for d in moved)


def test_talk_does_not_count_as_a_reaction(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=40)
    out = client.post("/move", json={"target": "ai.autofix", "remember": True}).json()
    who = next(d for d in out["swarm"] if d["react"])
    client.post("/talk", json={"person_id": who["id"], "message": "hi"})
    again = {d["id"]: d for d in client.get("/swarm").json()["swarm"]}
    assert again[who["id"]]["react"] == who["react"]


def test_line_art_assets_are_served(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=20)
    for path in ("/static/lalinea.js", "/static/linea-layout.js", "/static/linea.css"):
        res = client.get(path)
        assert res.status_code == 200, path
    for font in ("caveat-brush-latin", "patrick-hand-latin"):
        res = client.get(f"/static/fonts/{font}.woff2")
        assert res.status_code == 200
        assert res.headers["content-type"] == "font/woff2"
    assert (ROOT / "swarm" / "static" / "fonts" / "OFL-CaveatBrush.txt").is_file()
    assert (ROOT / "swarm" / "static" / "fonts" / "OFL-PatrickHand.txt").is_file()
    assert "fonts.googleapis" not in client.get("/static/linea.css").text


def test_floor_and_setup_use_the_one_line_art(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, n=20)
    floor = client.get("/").text
    for needle in (
        "/static/linea.css",
        "/static/lalinea.js",
        "/static/linea-layout.js",
        "perFigureLine",
        "1 figure = ",
        "prefers-reduced-motion",
        "skipAnim",
        'id="side"',
        'id="card"',
        'id="cold-line"',
    ):
        assert needle in floor, needle
    assert floor.index('<div id="card">') < floor.index('<div id="room">')
    setup = client.get("/setup").text
    for needle in ("/static/linea.css", "/static/lalinea.js", "masthead-art", "stripPainter", "drawSteps"):
        assert needle in setup, needle
    assert "Building the floor" in setup
