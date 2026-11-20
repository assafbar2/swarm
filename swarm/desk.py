"""Operator desk: talk ABOUT the swarm. Vin talks TO the room.

Physics already moved everyone. One call. Numbers already computed.
Hatch, jump, and scoring never call this.
"""
from __future__ import annotations

import json
from collections import Counter

from swarm.layout import GEO_LABELS, PLAN_LABELS, SEAT_LABELS
from swarm.physics import company_tally


DESK_SYS = """You brief the operator about the swarm.
Answer THIS question from the card only. The numbers are already computed.
Do not invent a geo, plan, seat, feature, or person who is not on the card.
Do not speak as a customer. You are the desk, not Vin.
2–5 short complete sentences. Always finish the last sentence. Dry is fine.
No markdown headings, no hashtags, no emoji.
just_left = people whose stage became gone on the last remembered walk.
just_flipped = everyone whose stage changed (pissed, in, gone). If just_left.n is 0, brief just_flipped — that is the news.
mix = the floor right now, including people who were already gone.
noun = what to call the people on the floor.
If there is no last walk, say so and brief the mix."""


def _shares(rows: list[dict], key: str, *, n: int = 4) -> list[dict]:
    c = Counter((r.get(key) or "?") for r in rows)
    return [{"key": k, "n": v} for k, v in c.most_common(n)]


def _pretty_seat(key: str) -> str:
    return SEAT_LABELS.get(key, key)


def _money(n: int) -> str:
    v = abs(int(n or 0))
    if v >= 1_000_000:
        s = f"${v / 1_000_000:.1f}M".replace(".0M", "M")
    elif v >= 1000:
        s = f"${round(v / 1000)}k"
    else:
        s = f"${v}"
    return s


def _nouns() -> str:
    from swarm.pack import current_pack

    try:
        return current_pack().nouns
    except Exception:
        return "builders"


def _top(rows: list[dict] | None, labels: dict) -> str:
    row = (rows or [None])[0]
    if not row:
        return ""
    return f"{labels.get(row['key'], row['key'])} ({row['n']})"


def _mix_brief(mix: dict, nouns: str) -> str:
    living = mix.get("living") or 0
    bits = [
        f"{living} {nouns} on the floor, {mix.get('gone') or 0} already gone, "
        f"{_money(mix.get('arr') or 0)} ARR."
    ]
    bits.append(
        f"{mix.get('trying') or 0} still trying, {mix.get('in') or 0} in, "
        f"{mix.get('pissed') or 0} pissed."
    )
    biggest = [
        b
        for b in (
            _top(mix.get("seat"), SEAT_LABELS),
            _top(mix.get("plan"), PLAN_LABELS),
            _top(mix.get("geo"), GEO_LABELS),
        )
        if b
    ]
    if biggest:
        bits.append("Biggest groups: " + ", ".join(biggest) + ".")
    return " ".join(bits)


def desk_card(people: list[dict], question: str, last_walk: dict | None) -> dict:
    living = [p for p in people if p["life"]["stage"] != "gone"]
    tally = company_tally(people)
    stages = Counter(p["life"]["stage"] for p in people)
    by_id = {p["id"]: p for p in people}
    flips = list((last_walk or {}).get("flips") or [])
    left = [f for f in flips if f.get("to") == "gone"]
    last = None
    if last_walk:
        last = {
            "target": last_walk.get("target"),
            "title": last_walk.get("title"),
            "remember": last_walk.get("remember"),
        }

    def _examples(rows: list[dict]) -> list[dict]:
        out = []
        for f in rows[:3]:
            p = by_id.get(f.get("id") or "")
            out.append(
                {
                    "name": (p or {}).get("display_name") or "someone",
                    "from": f.get("from"),
                    "to": f.get("to"),
                    "camp": f.get("camp"),
                    "seat": _pretty_seat(f.get("seat") or ""),
                    "geo": f.get("geo"),
                    "plan": f.get("plan"),
                    "shop": f.get("shop"),
                    "arr": f.get("arr") or 0,
                }
            )
        return out

    just_left = None
    if left:
        just_left = {
            "n": len(left),
            "arr": int(sum(int(f.get("arr") or 0) for f in left)),
            "seat": _shares(left, "seat"),
            "geo": _shares(left, "geo"),
            "plan": _shares(left, "plan"),
            "shop": _shares(left, "shop"),
            "camp": _shares(left, "camp"),
            "examples": _examples(left),
        }
    just_flipped = None
    if flips:
        to_counts = Counter(f.get("to") for f in flips)
        paths = Counter(f"{f.get('from')}→{f.get('to')}" for f in flips)
        just_flipped = {
            "n": len(flips),
            "to_gone": int(to_counts.get("gone") or 0),
            "to_pissed": int(to_counts.get("pissed") or 0),
            "to_in": int(to_counts.get("in") or 0),
            "to_trying": int(to_counts.get("trying") or 0),
            "paths": [{"key": k, "n": v} for k, v in paths.most_common(6)],
            "seat": _shares(flips, "seat"),
            "geo": _shares(flips, "geo"),
            "plan": _shares(flips, "plan"),
            "shop": _shares(flips, "shop"),
            "camp": _shares(flips, "camp"),
            "arr": int(sum(int(f.get("arr") or 0) for f in flips)),
            "examples": _examples(flips),
        }
    return {
        "question": question,
        "instruction": "Brief the operator. Stay on the card. Finish every sentence.",
        "noun": _nouns(),
        "last": last,
        "mix": {
            "n": len(people),
            "living": len(living),
            "gone": int(stages.get("gone") or 0),
            "trying": int(stages.get("trying") or 0),
            "in": int(stages.get("in") or 0),
            "pissed": int(stages.get("pissed") or 0),
            "arr": tally["arr"],
            "seat": _shares(
                [{"seat": p["human"]["seat"]} for p in living], "seat"
            ),
            "plan": _shares(
                [{"plan": p["account"]["plan"]} for p in living], "plan"
            ),
            "geo": _shares(
                [{"geo": p["human"]["geo"]} for p in living], "geo"
            ),
        },
        "just_left": just_left,
        "just_flipped": just_flipped,
    }


def desk_template(card: dict) -> str:
    mix = card.get("mix") or {}
    last = card.get("last") or {}
    left = card.get("just_left")
    flipped = card.get("just_flipped") or {}
    title = last.get("title") or last.get("target") or "the last walk"
    q = (card.get("question") or "").lower()
    about_left = any(w in q for w in ("left", "gone", "leav", "churn", "lost", "common"))
    living = mix.get("living")
    arr = _money(mix.get("arr") or 0)
    nouns = card.get("noun") or "builders"
    if left and left.get("n"):
        bits = [f"{left['n']} went gone after {title}."]
        if left.get("arr"):
            bits.append(f"They were worth {_money(left['arr'])} ARR.")
        seat = (left.get("seat") or [None])[0]
        if seat:
            bits.append(f"Most common seat: {_pretty_seat(seat['key'])} ({seat['n']}).")
        plan = (left.get("plan") or [None])[0]
        if plan:
            bits.append(f"Plan: {plan['key']} ({plan['n']}).")
        geo = (left.get("geo") or [None])[0]
        if geo:
            bits.append(f"Geo: {geo['key']} ({geo['n']}).")
        return " ".join(bits)
    if about_left and last:
        bits = [f"Nobody went gone on {title}."]
        if flipped.get("to_pissed"):
            bits.append(f"{flipped['to_pissed']} went pissed.")
            seat = (flipped.get("seat") or [None])[0]
            if seat:
                bits.append(f"Most common seat among who flipped: {_pretty_seat(seat['key'])} ({seat['n']}).")
            path = (flipped.get("paths") or [None])[0]
            if path:
                bits.append(f"Typical path: {path['key']} ({path['n']}).")
        bits.append(f"{living} {nouns} still here, {mix.get('gone') or 0} already gone, {arr} ARR.")
        return " ".join(bits)
    if last:
        return (
            f"Last move: {title}. "
            f"{flipped.get('to_gone') or 0} left and {flipped.get('to_pissed') or 0} got pissed. "
            f"{living} {nouns} still here, {arr} ARR."
        )
    return "No moves yet this morning. " + _mix_brief(mix, nouns)


def ask_operator(people: list[dict], question: str, last_walk: dict | None) -> tuple[str, str]:
    from swarm import llm

    card = desk_card(people, question, last_walk)
    fallback = desk_template(card)
    if not llm.available():
        return fallback, "template"
    try:
        text = llm.complete(
            DESK_SYS, json.dumps(card), timeout=28.0, max_tokens=2048, temperature=0.35
        )
    except Exception:
        return fallback, "template"
    text = (text or "").strip().strip('"').strip("'")
    if not text:
        return fallback, "template"
    text = text[:1200]
    if text[-1] not in ".!?":
        return fallback, "template"
    return text, "model"
