from pathlib import Path

from swarm.census import census_map, load_census
from swarm.db import ROOT, data_dir


def test_census_map_reads_the_file_not_the_floor():
    raw = load_census()
    wf = census_map(raw)
    assert wf["n"] == int(raw["n"])
    assert wf["source"] == "file"
    assert [g["key"] for g in wf["geo"]] == ["us", "europe", "latam", "east_asia", "india"]
    us = wf["geo"][0]
    assert 34 <= us["pct"] <= 38
    founder = next(s for s in us["seat"] if s["key"] == "founder")
    assert founder["pct"] > 50
    india = wf["geo"][-1]
    assert 20 <= india["pct"] <= 24


def test_data_dir_honors_swarm_data(monkeypatch, tmp_path):
    monkeypatch.setenv("SWARM_DATA", str(tmp_path / "alt"))
    assert data_dir() == tmp_path / "alt"
    monkeypatch.delenv("SWARM_DATA")
    assert data_dir() == ROOT / "data"
