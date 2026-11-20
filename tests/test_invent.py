import shutil

from fastapi.testclient import TestClient

from swarm.api import app
from swarm.census import load_census
from swarm.hatch import hatch
from swarm.invent import invent_spec, nearest_move
from swarm.physics import apply_move, band_pcts, fill_median
import swarm.db as dbmod
import swarm.floor as floormod
import swarm.pack as packmod


def _client(tmp_path, monkeypatch):
    dest = tmp_path / "packs"
    shutil.copytree(packmod.PACKS, dest)
    monkeypatch.setattr(packmod, "PACKS", dest)
    monkeypatch.setattr(packmod, "_PACK", None)
    monkeypatch.setattr(packmod, "_PACK_NAME", "demo")
    packmod.set_pack("demo")
    path = tmp_path / "s.sqlite"
    snaps = tmp_path / "snaps"
    snaps.mkdir()
    monkeypatch.setattr(dbmod, "DEFAULT_DB", path)
    monkeypatch.setattr(dbmod, "SNAPSHOT_DIR", snaps)
    monkeypatch.setattr(floormod, "OUT", tmp_path / "floor.html")
    return TestClient(app)


def test_band_pcts_uses_median():
    lo, mid, hi = band_pcts({"min_pct": 0, "median_pct": 12, "max_pct": 40})
    assert (lo, mid, hi) == (0.0, 12.0, 40.0)
    filled = fill_median({"camps": {"leaving": {"min_pct": 0, "max_pct": 10}}})
    assert filled["camps"]["leaving"]["median_pct"] == 5.0


def test_nearest_outage_is_saas_down():
    assert nearest_move("SaaS has been down for two hours") == "saas.down"


def test_invented_spec_has_least_typical_most():
    spec = invent_spec("We raised prices on the team plan", paint=False)
    assert spec["invented"] is True
    assert spec["title"]
    camps = spec["impact"]["camps"]
    assert camps
    for band in camps.values():
        if not isinstance(band, dict):
            continue
        assert "min_pct" in band and "median_pct" in band and "max_pct" in band
        assert band["min_pct"] <= band["median_pct"] <= band["max_pct"]


def test_invented_walk_does_not_need_a_key():
    people = hatch(load_census(), seed=1, n=80)
    spec = invent_spec("We shipped a noisy AI feature into the editor", paint=False)
    summary = apply_move(people, spec=spec, remember=False)
    assert summary["counts"]
    assert sum(summary["counts"].values()) == 80


def test_move_prompt_invents_without_wiping_life(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    hatched = client.post("/setup/hatch", json={"seed": 1, "n": 80})
    assert hatched.status_code == 200
    res = client.post(
        "/move",
        json={"prompt": "SaaS has been down for two hours", "remember": False, "hat": "eng"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["invented"] is True
    assert body["nearest"] == "saas.down"
    assert "down" in (body.get("prompt") or "").lower() or "SaaS" in (body.get("title") or "")
    assert "median" in (body.get("note") or "").lower()
    people = dbmod.load_people()
    assert all(p["life"]["stage"] for p in people)
