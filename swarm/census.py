from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

from swarm.layout import GEO_LABELS, PLAN_LABELS, SEAT_LABELS, SHOP_LABELS

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CENSUS = ROOT / "packs" / "demo" / "census.yaml"
REQUIRED_WATERFALL = (
    "geo",
    "seat",
    "shop",
    "age",
    "seniority",
    "education",
    "plan",
    "deployment",
    "motion",
    "framework",
    "stage",
    "quota_posture",
)
ALLOWED = {
    "geo": {"us", "europe", "india", "latam", "east_asia"},
    "seat": {"founder", "coder", "boss"},
    "shop": {"hobby", "startup", "corporate", "agency"},
    "age": {"23", "30", "40", "55"},
    "seniority": {"junior", "mid", "senior", "staff"},
    "education": {"bootcamp", "self_taught", "cs_degree", "other"},
    "plan": {"developer", "team", "business", "enterprise"},
    "deployment": {"saas", "self_hosted"},
    "motion": {"self_serve", "sales_assisted"},
    "framework": {
        "react",
        "next",
        "vue",
        "django",
        "fastapi",
        "flask",
        "rails",
        "laravel",
        "spring",
        "express",
        "flutter",
        "unity",
    },
    "stage": {"trying", "in", "pissed", "gone"},
    "quota_posture": {"headroom", "near_limit", "spiked_recently"},
}
GEO_ORDER = ("us", "europe", "latam", "east_asia", "india")
SEAT_ORDER = ("founder", "coder", "boss")
HOST_ORDER = ("saas", "self_hosted")
HOST_LABELS = {"saas": "SaaS", "self_hosted": "self-hosted"}
SHOP_ORDER = ("hobby", "startup", "corporate", "agency")
PLAN_ORDER = ("developer", "team", "business", "enterprise")
MAP_FIELDS = ("geo", "seat", "shop", "plan", "deployment")

INT_FIELDS = {"age"}


def _stringify_keys(obj):
    if isinstance(obj, dict):
        return {str(k): _stringify_keys(v) for k, v in obj.items()}
    return obj


class CensusError(ValueError):
    def __init__(self, message: str, line: int | None = None):
        self.line = line
        prefix = f"line {line}: " if line is not None else ""
        super().__init__(prefix + message)


def _line_of(text: str, needle: str) -> int | None:
    for i, row in enumerate(text.splitlines(), 1):
        if needle in row:
            return i
    return None


def validate_census(raw: dict, *, text: str = "") -> None:
    if not isinstance(raw, dict):
        raise CensusError("census must be a YAML mapping", 1)
    version = raw.get("schema_version")
    if version != 4:
        raise CensusError(
            f"schema_version must be 4 (got {version!r})",
            _line_of(text, "schema_version") or 1,
        )
    if "n" not in raw:
        raise CensusError("missing n", 1)
    try:
        n = int(raw["n"])
    except (TypeError, ValueError) as exc:
        raise CensusError("n must be an integer", _line_of(text, "n:") or 1) from exc
    if n < 1:
        raise CensusError("n must be >= 1", _line_of(text, "n:") or 1)
    waterfall = raw.get("waterfall")
    if not isinstance(waterfall, list) or not waterfall:
        raise CensusError("waterfall is required", _line_of(text, "waterfall") or 1)
    fields = [str(step.get("field") or "") for step in waterfall if isinstance(step, dict)]
    if tuple(fields) != REQUIRED_WATERFALL:
        raise CensusError(
            "waterfall fields must be "
            + " → ".join(REQUIRED_WATERFALL)
            + f" (got {' → '.join(fields)})",
            _line_of(text, "waterfall") or 1,
        )
    for step in waterfall:
        field = str(step.get("field") or "")
        allowed = ALLOWED.get(field)
        if not allowed:
            continue
        p = step.get("p") or {}
        values = _collect_p_values(p, field)
        bad = [v for v in values if str(v) not in allowed]
        if bad:
            raise CensusError(
                f"unknown {field} value {bad[0]!r}",
                _line_of(text, f"field: {field}") or _line_of(text, field) or 1,
            )


def _collect_p_values(p, field: str) -> list:
    out = []
    if field == "geo" and all(not isinstance(v, dict) for v in p.values()):
        return [k for k in p.keys() if k != "_default"]
    for key, val in p.items():
        if key == "_default":
            if isinstance(val, dict):
                out.extend(val.keys())
            continue
        if isinstance(val, dict):
            out.extend(val.keys())
        else:
            out.append(key)
    return out


def load_census(path: Path | None = None) -> dict:
    path = path or DEFAULT_CENSUS
    if path == DEFAULT_CENSUS:
        try:
            from swarm.pack import current_pack

            path = current_pack().census_path()
        except Exception:
            path = DEFAULT_CENSUS
    text = path.read_text()
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = (mark.line + 1) if mark is not None else None
        raise CensusError(str(exc).split("\n")[0], line) from exc
    validate_census(raw, text=text)
    steps = []
    for step in raw["waterfall"]:
        given = [str(g) for g in (step.get("given") or [])]
        steps.append(
            {
                "field": str(step["field"]),
                "given": given,
                "p": _stringify_keys(step["p"]),
            }
        )
    raw["_waterfall"] = steps
    raw["_path"] = str(path or DEFAULT_CENSUS)
    return raw


def resolve_weights(step: dict, picked: dict) -> dict[str, float]:
    """P(field | parents). Exact key, then wildcards, then _default."""
    table = step["p"]
    given = step["given"]
    if not given:
        return {k: float(v) for k, v in table.items() if k != "_default"}
    parts = [str(picked[g]) for g in given]
    exact = "|".join(parts)
    candidates = [exact]
    n = len(parts)
    if n == 1:
        candidates.append("*")
    elif n == 2:
        candidates += [f"*|{parts[1]}", f"{parts[0]}|*"]
    elif n == 3:
        candidates += [
            f"*|{parts[1]}|{parts[2]}",
            f"{parts[0]}|*|{parts[2]}",
            f"{parts[0]}|{parts[1]}|*",
            f"*|*|{parts[2]}",
            f"*|{parts[1]}|*",
        ]
    for key in candidates:
        row = table.get(key)
        if isinstance(row, dict):
            return {k: float(v) for k, v in row.items() if float(v) > 0}
    row = table.get("_default")
    if isinstance(row, dict):
        return {k: float(v) for k, v in row.items() if float(v) > 0}
    raise KeyError(f"no weights for {step['field']} given {exact}")


def roll_waterfall(rng, census: dict) -> dict:
    picked: dict = {}
    for step in census["_waterfall"]:
        weights = resolve_weights(step, picked)
        val = rng.choices(list(weights), weights=list(weights.values()), k=1)[0]
        if step["field"] in INT_FIELDS:
            val = int(val)
        picked[step["field"]] = val
    return picked


def integer_quotas(pcts: dict, n: int) -> dict:
    """Largest-remainder so counts sum to n. Kept for mix displays."""
    items = list(pcts.items())
    exact = [(k, pcts[k] / 100.0 * n) for k, _ in items]
    floored = [(k, int(v), v - int(v)) for k, v in exact]
    total = sum(f for _, f, _ in floored)
    need = n - total
    floored.sort(key=lambda t: t[2], reverse=True)
    counts = {k: f for k, f, _ in floored}
    for i in range(need):
        counts[floored[i % len(floored)][0]] += 1
    return counts


def census_joint(census: dict | None = None) -> list[tuple[dict, float]]:
    """Walk the displayed joints. Mass is percent of the whole file."""
    census = census or load_census()
    states: list[tuple[dict, float]] = [({}, 100.0)]
    want = set(MAP_FIELDS)
    for step in census["_waterfall"]:
        field = step["field"]
        if field not in want:
            continue
        nxt = []
        for picked, mass in states:
            weights = resolve_weights(step, picked)
            total = sum(weights.values()) or 1.0
            for val, p in weights.items():
                nxt.append(({**picked, field: val}, mass * (p / total)))
        states = nxt
    return states


def _share(rows: list[tuple[dict, float]], field: str, order: tuple, labels: dict, geo_pct: float, n: int) -> list[dict]:
    mass = defaultdict(float)
    for picked, w in rows:
        mass[picked[field]] += w
    out = []
    for key in order:
        w = mass.get(key) or 0.0
        if w <= 0:
            continue
        out.append(
            {
                "key": key,
                "label": labels.get(key, key),
                "n": round(n * w / 100.0),
                "pct": round(100.0 * w / geo_pct, 1) if geo_pct else 0.0,
            }
        )
    return out


def census_map(census: dict | None = None) -> dict:
    """Globe mix from the YAML, not from whoever is living on the floor."""
    census = census or load_census()
    n = int(census.get("n") or 0)
    by_geo: dict[str, list[tuple[dict, float]]] = defaultdict(list)
    for picked, mass in census_joint(census):
        by_geo[picked["geo"]].append((picked, mass))
    geo_pcts = {geo: sum(w for _, w in rows) for geo, rows in by_geo.items()}
    geo_n = integer_quotas(geo_pcts, n) if geo_pcts else {}
    geos = []
    for geo in GEO_ORDER:
        rows = by_geo.get(geo)
        if not rows:
            continue
        pct = geo_pcts[geo]
        geos.append(
            {
                "key": geo,
                "label": GEO_LABELS.get(geo, geo),
                "n": geo_n.get(geo, 0),
                "pct": round(pct, 1),
                "seat": _share(rows, "seat", SEAT_ORDER, SEAT_LABELS, pct, n),
                "host": _share(rows, "deployment", HOST_ORDER, HOST_LABELS, pct, n),
                "shop": _share(rows, "shop", SHOP_ORDER, SHOP_LABELS, pct, n),
                "plan": _share(rows, "plan", PLAN_ORDER, PLAN_LABELS, pct, n),
            }
        )
    return {"n": n, "living": n, "source": "file", "geo": geos}


def cascade_by_geo(census: dict | None = None) -> dict:
    """P(field | geo) as percents, summed over the rest of the waterfall."""
    census = census or load_census()
    by_geo = defaultdict(list)
    for picked, w in census_joint(census):
        by_geo[picked["geo"]].append((picked, w))
    geo_pcts = {geo: sum(w for _, w in rows) for geo, rows in by_geo.items()}

    def share(field: str, order: tuple) -> dict:
        out = {}
        for geo, rows in by_geo.items():
            mass = defaultdict(float)
            for picked, w in rows:
                mass[picked[field]] += w
            out[geo] = {key: round(100.0 * mass[key] / geo_pcts[geo], 1) for key in order if mass.get(key)}
        return out

    return {
        "seat_by_geo": share("seat", SEAT_ORDER),
        "shop_by_geo": share("shop", SHOP_ORDER),
        "plan_by_geo": share("plan", PLAN_ORDER),
        "host_by_geo": share("deployment", HOST_ORDER),
    }
