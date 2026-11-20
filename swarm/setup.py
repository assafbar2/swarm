"""First-run setup: questions or upload write pack files, then hatch."""
from __future__ import annotations

import copy

import yaml

from swarm.census import ALLOWED, CensusError, cascade_by_geo, load_census, validate_census
from swarm.pack import current_pack, demo_path, reload_pack

GEO_PRESETS = {
    "us-heavy": {"us": 55, "europe": 18, "india": 12, "latam": 8, "east_asia": 7},
    "global": {"us": 36, "europe": 22, "india": 22, "latam": 10, "east_asia": 10},
    "emea-heavy": {"us": 18, "europe": 48, "india": 12, "latam": 10, "east_asia": 12},
}
GEO_ORDER = ("us", "europe", "india", "latam", "east_asia")
SEAT_ORDER = ("founder", "coder", "boss")
SHOP_ORDER = ("hobby", "startup", "corporate", "agency")
PLAN_ORDER = ("developer", "team", "business", "enterprise")

# Sim size — how many people to mint. Not the CRM count.
# A huge book still caps at 2,000 so the floor stays watchable.
N_BY_SCALE_AND_SPREAD = {
    ("indie", "one"): 200,
    ("indie", "few"): 300,
    ("indie", "global"): 400,
    ("startup", "one"): 400,
    ("startup", "few"): 800,
    ("startup", "global"): 1200,
    ("midmarket", "one"): 800,
    ("midmarket", "few"): 1200,
    ("midmarket", "global"): 1600,
    ("enterprise", "one"): 1000,
    ("enterprise", "few"): 1600,
    ("enterprise", "global"): 2000,
}
SIM_N_FLOOR = 80
SIM_N_CAP = 2000
SHOP_BY_SCALE = {
    "indie": {"hobby": 50, "startup": 35, "agency": 10, "corporate": 5},
    "startup": {"startup": 55, "hobby": 15, "agency": 15, "corporate": 15},
    "midmarket": {"corporate": 45, "startup": 30, "agency": 15, "hobby": 10},
    "enterprise": {"corporate": 70, "startup": 15, "agency": 10, "hobby": 5},
}
PLAN_BY_SCALE = {
    "indie": {"developer": 50, "team": 30, "business": 15, "enterprise": 5},
    "startup": {"developer": 25, "team": 40, "business": 25, "enterprise": 10},
    "midmarket": {"developer": 10, "team": 25, "business": 40, "enterprise": 25},
    "enterprise": {"developer": 5, "team": 15, "business": 30, "enterprise": 50},
}
SEAT_BY_BUYERS = {
    "founders": {"founder": 60, "coder": 30, "boss": 10},
    "ics": {"coder": 80, "founder": 12, "boss": 8},
    "bosses": {"boss": 55, "coder": 30, "founder": 15},
    "mixed": None,
}
WELL_LABELS = {
    "usage": "they increase usage",
    "peers": "they tell a peer",
    "upgrade": "they add seats or upgrade",
    "stay": "they stay through a bad week",
}
BAD_LABELS = {
    "churn": "they churn",
    "freeze": "they freeze spend",
    "page": "they page you and do not come back",
    "quiet": "they go quiet",
}
SCALE_LABELS = {
    "indie": "independents and tiny teams",
    "startup": "startups and scale-ups",
    "midmarket": "mid-market companies",
    "enterprise": "global enterprises",
}
SPREAD_LABELS = {
    "one": "mostly one market",
    "few": "a few regions",
    "global": "sold worldwide",
}
HOME_ONE = {
    "us": {"us": 84, "europe": 6, "india": 4, "latam": 4, "east_asia": 2},
    "europe": {"europe": 82, "us": 8, "india": 4, "latam": 3, "east_asia": 3},
    "india": {"india": 80, "us": 8, "europe": 6, "east_asia": 4, "latam": 2},
    "latam": {"latam": 78, "us": 12, "europe": 5, "india": 3, "east_asia": 2},
    "east_asia": {"east_asia": 80, "us": 8, "europe": 5, "india": 5, "latam": 2},
}
MOVE_PATCH_KEYS = (
    "kind",
    "hat",
    "title",
    "hint",
    "blurb",
    "camps",
    "feel",
    "impact",
    "big_leave",
    "join_only",
    "bill_memory",
    "gift",
    "strip_signals",
    "strip_capabilities",
)


def sample_census_path():
    return demo_path() / "census.sample.yaml"


def sim_n_from_volume(volume: int, spread: str | None) -> int:
    """Map real customers + spread onto a representative floor.

    10,000 customers in a few regions → 1,600 people, not 10,000 dots.
    A tiny book can mint close to all of them. Cap is 2,000.
    """
    volume = int(volume)
    spread = spread or "global"
    if volume <= 250:
        base = max(SIM_N_FLOOR, volume)
    elif volume <= 800:
        base = 300
    elif volume <= 2000:
        base = 600
    elif volume <= 5000:
        base = 1000
    elif volume <= 10000:
        base = 1600
    else:
        base = SIM_N_CAP
    if spread == "one":
        base = max(SIM_N_FLOOR, int(round(base * 0.7)))
    elif spread == "global" and volume >= 5000:
        base = min(SIM_N_CAP, int(round(base * 1.15)))
    return min(SIM_N_CAP, max(SIM_N_FLOOR, base))


def choose_n(scale: str | None, spread: str | None, volume=None) -> int:
    vol = parse_volume(volume)
    if vol is not None:
        return sim_n_from_volume(vol, spread)
    key = (scale or "startup", spread or "global")
    if key not in N_BY_SCALE_AND_SPREAD:
        key = ("startup", "global")
    return N_BY_SCALE_AND_SPREAD[key]


def parse_volume(raw) -> int | None:
    if raw is None or raw == "" or str(raw).strip() in ("custom", "auto"):
        return None
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return None
    return max(50, min(20000, n))


def choose_geo(spread: str | None, home: str | None = None) -> dict:
    spread = spread or "global"
    home = home if home in ALLOWED["geo"] else "us"
    if spread == "one":
        return dict(HOME_ONE.get(home) or HOME_ONE["us"])
    if spread == "few":
        if home == "europe":
            return dict(GEO_PRESETS["emea-heavy"])
        if home == "india":
            return {"india": 48, "us": 18, "east_asia": 16, "europe": 12, "latam": 6}
        if home == "latam":
            return {"latam": 42, "us": 28, "europe": 14, "india": 10, "east_asia": 6}
        if home == "east_asia":
            return {"east_asia": 42, "us": 20, "india": 18, "europe": 14, "latam": 6}
        return dict(GEO_PRESETS["us-heavy"])
    return dict(GEO_PRESETS["global"])


def size_reason(n: int, scale: str | None, spread: str | None, volume=None) -> str:
    vol = parse_volume(volume)
    if vol is not None:
        return (
            f"You have about {vol:,} customers. This is a sim, so Swarm hatches {n:,} people "
            "who keep that mix — a floor you can watch, not a copy of the CRM."
        )
    scale_l = SCALE_LABELS.get(scale or "", "")
    spread_l = SPREAD_LABELS.get(spread or "", "")
    if scale_l and spread_l:
        return (
            f"Swarm will hatch {n:,} people. That is the sim size for {scale_l}, {spread_l}. "
            "A tight regional mix can be 200. A huge worldwide book still caps at 2,000."
        )
    return (
        f"Swarm will hatch {n:,} people from this mix. "
        "That is the sim size, not every account on the books."
    )


def _note_from_steps(steps: dict, n: int) -> str | None:
    product = str(steps.get("product") or "").strip()
    well = str(steps.get("well") or "").strip()
    badly = str(steps.get("badly") or "").strip()
    if not (product or well or badly or steps.get("scale") or steps.get("spread") or steps.get("volume")):
        return None
    vol = parse_volume(steps.get("volume"))
    if vol is not None and vol != n:
        bits = [
            f"About {vol:,} real customers. This floor is {n:,} people who keep that mix — a sim, not the CRM."
        ]
    else:
        bits = [
            f"{n:,} people on this floor — the sim size, not a copy of every account."
        ]
    if product:
        bits.append(f"Product they bought: {product}.")
    if well:
        bits.append(f"When it goes well: {WELL_LABELS.get(well, well)}.")
    if badly:
        bits.append(f"When it goes badly: {BAD_LABELS.get(badly, badly)}.")
    return " ".join(bits)


def _expand_qualitative(steps: dict) -> None:
    """Map business answers onto census fields. Explicit keys already on steps win."""
    scale = steps.get("scale") if steps.get("scale") in SHOP_BY_SCALE else None
    spread = steps.get("spread") if steps.get("spread") in SPREAD_LABELS else None
    home = steps.get("home") if steps.get("home") in ALLOWED["geo"] else None
    buyers = steps.get("buyers") if steps.get("buyers") in SEAT_BY_BUYERS else None
    vol = parse_volume(steps.get("volume"))
    if vol is not None and "n" not in steps:
        steps["n"] = choose_n(scale, spread, volume=vol)
    elif (scale or spread) and "n" not in steps:
        steps["n"] = choose_n(scale, spread)
    if (scale or spread) and "geo" not in steps:
        steps["geo"] = choose_geo(spread, home)
    if scale and "shop_by_geo" not in steps:
        mix = SHOP_BY_SCALE[scale]
        steps["shop_by_geo"] = {g: dict(mix) for g in GEO_ORDER}
    if scale and "plan_by_geo" not in steps:
        mix = PLAN_BY_SCALE[scale]
        steps["plan_by_geo"] = {g: dict(mix) for g in GEO_ORDER}
    if buyers and buyers != "mixed" and "seat_by_geo" not in steps:
        mix = SEAT_BY_BUYERS[buyers]
        if mix:
            steps["seat_by_geo"] = {g: dict(mix) for g in GEO_ORDER}


def _demo_census_raw() -> dict:
    return yaml.safe_load((demo_path() / "census.yaml").read_text())


def _waterfall_step(census: dict, field: str) -> dict:
    for step in census.get("waterfall") or []:
        if step.get("field") == field:
            return step
    raise CensusError(f"census is missing waterfall field {field}", 1)


def _dump(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _floats(row: dict, allowed: set[str]) -> dict:
    return {k: float(v) for k, v in row.items() if k in allowed}


def _load_pack_yaml(path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def wizard_draft() -> dict:
    """Current pack as the wizard's starting answers — already cascaded by region."""
    pack = current_pack()
    compiled = load_census(pack.census_path())
    hats_doc = _load_pack_yaml(pack.hats_path())
    moves_doc = _load_pack_yaml(pack.moves_path())
    cascade = cascade_by_geo(compiled)
    geo = dict(_waterfall_step(compiled, "geo").get("p") or {})
    return {
        "noun": pack.noun,
        "n": int(compiled.get("n") or choose_n("startup", "global")),
        "geo": {k: float(geo.get(k) or 0) for k in GEO_ORDER},
        "seat_by_geo": cascade["seat_by_geo"],
        "shop_by_geo": cascade["shop_by_geo"],
        "plan_by_geo": cascade["plan_by_geo"],
        "deployment": cascade["host_by_geo"],
        "hats": list(hats_doc.get("hats") or pack.hats or []),
        "hat_default": str(hats_doc.get("default") or pack.hat_default or "product"),
        "moves": list(moves_doc.get("moves") or []),
        "hat_ids": [h.get("id") for h in (hats_doc.get("hats") or []) if h.get("id")],
    }


def apply_answers(steps: dict) -> dict:
    """Write pack files from wizard answers. Missing steps keep demo defaults."""
    steps = dict(steps or {})
    _expand_qualitative(steps)
    pack = current_pack()
    census = yaml.safe_load(pack.census_path().read_text()) or _demo_census_raw()
    original = copy.deepcopy(census)
    noun = str(steps.get("noun") or pack.noun or "builder")
    if steps.get("n") is not None:
        n = int(steps["n"])
    else:
        n = int(census.get("n") or choose_n("startup", "global"))
    census["n"] = n
    note = _note_from_steps(steps, n)
    if note:
        census["note"] = note
    geo = steps.get("geo")
    if isinstance(geo, str) and geo in GEO_PRESETS:
        _waterfall_step(census, "geo")["p"] = dict(GEO_PRESETS[geo])
    elif isinstance(geo, dict):
        _waterfall_step(census, "geo")["p"] = _floats(geo, ALLOWED["geo"])
    seat = steps.get("seat")
    if seat == "founder-led":
        seat_p = _waterfall_step(census, "seat")["p"]
        for geo_key in ("us", "latam", "europe"):
            if geo_key in seat_p:
                seat_p[geo_key] = {"founder": 60, "coder": 30, "boss": 10}
    elif seat == "ic-heavy":
        seat_p = _waterfall_step(census, "seat")["p"]
        for geo_key in list(seat_p):
            if geo_key == "_default" or geo_key in ALLOWED["geo"]:
                seat_p[geo_key] = {"coder": 80, "founder": 12, "boss": 8}
    seat_by_geo = steps.get("seat_by_geo")
    if isinstance(seat_by_geo, dict):
        seat_p = _waterfall_step(census, "seat")["p"]
        for geo_key, mix in seat_by_geo.items():
            if geo_key in ALLOWED["geo"] and isinstance(mix, dict):
                seat_p[geo_key] = _floats(mix, ALLOWED["seat"])
    shop_by_geo = steps.get("shop_by_geo") or steps.get("shop")
    if isinstance(shop_by_geo, dict) and shop_by_geo:
        # New shape is {geo: {hobby, startup, ...}}. Old shape was a single mix for _default.
        first = next(iter(shop_by_geo.values()), None)
        per_geo = all(k in ALLOWED["geo"] for k in shop_by_geo) and isinstance(first, dict) and not (
            set(shop_by_geo) <= ALLOWED["shop"]
        )
        shop_p = _waterfall_step(census, "shop")["p"]
        if per_geo:
            for geo_key, mix in shop_by_geo.items():
                if geo_key not in ALLOWED["geo"] or not isinstance(mix, dict):
                    continue
                row = _floats(mix, ALLOWED["shop"])
                founder = dict(row)
                extra = float(founder.get("corporate") or 0)
                if extra:
                    founder["corporate"] = 0.0
                    founder["startup"] = float(founder.get("startup") or 0) + extra
                shop_p[f"{geo_key}|founder"] = founder
                shop_p[f"{geo_key}|coder"] = dict(row)
                shop_p[f"{geo_key}|boss"] = dict(row)
        else:
            shop_p["_default"] = _floats(shop_by_geo, ALLOWED["shop"])
    plan_by_geo = steps.get("plan_by_geo")
    if isinstance(plan_by_geo, dict) and plan_by_geo:
        plan_step = _waterfall_step(census, "plan")
        plan_step["given"] = ["geo"]
        plan_p = {}
        for geo_key, mix in plan_by_geo.items():
            if geo_key in ALLOWED["geo"] and isinstance(mix, dict):
                plan_p[geo_key] = _floats(mix, ALLOWED["plan"])
        if plan_p:
            plan_p.setdefault("_default", dict(next(iter(plan_p.values()))))
            plan_step["p"] = plan_p
    plan = steps.get("plan")
    if isinstance(plan, dict) and not plan_by_geo:
        _waterfall_step(census, "plan")["p"]["_default"] = _floats(plan, ALLOWED["plan"])
    host = steps.get("deployment")
    if isinstance(host, dict):
        dep = _waterfall_step(census, "deployment")["p"]
        for geo_key, val in host.items():
            if geo_key not in ALLOWED["geo"]:
                continue
            if isinstance(val, dict):
                saas = float(val.get("saas") or 0)
                if val.get("self_hosted") is None:
                    sh = 100.0 - saas
                else:
                    sh = float(val.get("self_hosted") or 0)
            else:
                saas = float(val)
                sh = 100.0 - saas
            dep[f"{geo_key}|*"] = {"saas": saas, "self_hosted": sh}

    wrote: list[str] = []
    if census != original:
        validate_census(census, text=_dump(census))
        pack.census_path().write_text(_dump(census))
        wrote.append("census")

    if noun != pack.noun:
        meta = _load_pack_yaml(pack.pack_path())
        meta["noun"] = noun
        meta.pop("noun_plural", None)
        if isinstance(meta.get("scoreboard"), dict):
            meta["scoreboard"].pop("customers", None)
        pack.pack_path().write_text(_dump(meta))
        wrote.append("pack")

    hats = steps.get("hats")
    if isinstance(hats, list) and hats:
        default = str(steps.get("hat_default") or hats[0].get("id") or "product")
        existing_hats = _load_pack_yaml(pack.hats_path())
        if list(existing_hats.get("hats") or []) != hats or str(existing_hats.get("default") or "") != default:
            hats_doc = {"schema_version": 1, "default": default, "hats": hats}
            pack.hats_path().write_text(_dump(hats_doc))
            wrote.append("hats")

    moves = steps.get("moves")
    if isinstance(moves, list):
        existing = _load_pack_yaml(pack.moves_path())
        by_id = {m["id"]: m for m in (existing.get("moves") or []) if m.get("id")}
        out = []
        for item in moves:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            if item.get("drop"):
                continue
            mid = item["id"]
            base = dict(
                by_id.get(mid)
                or {
                    "id": mid,
                    "kind": "tell",
                    "hat": "product",
                    "title": mid,
                    "camps": [],
                    "feel": {"base": {}, "rules": []},
                    "impact": {"camps": {}},
                }
            )
            for key in MOVE_PATCH_KEYS:
                if key in item and item[key] is not None:
                    base[key] = item[key]
            out.append(base)
        if out != list(existing.get("moves") or []):
            existing["moves"] = out
            pack.moves_path().write_text(_dump(existing))
            wrote.append("moves")

    reload_pack()
    return {
        "ok": True,
        "n": n,
        "noun": noun,
        "pack": pack.name,
        "wrote": wrote,
        "reason": size_reason(n, steps.get("scale"), steps.get("spread"), steps.get("volume")),
    }


def save_uploaded_yaml(kind: str, text: str) -> dict:
    pack = current_pack()
    raw = yaml.safe_load(text)
    if kind == "census":
        validate_census(raw, text=text)
        pack.census_path().write_text(text if text.endswith("\n") else text + "\n")
    elif kind == "hats":
        if not isinstance(raw, dict) or "hats" not in raw:
            raise CensusError("hats.yaml needs a hats list", 1)
        pack.hats_path().write_text(text if text.endswith("\n") else text + "\n")
    elif kind == "moves":
        if not isinstance(raw, dict) or "moves" not in raw:
            raise CensusError("moves.yaml needs a moves list", 1)
        pack.moves_path().write_text(text if text.endswith("\n") else text + "\n")
    else:
        raise CensusError(f"unknown upload {kind}", 1)
    reload_pack()
    return {"ok": True, "kind": kind}


def load_sample() -> dict:
    """Copy the frozen sample census into the current pack. Does not hatch."""
    path = sample_census_path()
    if not path.is_file():
        raise CensusError("sample census is missing", 1)
    result = save_uploaded_yaml("census", path.read_text())
    raw = yaml.safe_load(path.read_text()) or {}
    n = int(raw.get("n") or 0)
    result["source"] = "sample"
    result["n"] = n
    result["path"] = str(path)
    result["reason"] = (
        f"Loaded the sample census ({n:,} people for this mix). "
        "Headcount is this file's n, not a Swarm constant. Hatch when you are ready."
    )
    return result


def audience_breakout(people: list[dict]) -> dict:
    from collections import Counter

    from swarm.layout import GEO_LABELS, PLAN_LABELS, SEAT_LABELS, SHOP_LABELS

    n = len(people)

    def rows(getter, order, labels):
        c = Counter(getter(p) for p in people)
        out = []
        for k in order:
            v = c.get(k) or 0
            if not v:
                continue
            out.append(
                {
                    "id": k,
                    "label": labels.get(k, k),
                    "n": int(v),
                    "pct": round(100.0 * v / n) if n else 0,
                }
            )
        return out

    return {
        "n": n,
        "geo": rows(lambda p: p["human"]["geo"], GEO_ORDER, GEO_LABELS),
        "seat": rows(lambda p: p["human"]["seat"], SEAT_ORDER, SEAT_LABELS),
        "shop": rows(lambda p: p["human"]["shop"], SHOP_ORDER, SHOP_LABELS),
        "plan": rows(lambda p: (p.get("account") or {}).get("plan") or "team", PLAN_ORDER, PLAN_LABELS),
    }


def run_setup_hatch(*, seed: int = 1, n: int | None = None) -> dict:
    from swarm.census import load_census
    from swarm.db import copy_swarm, save_people
    from swarm.floor import write_floor
    from swarm.hatch import hatch
    from swarm.pack import reload_pack

    reload_pack()
    census = load_census()
    people = hatch(census, seed=seed, n=n)
    db = save_people(people, seed=seed)
    write_floor(people)
    copy_swarm("hatch")
    return {
        "ok": True,
        "n": len(people),
        "seed": seed,
        "db": str(db),
        "breakout": audience_breakout(people),
    }
