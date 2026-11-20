"""Load a flavor pack from packs/<name>/."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from swarm.layout import _row

ROOT = Path(__file__).resolve().parent.parent
PACKS = ROOT / "packs"

_PACK = None
_PACK_NAME = (os.environ.get("SWARM_PACK") or "demo").strip() or "demo"


def packs_dir() -> Path:
    return PACKS


def default_pack_name() -> str:
    return _PACK_NAME


class Pack:
    def __init__(self, name: str, path: Path, data: dict):
        self.name = name
        self.path = path
        self.raw = data
        self.id = str(data.get("id") or name)
        self.schema_version = int(data.get("schema_version") or 1)
        self.noun = str(data.get("noun") or "builder")
        self.nouns = str(data.get("noun_plural") or plural(self.noun))
        self.title = str(data.get("title") or "Swarm")
        self.run_months = int(data.get("run_months") or 24)
        self.join_on_jump = str(data.get("join_on_jump") or "")
        scoreboard = data.get("scoreboard") or {}
        self.scoreboard_customers = str(scoreboard.get("customers") or self.nouns)
        self.scoreboard_arr = str(scoreboard.get("arr") or "arr")
        self.room_title = str(data.get("room_title") or "The champions*")
        self.operator_label = str(data.get("operator_label") or "Operator")
        self.vin_label = str(data.get("vin_label") or "Vin")
        self.cold_open = data.get("cold_open") or {}
        self.hats = data.get("hats") or []
        self.hat_default = str(data.get("hat_default") or "product")
        self.census = data.get("census") or {}
        self.flavor = data.get("flavor") or {}
        self.catalog = data.get("catalog") or {}
        self.constraints = data.get("constraints") or {}
        self.moves: dict[str, dict] = data.get("moves") or {}

    def move(self, target: str) -> dict:
        return self.moves[target]

    def has_move(self, target: str) -> bool:
        return target in self.moves

    def census_path(self) -> Path:
        return self.path / "census.yaml"

    def hats_path(self) -> Path:
        return self.path / "hats.yaml"

    def moves_path(self) -> Path:
        return self.path / "moves.yaml"

    def pack_path(self) -> Path:
        return self.path / "pack.yaml"

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "noun": self.noun,
            "nouns": self.nouns,
            "title": self.title,
            "run_months": self.run_months,
            "scoreboard": {
                "customers": self.scoreboard_customers,
                "arr": self.scoreboard_arr,
            },
            "room_title": self.room_title,
            "operator_label": self.operator_label,
            "vin_label": self.vin_label,
            "cold_open": self.cold_open,
            "hats": self.hats,
            "hat_default": self.hat_default,
        }


def plural(noun: str) -> str:
    word = (noun or "").strip() or "builder"
    low = word.lower()
    if low.endswith("s"):
        return word
    if low.endswith("y") and low[-2:-1] not in ("a", "e", "i", "o", "u"):
        return word[:-1] + "ies"
    return word + "s"


def _load_yaml(path: Path, default=None):
    if not path.exists():
        return default if default is not None else {}
    raw = yaml.safe_load(path.read_text()) or {}
    return raw


def _compile_move(raw: dict) -> dict:
    camps_in = list(raw.get("camps") or [])
    ids = [str(c["id"]) for c in camps_in]
    labels = {str(c["id"]): str(c.get("label") or c["id"]) for c in camps_in}
    camps = _row(ids) if ids else {}
    impact = dict(raw.get("impact") or {})
    camp_bands = {}
    for camp, band in (impact.get("camps") or {}).items():
        if not isinstance(band, dict):
            camp_bands[camp] = band
            continue
        row = dict(band)
        lo = float(row["min_pct"]) if row.get("min_pct") is not None else 0.0
        hi = float(row["max_pct"]) if row.get("max_pct") is not None else 100.0
        if hi < lo:
            lo, hi = hi, lo
        mid = row.get("median_pct")
        row["min_pct"] = lo
        row["max_pct"] = hi
        row["median_pct"] = (lo + hi) / 2.0 if mid is None else min(hi, max(lo, float(mid)))
        camp_bands[camp] = row
    impact["camps"] = camp_bands
    return {
        "id": str(raw["id"]),
        "kind": str(raw.get("kind") or "tell"),
        "hat": str(raw.get("hat") or "product"),
        "title": str(raw.get("title") or raw["id"]),
        "hint": str(raw.get("hint") or raw.get("title") or raw["id"]),
        "blurb": str(raw.get("blurb") or raw.get("title") or raw["id"]),
        "camps": camps,
        "labels": labels,
        "feel": raw.get("feel") or {},
        "impact": impact,
        "big_leave": bool(raw.get("big_leave")),
        "join_only": bool(raw.get("join_only")),
        "bill_memory": bool(raw.get("bill_memory")),
        "gift": bool(raw.get("gift")),
        "strip_signals": [str(x) for x in (raw.get("strip_signals") or [])],
        "strip_capabilities": [str(x) for x in (raw.get("strip_capabilities") or [])],
    }


def load_pack(name: str | None = None) -> Pack:
    name = (name or default_pack_name()).strip() or "demo"
    path = PACKS / name
    if not path.is_dir():
        raise FileNotFoundError(f"no pack {name} at {path}")
    meta = _load_yaml(path / "pack.yaml")
    hats_raw = _load_yaml(path / "hats.yaml")
    moves_raw = _load_yaml(path / "moves.yaml")
    flavor = _load_yaml(path / "flavor.yaml")
    catalog = _load_yaml(path / "catalog.yaml")
    constraints = _load_yaml(path / "constraints.yaml")
    census = _load_yaml(path / "census.yaml")

    hats = list(hats_raw.get("hats") or [])
    hat_default = str(hats_raw.get("default") or (hats[0]["id"] if hats else "product"))
    moves = {}
    for item in moves_raw.get("moves") or []:
        spec = _compile_move(item)
        moves[spec["id"]] = spec

    data = dict(meta)
    data["hats"] = hats
    data["hat_default"] = hat_default
    data["moves"] = moves
    data["flavor"] = flavor
    data["catalog"] = catalog
    data["constraints"] = constraints
    data["census"] = census
    return Pack(name, path, data)


def set_pack(name: str) -> Pack:
    global _PACK, _PACK_NAME
    _PACK_NAME = (name or "demo").strip() or "demo"
    os.environ["SWARM_PACK"] = _PACK_NAME
    _PACK = load_pack(_PACK_NAME)
    return _PACK


def current_pack() -> Pack:
    global _PACK
    if _PACK is None:
        _PACK = load_pack(_PACK_NAME)
    return _PACK


def reload_pack() -> Pack:
    global _PACK
    _PACK = load_pack(_PACK_NAME)
    return _PACK


def write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def demo_path() -> Path:
    return PACKS / "demo"
