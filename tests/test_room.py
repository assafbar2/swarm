import pytest

from swarm.census import load_census
from swarm.hatch import hatch
from swarm.physics import apply_move
from swarm.room import ASK_SYS, ask_reply, ask_the_room, room_talk, speak, talk_reply
import swarm.llm as llm


def test_room_talk_is_stratified_and_capped():
    people = hatch(load_census(), seed=1, n=200)
    apply_move(people, target="ai.autofix")
    quotes = room_talk(people, per_camp=10, max_n=60)
    assert 1 <= len(quotes) <= 60
    camps = {q["camp"] for q in quotes}
    geos = {q["geo"] for q in quotes}
    assert len(camps) >= 2
    assert len(geos) >= 2
    spoken = [p for p in people if p.get("_quote")]
    assert len(spoken) == len(quotes)
    assert any(q["asshole"] for q in quotes)
    assert quotes[0]["asshole"]


def test_talk_reply_plays_the_card():
    people = hatch(load_census(), seed=1, n=40)
    p = people[0]
    a = talk_reply(p, "Would you leave Autofix on?")
    b = talk_reply(p, "why did you install this?")
    assert a
    assert b
    assert b == p["origin"] or p["origin"][:12] in b


def test_room_llm_rewrites_every_line_from_the_card(monkeypatch):
    people = hatch(load_census(), seed=1, n=80)
    apply_move(people, target="quota.email")

    def fake_complete(system, user, **kwargs):
        import json

        cards = json.loads(user)
        return json.dumps([{"id": c["id"], "text": f"CARD {c['geo']} {c['plan']} {c['camp']}"} for c in cards])

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", fake_complete)
    quotes = room_talk(people)
    assert quotes
    painted = [q for q in quotes if q["voice"] == "model"]
    assert 1 <= len(painted) <= 12
    assert all(q["text"].startswith("CARD ") for q in painted)


def test_speak_uses_the_model_when_on(monkeypatch):
    people = hatch(load_census(), seed=1, n=20)
    p = people[0]
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(
        llm,
        "complete",
        lambda system, user, **k: f"I am {p['human']['seat']} in {p['human']['geo']}.",
    )
    text, src = speak(p, "who are you")
    assert src == "model"
    assert p["human"]["geo"] in text
    assert p["human"]["seat"] in text


def test_ask_the_room_plays_the_card(monkeypatch):
    people = hatch(load_census(), seed=1, n=80)
    apply_move(people, target="saas.down")

    def fake_complete(system, user, **kwargs):
        import json

        payload = json.loads(user)
        return json.dumps([{"id": c["id"], "text": f"ASK {c['camp']}"} for c in payload["people"]])

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", fake_complete)
    replies, src = ask_the_room(people, "Would you stay?", title="SaaS down")
    assert src == "model"
    assert replies
    assert all(r["text"].startswith("ASK ") for r in replies)
    them = next(p for p in people if p["id"] == replies[0]["id"])
    assert them["life"]["memory"][-1]["kind"] == "ask"
    assert them["life"]["memory"][-1]["user"] == "Would you stay?"


def test_ask_the_room_uses_the_question_and_a_spread(monkeypatch):
    people = hatch(load_census(), seed=1, n=80)
    apply_move(people, target="saas.down")
    seen = {}

    def fake_complete(system, user, **kwargs):
        import json

        seen["system"] = system
        seen["temperature"] = kwargs.get("temperature")
        payload = json.loads(user)
        seen["question"] = payload["question"]
        return json.dumps(
            [
                {"id": c["id"], "text": f"{payload['question']} — {c['camp']} here"}
                for c in payload["people"]
            ]
        )

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", fake_complete)
    replies, src = ask_the_room(people, "Would you stay if session replay were free?")
    assert src == "model"
    assert seen["temperature"] == 0.85
    assert seen["question"] == "Would you stay if session replay were free?"
    assert "spread" in seen["system"].lower() or "different" in seen["system"].lower()
    assert "humor" in seen["system"].lower() or "funny" in seen["system"].lower()
    texts = [r["text"] for r in replies]
    assert len(set(texts)) >= 3
    assert all("Would you stay" in t for t in texts)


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
def test_ask_the_room_requires_byok_with_no_key(monkeypatch, how):
    _no_model(monkeypatch, how)
    people = hatch(load_census(), seed=1, n=80)
    apply_move(people, target="saas.down")
    question = "Would you stay if we gave you free session replay?"
    replies, src = ask_the_room(people, question)
    assert src == how
    assert replies == []


@pytest.mark.parametrize("how", ["missing key", "off"])
def test_ask_one_camp_requires_byok_with_no_key(monkeypatch, how):
    _no_model(monkeypatch, how)
    people = hatch(load_census(), seed=1, n=80)
    apply_move(people, target="saas.down")
    camp = people[0]["_camp"]
    replies, src = ask_the_room(people, "Why?", camp=camp)
    assert src == how
    assert replies == []


@pytest.mark.parametrize("how", ["missing key", "off"])
def test_speak_plays_talk_reply_with_no_key(monkeypatch, how):
    _no_model(monkeypatch, how)
    people = hatch(load_census(), seed=1, n=40)
    p = people[0]
    for message in ("Would you leave Autofix on?", "why did you install this?", ""):
        text, src = speak(p, message)
        assert src == "template"
        assert text == talk_reply(p, message)
        assert text and text != "Missing key."


def test_ask_reply_answers_this_question():
    people = hatch(load_census(), seed=1, n=40)
    p = next(x for x in people if x["life"]["stage"] != "gone")
    line = ask_reply(p, "Should we ship Autofix to India first?")
    assert line
    low = line.lower()
    assert "autofix" in low or "india" in low or "ship" in low


def test_ask_sys_wants_a_spread():
    low = ASK_SYS.lower()
    assert "question" in low
    assert "humor" in low or "funny" in low
    assert "spread" in low or "different" in low


def test_ask_one_camp_only(monkeypatch):
    people = hatch(load_census(), seed=1, n=80)
    apply_move(people, target="saas.down")
    camp = people[0]["_camp"]

    def fake_complete(system, user, **kwargs):
        import json

        payload = json.loads(user)
        return json.dumps([{"id": c["id"], "text": "Because."} for c in payload["people"]])

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", fake_complete)
    replies, src = ask_the_room(people, "Why?", camp=camp)
    assert src == "model"
    assert replies
    assert all(r["camp"] == camp for r in replies)
