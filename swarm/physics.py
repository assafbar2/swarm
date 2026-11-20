from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from random import Random

from swarm.layout import GROUPS, group_value, place_stable


def _account(p: dict) -> dict:
    return p.get("account") or {}


def _has_session(p: dict) -> bool:
    signals = ((_account(p).get("using") or {}).get("signals") or [])
    return "session.web" in signals or any(str(x).startswith("session.") for x in signals)


def _has_replay(p: dict) -> bool:
    """Alias used by physics tests — session replay lives at session.web."""
    return _has_session(p)


def _pythonish(p: dict) -> bool:
    a, h = _account(p), p["human"]
    platforms = a.get("platforms") or []
    fw = (h.get("frameworks") or [""])[0]
    return "python" in platforms or fw in ("django", "fastapi", "flask")


def _using_ids(p: dict) -> list[str]:
    using = (_account(p).get("using") or {})
    return list(using.get("signals") or []) + list(using.get("capabilities") or [])


def _left_over_bill(p: dict) -> bool:
    for m in (p.get("life") or {}).get("memory") or []:
        if m.get("kind") in ("price", "take") or m.get("bill_memory"):
            return True
    return (_account(p).get("quota_posture") in ("near_limit", "spiked_recently"))


def _has_any(p: dict, ids: list[str]) -> bool:
    have = set(_using_ids(p))
    return any(i in have for i in ids)


def _match_when(p: dict, when: dict) -> bool:
    if not when:
        return True
    h, a, t, life = p["human"], _account(p), p["temperament"], p["life"]
    using = _using_ids(p)
    for key, val in when.items():
        if key == "pythonish":
            if bool(_pythonish(p)) != bool(val):
                return False
            continue
        if key == "bill_memory":
            if bool(_left_over_bill(p)) != bool(val):
                return False
            continue
        if key == "using":
            want = val if isinstance(val, list) else [val]
            if not any(w in using for w in want):
                return False
            continue
        if key == "using_prefix":
            prefixes = val if isinstance(val, list) else [val]
            if not any(str(x).startswith(str(pref)) for x in using for pref in prefixes):
                return False
            continue
        if key in ("change_appetite", "loyalty", "loud", "price_sensitivity"):
            x = float(t.get(key) or 0)
            if isinstance(val, dict):
                if "min" in val and x < float(val["min"]):
                    return False
                if "max" in val and x > float(val["max"]):
                    return False
            elif x != float(val):
                return False
            continue
        if key == "age":
            got = int(h["age"])
            want = val if isinstance(val, list) else [val]
            if got not in [int(x) for x in want]:
                return False
            continue
        if key == "stage":
            got = life["stage"]
            want = val if isinstance(val, list) else [val]
            if got not in want:
                return False
            continue
        if key == "framework":
            fw = (h.get("frameworks") or [""])[0]
            want = val if isinstance(val, list) else [val]
            if fw not in want:
                return False
            continue
        if key in ("seat", "seniority", "geo", "shop"):
            got = h.get(key)
            want = val if isinstance(val, list) else [val]
            if got not in want:
                return False
            continue
        if key in ("plan", "deployment", "quota_posture", "competitive_frame", "sdk_hygiene"):
            got = a.get(key)
            want = val if isinstance(val, list) else [val]
            if got not in want:
                return False
            continue
        return False
    return True


def feel(p: dict, spec: dict) -> dict[str, float]:
    """Score camps from pack `feel` rules. `set` / `else_set` replace and stop (a gate)."""
    feel_spec = spec.get("feel") or {}
    scores = {str(k): float(v) for k, v in (feel_spec.get("base") or {}).items()}
    for cid in spec.get("labels") or {}:
        scores.setdefault(cid, 0.0)
    p["_feel_locked"] = False
    for rule in feel_spec.get("rules") or []:
        matched = _match_when(p, rule.get("when") or {})
        if matched and "set" in rule:
            for k, v in (rule["set"] or {}).items():
                scores[str(k)] = float(v)
            p["_feel_locked"] = True
            return scores
        if (not matched) and "else_set" in rule:
            for k, v in (rule["else_set"] or {}).items():
                scores[str(k)] = float(v)
            p["_feel_locked"] = True
            return scores
        if matched and "add" in rule:
            for k, v in (rule["add"] or {}).items():
                scores[str(k)] = scores.get(str(k), 0.0) + float(v)
        if (not matched) and "else_add" in rule:
            for k, v in (rule["else_add"] or {}).items():
                scores[str(k)] = scores.get(str(k), 0.0) + float(v)
    return scores


def pick_camp(scores: dict[str, float]) -> str:
    return max(scores, key=scores.get)


def _moves() -> dict:
    from swarm.pack import current_pack

    return current_pack().moves


class _Moves:
    def __getitem__(self, key):
        return _moves()[key]

    def get(self, key, default=None):
        return _moves().get(key, default)

    def __contains__(self, key):
        return key in _moves()

    def items(self):
        return _moves().items()

    def keys(self):
        return _moves().keys()

    def values(self):
        return _moves().values()

    def __iter__(self):
        return iter(_moves())


MOVES = _Moves()


ARR_USD = {"0": 0, "1k": 1000, "10k": 10000, "50k": 50000, "150k_plus": 150000}
ARR_BANDS = ("0", "1k", "10k", "50k", "150k_plus")


def arr_usd(p: dict) -> int:
    if (p.get("life") or {}).get("stage") == "gone":
        return 0
    band = str(_account(p).get("arr_band") or "0")
    return int(ARR_USD.get(band, 0))


def company_tally(people: list[dict]) -> dict:
    living = [p for p in people if p["life"]["stage"] != "gone"]
    return {"customers": len(living), "arr": sum(arr_usd(p) for p in living)}


def _grow_arr(p: dict) -> None:
    s = _account(p)
    plan = s.get("plan") or "developer"
    band = str(s.get("arr_band") or "0")
    if plan == "developer":
        s["plan"] = "team"
        s["arr_band"] = "1k"
        if s.get("renewal_in_days") is None:
            s["renewal_in_days"] = 365
        return
    i = ARR_BANDS.index(band) if band in ARR_BANDS else 0
    if i < len(ARR_BANDS) - 1:
        s["arr_band"] = ARR_BANDS[i + 1]
    if plan == "team" and s["arr_band"] in ("10k", "50k", "150k_plus"):
        s["plan"] = "business"
    elif plan == "business" and s["arr_band"] == "150k_plus":
        s["plan"] = "enterprise"


def _maybe_grow_arr(p: dict, chance: float) -> None:
    rng = Random(p["id"] + ":arr:" + str(p.get("_move") or ""))
    if rng.random() < chance:
        _grow_arr(p)


def _shrink_arr(p: dict) -> None:
    s = _account(p)
    band = str(s.get("arr_band") or "0")
    if band not in ARR_BANDS:
        return
    i = ARR_BANDS.index(band)
    if i <= 0:
        return
    s["arr_band"] = ARR_BANDS[i - 1]
    if s["arr_band"] == "0":
        s["plan"] = "developer"
        s["renewal_in_days"] = None
    elif s["arr_band"] == "1k" and s.get("plan") in ("business", "enterprise"):
        s["plan"] = "team"
    elif s["arr_band"] in ("10k", "50k") and s.get("plan") == "enterprise":
        s["plan"] = "business"


USERS_MONTH_PCT = 0.02
ARR_MONTH_PCT = 0.04


def nudge_month_tally(people: list[dict], before_tally: dict, rng: Random) -> list[dict]:
    """Move living count up to ±2% and ARR up to ±4% vs last month. Returns newcomers."""
    from swarm.hatch import hatch_more

    users0 = int(before_tally.get("customers") or 0)
    arr0 = int(before_tally.get("arr") or 0)
    if users0 <= 0:
        return []
    target_u = max(1, int(round(users0 * (1.0 + rng.uniform(-USERS_MONTH_PCT, USERS_MONTH_PCT)))))
    target_a = max(0, int(round(arr0 * (1.0 + rng.uniform(-ARR_MONTH_PCT, ARR_MONTH_PCT)))))
    newcomers: list[dict] = []
    living = [p for p in people if p["life"]["stage"] != "gone"]
    have = len(living)
    if have < target_u:
        extra = hatch_more(
            target_u - have,
            seed=rng.randrange(1, 10**9),
            force={"life.stage": "trying"},
            taken={p.get("display_name") or "" for p in people},
        )
        people.extend(extra)
        newcomers.extend(extra)
    elif have > target_u:
        rng.shuffle(living)
        for p in living[: have - target_u]:
            p["life"]["stage"] = "gone"
            p["life"]["usage"] = 0.0
    _nudge_arr_to(people, target_a, rng)
    return newcomers


def _nudge_arr_to(people: list[dict], target: int, rng: Random) -> None:
    def _snap(p: dict) -> tuple:
        s = _account(p)
        return (s.get("plan"), s.get("arr_band"), s.get("renewal_in_days"))

    def _restore(p: dict, snap: tuple) -> None:
        s = _account(p)
        s["plan"], s["arr_band"], s["renewal_in_days"] = snap

    now = company_tally(people)["arr"]
    for _ in range(800):
        if now == target:
            return
        living = [p for p in people if p["life"]["stage"] != "gone"]
        if not living:
            return
        rng.shuffle(living)
        step = _grow_arr if now < target else _shrink_arr
        moved = False
        for p in living:
            before = arr_usd(p)
            snap = _snap(p)
            step(p)
            after = arr_usd(p)
            nxt = now - before + after
            if abs(nxt - target) < abs(now - target):
                now = nxt
                moved = True
                break
            _restore(p, snap)
        if not moved:
            return


def move_catalog() -> list[dict]:
    return [
        {
            "target": key,
            "kind": spec["kind"],
            "hat": spec.get("hat") or "product",
            "title": spec["title"],
            "hint": spec.get("hint") or spec["title"],
            "blurb": spec.get("blurb") or spec["title"],
            "camps": list(spec.get("camps") or spec.get("labels") or []),
        }
        for key, spec in MOVES.items()
    ]


def _eligible(people: list[dict], spec: dict) -> list[dict]:
    if spec.get("gift"):
        return list(people)
    return [p for p in people if p["life"]["stage"] != "gone"]


def band_pcts(band) -> tuple[float, float, float]:
    """Least, typical, most — percent of people this activity can touch."""
    if not isinstance(band, dict):
        return 0.0, 50.0, 100.0
    lo = float(band["min_pct"]) if band.get("min_pct") is not None else 0.0
    hi = float(band["max_pct"]) if band.get("max_pct") is not None else 100.0
    if hi < lo:
        lo, hi = hi, lo
    if band.get("median_pct") is None:
        mid = (lo + hi) / 2.0
    else:
        mid = min(hi, max(lo, float(band["median_pct"])))
    return lo, mid, hi


def fill_median(impact: dict | None) -> dict:
    """Make sure every camp band has a typical (median) percent."""
    impact = dict(impact or {})
    camps = {}
    for camp, band in (impact.get("camps") or {}).items():
        if not isinstance(band, dict):
            camps[camp] = band
            continue
        row = dict(band)
        lo, mid, hi = band_pcts(row)
        row["min_pct"] = lo
        row["median_pct"] = mid
        row["max_pct"] = hi
        camps[camp] = row
    impact["camps"] = camps
    return impact


def _clamp_camps(people: list[dict], spec: dict) -> None:
    """Keep camps inside least/most, and pull the mix toward typical (median)."""
    bands = fill_median((spec.get("impact") or {})).get("camps") or {}
    if not bands:
        return
    eligible = _eligible(people, spec)
    n = len(eligible)
    if n <= 0:
        return
    rng = Random("clamp:" + str(spec.get("id") or "") + str(n))
    targets = {}
    for camp, band in bands.items():
        lo, mid, hi = band_pcts(band)
        if hi <= lo:
            targets[camp] = lo
        else:
            targets[camp] = rng.triangular(lo, hi, mid)

    def counts() -> Counter:
        return Counter(p.get("_camp") for p in eligible)

    def pct(c: Counter, camp: str) -> float:
        return 100.0 * c.get(camp, 0) / n

    def move_one(src: str, dest: str) -> bool:
        if src == dest:
            return False
        camps = spec.get("camps") or {}
        if dest not in camps and dest not in (spec.get("labels") or {}):
            return False
        pool = [p for p in eligible if p.get("_camp") == src and p["id"] not in locked]
        rng.shuffle(pool)
        if not pool:
            return False
        p = pool[0]
        p["_camp"] = dest
        p["_x"], p["_y"] = place_stable(camps or spec.get("labels") or {dest: dest}, dest, p["id"])
        return True

    locked = {p["id"] for p in eligible if p.get("_feel_locked")}
    for _ in range(400):
        c = counts()
        over = []
        under = []
        for camp, band in bands.items():
            lo, _mid, hi = band_pcts(band)
            now = pct(c, camp)
            if now > hi + 0.05:
                over.append(camp)
            elif now < lo - 0.05:
                under.append(camp)
        if over and under and move_one(over[0], under[0]):
            continue
        if over or under:
            return
        # Inside the edges: pull toward the triangular typical draw.
        high = []
        low = []
        for camp, band in bands.items():
            lo, _mid, hi = band_pcts(band)
            now = pct(c, camp)
            want = targets.get(camp, _mid)
            if hi - lo <= 6:
                continue
            if now > want + 0.8 and now > lo + 0.05:
                high.append((now - want, camp))
            elif now < want - 0.8 and now < hi - 0.05:
                low.append((want - now, camp))
        if not high or not low:
            return
        high.sort(reverse=True)
        low.sort(reverse=True)
        if not move_one(high[0][1], low[0][1]):
            return


def apply_move(
    people: list[dict],
    *,
    target: str = "ai.autofix",
    remember: bool = True,
    spec: dict | None = None,
) -> dict:
    spec = spec or MOVES[target]
    target = str(spec.get("id") or target)
    counts: Counter = Counter()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for p in people:
        camp = pick_camp(feel(p, spec))
        p["_camp"] = camp
        p["_move"] = target
        p["_x"], p["_y"] = place_stable(spec["camps"], camp, p["id"])
        counts[camp] += 1
    _clamp_camps(people, spec)
    counts = Counter(p.get("_camp") for p in people)
    before_life = {p["id"]: p["life"]["stage"] for p in people}
    before_tally = company_tally(people)
    before_sent = {p["id"]: float(p["life"].get("sentiment") or 0) for p in people}
    for p in people:
        camp = p["_camp"]
        if remember:
            mem = {
                "at": now,
                "kind": spec["kind"],
                "target": target,
                "remember": True,
                "camp": camp,
                "quote": None,
            }
            if spec.get("bill_memory"):
                mem["bill_memory"] = True
            p["life"].setdefault("memory", []).append(mem)
            _remember_event(p, camp, spec)
    if remember:
        _apply_life_impact(people, spec, before_life, before_tally, before_sent)
    return {
        "target": target,
        "title": spec["title"],
        "mode": "move",
        "labels": spec["labels"],
        "counts": {k: int(counts.get(k) or 0) for k in spec["camps"]},
        "camps": {k: list(v) for k, v in spec["camps"].items()},
    }


def _become_gone(p: dict) -> None:
    life = p["life"]
    life["sentiment"] = min(life["sentiment"], -0.4)
    if life["stage"] == "gone":
        return
    life["stage"] = "gone"
    life["usage"] = 0.0


def _leave_from_camp(p: dict, spec: dict, *, had_stripped: bool = False) -> None:
    """Leaving square: trying bounce. Big takes also walk in-customers who were hit."""
    life, t, s = p["life"], p["temperament"], _account(p)
    stage = life["stage"]
    life["sentiment"] = min(life["sentiment"], -0.4)
    if stage == "gone":
        return
    if stage == "trying":
        _become_gone(p)
        return
    if stage == "pissed":
        bar = 0.55 if spec.get("big_leave") else 0.45
        if t["loyalty"] < bar:
            _become_gone(p)
        return
    if spec.get("strip_signals") and had_stripped:
        plan, shop = s.get("plan"), p["human"].get("shop")
        if plan in ("business", "enterprise"):
            life["stage"] = "pissed"
            return
        if (
            t["loyalty"] < 0.6
            or t["price_sensitivity"] > 0.5
            or shop == "hobby"
            or plan == "developer"
        ):
            _become_gone(p)
            return
        life["stage"] = "pissed"
        return
    if spec["kind"] == "price" and not spec.get("join_only") and (
        t["price_sensitivity"] > 0.5 or s.get("plan") == "developer" or t["loyalty"] < 0.48
    ):
        _become_gone(p)
        return
    if spec.get("big_leave") and t["loyalty"] < 0.38:
        _become_gone(p)
        return
    life["stage"] = "pissed"


def _remember_outage(p: dict, camp: str) -> None:
    """90 minutes blind. Trying bounce. Pissed treat it as the last straw. In get pissed."""
    life, s, t = p["life"], _account(p), p["temperament"]
    stage = life["stage"]
    if camp == "wait_it_out":
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.05)
        return
    if camp == "dual_run":
        s["competitive_frame"] = "dual_run"
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.1)
        if stage == "trying" or (stage == "pissed" and t["loyalty"] < 0.5):
            _become_gone(p)
        return
    if camp == "we_were_blind":
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.3)
        if stage in ("trying", "pissed"):
            _become_gone(p)
        elif stage == "in":
            life["stage"] = "pissed"
        return


def _remember_event(p: dict, camp: str, spec: dict) -> None:
    life, s, t = p["life"], _account(p), p["temperament"]
    stage = life["stage"]
    target = spec["id"]
    kind = spec["kind"]
    had_stripped = _has_any(p, spec.get("strip_signals") or [])
    if spec.get("gift"):
        _remember_quota_reset(p, camp)
        return
    if spec.get("join_only") and camp == "leaving":
        return
    if spec.get("strip_signals") and camp in ("leaving", "hell_no", "cut_usage"):
        _strip_ids(s, spec.get("strip_signals") or [], spec.get("strip_capabilities") or [])
    if camp == "leaving":
        _leave_from_camp(p, spec, had_stripped=had_stripped)
        return
    if kind == "break" and camp in ("wait_it_out", "we_were_blind", "dual_run"):
        _remember_outage(p, camp)
        return
    if camp == "hell_no":
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.18)
        if stage == "trying" and kind in ("tell", "price"):
            _become_gone(p)
            return
        if spec.get("strip_signals") and had_stripped and s.get("plan") not in ("business", "enterprise"):
            if stage == "trying" or (
                stage == "in" and (t["loyalty"] < 0.5 or t["price_sensitivity"] > 0.55)
            ):
                _become_gone(p)
                return
        if kind == "price" and not spec.get("join_only") and stage == "in" and (
            t["price_sensitivity"] > 0.6 or s.get("plan") == "developer"
        ):
            _become_gone(p)
            return
        if stage == "in" and life["sentiment"] < -0.45:
            life["stage"] = "pissed"
        return
    if camp == "cut_usage":
        life["usage"] = max(0.05, float(life.get("usage") or 0.4) - 0.15)
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.12)
        return
    if camp in ("rewrite", "pin_and_wait"):
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.08)
        return
    if camp == "dual_run":
        s["competitive_frame"] = "dual_run"
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.1)
        return
    if camp == "wait_it_out":
        life["sentiment"] = max(-1.0, life["sentiment"] - 0.05)
        return
    if camp == "pay_it":
        life["sentiment"] = min(1.0, life["sentiment"] + 0.04)
        _maybe_grow_arr(p, 0.65)
        return
    if camp in ("love_it", "thanks", "yes_leave_it") or (kind == "ship" and camp == "try_it"):
        life["sentiment"] = min(1.0, life["sentiment"] + 0.18)
        graduate = camp != "try_it" or not spec.get("join_only")
        if graduate and life["stage"] == "trying":
            life["stage"] = "in"
            life["usage"] = min(1.0, float(life.get("usage") or 0.3) + 0.15)
        elif graduate and life["stage"] == "pissed":
            life["stage"] = "in"
            life["sentiment"] = min(0.5, life["sentiment"] + 0.25)
        elif camp == "try_it":
            life["usage"] = min(1.0, float(life.get("usage") or 0.3) + 0.08)
        caps = s["using"]["capabilities"]
        if kind == "ship" and target not in caps:
            caps.append(target)
        if camp in ("love_it", "yes_leave_it"):
            _maybe_grow_arr(p, 0.5)
        elif camp == "try_it":
            _maybe_grow_arr(p, 0.2)
        return


def _remember_quota_reset(p: dict, camp: str) -> None:
    """CS gave usage back for free. They send more. A slice who left over a bill come back."""
    life, s = p["life"], _account(p)
    s["quota_posture"] = "headroom"
    usage = float(life.get("usage") or 0.3)
    if camp == "love_it":
        life["sentiment"] = min(1.0, life["sentiment"] + 0.35)
        if life["stage"] == "gone":
            life["stage"] = "in"
            life["usage"] = min(1.0, max(0.4, usage + 0.28))
        else:
            life["usage"] = min(1.0, usage + 0.28)
            if life["stage"] in ("pissed", "trying"):
                life["stage"] = "in"
        _maybe_grow_arr(p, 0.25)
        return
    if camp == "try_it":
        life["sentiment"] = min(1.0, life["sentiment"] + 0.2)
        life["usage"] = min(1.0, usage + 0.18)
        if life["stage"] == "pissed":
            life["stage"] = "in"
        return
    if camp == "later":
        life["sentiment"] = min(1.0, life["sentiment"] + 0.08)
        life["usage"] = min(1.0, usage + 0.08)
        return
    if camp == "not_me":
        life["sentiment"] = min(1.0, life["sentiment"] + 0.04)


def _strip_ids(s: dict, signals: list[str], caps: list[str]) -> None:
    using = s.get("using") or {}
    if signals:
        have = using.get("signals") or []
        using["signals"] = [x for x in have if x not in signals]
    if caps:
        have_c = using.get("capabilities") or []
        using["capabilities"] = [x for x in have_c if x not in caps]
    s["using"] = using


def _apply_life_impact(
    people: list[dict],
    spec: dict,
    before_life: dict[str, str],
    before_tally: dict,
    before_sent: dict[str, float],
) -> None:
    impact = spec.get("impact") or {}
    living0 = [p for p in people if before_life.get(p["id"]) != "gone"]
    ln = len(living0) or 1
    life_b = impact.get("life") or {}
    if life_b:
        pissed0 = sum(1 for p in people if before_life.get(p["id"]) == "pissed")
        gone0 = sum(1 for p in people if before_life.get(p["id"]) == "gone")
        pissed1 = sum(1 for p in people if p["life"]["stage"] == "pissed")
        gone1 = sum(1 for p in people if p["life"]["stage"] == "gone")
        pissed_pct = 100.0 * (pissed1 - pissed0) / ln
        gone_pct = 100.0 * (gone1 - gone0) / ln
        pband = life_b.get("pissed_delta_pct") or {}
        gband = life_b.get("gone_delta_pct") or {}
        # Only nudge if wildly outside. Prefer original remember physics.
        if gband and gone_pct > float(gband.get("max", 100)) + 0.5:
            extra = int(gone1 - gone0 - (float(gband["max"]) / 100.0) * ln)
            freshly = [
                p
                for p in people
                if before_life.get(p["id"]) != "gone" and p["life"]["stage"] == "gone"
            ]
            for p in freshly[: max(0, extra)]:
                p["life"]["stage"] = "pissed"
                p["life"]["usage"] = max(0.2, float(p["life"].get("usage") or 0.2))
        if pband:
            pass  # remember already moved life; do not double-apply
    sent_b = (impact.get("sentiment") or {}).get("delta") or {}
    if sent_b:
        lo = float(sent_b.get("min", -1))
        hi = float(sent_b.get("max", 1))
        for p in people:
            camp = p.get("_camp")
            if camp == "not_me":
                continue
            delta = float(p["life"].get("sentiment") or 0) - before_sent.get(p["id"], 0)
            if delta < lo:
                p["life"]["sentiment"] = max(-1.0, before_sent.get(p["id"], 0) + lo)
            elif delta > hi:
                p["life"]["sentiment"] = min(1.0, before_sent.get(p["id"], 0) + hi)


def to_group_floor(people: list[dict], by: str = "stage") -> tuple[dict, dict]:
    camps, labels, _title = GROUPS.get(by, GROUPS["stage"])
    for p in people:
        camp = group_value(p, by)
        if camp not in camps:
            camp = next(iter(camps))
        p["_camp"] = camp
        p["_x"], p["_y"] = place_stable(camps, camp, p["id"])
    return camps, labels


def to_life_floor(people: list[dict]) -> None:
    to_group_floor(people, "stage")


def jump(people: list[dict], *, days: int = 30, seed: int = 1, relayout: bool = True, sour: bool = True) -> dict:
    from swarm.pack import current_pack

    rng = Random(seed + days + len(people))
    months = max(1, round(days / 30))
    changed = Counter()
    join_id = current_pack().join_on_jump
    for p in people:
        s, life, t = _account(p), p["life"], p["temperament"]
        before = life["stage"]
        s["tenure_months"] = int(s["tenure_months"]) + months
        if s.get("renewal_in_days") is not None:
            s["renewal_in_days"] = max(0, int(s["renewal_in_days"]) - days)
        r = rng.random()
        stage = life["stage"]
        if stage == "trying" and s["tenure_months"] >= 2 and r < 0.32 + t["change_appetite"] * 0.2:
            life["stage"] = "in"
            life["usage"] = min(1.0, life["usage"] + 0.2)
            life["sentiment"] = min(1.0, life["sentiment"] + 0.1)
        elif sour and stage == "pissed":
            if t["price_sensitivity"] > 0.6 and t["loyalty"] < 0.45 and r < 0.22:
                life["stage"] = "gone"
                life["usage"] = 0.0
            elif r < 0.28:
                life["stage"] = "in"
                life["sentiment"] = min(0.4, life["sentiment"] + 0.25)
        elif stage == "in":
            if sour and s["quota_posture"] == "spiked_recently" and t["price_sensitivity"] > 0.55 and r < 0.14:
                life["stage"] = "pissed"
                life["sentiment"] = max(-1.0, life["sentiment"] - 0.3)
            elif t["change_appetite"] > 0.65 and r < 0.08:
                caps = s["using"]["capabilities"]
                if join_id and join_id not in caps and s["plan"] != "developer":
                    caps.append(join_id)
        if life["stage"] == "in" and before == "trying" and s.get("plan") == "developer" and rng.random() < 0.32:
            s["plan"] = "team"
            s["arr_band"] = "1k"
            if s.get("renewal_in_days") is None:
                s["renewal_in_days"] = 365
        elif life["stage"] == "in" and before == "in" and t["loyalty"] > 0.55 and rng.random() < 0.06:
            _grow_arr(p)
        if life["stage"] != before:
            changed[f"{before}->{life['stage']}"] += 1
    if relayout:
        to_life_floor(people)
    return {"days": days, "transitions": dict(changed)}
