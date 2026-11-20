from __future__ import annotations

import uuid
from random import Random

from swarm.census import load_census, roll_waterfall
from swarm.constraints import reject_reason
from swarm.flavor import compile_voice, name_for, origin_for
from swarm.using import FRAMEWORK_PLATFORMS, assign_using
from swarm.layout import LIFE, place_stable

CAMPS = LIFE  # back-compat


def propose(rng: Random, census: dict, filled: dict | None = None) -> dict:
    """Walk the census waterfall, then fill temperament / using / tenure."""
    w = roll_waterfall(rng, census)
    geo, seat, shop = w["geo"], w["seat"], w["shop"]
    age, seniority, education = int(w["age"]), w["seniority"], w["education"]
    plan, deployment, motion = w["plan"], w["deployment"], w["motion"]
    framework, stage, quota_posture = w["framework"], w["stage"], w["quota_posture"]

    if stage == "trying":
        tenure = rng.randint(0, 8)
    elif stage == "gone":
        tenure = rng.randint(14, 96)
    else:
        tenure = rng.randint(4, 84)

    # temperament — then using, which needs change_appetite
    def trait(lo=0.15, hi=0.85, shift=0.0) -> float:
        x = rng.random() * (hi - lo) + lo + shift
        return max(0.05, min(0.95, x))

    change = trait(shift=0.15 if age == 23 else (-0.2 if age == 55 else 0))
    loud = trait(shift=0.28 if seat == "founder" else (0.12 if stage == "pissed" else 0))
    price = trait(shift=0.25 if plan == "developer" or shop == "hobby" else -0.1)
    if shop == "corporate":
        price = trait(shift=-0.15)
    trust = trait(shift=-0.15 if deployment == "self_hosted" else 0.05)
    noise_t = trait(shift=-0.2 if stage == "pissed" else 0)
    loyalty = trait(shift=-0.25 if stage == "gone" else 0.05)

    using = assign_using(
        stage=stage,
        seat=seat,
        shop=shop,
        geo=geo,
        plan=plan,
        tenure=tenure,
        change_appetite=change,
        rng=rng,
    )

    arr = {
        "developer": "0",
        "team": rng.choice(["1k", "10k"]),
        "business": rng.choice(["10k", "50k"]),
        "enterprise": rng.choice(["50k", "150k_plus"]),
    }[plan]

    hygiene = "current"
    if age == 55 or deployment == "self_hosted":
        hygiene = rng.choice(["one_behind", "pinned_old", "pinned_old"])
    elif rng.random() < 0.25:
        hygiene = "one_behind"

    noise = "low"
    if stage == "pissed":
        noise = rng.choice(["moderate", "drowning", "drowning"])
    elif rng.random() < 0.35:
        noise = "moderate"

    competitive = "ours_only"
    if stage == "gone":
        competitive = rng.choice(["evaluating_exit", "dual_run", "also_competitor"])
    elif rng.random() < 0.18:
        competitive = rng.choice(["dual_run", "also_competitor", "self_rolled"])

    residency = "eu" if geo == "europe" else ("us" if rng.random() < 0.75 else "eu")
    if geo == "india":
        residency = "us"

    memory = []
    if stage == "gone":
        memory.append(
            {
                "at": "2025-11-01T00:00:00Z",
                "kind": "price",
                "target": "quotas",
                "remember": True,
                "camp": "leaving",
                "quote": "The bill jumped. We left.",
            }
        )

    renewal = None if plan == "developer" else rng.randint(10, 340)

    person = {
        "id": uuid.uuid4().hex[:12],
        "schema_version": 4,
        "display_name": "",
        "origin": "",
        "voice": "",
        "human": {
            "age": age,
            "seniority": seniority,
            "education": education,
            "geo": geo,
            "shop": shop,
            "frameworks": [framework],
            "seat": seat,
        },
        "account": {
            "plan": plan,
            "motion": motion,
            "deployment": deployment,
            "tenure_months": tenure,
            "renewal_in_days": renewal,
            "arr_band": arr,
            "quota_posture": quota_posture,
            "competitive_frame": competitive,
            "platforms": list(FRAMEWORK_PLATFORMS[framework]),
            "sdk_hygiene": hygiene,
            "using": using,
            "alert_noise": noise,
            "data_residency": residency,
        },
        "temperament": {
            "noise_tolerance": round(noise_t, 3),
            "price_sensitivity": round(price, 3),
            "change_appetite": round(change, 3),
            "trust": round(trust, 3),
            "loud": round(loud, 3),
            "loyalty": round(loyalty, 3),
        },
        "life": {
            "stage": stage,
            "sentiment": round(
                {"trying": 0.2, "in": 0.35, "pissed": -0.55, "gone": -0.8}[stage]
                + rng.uniform(-0.15, 0.15),
                3,
            ),
            "usage": round(
                min(
                    1.0,
                    {"trying": 0.15, "in": 0.6, "pissed": 0.45, "gone": 0.0}[stage]
                    + (0.25 if noise == "drowning" else 0)
                    + (0.1 if loud > 0.7 else 0),
                ),
                3,
            ),
            "memory": memory,
        },
    }
    return person


def hatch(census: dict | None = None, *, seed: int = 1, n: int | None = None) -> list[dict]:
    census = census or load_census()
    n = n or int(census["n"])
    rng = Random(seed)
    name_rng = Random(seed * 1_000_003 + 17)
    people: list[dict] = []
    taken_names: set[str] = set()
    stuck = 0
    max_stuck = 40_000

    while len(people) < n:
        p = propose(rng, census)
        why = reject_reason(p)
        if why:
            stuck += 1
            if stuck > max_stuck:
                raise RuntimeError(f"hatch stuck on reject={why} at {len(people)}/{n}")
            continue
        p["display_name"] = name_for(p["human"]["geo"], name_rng, taken_names)
        p["origin"] = origin_for(p, name_rng)
        p["voice"] = compile_voice(p)
        p["_x"], p["_y"] = place_stable(LIFE, p["life"]["stage"], p["id"])
        people.append(p)
        stuck = 0
    return people


def _apply_force(p: dict, force: dict) -> None:
    for dotted, val in force.items():
        keys = dotted.split(".")
        cur = p
        for key in keys[:-1]:
            cur = cur[key]
        cur[keys[-1]] = val


def _repair_forced(p: dict) -> None:
    """Keep a forced slice legal. Never rewrite a living person this way — only new hatches."""
    h, s, life = p["human"], p["account"], p["life"]
    if h["seat"] == "founder" and h["shop"] == "corporate":
        h["seat"] = "boss"
    if h["age"] == 23 and h["seat"] == "boss":
        h["seat"] = "coder"
    if s["deployment"] == "self_hosted" and s["plan"] == "developer":
        s["plan"] = "team"
    if life["stage"] == "trying" and s["plan"] == "enterprise":
        life["stage"] = "in"
    if life["stage"] == "gone":
        life["stage"] = "in"
        life["usage"] = 0.45
        life["sentiment"] = 0.2
        life["memory"] = []
    signals = s["using"].get("signals") or []
    if h["geo"] == "india" and h["shop"] == "corporate" and "session.web" in signals:
        s["using"]["signals"] = [x for x in signals if x != "session.web"]
    caps = s["using"].get("capabilities") or []
    if "ai.mcp" in caps and h["shop"] == "hobby" and s["tenure_months"] < 2:
        s["using"]["capabilities"] = [x for x in caps if x != "ai.mcp"]


def hatch_more(n: int, *, seed: int, force: dict | None = None, taken: set[str] | None = None) -> list[dict]:
    """Mint extra people for a forced slice. Overflow is off — we asked for this crowd."""
    census = load_census()
    rng = Random(seed)
    taken_names = set(taken or [])
    out: list[dict] = []
    stuck = 0
    while len(out) < n:
        p = propose(rng, census)
        if force:
            _apply_force(p, force)
            _repair_forced(p)
        why = reject_reason(p)
        if why:
            stuck += 1
            if stuck > 80_000:
                raise RuntimeError(f"hatch_more stuck on reject={why} force={force}")
            continue
        p["display_name"] = name_for(p["human"]["geo"], rng, taken_names)
        p["origin"] = origin_for(p, rng)
        p["voice"] = compile_voice(p)
        p["_x"], p["_y"] = place_stable(LIFE, p["life"]["stage"], p["id"])
        out.append(p)
        stuck = 0
    return out
