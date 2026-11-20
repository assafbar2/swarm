import shutil

from fastapi.testclient import TestClient

from swarm.api import app
from swarm.db import load_people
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


def test_empty_data_opens_setup(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    page = client.get("/", follow_redirects=False)
    assert page.status_code == 302
    assert page.headers["location"] == "/setup"
    setup = client.get("/setup")
    assert setup.status_code == 200
    assert "Download the sample" in setup.text
    assert 'download="census.sample.yaml"' in setup.text
    assert 'href="/setup/census.sample"' in setup.text
    assert "Answer the questions" in setup.text
    assert "Load the sample" in setup.text
    assert "Census format instructions" in setup.text
    assert "sell to people who build" in setup.text
    assert "Cloudflare" in setup.text
    assert "Jump into 2,000-builder demo" in setup.text
    assert "starting number for the random draw" in setup.text
    assert "Same file and the same seed hatch the same people" in setup.text
    assert "A different seed keeps the mix and gives you different people" in setup.text
    assert "Hatch</b> means mint the people" in setup.text
    assert "whole audience walks" not in setup.text
    assert "How many on the floor?" not in setup.text
    assert "two thousand is the size" not in setup.text.lower()
    assert "re-run in tests" not in setup.text
    assert "different roll" not in setup.text


def test_sample_census_download(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    sample = client.get("/setup/census.sample")
    assert sample.status_code == 200
    disp = sample.headers.get("content-disposition") or ""
    assert "attachment" in disp.lower()
    assert "census.sample.yaml" in disp
    text = sample.text
    assert "schema_version: 4" in text
    assert "n: 2000" in text
    assert "waterfall:" in text
    assert "not a Swarm constant" in text


def test_census_format_instructions(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    page = client.get("/setup/census.format")
    assert page.status_code == 200
    assert "schema_version" in page.text
    assert "waterfall" in page.text
    assert "sim size" in page.text.lower() or "not a copy of the crm" in page.text.lower() or "sample" in page.text.lower()


def test_upload_sample_hatches(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    sample = client.get("/setup/census.sample").text
    res = client.post(
        "/setup/census",
        files={"file": ("census.yaml", sample.encode(), "text/yaml")},
    )
    assert res.status_code == 200
    hatched = client.post("/setup/hatch", json={"seed": 1, "n": 80})
    assert hatched.status_code == 200
    assert hatched.json()["n"] == 80
    floor = client.get("/", follow_redirects=False)
    assert floor.status_code == 200
    assert "<title>Swarm</title>" in floor.text


def test_broken_yaml_is_refused_with_a_line(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    broken = "n: 2000\nschema_version: 3\nwaterfall: []\n"
    res = client.post(
        "/setup/census",
        files={"file": ("census.yaml", broken.encode(), "text/yaml")},
    )
    assert res.status_code == 400
    detail = str(res.json()["detail"])
    assert "line" in detail.lower()
    assert "schema_version" in detail
    assert not dbmod.DEFAULT_DB.exists()


def test_invalid_yaml_is_refused_with_a_line(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    res = client.post(
        "/setup/census",
        files={"file": ("census.yaml", b"n: [\n", "text/yaml")},
    )
    assert res.status_code == 400
    detail = str(res.json()["detail"])
    assert "line" in detail.lower() or "yaml" in detail.lower()


def test_answers_defaults_hatch(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    wrote = client.post("/setup/answers", json={"steps": {}})
    assert wrote.status_code == 200
    hatched = client.post("/setup/hatch", json={"seed": 1, "n": 60})
    assert hatched.status_code == 200
    assert hatched.json()["n"] == 60
    assert len(load_people()) == 60


def test_questions_decide_headcount_and_spread(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    indie = client.post(
        "/setup/answers",
        json={"steps": {"scale": "indie", "spread": "one", "home": "us", "buyers": "founders"}},
    )
    assert indie.status_code == 200
    assert indie.json()["n"] == 200
    import yaml

    census = yaml.safe_load((packmod.PACKS / "demo" / "census.yaml").read_text())
    assert census["n"] == 200
    geo = next(s for s in census["waterfall"] if s["field"] == "geo")
    assert geo["p"]["us"] > 70
    shop = next(s for s in census["waterfall"] if s["field"] == "shop")
    assert shop["p"]["us|coder"]["hobby"] == 50
    ent = client.post(
        "/setup/answers",
        json={"steps": {"scale": "enterprise", "spread": "global"}},
    )
    assert ent.status_code == 200
    assert ent.json()["n"] == 2000
    census = yaml.safe_load((packmod.PACKS / "demo" / "census.yaml").read_text())
    assert census["n"] == 2000


def test_load_sample_copies_frozen_file(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    client.post("/setup/answers", json={"steps": {"scale": "indie", "spread": "one"}})
    res = client.post("/setup/sample")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["source"] == "sample"
    assert body["n"] == 2000
    text = (packmod.PACKS / "demo" / "census.yaml").read_text()
    assert "not a Swarm constant" in text
    assert "n: 2000" in text


def test_geo_sliders_change_the_mix(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    wrote = client.post(
        "/setup/answers",
        json={
            "steps": {
                "n": 200,
                "geo": {"us": 80, "europe": 5, "india": 5, "latam": 5, "east_asia": 5},
            }
        },
    )
    assert wrote.status_code == 200
    hatched = client.post("/setup/hatch", json={"seed": 1, "n": 200})
    assert hatched.status_code == 200
    people = load_people()
    us = sum(1 for p in people if p["human"]["geo"] == "us")
    assert us > 120, us


def test_empty_answers_keep_census_comments(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    path = packmod.PACKS / "demo" / "census.yaml"
    before = path.read_text()
    wrote = client.post("/setup/answers", json={"steps": {}})
    assert wrote.status_code == 200
    assert wrote.json()["wrote"] == []
    after = path.read_text()
    assert after == before
    assert "Comments below are recommended" in after


def test_wizard_asks_audience_hats_and_impact(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    page = client.get("/setup")
    assert "What product did you build for them?" in page.text
    assert "Business Ops" in page.text
    assert "Marketing" in page.text
    assert "Who do you start as?" in page.text
    assert "jobs on the floor" in page.text
    assert "Least" in page.text
    assert "Median" in page.text
    assert "Most" in page.text
    assert "past experience" in page.text
    assert "These activities are a starter set" in page.text
    assert "About how many customers do you have?" in page.text
    assert "This is a sim" in page.text
    assert "not a copy of the CRM" in page.text or "not a copy of the CRM" in page.text.lower() or "sim, so" in page.text
    assert "What should the mix break out by?" in page.text
    assert "Building the floor" in page.text
    assert "Nine questions" in page.text
    assert "Walk in as this" not in page.text
    assert "Different way in" in page.text
    assert 'id="paths"' in page.text
    assert "minmax(7em, 1fr) 4.8em 5.6em 4.8em" in page.text
    assert "default this morning" not in page.text
    assert "whose shoes" not in page.text
    assert "This floor <i>is</i> that audience" in page.text
    assert "You are not here to discover who they are" in page.text
    draft = client.get("/setup/draft")
    assert draft.status_code == 200
    body = draft.json()
    assert body["n"] == 2000
    assert "us" in body["geo"]
    assert body["seat_by_geo"]["us"]["founder"] > 40
    assert body["shop_by_geo"]["india"]["corporate"] > 40
    assert body["plan_by_geo"]["us"]
    assert body["hats"]
    assert body["moves"]


def test_shop_and_host_answers_write_census(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    wrote = client.post(
        "/setup/answers",
        json={
            "steps": {
                "shop_by_geo": {
                    "us": {"hobby": 10, "startup": 20, "corporate": 60, "agency": 10},
                    "india": {"hobby": 5, "startup": 10, "corporate": 80, "agency": 5},
                },
                "plan_by_geo": {
                    "us": {"developer": 10, "team": 20, "business": 40, "enterprise": 30},
                    "india": {"developer": 5, "team": 15, "business": 35, "enterprise": 50},
                },
                "deployment": {"europe": {"saas": 20, "self_hosted": 80}},
            }
        },
    )
    assert wrote.status_code == 200
    assert "census" in wrote.json()["wrote"]
    import yaml

    census = yaml.safe_load((packmod.PACKS / "demo" / "census.yaml").read_text())
    shop = next(s for s in census["waterfall"] if s["field"] == "shop")
    plan = next(s for s in census["waterfall"] if s["field"] == "plan")
    dep = next(s for s in census["waterfall"] if s["field"] == "deployment")
    assert shop["p"]["us|coder"]["corporate"] == 60
    assert shop["p"]["us|founder"]["corporate"] == 0
    assert plan["given"] == ["geo"]
    assert plan["p"]["india"]["enterprise"] == 50
    assert dep["p"]["europe|*"]["self_hosted"] == 80


def test_hats_and_moves_write_without_hatch(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    draft = client.get("/setup/draft").json()
    hats = list(draft["hats"])
    hats[0] = {"id": "product", "label": "desk"}
    moves = list(draft["moves"])
    moves[0] = dict(moves[0])
    moves[0]["title"] = "Autofix is loud now"
    wrote = client.post(
        "/setup/answers",
        json={
            "steps": {
                "hats": hats,
                "hat_default": "eng",
                "moves": moves,
            }
        },
    )
    assert wrote.status_code == 200
    assert "hats" in wrote.json()["wrote"]
    assert "moves" in wrote.json()["wrote"]
    import yaml

    hats_doc = yaml.safe_load((packmod.PACKS / "demo" / "hats.yaml").read_text())
    assert hats_doc["default"] == "eng"
    assert hats_doc["hats"][0]["label"] == "desk"
    catalog = client.get("/moves").json()["moves"]
    assert any(m["title"] == "Autofix is loud now" for m in catalog)
    assert any(m["target"] == "saas.down" for m in catalog)


def test_volume_question_sets_headcount(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    wrote = client.post(
        "/setup/answers",
        json={"steps": {"volume": 500, "scale": "enterprise", "spread": "global", "segments": ["geo", "seat"]}},
    )
    assert wrote.status_code == 200
    assert wrote.json()["n"] == 300
    import yaml

    census = yaml.safe_load((packmod.PACKS / "demo" / "census.yaml").read_text())
    assert census["n"] == 300


def test_ten_thousand_customers_mint_a_sample(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    wrote = client.post(
        "/setup/answers",
        json={"steps": {"volume": 10000, "spread": "few"}},
    )
    assert wrote.status_code == 200
    assert wrote.json()["n"] == 1600
    from swarm.setup import sim_n_from_volume

    assert sim_n_from_volume(10000, "few") == 1600
    assert sim_n_from_volume(10000, "one") == 1120
    assert sim_n_from_volume(10000, "global") == 1840
    assert sim_n_from_volume(80, "global") == 80


def test_hatch_returns_audience_breakout(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    client.post("/setup/answers", json={"steps": {"volume": 80}})
    hatched = client.post("/setup/hatch", json={"seed": 1, "n": 80})
    assert hatched.status_code == 200
    body = hatched.json()
    assert body["n"] == 80
    assert body["breakout"]["n"] == 80
    assert body["breakout"]["geo"]
    assert body["breakout"]["seat"]
    mix = client.get("/swarm").json()["mix"]
    assert mix["n"] == 80
    assert mix["waterfall"]["source"] == "hatch"
    geo_n = sum(g["n"] for g in mix["waterfall"]["geo"])
    assert geo_n == 80


def test_noun_names_the_tally(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    assert packmod.current_pack().public()["scoreboard"]["customers"] == "builders"
    wrote = client.post("/setup/answers", json={"steps": {"noun": "customer"}})
    assert wrote.status_code == 200
    assert "pack" in wrote.json()["wrote"]
    public = packmod.current_pack().public()
    assert public["noun"] == "customer"
    assert public["nouns"] == "customers"
    assert public["scoreboard"]["customers"] == "customers"
    client.post("/setup/hatch", json={"seed": 1, "n": 40})
    floor = client.get("/swarm").json()
    assert floor["pack"]["scoreboard"]["customers"] == "customers"


def test_plural_nouns():
    assert packmod.plural("builder") == "builders"
    assert packmod.plural("prospect") == "prospects"
    assert packmod.plural("company") == "companies"
    assert packmod.plural("boys") == "boys"
