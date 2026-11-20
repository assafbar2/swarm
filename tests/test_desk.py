import pytest

from swarm.census import load_census
from swarm.db import load_people, save_people
from swarm.desk import ask_operator, desk_card, desk_template
from swarm.engine import load_last_walk, run_desk, run_move
from swarm.hatch import hatch
import swarm.db as dbmod
import swarm.llm as llm


def _seed(tmp_path, monkeypatch, n=200):
    path = tmp_path / "s.sqlite"
    snaps = tmp_path / "snaps"
    snaps.mkdir()
    monkeypatch.setattr(dbmod, "DEFAULT_DB", path)
    monkeypatch.setattr(dbmod, "SNAPSHOT_DIR", snaps)
    save_people(hatch(load_census(), seed=1, n=n), seed=1, path=path)
    return path


def test_remembered_move_records_who_flipped(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    run_move(target="saas.down", remember=True)
    walk = load_last_walk()
    assert walk
    assert walk["target"] == "saas.down"
    assert walk["remember"] is True
    assert walk["flips"]
    assert any(f["to"] == "pissed" for f in walk["flips"])


def test_desk_template_names_who_just_left():
    card = {
        "question": "What's common about who just left?",
        "last": {"target": "session.take", "title": "Session replay is Business now. Off the free plan."},
        "mix": {"living": 1700, "gone": 300, "arr": 10_000_000},
        "just_left": {
            "n": 12,
            "arr": 12000,
            "seat": [{"key": "coder", "n": 9}],
            "plan": [{"key": "developer", "n": 10}],
            "geo": [{"key": "us", "n": 7}],
        },
        "just_flipped": {"n": 20, "to_gone": 12, "to_pissed": 8},
    }
    text = desk_template(card)
    assert "12 went gone" in text
    assert "IC Eng" in text
    assert "developer" in text


def test_desk_template_says_nobody_left_when_empty():
    card = desk_card(
        [
            {
                "id": "a",
                "display_name": "A",
                "human": {"seat": "coder", "geo": "us", "shop": "startup"},
                "account": {"plan": "team", "arr_band": "1k"},
                "life": {"stage": "in"},
            }
        ],
        "What's common about who just left?",
        {"target": "ai.mcp", "title": "Ship editor MCP", "remember": True, "flips": []},
    )
    text = desk_template(card)
    assert "Nobody went gone" in text


def test_desk_uses_the_model_when_on(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    run_move(target="saas.down", remember=True)
    seen = {}

    def fake_complete(system, user, **kwargs):
        import json

        seen["system"] = system
        seen["card"] = json.loads(user)
        seen["max_tokens"] = kwargs.get("max_tokens")
        return "Most who flipped were ICs who flew blind."

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", fake_complete)
    people = load_people()
    text, src = ask_operator(people, "What's common about who just left?", load_last_walk())
    assert src == "model"
    assert "ICs" in text
    assert seen["card"]["question"].startswith("What's common")
    assert "just_left" in seen["card"]
    assert seen["card"]["just_flipped"]
    assert seen["card"]["just_flipped"]["paths"]
    assert seen["max_tokens"] >= 2000
    assert "customer" in seen["system"].lower() or "desk" in seen["system"].lower()


def test_cut_off_model_line_falls_back_to_template(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    run_move(target="saas.down", remember=True)
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(
        llm,
        "complete",
        lambda system, user, **k: "Nobody went gone on the last walk. One account flipped to",
    )
    people = load_people()
    text, src = ask_operator(people, "What's common about who just left?", load_last_walk())
    assert src == "template"
    assert text[-1] in ".!?"
    assert "flipped to" not in text or text.strip().endswith(".")


def _no_model(monkeypatch, how):
    if how == "missing key":
        monkeypatch.setattr(llm, "_key", lambda: "")
        monkeypatch.delenv("SWARM_LLM", raising=False)
    else:
        monkeypatch.setenv("SWARM_LLM", "off")

    def boom(*a, **k):
        raise AssertionError("no model call without a key")

    monkeypatch.setattr(llm, "complete", boom)
    assert llm.off_reason() == how


@pytest.mark.parametrize("how", ["missing key", "off"])
def test_operator_briefs_from_the_template_with_no_key(tmp_path, monkeypatch, how):
    _seed(tmp_path, monkeypatch, n=80)
    _no_model(monkeypatch, how)
    people = load_people()
    question = "Who's on the floor this morning?"
    text, src = ask_operator(people, question, None)
    assert src == "template"
    assert text == desk_template(desk_card(people, question, None))
    assert text.startswith("No moves yet this morning.")
    assert "builders on the floor" in text
    assert "pissed" in text
    assert "Biggest groups:" in text


@pytest.mark.parametrize("how", ["missing key", "off"])
def test_run_desk_briefs_the_last_walk_with_no_key(tmp_path, monkeypatch, how):
    _seed(tmp_path, monkeypatch, n=80)
    _no_model(monkeypatch, how)
    run_move(target="saas.down", remember=True)
    out = run_desk("What's common about who just left?")
    assert out["desk"]["voice"] == "template"
    assert out["desk"]["text"] != "Missing key."
    assert "SaaS" in out["desk"]["text"] or "gone" in out["desk"]["text"]
    assert out["desk"]["text"][-1] in ".!?"


def test_run_desk_returns_a_briefing(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda system, user, **k: "No remembered walk yet. Swarm is small.")
    out = run_desk("What's common about who just left?")
    assert out["desk"]["message"].startswith("What's common")
    assert out["desk"]["text"]
    assert out["desk"]["voice"] == "model"
    assert "No remembered walk" in out["desk"]["text"]
    run_move(target="saas.down", remember=True)
    monkeypatch.setattr(llm, "complete", lambda system, user, **k: "Most who flipped were ICs who flew blind.")
    after = run_desk("What's common about who just left?")
    assert after["desk"]["text"]
    assert "No remembered walk" not in after["desk"]["text"]
