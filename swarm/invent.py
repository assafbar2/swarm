"""Turn a typed activity into a move spec the floor can walk."""
from __future__ import annotations

import copy
import re

from swarm.pack import _compile_move
from swarm.physics import MOVES, fill_median


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(t) > 2}


def nearest_move(text: str) -> str:
    want = _tokens(text)
    best = ""
    best_n = -1
    for key, spec in MOVES.items():
        blob = " ".join(
            str(spec.get(k) or "") for k in ("id", "title", "hint", "blurb", "kind")
        )
        n = len(want & _tokens(blob))
        if spec.get("kind") == "break" and {"down", "outage", "broke", "break"} & want:
            n += 2
        if spec.get("kind") == "price" and {"price", "bill", "quota", "cost"} & want:
            n += 2
        if spec.get("kind") == "ship" and {"ship", "launch", "release", "feature"} & want:
            n += 2
        if n > best_n:
            best, best_n = str(key), n
    return best or "ai.autofix"


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (s[:40] or "new").strip("-")


def _paint_with_llm(raw: dict, text: str) -> dict:
    try:
        from swarm import llm
    except Exception:
        return raw
    if not llm.available():
        return raw
    camps = ", ".join(f"{c.get('id')}: {c.get('label')}" for c in (raw.get("camps") or []))
    user = (
        f"Activity the operator typed: {text}\n"
        f"Closest known activity: {raw.get('title')}\n"
        f"Keep these camp ids: {camps}\n"
        "Return JSON with keys title, hint, kind (ship|break|price|tell), "
        "and optional feel_base (camp id to number). No markdown."
    )
    try:
        blob = llm.complete(
            "You describe how customers react to a product change. JSON only. Keep camp ids.",
            user,
            timeout=4.0,
            max_tokens=400,
            temperature=0.3,
        )
        data = llm.parse_json_object(blob) if hasattr(llm, "parse_json_object") else None
        if data is None:
            from swarm.llm import parse_json_list

            # fall back: try a mapping from a fenced object
            import json

            raw_txt = blob.strip()
            if raw_txt.startswith("```"):
                raw_txt = raw_txt.strip("`")
                raw_txt = raw_txt.split("\n", 1)[-1]
            start = raw_txt.find("{")
            end = raw_txt.rfind("}")
            data = json.loads(raw_txt[start : end + 1]) if start >= 0 and end > start else {}
        if not isinstance(data, dict):
            return raw
        if data.get("title"):
            raw["title"] = str(data["title"])[:160]
            raw["blurb"] = raw["title"]
        if data.get("hint"):
            raw["hint"] = str(data["hint"])[:240]
        if data.get("kind") in ("ship", "break", "price", "tell"):
            raw["kind"] = data["kind"]
        base = data.get("feel_base")
        if isinstance(base, dict) and raw.get("feel"):
            feel = dict(raw["feel"])
            feel["base"] = {str(k): float(v) for k, v in base.items()}
            raw["feel"] = feel
    except Exception:
        return raw
    return raw


def invent_spec(text: str, *, hat: str = "product", paint: bool | None = None) -> dict:
    """Clone the nearest catalog move, set least/typical/most, paint with a model if a key exists."""
    text = (text or "").strip()
    if not text:
        raise ValueError("type an activity")
    nearest = nearest_move(text)
    src = MOVES[nearest]
    raw = {
        "id": "invent." + _slug(text),
        "kind": src.get("kind") or "tell",
        "hat": hat or src.get("hat") or "product",
        "title": text,
        "hint": src.get("hint") or text,
        "blurb": text,
        "camps": [{"id": cid, "label": (src.get("labels") or {}).get(cid, cid)} for cid in (src.get("camps") or {})],
        "feel": copy.deepcopy(src.get("feel") or {}),
        "impact": fill_median(copy.deepcopy(src.get("impact") or {})),
        "big_leave": bool(src.get("big_leave")),
        "join_only": bool(src.get("join_only")),
        "bill_memory": bool(src.get("bill_memory")),
        "gift": bool(src.get("gift")),
        "strip_signals": list(src.get("strip_signals") or []),
        "strip_capabilities": list(src.get("strip_capabilities") or []),
    }
    if not raw["camps"]:
        raw["camps"] = [
            {"id": "yes_leave_it", "label": "Fine with it"},
            {"id": "yes_but_manual", "label": "Cautious"},
            {"id": "hell_no", "label": "Against it"},
            {"id": "not_me", "label": "Not them"},
            {"id": "leaving", "label": "Leaving"},
        ]
        raw["impact"] = fill_median(
            {
                "camps": {
                    "yes_leave_it": {"min_pct": 8, "median_pct": 18, "max_pct": 30},
                    "yes_but_manual": {"min_pct": 15, "median_pct": 28, "max_pct": 40},
                    "hell_no": {"min_pct": 10, "median_pct": 22, "max_pct": 36},
                    "not_me": {"min_pct": 12, "median_pct": 24, "max_pct": 40},
                    "leaving": {"min_pct": 0, "median_pct": 8, "max_pct": 18},
                }
            }
        )
        raw["feel"] = {
            "base": {
                "yes_leave_it": 0.3,
                "yes_but_manual": 0.4,
                "hell_no": 0.25,
                "not_me": 0.2,
                "leaving": 0.08,
            },
            "rules": [],
        }
    if paint is None:
        try:
            from swarm import llm as llm_mod

            paint = llm_mod.available()
        except Exception:
            paint = False
    if paint:
        raw = _paint_with_llm(raw, text)
    compiled = _compile_move(raw)
    compiled["nearest"] = nearest
    compiled["invented"] = True
    compiled["prompt"] = text
    return compiled
