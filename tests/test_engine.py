from swarm.census import load_census
from swarm.db import load_people, save_people
from swarm.engine import (
    current_day,
    run_clear_copies,
    run_copy,
    run_group,
    run_jump,
    run_move,
    run_reset,
    run_restore,
    run_talk,
)
import swarm.engine as engine
from swarm.hatch import hatch
from swarm.physics import MOVES, _grow_arr, arr_usd, company_tally
import swarm.db as dbmod


def _seed(tmp_path, monkeypatch, n=80):
    path = tmp_path / "s.sqlite"
    snaps = tmp_path / "snaps"
    snaps.mkdir()
    monkeypatch.setattr(dbmod, "DEFAULT_DB", path)
    monkeypatch.setattr(dbmod, "SNAPSHOT_DIR", snaps)
    people = hatch(load_census(), seed=1, n=n)
    save_people(people, seed=1, path=path)
    return path


def test_move_walks_everyone(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    out = run_move(target="ai.autofix", remember=False)
    people = load_people()
    assert len(people) == 80
    assert sum(out["counts"].values()) == 80
    assert out["quotes"]
    assert people[0]["_camp"] in out["labels"]
    for p in people:
        mem = p["life"].get("memory") or []
        assert not any(m.get("target") == "ai.autofix" for m in mem)


def test_move_remember_writes_memory(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    run_move(target="ai.autofix", remember=True)
    people = load_people()
    remembered = [p for p in people if any(m.get("target") == "ai.autofix" for m in p["life"].get("memory") or [])]
    assert len(remembered) == 40


def test_outage_walks_everyone_and_self_hosted_sit_out(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    out = run_move(target="saas.down", remember=True)
    people = load_people()
    assert sum(out["counts"].values()) == 200
    assert out["target"] == "saas.down"
    assert "we_were_blind" in out["labels"]
    remembered = [p for p in people if any(m.get("target") == "saas.down" for m in p["life"].get("memory") or [])]
    assert len(remembered) == 200
    self_hosted = [p for p in remembered if p["account"]["deployment"] == "self_hosted"]
    assert self_hosted
    assert all(p["_camp"] == "not_me" for p in self_hosted)
    blinded = [p for p in people if p["_camp"] == "we_were_blind"]
    assert blinded
    assert out["day"] == 30


def test_floor_counts_follow_square_order(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    out = run_move(target="saas.down", remember=False)
    assert list(out["counts"]) == list(out["camps"])


def test_month_mix_nudge_only_on_manual_jump(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    calls = []

    def fake_nudge(people, before_tally, rng):
        calls.append(1)
        return []

    monkeypatch.setattr(engine, "nudge_month_tally", fake_nudge)
    run_move(target="ai.mcp", remember=True)
    assert calls == []
    run_jump(days=30)
    assert calls == [1]


def test_jump_moves_users_and_arr_within_a_month(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=400)
    before = company_tally(load_people())
    run_jump(days=30)
    after = company_tally(load_people())
    users0 = max(before["customers"], 1)
    arr0 = max(before["arr"], 1)
    assert abs(after["customers"] - before["customers"]) / users0 <= 0.02 + 1 / users0
    assert abs(after["arr"] - before["arr"]) / arr0 <= 0.04 + 1000 / arr0


def test_jump_changes_some_lives(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    before = [p["life"]["stage"] for p in load_people()]
    out = run_jump(days=30)
    after = [p["life"]["stage"] for p in load_people()]
    assert out["day"] == 30
    assert out["mode"] == "life"
    assert out["transitions"]
    assert before != after
    assert out["quotes"]


def test_new_scars_walk_everyone(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=120)
    for target in ("quota.email", "sdk.break", "logs.pack", "ai.mcp", "quota.reset", "sdk.launch", "ui.snapshots", "session.take"):
        out = run_move(target=target, remember=False)
        assert sum(out["counts"].values()) == 120
        assert target in MOVES
        assert out["quotes"]


def test_sdk_break_spares_non_python(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    out = run_move(target="sdk.break", remember=False)
    people = load_people()
    not_me = out["counts"].get("not_me", 0)
    assert not_me > 0
    pythonish_ids = {
        p["id"]
        for p in people
        if "python" in (p["account"].get("platforms") or [])
        or p["human"]["frameworks"][0] in ("django", "fastapi", "flask")
    }
    others = [p for p in people if p["id"] not in pythonish_ids]
    assert others
    assert all(p["_camp"] == "not_me" for p in others)


def test_copy_restore_roundtrip(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=60)
    snap = run_copy("before")
    assert snap["copy_id"] == "before"
    run_jump(days=30)
    out = run_restore("before")
    assert out["copy_id"] == "before"
    assert out["day"] == 0
    assert len(load_people()) == 60


def test_clear_copies_is_all_or_nothing(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    run_copy("a")
    run_copy("b")
    out = run_clear_copies()
    assert out["cleared"] == 2
    assert out["copies"] == []
    assert run_clear_copies()["cleared"] == 0


def test_group_by_geo_not_just_color(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    out = run_group("geo")
    assert out["group_by"] == "geo"
    assert "india" in out["labels"]
    people = load_people()
    geos = {p["human"]["geo"] for p in people}
    camps = {p["_camp"] for p in people}
    assert camps <= geos
    assert all(p["_camp"] == p["human"]["geo"] for p in people)


def test_reset_is_day_zero(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    run_copy("hatch")
    run_jump(days=30)
    assert current_day() == 30
    out = run_reset()
    assert current_day() == 0
    assert out["day"] == 0
    assert len(load_people()) == 40


def test_remembered_move_ticks_a_month(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    out = run_move(target="ai.autofix", remember=True)
    assert out["day"] == 30
    rehearsal = run_move(target="ai.autofix", remember=False)
    assert rehearsal["day"] == 30


def test_good_ships_do_not_sour_life(tmp_path, monkeypatch):
    for target in ("ai.mcp", "ui.snapshots"):
        folder = tmp_path / target.replace(".", "_")
        folder.mkdir()
        _seed(folder, monkeypatch, n=200)
        before_gone = sum(1 for p in load_people() if p["life"]["stage"] == "gone")
        out = run_move(target=target, remember=True)
        after_gone = sum(1 for p in load_people() if p["life"]["stage"] == "gone")
        gone_delta = next(t["delta"] for t in out["trend"] if t["key"] == "gone")
        assert out["day"] == 30
        assert gone_delta == 0
        assert after_gone == before_gone
        assert (out.get("tally_delta") or {}).get("customers", 0) >= 0


def test_remembered_move_changes_life_counts(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    before = [p["life"]["stage"] for p in load_people()]
    out = run_move(target="ai.mcp", remember=True)
    after = [p["life"]["stage"] for p in load_people()]
    assert out["remember"] is True
    assert any(t["delta"] for t in out["trend"])
    assert before != after
    assert out["tally"]["arr"] >= 0
    assert "tally_delta" in out


def test_hat_briefs_follow_the_hat(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=120)
    from swarm.engine import swarm_payload

    briefs = swarm_payload()["briefs"]
    assert "pissed" in briefs["context"]["cs"]
    assert "Pick a hat" not in (briefs["context"].get("all") or "")
    assert any(ch.isdigit() for ch in briefs["context"]["all"])
    assert briefs["context"]["product"].startswith("Desk:")
    assert "forecast" not in briefs
    assert "cs" not in briefs
    assert "product" not in briefs


def test_replay_take_spares_business_and_hits_developer(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=200)
    before_plan = {p["id"]: p["account"]["plan"] for p in load_people()}
    out = run_move(target="session.take", remember=True)
    people = load_people()
    assert sum(out["counts"].values()) == 200
    remembered = [p for p in people if any(m.get("target") == "session.take" for m in p["life"].get("memory") or [])]
    business = [p for p in remembered if before_plan[p["id"]] in ("business", "enterprise") and p["life"]["stage"] != "gone"]
    assert business
    assert all(p["_camp"] == "not_me" for p in business)
    developer = [p for p in remembered if before_plan[p["id"]] == "developer" and p["life"]["stage"] != "gone"]
    assert developer
    assert any(p["_camp"] in ("hell_no", "leaving", "cut_usage") for p in developer)


def test_gone_customers_drop_arr(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    people = load_people()
    before = company_tally(people)
    assert before["customers"] <= 80
    assert before["arr"] >= 0
    paying = next(p for p in people if p["life"]["stage"] != "gone" and arr_usd(p) > 0)
    paying["life"]["stage"] = "gone"
    after = company_tally(people)
    assert after["customers"] == before["customers"] - 1
    assert after["arr"] < before["arr"]


def test_good_outcome_grows_a_persons_arr(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=80)
    people = load_people()
    p = next(x for x in people if x["life"]["stage"] == "in" and x["account"]["plan"] == "developer")
    before = arr_usd(p)
    _grow_arr(p)
    assert p["account"]["plan"] == "team"
    assert arr_usd(p) > before


def test_talk_writes_memory(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    pid = load_people()[0]["id"]
    out = run_talk(pid, "Would you leave Autofix on?")
    assert out["reply"]
    assert out["id"] == pid
    them = next(p for p in load_people() if p["id"] == pid)
    mem = them["life"]["memory"]
    assert mem[-1]["kind"] == "talk"
    assert mem[-1]["user"].startswith("Would you")


def test_quota_reset_is_a_gift(tmp_path, monkeypatch):
    path = _seed(tmp_path, monkeypatch, n=200)
    people = load_people()
    spiked = 0
    for p in people:
        if p["life"]["stage"] == "gone":
            continue
        if spiked < 50:
            p["account"]["quota_posture"] = "spiked_recently"
            p["life"]["stage"] = "pissed"
            p["life"]["usage"] = 0.35
            spiked += 1
    save_people(people, seed=1, path=path)
    before = {p["id"]: (float(p["life"].get("usage") or 0), p["life"]["stage"]) for p in load_people()}
    out = run_move(target="quota.reset", remember=True)
    after = load_people()
    loved = [p for p in after if p["_camp"] == "love_it"]
    assert loved
    assert any(float(p["life"]["usage"]) > before[p["id"]][0] + 0.1 for p in loved)
    assert any(before[p["id"]][1] == "pissed" and p["life"]["stage"] == "in" for p in loved)
    note = (out.get("note") or "").lower()
    assert "gift" in note or "send more" in note
    assert "Thank you" in out["labels"]["love_it"]
    blob = " ".join(q["text"].lower() for q in out["quotes"] if q["camp"] == "love_it")
    assert "thank" in blob or "send more" in blob or "headroom" in blob


def test_two_years_ends_the_game(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    dbmod.meta_set("sim_day", "690")
    out = run_jump(days=30)
    assert out["day"] == 720
    assert out["game"]["over"] is True
    assert out["game"]["month"] == 24
    assert out["game_over"] is True
    blocked = run_jump(days=30)
    assert blocked["day"] == 720
    assert blocked["game"]["over"] is True
    moved = run_move(target="ai.mcp", remember=False)
    assert moved["game"]["over"] is True
    assert "Month 24" in (moved.get("note") or "")
    assert "rest" in (moved.get("note") or "")


def test_remembered_move_can_end_the_game(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, n=40)
    dbmod.meta_set("sim_day", "690")
    out = run_move(target="ai.mcp", remember=True)
    assert out["day"] == 720
    assert out["game"]["over"] is True
    assert "Month 24" in (out.get("note") or "")
    assert "rest" in (out.get("note") or "")
