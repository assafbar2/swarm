from __future__ import annotations

import json
import secrets
from collections import Counter
from datetime import datetime, timezone
from random import Random

from swarm.db import (
    clear_copies,
    copy_swarm,
    get_person,
    insert_people,
    list_copies,
    load_people,
    log_event,
    meta_get,
    meta_set,
    restore_swarm,
    swarm_dots,
    upsert_people,
)
from swarm.layout import GEO_LABELS, GROUPS, PLAN_LABELS, SEAT_LABELS, SHOP_LABELS, place_stable
from swarm.desk import ask_operator
from swarm.physics import (
    MOVES,
    apply_move,
    arr_usd,
    company_tally,
    feel,
    jump,
    move_catalog,
    nudge_month_tally,
    pick_camp,
    to_group_floor,
)
from swarm.room import ask_the_room, room_talk, speak


def current_mode() -> str:
    return meta_get("mode", "life") or "life"


def current_day() -> int:
    return int(meta_get("sim_day", "0") or 0)


def current_target() -> str:
    return meta_get("move_target", "") or ""


def current_group() -> str:
    by = meta_get("group_by", "stage") or "stage"
    return by if by in GROUPS else "stage"


STAGES = ("trying", "in", "pissed", "gone")
GAME_MONTHS = 24
GAME_DAYS = GAME_MONTHS * 30


def game_months() -> int:
    from swarm.pack import current_pack

    return int(current_pack().run_months or GAME_MONTHS)


def game_days() -> int:
    return game_months() * 30


def _stage_counts(people: list[dict]) -> dict:
    return dict(Counter(p["life"]["stage"] for p in people))


def _flips(people: list[dict], before_stage: dict[str, str], before_arr: dict[str, int]) -> list[dict]:
    out = []
    for p in people:
        prev = before_stage.get(p["id"])
        now = p["life"]["stage"]
        if not prev or prev == now:
            continue
        out.append(
            {
                "id": p["id"],
                "from": prev,
                "to": now,
                "camp": p.get("_camp") or now,
                "arr": int(before_arr.get(p["id"]) or 0),
                "seat": p["human"]["seat"],
                "geo": p["human"]["geo"],
                "plan": p["account"]["plan"],
                "shop": p["human"]["shop"],
            }
        )
    return out


def _save_last_walk(*, target: str, title: str, remember: bool, flips: list[dict]) -> None:
    meta_set(
        "last_walk",
        json.dumps(
            {
                "target": target,
                "title": title,
                "remember": remember,
                "flips": flips,
            }
        ),
    )


def load_last_walk() -> dict | None:
    raw = meta_get("last_walk", "") or ""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def clear_last_walk() -> None:
    meta_set("last_walk", "")


def _current_seed() -> int:
    try:
        return int(meta_get("seed", "1") or 1)
    except ValueError:
        return 1


def load_history() -> list[dict]:
    raw = meta_get("history", "") or ""
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def _ensure_history(people: list[dict]) -> list[dict]:
    hist = load_history()
    if hist:
        return hist
    tally = company_tally(people)
    stages = _stage_counts(people)
    row = {
        "month": 0,
        "day": 0,
        "customers": tally["customers"],
        "arr": tally["arr"],
        "trying": int(stages.get("trying") or 0),
        "in": int(stages.get("in") or 0),
        "pissed": int(stages.get("pissed") or 0),
        "gone": int(stages.get("gone") or 0),
        "event": "Day 0",
    }
    meta_set("history", json.dumps([row]))
    return [row]


def _append_history(people: list[dict], *, event: str, shock: str | None = None) -> list[dict]:
    hist = _ensure_history(people)
    tally = company_tally(people)
    stages = _stage_counts(people)
    day = current_day()
    month = min(game_months(), day // 30)
    row = {
        "month": month,
        "day": day,
        "customers": tally["customers"],
        "arr": tally["arr"],
        "trying": int(stages.get("trying") or 0),
        "in": int(stages.get("in") or 0),
        "pissed": int(stages.get("pissed") or 0),
        "gone": int(stages.get("gone") or 0),
        "event": event,
    }
    if shock:
        row["shock"] = shock
    if hist and hist[-1].get("month") == month and month > 0:
        hist[-1] = row
    else:
        hist.append(row)
    meta_set("history", json.dumps(hist))
    return hist


ONE_SHOT_KINDS = frozenset({"ship", "take"})
REPEAT_COOLDOWN_MONTHS = 2


def load_move_usage() -> dict[str, list[int]]:
    raw = meta_get("move_usage", "") or ""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _record_move_used(target: str, month: int) -> None:
    usage = load_move_usage()
    months = list(usage.get(target) or [])
    months.append(month)
    usage[target] = months
    meta_set("move_usage", json.dumps(usage))


def check_move_allowed(target: str, spec: dict | None = None) -> str | None:
    """Return a human reason if this move is locked or cooling down, else None."""
    if spec and spec.get("invented"):
        return None
    usage = load_move_usage()
    used_months = usage.get(target) or []
    if not used_months:
        return None
    spec = spec or MOVES.get(target) or {}
    kind = str(spec.get("kind") or "")
    if kind in ONE_SHOT_KINDS:
        return f"Already executed in month {used_months[-1]}. Try it still works."
    cur_m = current_day() // 30
    wait = REPEAT_COOLDOWN_MONTHS - (cur_m - int(used_months[-1]))
    if wait > 0:
        unit = "month" if wait == 1 else "months"
        return f"Cooling down ({wait} {unit} left). Try it still works."
    return None


def _annotated_catalog() -> list[dict]:
    usage = load_move_usage()
    cur_m = current_day() // 30
    out = []
    for item in move_catalog():
        target = item["target"]
        used_months = usage.get(target) or []
        kind = str(item.get("kind") or "")
        locked = False
        cooldown_left = 0
        status = ""
        if used_months:
            if kind in ONE_SHOT_KINDS:
                locked = True
                status = f"Done (m{used_months[-1]})"
            else:
                wait = REPEAT_COOLDOWN_MONTHS - (cur_m - int(used_months[-1]))
                if wait > 0:
                    cooldown_left = wait
                    status = f"Wait {wait}m"
        row = dict(item)
        row["used"] = bool(used_months)
        row["locked"] = locked
        row["cooldown_left"] = cooldown_left
        row["status"] = status
        out.append(row)
    return out


def _shock_schedule() -> list[tuple[int, str]]:
    rng = Random(f"shocks:{_current_seed()}")
    return [
        (rng.choice([5, 6, 7]), "unplanned_outage"),
        (rng.choice([12, 13, 14]), "rival_price_cut"),
        (rng.choice([18, 19, 20]), "renewal_crunch"),
    ]


def _load_shocks_fired() -> list[str]:
    raw = meta_get("shocks_fired", "") or ""
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def _maybe_fire_shock(people: list[dict], prev_month: int, new_month: int) -> dict | None:
    """Trigger deterministic-with-seed external market shocks during a 24-month run."""
    if new_month <= prev_month:
        return None
    fired = _load_shocks_fired()
    for target_m, shock_id in _shock_schedule():
        if shock_id in fired:
            continue
        if prev_month < target_m <= new_month:
            shock = _apply_shock(people, shock_id, target_m)
            fired.append(shock_id)
            meta_set("shocks_fired", json.dumps(fired))
            return shock
    return None


def _apply_shock(people: list[dict], shock_id: str, month: int) -> dict:
    rng = Random(f"shock:{_current_seed()}:{shock_id}:{month}")
    hit_pissed = 0
    hit_gone = 0
    hit_grew = 0
    if shock_id == "unplanned_outage":
        for p in people:
            s, life, t = p["account"], p["life"], p["temperament"]
            if life["stage"] == "gone" or s.get("deployment") == "self_hosted":
                continue
            life["sentiment"] = round(max(-1.0, float(life.get("sentiment") or 0) - 0.14), 3)
            r = rng.random()
            if life["stage"] == "pissed" and t["loyalty"] < 0.45 and r < 0.25:
                life["stage"] = "gone"
                life["usage"] = 0.0
                hit_gone += 1
            elif life["stage"] == "trying" and r < 0.18:
                life["stage"] = "gone"
                life["usage"] = 0.0
                hit_gone += 1
            elif life["stage"] == "in" and t["loyalty"] < 0.5 and r < 0.12:
                life["stage"] = "pissed"
                hit_pissed += 1
        return {
            "id": shock_id,
            "month": month,
            "title": "Shock: Upstream cloud outage hit SaaS for 75 minutes",
            "summary": f"Self-hosted stayed up. SaaS took the hit: {hit_pissed} went pissed, {hit_gone} churned.",
        }
    if shock_id == "rival_price_cut":
        for p in people:
            s, life, t = p["account"], p["life"], p["temperament"]
            if life["stage"] == "gone":
                continue
            if t["price_sensitivity"] > 0.58 and rng.random() < 0.22:
                s["competitive_frame"] = "dual_run"
                life["sentiment"] = round(max(-1.0, float(life.get("sentiment") or 0) - 0.16), 3)
                if life["stage"] == "in" and t["loyalty"] < 0.52:
                    life["stage"] = "pissed"
                    hit_pissed += 1
                elif life["stage"] == "pissed" and t["loyalty"] < 0.42:
                    life["stage"] = "gone"
                    life["usage"] = 0.0
                    hit_gone += 1
        return {
            "id": shock_id,
            "month": month,
            "title": "Shock: A rival slashed pricing by 30%",
            "summary": f"Price-sensitive buyers started dual-running: {hit_pissed} went pissed, {hit_gone} left.",
        }
    for p in people:
        s, life, t = p["account"], p["life"], p["temperament"]
        if life["stage"] == "gone":
            continue
        if life["stage"] == "pissed" and s.get("plan") in ("team", "business", "enterprise") and rng.random() < 0.28:
            life["stage"] = "gone"
            life["usage"] = 0.0
            hit_gone += 1
        elif life["stage"] == "in" and t["loyalty"] > 0.65 and rng.random() < 0.12:
            from swarm.physics import _grow_arr

            _grow_arr(p)
            hit_grew += 1
    return {
        "id": shock_id,
        "month": month,
        "title": "Shock: Annual renewal crunch",
        "summary": f"Procurement audited every seat: {hit_gone} pissed accounts churned, {hit_grew} loyal accounts expanded.",
    }


def build_report_card(people: list[dict], history: list[dict]) -> dict:
    open_t = _opening_tally(people)
    end_t = company_tally(people)
    stages = _stage_counts(people)
    open_c = max(1, int(open_t.get("customers") or 1))
    open_a = max(1, int(open_t.get("arr") or 1))
    end_c = int(end_t.get("customers") or 0)
    end_a = int(end_t.get("arr") or 0)
    cust_pct = round(100.0 * (end_c - open_c) / open_c, 1)
    arr_pct = round(100.0 * (end_a - open_a) / open_a, 1)
    pissed_n = int(stages.get("pissed") or 0)
    gone_n = int(stages.get("gone") or 0)
    pissed_pct = round(100.0 * pissed_n / max(1, end_c), 1)

    score = arr_pct * 0.65 + cust_pct * 0.55 - max(0.0, pissed_pct - 12.0) * 0.6
    if score >= 25:
        grade, verdict = "S", "Board gave you the keys to the company."
    elif score >= 12:
        grade, verdict = "A", "Promoted to SVP. The floor actually likes you."
    elif score >= 2:
        grade, verdict = "B", "Solid 24 months. You survived the board and the crowd."
    elif score >= -8:
        grade, verdict = "C", "Flatline. Renewal season was tense, but the lights are on."
    elif score >= -20:
        grade, verdict = "D", "Rough stretch. The champions are loud and ARR slipped."
    else:
        grade, verdict = "F", "The board quietly started a search."

    best = None
    worst = None
    for i in range(1, len(history)):
        prev_r, cur_r = history[i - 1], history[i]
        d_arr = int(cur_r.get("arr") or 0) - int(prev_r.get("arr") or 0)
        entry = {"month": cur_r.get("month"), "event": cur_r.get("event"), "arr_delta": d_arr}
        if best is None or d_arr > best["arr_delta"]:
            best = entry
        if worst is None or d_arr < worst["arr_delta"]:
            worst = entry

    usage = load_move_usage()
    moves_taken = sum(len(v) for v in usage.values())
    shocks = len(_load_shocks_fired())
    summary_text = (
        f"Swarm 24-Month Report Card — Grade {grade} ({verdict})\n"
        f"Customers: {open_c:,} -> {end_c:,} ({cust_pct:+.1f}%) | "
        f"ARR: ${open_a:,} -> ${end_a:,} ({arr_pct:+.1f}%) | "
        f"Pissed: {pissed_pct:.1f}% | Gone: {gone_n:,} | Moves: {moves_taken} | Shocks: {shocks}"
    )
    return {
        "grade": grade,
        "verdict": verdict,
        "open_customers": open_c,
        "end_customers": end_c,
        "customers_delta": end_c - open_c,
        "customers_pct": cust_pct,
        "open_arr": open_a,
        "end_arr": end_a,
        "arr_delta": end_a - open_a,
        "arr_pct": arr_pct,
        "pissed_pct": pissed_pct,
        "gone": gone_n,
        "moves_taken": moves_taken,
        "shocks_survived": shocks,
        "best_month": best,
        "worst_month": worst,
        "summary_text": summary_text,
    }


def last_walk_public(walk: dict | None = None) -> dict | None:
    walk = walk if walk is not None else load_last_walk()
    if not walk:
        return None
    flips = walk.get("flips") or []
    return {
        "target": walk.get("target"),
        "title": walk.get("title"),
        "remember": walk.get("remember"),
        "flipped": len(flips),
        "left": sum(1 for f in flips if f.get("to") == "gone"),
    }


def _trend(before: dict, after: dict, keys: tuple = STAGES) -> list[dict]:
    out = []
    for key in keys:
        b, a = int(before.get(key) or 0), int(after.get(key) or 0)
        out.append({"key": key, "before": b, "after": a, "delta": a - b})
    return out


GEO_ORDER = ("us", "europe", "latam", "east_asia", "india")
SEAT_ORDER = ("founder", "coder", "boss")
HOST_ORDER = ("saas", "self_hosted")
HOST_LABELS = {"saas": "SaaS", "self_hosted": "self-hosted"}
SHOP_ORDER = ("startup", "corporate", "hobby", "agency")
PLAN_ORDER = ("developer", "team", "business", "enterprise")


def _share(people: list[dict], getter, order: tuple, labels: dict) -> list[dict]:
    n = len(people) or 1
    c = Counter(getter(p) for p in people)
    return [
        {"key": k, "label": labels.get(k, k), "n": c[k], "pct": round(100.0 * c[k] / n, 1)}
        for k in order
        if c[k]
    ]


def census_stamp() -> dict:
    from swarm.census import load_census
    from swarm.pack import current_pack

    raw = load_census()
    pack = current_pack()
    try:
        file = str(pack.census_path().relative_to(pack.path.parent.parent))
    except ValueError:
        file = str(pack.census_path())
    return {
        "n": int(raw.get("n") or 0),
        "file": file,
        "line": str(raw.get("note") or ""),
    }


def waterfall_view(people: list[dict], *, living_only: bool = False) -> dict:
    """Cascade from the people who were hatched. Not the YAML guess, not a post-walk living slice."""
    src = [p for p in people if p["life"]["stage"] != "gone"] if living_only else list(people)
    n = len(src) or 1
    geos = []
    for geo in GEO_ORDER:
        bucket = [p for p in src if p["human"]["geo"] == geo]
        if not bucket:
            continue
        geos.append(
            {
                "key": geo,
                "label": GEO_LABELS.get(geo, geo),
                "n": len(bucket),
                "pct": round(100.0 * len(bucket) / n, 1),
                "seat": _share(bucket, lambda p: p["human"]["seat"], SEAT_ORDER, SEAT_LABELS),
                "host": _share(
                    bucket, lambda p: p["account"].get("deployment") or "saas", HOST_ORDER, HOST_LABELS
                ),
                "shop": _share(bucket, lambda p: p["human"]["shop"], SHOP_ORDER, SHOP_LABELS),
                "plan": _share(bucket, lambda p: p["account"].get("plan") or "team", PLAN_ORDER, PLAN_LABELS),
            }
        )
    return {"living": n, "n": len(src), "source": "hatch", "geo": geos}


def mix_brief(people: list[dict] | None = None) -> dict:
    people = people if people is not None else load_people()
    n = len(people)
    living = [p for p in people if p["life"]["stage"] != "gone"]
    ln = len(living) or 1
    india_n = sum(
        1 for p in living if p["human"]["geo"] == "india" and p["human"]["shop"] == "corporate"
    )
    tally = company_tally(people)
    stamp = census_stamp()
    stamp["n"] = n
    wf = waterfall_view(people)
    return {
        "n": n,
        "living": tally["customers"],
        "customers": tally["customers"],
        "arr": tally["arr"],
        "day": current_day(),
        "stage": _stage_counts(people),
        "geo": dict(Counter(p["human"]["geo"] for p in people)),
        "floor": dict(Counter(p.get("_camp") or p["life"]["stage"] for p in people)),
        "india_corporate": india_n,
        "india_corporate_pct": round(100.0 * india_n / ln, 1),
        "group_by": current_group(),
        "census": stamp,
        "waterfall": wf | stamp,
    }


def _pythonish(p: dict) -> bool:
    platforms = p["account"].get("platforms") or []
    fw = (p["human"].get("frameworks") or [""])[0]
    return "python" in platforms or fw in ("django", "fastapi", "flask")


def hat_briefs(people: list[dict]) -> dict:
    """This morning’s mix for the hat. Not a walk. They walk when you hit Go."""
    living = [p for p in people if p["life"]["stage"] != "gone"]
    ln = len(living) or 1
    pissed = sum(1 for p in living if p["life"]["stage"] == "pissed")
    trying = sum(1 for p in living if p["life"]["stage"] == "trying")
    near = sum(1 for p in living if p["account"].get("quota_posture") == "near_limit")
    spiked = sum(1 for p in living if p["account"].get("quota_posture") == "spiked_recently")
    coder = sum(1 for p in living if p["human"]["seat"] == "coder")
    founder = sum(1 for p in living if p["human"]["seat"] == "founder")
    hosted = sum(1 for p in living if p["account"].get("deployment") == "self_hosted")
    python_n = sum(1 for p in living if _pythonish(p))
    ai_n = sum(
        1
        for p in living
        if any(str(x).startswith("ai.") for x in p["account"]["using"].get("capabilities") or [])
    )
    session_n = sum(
        1
        for p in living
        if any(str(x).startswith("session.") for x in p["account"]["using"].get("signals") or [])
    )
    developer = sum(1 for p in living if p["account"].get("plan") == "developer")
    ctx = {
        "trying": trying,
        "coder": coder,
        "ai_n": ai_n,
        "session_n": session_n,
        "python_n": python_n,
        "hosted": hosted,
        "saas": ln - hosted,
        "pissed": pissed,
        "near_pct": round(100.0 * near / ln),
        "spiked_pct": round(100.0 * spiked / ln),
        "developer": developer,
        "founder": founder,
    }
    from swarm.pack import current_pack

    templates = (current_pack().flavor.get("hat_briefs") or {}) or {
        "product": "Desk: {trying} still trying · {coder} ICs · {ai_n} on Autofix · {session_n} have session replay",
        "eng": "{python_n} Python · {hosted} self-hosted · {saas} SaaS",
        "cs": "{pissed} pissed · {near_pct}% near the limit · {spiked_pct}% spiked",
        "pricing": "{developer} on developer · {founder} founders · {session_n} still have session replay",
        "marketing": "{pissed} pissed · {founder} founders · {trying} still trying",
        "all": "{trying} trying · {pissed} pissed · {coder} ICs · {python_n} Python",
    }
    return {"context": {hat: tmpl.format(**ctx) for hat, tmpl in templates.items()}}


def _opening_tally(people: list[dict]) -> dict:
    raw_c = meta_get("open_customers", "")
    raw_a = meta_get("open_arr", "")
    if raw_c == "" or raw_a == "":
        t = company_tally(people)
        meta_set("open_customers", str(t["customers"]))
        meta_set("open_arr", str(t["arr"]))
        return t
    return {"customers": int(raw_c), "arr": int(raw_a)}


def game_state(people: list[dict], history: list[dict] | None = None) -> dict:
    day = current_day()
    months = game_months()
    days = months * 30
    over = day >= days
    out = {
        "day": day,
        "month": min(months, day // 30),
        "months": months,
        "over": over,
        "open": _opening_tally(people),
    }
    if over:
        hist = history if history is not None else _ensure_history(people)
        out["report"] = build_report_card(people, hist)
    return out


def _game_over_note() -> str:
    return f"Month {game_months()}. The floor is at rest."


def _tick_month(
    people: list[dict], *, days: int = 30, relayout: bool = True, settle: bool = False
) -> tuple[list[dict], int, dict]:
    """Advance the clock. Returns (newcomers, days ticked, jump summary).

    settle=True: time passes (tenure, trying→in). No monthly churn, no mix nudge.
    That's the month that rides with a remembered Go — the move keeps the scoreboard.
    """
    left = game_days() - current_day()
    if left <= 0:
        return [], 0, {}
    days = min(max(1, days), left)
    before_tally = company_tally(people)
    summary = jump(people, days=days, relayout=relayout, sour=not settle)
    newcomers = [] if settle else nudge_month_tally(people, before_tally, Random(secrets.randbits(64)))
    return newcomers, days, summary


def _decorate(summary: dict, people: list[dict], *, quotes=None, trend=None, remember=None, before_tally=None, shock=None) -> dict:
    summary["quotes"] = quotes if quotes is not None else summary.get("quotes") or room_talk(people, write_back=False)
    summary["day"] = current_day()
    summary["mix"] = mix_brief(people)
    summary["briefs"] = hat_briefs(people)
    summary["moves"] = _annotated_catalog()
    summary["copies"] = list_copies()
    summary["swarm"] = swarm_dots(people)
    summary["group_by"] = current_group()
    summary["room"] = (
        "model" if any(q.get("voice") == "model" for q in (summary.get("quotes") or [])) else "template"
    )
    from swarm import llm as llmmod

    summary["llm"] = llmmod.available()
    tally = company_tally(people)
    summary["tally"] = tally
    hist = _ensure_history(people)
    summary["history"] = hist
    summary["game"] = game_state(people, hist)
    if summary["game"]["over"]:
        summary["game_over"] = True
        if not summary.get("note"):
            summary["note"] = _game_over_note()
    if before_tally is not None:
        summary["tally_delta"] = {
            "customers": tally["customers"] - before_tally["customers"],
            "arr": tally["arr"] - before_tally["arr"],
        }
    if trend is not None:
        summary["trend"] = trend
    if remember is not None:
        summary["remember"] = remember
    if shock is not None:
        summary["shock"] = shock
    summary["last_walk"] = last_walk_public()
    return summary


def swarm_payload() -> dict:
    people = load_people()
    mode = current_mode()
    target = current_target()
    spec = MOVES.get(target) if mode == "move" else None
    if spec:
        camps, labels, title = spec["camps"], spec["labels"], spec["title"]
    else:
        by = current_group()
        camps, labels, title = GROUPS[by]
        title = f"Grouped by {title}"
    from swarm.pack import current_pack

    pack = current_pack()
    return _decorate(
        {
            "mode": mode,
            "target": target if spec else "life",
            "title": title,
            "labels": labels,
            "camps": {k: list(v) for k, v in camps.items()},
            "pack": pack.public(),
            "hats": pack.hats,
        },
        people,
    )


def run_move(*, target: str = "ai.autofix", remember: bool = True, spec: dict | None = None) -> dict:
    people = load_people()
    if current_day() >= game_days():
        return swarm_payload() | {"note": _game_over_note(), "game_over": True}
    if remember:
        blocked_reason = check_move_allowed(target, spec)
        if blocked_reason:
            raise ValueError(blocked_reason)
    _ensure_history(people)
    before = _stage_counts(people)
    before_tally = company_tally(people)
    before_stage = {p["id"]: p["life"]["stage"] for p in people}
    before_arr = {p["id"]: arr_usd(p) for p in people}
    prev_month = current_day() // 30
    summary = apply_move(people, target=target, remember=remember, spec=spec)
    after_move = _stage_counts(people)
    after_move_tally = company_tally(people)
    flips = _flips(people, before_stage, before_arr)
    shock = None
    if remember:
        newcomers, days, _tick = _tick_month(people, days=30, relayout=False, settle=True)
        if days:
            insert_people(newcomers)
            meta_set("sim_day", str(current_day() + days))
        new_month = current_day() // 30
        if not (spec and spec.get("invented")):
            _record_move_used(target, new_month)
        shock = _maybe_fire_shock(people, prev_month, new_month)
    quotes = room_talk(people)
    upsert_people(people)
    meta_set("mode", "move")
    meta_set("move_target", target)
    if remember:
        _save_last_walk(
            target=target,
            title=summary.get("title") or target,
            remember=True,
            flips=flips,
        )
        _append_history(
            people,
            event=summary.get("blurb") or summary.get("title") or target,
            shock=shock["title"] if shock else None,
        )
    log_event("move", {"counts": summary["counts"], "remember": remember}, target)
    trend = _trend(before, after_move)
    note = None
    if not remember:
        note = "Try it — they walked, then forgot. Life counts stay put. Hit GO to make it stick."
    else:
        deltas = {row["key"]: row["delta"] for row in trend}
        if target == "quota.reset":
            note = "Usage back, no bill. They'll send more — that's the gift."
        elif deltas.get("pissed", 0) < 0 and deltas.get("gone", 0) > 0:
            note = "Pissed dropped because they left (gone) — they didn't calm down."
        elif deltas.get("trying", 0) < 0 and deltas.get("in", 0) > 0 and deltas.get("gone", 0) <= 0:
            note = "Trying dropped because they came in — they didn't leave."
    payload = _decorate(
        summary,
        people,
        quotes=quotes,
        trend=trend,
        remember=remember,
        before_tally=before_tally,
        shock=shock,
    )
    payload["tally_delta"] = {
        "customers": after_move_tally["customers"] - before_tally["customers"],
        "arr": after_move_tally["arr"] - before_tally["arr"],
    }
    if spec:
        payload["invented"] = bool(spec.get("invented"))
        payload["nearest"] = spec.get("nearest")
        payload["prompt"] = spec.get("prompt")
        if spec.get("invented"):
            near = spec.get("nearest")
            near_title = (MOVES.get(near) or {}).get("title") if near else None
            invented = (
                f"They reacted to “{spec.get('title') or target}”"
                + (f", starting from {near_title}" if near_title else "")
                + ". Least / median / most shaped how they split."
            )
            note = f"{invented} {note}".strip() if note else invented
    if payload.get("game_over"):
        payload["note"] = _game_over_note()
    elif note:
        payload["note"] = note
    return payload


def run_jump(*, days: int = 30) -> dict:
    people = load_people()
    if current_day() >= game_days():
        return swarm_payload() | {"note": _game_over_note(), "game_over": True}
    _ensure_history(people)
    before = _stage_counts(people)
    before_tally = company_tally(people)
    before_stage = {p["id"]: p["life"]["stage"] for p in people}
    before_arr = {p["id"]: arr_usd(p) for p in people}
    prev_month = current_day() // 30
    newcomers, days, summary = _tick_month(people, days=days)
    if not days:
        return swarm_payload() | {"note": _game_over_note(), "game_over": True}
    day = current_day() + days
    new_month = day // 30
    shock = _maybe_fire_shock(people, prev_month, new_month)
    quotes = room_talk(people)
    meta_set("group_by", "stage")
    camps, labels = to_group_floor(people, "stage")
    upsert_people(people)
    insert_people(newcomers)
    meta_set("sim_day", str(day))
    meta_set("mode", "life")
    _save_last_walk(
        target="jump",
        title="A month later",
        remember=True,
        flips=_flips(people, before_stage, before_arr),
    )
    _append_history(
        people,
        event="Jump a month",
        shock=shock["title"] if shock else None,
    )
    log_event("jump", summary)
    after = _stage_counts(people)
    summary.update(
        {
            "mode": "life",
            "target": "life",
            "title": "A month later",
            "labels": labels,
            "camps": {k: list(v) for k, v in camps.items()},
            "stages": after,
        }
    )
    return _decorate(
        summary,
        people,
        quotes=quotes,
        trend=_trend(before, after),
        before_tally=before_tally,
        shock=shock,
    )


def run_life() -> dict:
    people = load_people()
    by = current_group()
    to_group_floor(people, by)
    upsert_people(people)
    meta_set("mode", "life")
    return swarm_payload()


def last_go_target(people: list[dict]) -> str | None:
    """The newest catalog move anyone remembers. Try it is forgotten, so it never counts."""
    best_at, best = "", None
    for p in people:
        for m in reversed((p.get("life") or {}).get("memory") or []):
            if m.get("kind") in ("talk", "ask") or not m.get("target") or not m.get("camp"):
                continue
            if m["target"] in MOVES and str(m.get("at") or "") > best_at:
                best_at, best = str(m.get("at") or ""), m["target"]
            break
    return best


def run_reaction() -> dict:
    """Stand everyone where they landed on the last GO, without walking the move again."""
    people = load_people()
    target = last_go_target(people)
    if not target:
        raise LookupError("no GO yet")
    spec = MOVES[target]
    for p in people:
        camp = None
        for m in reversed(p["life"].get("memory") or []):
            if m.get("target") == target and m.get("camp"):
                camp = m["camp"]
                break
        if camp not in spec["camps"]:
            camp = pick_camp(feel(p, spec))
        p["_camp"] = camp
        p["_x"], p["_y"] = place_stable(spec["camps"], camp, p["id"])
    upsert_people(people)
    meta_set("mode", "move")
    meta_set("move_target", target)
    return swarm_payload()


def run_group(by: str) -> dict:
    if by not in GROUPS:
        raise KeyError(by)
    people = load_people()
    to_group_floor(people, by)
    upsert_people(people)
    meta_set("mode", "life")
    meta_set("group_by", by)
    return swarm_payload()


def run_reset() -> dict:
    clear_last_walk()
    meta_set("history", "")
    meta_set("move_usage", "")
    meta_set("shocks_fired", "")
    copies = {c["copy_id"] for c in list_copies()}
    if "hatch" in copies:
        return run_restore("hatch")
    if "start" in copies:
        return run_restore("start")
    from swarm import db as dbmod
    from swarm.census import load_census
    from swarm.hatch import hatch

    people = hatch(load_census(), seed=1)
    dbmod.save_people(people, seed=1)
    dbmod.copy_swarm("hatch")
    return swarm_payload()


def person_card(person_id: str) -> dict | None:
    p = get_person(person_id)
    if not p:
        return None
    return {
        "id": p["id"],
        "name": p["display_name"],
        "origin": p["origin"],
        "voice": p["voice"],
        "human": p["human"],
        "account": {
            "plan": p["account"]["plan"],
            "deployment": p["account"]["deployment"],
            "platforms": p["account"].get("platforms") or [],
            "using": p["account"]["using"],
        },
        "life": p["life"],
        "temperament": p["temperament"],
        "quote": p.get("_quote"),
    }


def run_talk(person_id: str, message: str) -> dict:
    p = get_person(person_id)
    if not p:
        raise KeyError(person_id)
    reply, source = speak(p, message)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p["life"].setdefault("memory", []).append(
        {
            "at": now,
            "kind": "talk",
            "target": None,
            "remember": True,
            "camp": p.get("_camp") or p["life"]["stage"],
            "quote": reply,
            "user": message,
            "voice": source,
        }
    )
    p["_quote"] = reply
    p["life"]["last_quote"] = reply
    p["life"]["last_quote_voice"] = source
    upsert_people([p])
    log_event("talk", {"message": message, "reply": reply, "voice": source}, person_id)
    card = person_card(person_id)
    assert card is not None
    card["reply"] = reply
    card["voice_source"] = source
    return card


def run_desk(message: str) -> dict:
    msg = (message or "").strip()
    if not msg:
        raise ValueError("empty desk")
    people = load_people()
    text, source = ask_operator(people, msg, load_last_walk())
    log_event("desk", {"message": msg, "voice": source, "n": len(text)})
    payload = swarm_payload()
    payload["desk"] = {"message": msg, "text": text, "voice": source}
    return payload


def run_ask(message: str, camp: str | None = None) -> dict:
    msg = (message or "").strip()
    if not msg:
        raise ValueError("empty ask")
    people = load_people()
    spec = MOVES.get(current_target()) if current_mode() == "move" else None
    title = spec["title"] if spec else "the floor as it stands"
    labels = spec["labels"] if spec else GROUPS.get(current_group(), GROUPS["stage"])[1]
    replies, source = ask_the_room(
        people,
        msg,
        camp=camp or None,
        title=title,
        labels=labels,
    )
    touched = [p for p in people if any(p["id"] == r["id"] for r in replies)]
    upsert_people(touched)
    log_event("ask", {"message": msg, "camp": camp, "n": len(replies), "voice": source})
    quotes = room_talk(people, write_back=False)
    from swarm import llm as llmmod

    # Do not return swarm/camps. Ask Vin talks; it must not relayout the floor.
    # applyPayload used to treat a missing swarm as [] and wipe every dot.
    return {
        "asked": {
            "message": msg,
            "camp": camp,
            "label": (labels.get(camp) if camp else None) or camp,
            "replies": replies,
            "voice": source,
        },
        "quotes": quotes,
        "room": (
            "model" if any(q.get("voice") == "model" for q in quotes) else "template"
        ),
        "llm": llmmod.available(),
        "day": current_day(),
        "game": game_state(people),
    }


def run_clear_copies() -> dict:
    out = clear_copies()
    log_event("clear_copies", out)
    out["copies"] = list_copies()
    return out


def run_copy(copy_id: str | None = None) -> dict:
    out = copy_swarm(copy_id)
    log_event("copy", out)
    out["copies"] = list_copies()
    return out


def run_restore(copy_id: str) -> dict:
    restore_swarm(copy_id)
    clear_last_walk()
    log_event("restore", {"copy_id": copy_id})
    payload = swarm_payload()
    payload["copy_id"] = copy_id
    return payload


def ensure_swarm() -> None:
    """If a save exists with no hatch snapshot, keep one. Do not auto-hatch — that's /setup."""
    from swarm import db as dbmod

    if not dbmod.DEFAULT_DB.exists():
        return
    ids = {c["copy_id"] for c in dbmod.list_copies()}
    if "hatch" not in ids and (meta_get("sim_day", "0") or "0") == "0":
        dbmod.copy_swarm("hatch")
