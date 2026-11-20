from swarm.census import load_census
from swarm.hatch import hatch
from swarm.physics import apply_move, _has_replay, _pythonish


def _walk(n=400, seed=1, target="ai.autofix"):
    people = hatch(load_census(), seed=seed, n=n)
    before = {p["id"]: p["life"]["stage"] for p in people}
    apply_move(people, target=target, remember=True)
    left = [p for p in people if before[p["id"]] != "gone" and p["life"]["stage"] == "gone"]
    joined = [p for p in people if before[p["id"]] != "in" and p["life"]["stage"] == "in"]
    back = [p for p in people if before[p["id"]] == "gone" and p["life"]["stage"] == "in"]
    return people, before, left, joined, back


def test_autofix_is_small_and_mixed():
    people, before, left, joined, back = _walk(target="ai.autofix")
    assert left and joined
    assert len(left) < 40
    assert not back
    seniors = [
        p
        for p in left
        if before[p["id"]] == "trying"
        and (
            p["human"]["seniority"] in ("senior", "staff")
            or (p["human"]["geo"] == "india" and p["human"]["shop"] == "corporate")
            or p["temperament"]["change_appetite"] < 0.35
        )
    ]
    assert seniors


def test_outage_is_big_negative_nobody_joins():
    people, before, left, joined, back = _walk(target="saas.down")
    assert len(left) >= 20
    assert not joined
    assert not back
    self_hosted = [p for p in people if p["account"]["deployment"] == "self_hosted"]
    assert self_hosted
    assert all(p["_camp"] == "not_me" for p in self_hosted)
    assert any(before[p["id"]] == "trying" for p in left)
    assert any(before[p["id"]] == "pissed" for p in left)


def test_quota_email_hits_overage_not_headroom():
    people, before, left, joined, back = _walk(target="quota.email")
    assert len(left) >= 15
    assert not joined
    assert not back
    headroom_left = [
        p
        for p in left
        if p["account"].get("quota_posture") == "headroom" and before[p["id"]] != "pissed"
    ]
    assert len(headroom_left) < len(left)
    assert any(
        before[p["id"]] == "trying" or p["account"].get("quota_posture") == "spiked_recently"
        for p in left
    )


def test_sdk_break_is_small_and_python_only():
    people, before, left, joined, back = _walk(target="sdk.break")
    assert 0 < len(left) <= 25
    assert not joined
    assert not back
    assert all(_pythonish(p) for p in left)
    others = [p for p in people if not _pythonish(p)]
    assert others
    assert all(p["_camp"] == "not_me" for p in others)


def test_logs_pack_is_a_ship_nobody_leaves():
    _people, _before, left, joined, back = _walk(target="logs.pack")
    assert not left
    assert not back


def test_editor_mcp_joins_and_nobody_leaves():
    _people, _before, left, joined, back = _walk(target="ai.mcp")
    assert not left
    assert joined
    assert not back


def test_sdk_launch_joins_python_and_nobody_leaves():
    _people, _before, left, joined, back = _walk(target="sdk.launch")
    assert not left
    assert joined
    assert not back
    assert all(_pythonish(p) for p in joined)


def test_snapshots_joins_frontend_and_nobody_leaves():
    _people, _before, left, joined, back = _walk(target="ui.snapshots")
    assert not left
    assert joined
    assert not back
    assert all((p["human"].get("frameworks") or [""])[0] in ("react", "next", "vue") for p in joined)


def test_optional_ship_try_it_stays_trying():
    people, before, left, _joined, _back = _walk(target="ui.snapshots")
    assert not left
    tryers = [p for p in people if p["_camp"] == "try_it" and before[p["id"]] == "trying"]
    assert tryers
    assert all(p["life"]["stage"] == "trying" for p in tryers)
    loved = [p for p in people if p["_camp"] == "love_it" and before[p["id"]] == "trying"]
    assert all(p["life"]["stage"] == "in" for p in loved)


def test_usage_reset_wins_back_a_slice_of_gone():
    people, before, left, joined, back = _walk(target="quota.reset")
    gone_before = sum(1 for stage in before.values() if stage == "gone")
    assert gone_before
    assert back
    assert len(back) < gone_before * 0.65
    assert not left
    assert any(before[p["id"]] in ("trying", "pissed", "gone") for p in joined)


def test_replay_take_trying_with_replay_leave():
    people = hatch(load_census(), seed=1, n=400)
    before = {p["id"]: p["life"]["stage"] for p in people}
    before_plan = {p["id"]: p["account"]["plan"] for p in people}
    had_replay = {p["id"]: _has_replay(p) for p in people}
    apply_move(people, target="session.take", remember=True)
    left = [p for p in people if before[p["id"]] != "gone" and p["life"]["stage"] == "gone"]
    joined = [p for p in people if before[p["id"]] != "in" and p["life"]["stage"] == "in"]
    assert len(left) >= 8
    assert not joined
    assert any(had_replay[p["id"]] for p in left)
    business = [
        p
        for p in people
        if before_plan[p["id"]] in ("business", "enterprise") and before[p["id"]] != "gone"
    ]
    assert business
    assert all(p["_camp"] == "not_me" for p in business)
