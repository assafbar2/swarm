from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    override = (os.environ.get("SWARM_DATA") or "").strip()
    if override:
        return Path(override)
    return ROOT / "data"


DEFAULT_DB = data_dir() / "swarm.sqlite"
SNAPSHOT_DIR = data_dir() / "snapshots"
COPY_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

_SESSION_DIR: ContextVar[Path | None] = ContextVar("swarm_session_dir", default=None)


@contextmanager
def session_dir_scope(directory: Path | None):
    """Isolate SQLite DB and snapshots to a per-session directory when hosted."""
    tok = _SESSION_DIR.set(directory)
    try:
        yield
    finally:
        _SESSION_DIR.reset(tok)


def active_db(path: Path | None = None) -> Path:
    if path is not None:
        return path
    sdir = _SESSION_DIR.get()
    if sdir is not None:
        return sdir / "swarm.sqlite"
    return DEFAULT_DB


def active_snapshot_dir() -> Path:
    sdir = _SESSION_DIR.get()
    if sdir is not None:
        return sdir / "snapshots"
    return SNAPSHOT_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS builders (
  id    TEXT PRIMARY KEY,
  stage TEXT NOT NULL,
  geo   TEXT NOT NULL,
  shop  TEXT NOT NULL,
  seat  TEXT NOT NULL,
  age   INTEGER NOT NULL,
  plan  TEXT NOT NULL,
  x     REAL NOT NULL,
  y     REAL NOT NULL,
  body  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  kind TEXT NOT NULL,
  target TEXT,
  payload TEXT NOT NULL
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = active_db(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def _row(p: dict) -> tuple:
    h, s = p["human"], p["account"]
    body = {k: v for k, v in p.items() if not k.startswith("_")}
    if p.get("_quote"):
        body.setdefault("life", {})["last_quote"] = p["_quote"]
    if p.get("_camp"):
        body.setdefault("life", {})["camp"] = p["_camp"]
    return (
        p["id"],
        p["life"]["stage"],
        h["geo"],
        h["shop"],
        h["seat"],
        h["age"],
        s["plan"],
        p["_x"],
        p["_y"],
        json.dumps(body),
    )


def save_people(people: list[dict], *, seed: int, path: Path | None = None) -> Path:
    path = active_db(path)
    if path.exists():
        path.unlink()
    con = connect(path)
    con.executemany(
        "INSERT INTO builders (id, stage, geo, shop, seat, age, plan, x, y, body) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        [_row(p) for p in people],
    )
    con.execute("INSERT INTO meta (key, value) VALUES ('seed', ?)", (str(seed),))
    con.execute("INSERT INTO meta (key, value) VALUES ('n', ?)", (str(len(people)),))
    con.execute("INSERT INTO meta (key, value) VALUES ('sim_day', '0')")
    con.execute("INSERT INTO meta (key, value) VALUES ('mode', 'life')")
    try:
        from swarm.pack import current_pack

        con.execute("INSERT INTO meta (key, value) VALUES ('pack', ?)", (current_pack().name,))
    except Exception:
        con.execute("INSERT INTO meta (key, value) VALUES ('pack', 'demo')")
    con.commit()
    con.close()
    return path


def insert_people(people: list[dict], path: Path | None = None) -> None:
    if not people:
        return
    con = connect(path)
    con.executemany(
        "INSERT INTO builders (id, stage, geo, shop, seat, age, plan, x, y, body) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        [_row(p) for p in people],
    )
    con.commit()
    con.close()


def upsert_people(people: list[dict], path: Path | None = None) -> None:
    con = connect(path)
    con.executemany(
        "UPDATE builders SET stage=?, geo=?, shop=?, seat=?, age=?, plan=?, x=?, y=?, body=? WHERE id=?",
        [
            (r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[0])
            for r in (_row(p) for p in people)
        ],
    )
    con.commit()
    con.close()


def meta_get(key: str, default: str = "", path: Path | None = None) -> str:
    con = connect(path)
    row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    con.close()
    return row["value"] if row else default


def meta_set(key: str, value: str, path: Path | None = None) -> None:
    con = connect(path)
    con.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    con.commit()
    con.close()


def log_event(kind: str, payload: dict, target: str | None = None, path: Path | None = None) -> None:
    from datetime import datetime, timezone

    con = connect(path)
    con.execute(
        "INSERT INTO events (at, kind, target, payload) VALUES (?,?,?,?)",
        (
            datetime.now(timezone.utc).isoformat(),
            kind,
            target,
            json.dumps(payload),
        ),
    )
    con.commit()
    con.close()


def get_person(person_id: str, path: Path | None = None) -> dict | None:
    con = connect(path)
    row = con.execute("SELECT body, x, y FROM builders WHERE id=?", (person_id,)).fetchone()
    con.close()
    if not row:
        return None
    p = json.loads(row["body"])
    p["_x"] = row["x"]
    p["_y"] = row["y"]
    p["_camp"] = p.get("life", {}).get("camp") or p["life"]["stage"]
    p["_quote"] = p.get("life", {}).get("last_quote")
    return p


def last_react(p: dict) -> tuple[str | None, str | None]:
    """The last move they remember, and the camp they took on it. Talk and Ask are not moves."""
    for m in reversed((p.get("life") or {}).get("memory") or []):
        if m.get("kind") in ("talk", "ask") or not m.get("target") or not m.get("camp"):
            continue
        return m["target"], m["camp"]
    return None, None


def swarm_dots(people: list[dict]) -> list[dict]:
    from swarm.room import heat_of

    heats = [heat_of(p) for p in people]
    cutoff = 9.0
    if heats:
        ranked = sorted(heats)
        cutoff = max(3.4, ranked[max(0, int(len(ranked) * 0.92))])
    out = []
    for p, hot in zip(people, heats):
        human, life = p["human"], p["life"]
        react_move, react = last_react(p)
        out.append(
            {
                "id": p["id"],
                "name": p["display_name"],
                "x": p["_x"],
                "y": p["_y"],
                "stage": life["stage"],
                "camp": p.get("_camp") or life.get("camp") or life["stage"],
                "geo": human["geo"],
                "shop": human["shop"],
                "seat": human["seat"],
                "age": human["age"],
                "plan": p["account"]["plan"],
                "framework": human["frameworks"][0],
                "origin": p["origin"],
                "quote": p.get("_quote") or life.get("last_quote"),
                "loud": p["temperament"].get("loud"),
                "usage": life.get("usage"),
                "heat": round(hot, 2),
                "asshole": hot >= cutoff,
                "react": react,
                "react_move": react_move,
            }
        )
    return out


def load_people(path: Path | None = None) -> list[dict]:
    con = connect(path)
    out = []
    for row in con.execute("SELECT body, x, y FROM builders"):
        p = json.loads(row["body"])
        p["_x"] = row["x"]
        p["_y"] = row["y"]
        p["_camp"] = p.get("life", {}).get("camp") or p["life"]["stage"]
        p["_quote"] = p.get("life", {}).get("last_quote")
        out.append(p)
    con.close()
    return out


def _safe_copy_id(copy_id: str) -> str:
    if not COPY_ID_RE.fullmatch(copy_id or ""):
        raise ValueError("bad copy id")
    return copy_id


def _backup(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()
    source = sqlite3.connect(src)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
        target.commit()
    finally:
        target.close()
        source.close()


def copy_swarm(copy_id: str | None = None, path: Path | None = None) -> dict:
    src = active_db(path)
    if not src.exists():
        raise FileNotFoundError("no swarm yet")
    cid = _safe_copy_id(
        copy_id or datetime.now(timezone.utc).strftime("%d%b-%H%M-UTC")
    )
    dest = active_snapshot_dir() / f"{cid}.sqlite"
    _backup(src, dest)
    return {"copy_id": cid, "path": str(dest)}


def restore_swarm(copy_id: str, path: Path | None = None) -> dict:
    cid = _safe_copy_id(copy_id)
    src = active_snapshot_dir() / f"{cid}.sqlite"
    if not src.exists():
        raise KeyError(cid)
    dest = active_db(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _backup(src, dest)
    return {"copy_id": cid, "path": str(dest)}


def _copy_day(path: Path) -> int:
    """The game day inside a saved snapshot. 0 when the save predates the clock."""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM meta WHERE key='sim_day'").fetchone()
        finally:
            con.close()
        return int(row[0]) if row and row[0] else 0
    except (sqlite3.Error, ValueError):
        return 0


def list_copies() -> list[dict]:
    sdir = active_snapshot_dir()
    if not sdir.exists():
        return []
    out = []
    for p in sorted(sdir.glob("*.sqlite"), key=lambda x: x.stat().st_mtime, reverse=True):
        day = _copy_day(p)
        out.append(
            {
                "copy_id": p.stem,
                "bytes": p.stat().st_size,
                "mtime": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(),
                "day": day,
                "month": day // 30,
            }
        )
    return out


def clear_copies() -> dict:
    """Delete every snapshot. All or nothing."""
    n = 0
    sdir = active_snapshot_dir()
    if sdir.exists():
        for p in sdir.glob("*.sqlite"):
            p.unlink()
            n += 1
    return {"cleared": n}
