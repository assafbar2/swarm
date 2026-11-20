from __future__ import annotations

from random import Random

# Server coords are a relative hatch. The live floor refits them to the window
# as one row of vertical columns (gone/leaving included — not a strip underneath).
TOP = 80
ROW_H = 420
LEFT = 24
WIDTH = 1100
GAP = 12


def _row(keys: list[str], *, y: float = TOP, h: float = ROW_H) -> dict[str, tuple]:
    n = len(keys)
    w = (WIDTH - GAP * (n - 1)) / n
    out = {}
    for i, key in enumerate(keys):
        out[key] = (LEFT + i * (w + GAP), y, w, h)
    return out


def _with_leaving(keys: list[str]) -> dict[str, tuple]:
    return _row(list(keys) + ["leaving"])


LIFE = _row(["trying", "in", "pissed", "gone"])

LIFE_LABELS = {
    "trying": "Trying",
    "in": "In",
    "pissed": "Pissed",
    "gone": "Gone",
}

GEO = _row(["us", "europe", "latam", "east_asia", "india"])
GEO_LABELS = {
    "us": "US",
    "europe": "Europe",
    "india": "India",
    "latam": "LatAm",
    "east_asia": "East Asia",
}

AGE = _row(["23", "30", "40", "55"])
AGE_LABELS = {"23": "23", "30": "30", "40": "40", "55": "55"}

SHOP = _row(["hobby", "startup", "corporate", "agency"])
SHOP_LABELS = {
    "hobby": "Hobby",
    "startup": "Startup",
    "corporate": "Corporate",
    "agency": "Agency",
}

PLAN = _row(["developer", "team", "business", "enterprise"])
PLAN_LABELS = {
    "developer": "Developer",
    "team": "Team",
    "business": "Business",
    "enterprise": "Enterprise",
}

SEAT = _row(["coder", "founder", "boss"])
SEAT_LABELS = {"coder": "IC Eng", "founder": "Founder", "boss": "Boss"}

FIVE = _with_leaving(["yes_leave_it", "yes_but_manual", "hell_no", "not_me"])
GOOD = _with_leaving(["love_it", "try_it", "later", "not_me"])

GROUPS = {
    "stage": (LIFE, LIFE_LABELS, "Today"),
    "seat": (SEAT, SEAT_LABELS, "Who buys"),
    "plan": (PLAN, PLAN_LABELS, "Plan"),
    "shop": (SHOP, SHOP_LABELS, "Shop"),
    "geo": (GEO, GEO_LABELS, "Geo"),
    "age": (AGE, AGE_LABELS, "Age"),
}


def group_value(p: dict, by: str) -> str:
    if by == "stage":
        return p["life"]["stage"]
    if by == "age":
        return str(p["human"]["age"])
    if by == "plan":
        return p["account"]["plan"]
    if by == "geo":
        return p["human"]["geo"]
    if by == "shop":
        return p["human"]["shop"]
    if by == "seat":
        return p["human"]["seat"]
    return p["life"]["stage"]


def place(camps: dict, camp: str, rng: Random) -> tuple[float, float]:
    x, y, w, h = camps[camp]
    pad = 16
    top = 22  # titles live above the square now; keep a little air at the top
    return (
        x + pad + rng.random() * max(8, w - 2 * pad),
        y + top + rng.random() * max(8, h - top - pad),
    )


def place_stable(camps: dict, camp: str, person_id: str) -> tuple[float, float]:
    rng = Random(person_id + camp)
    if camp not in camps:
        camp = next(iter(camps))
    return place(camps, camp, rng)
