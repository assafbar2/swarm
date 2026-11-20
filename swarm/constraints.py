from __future__ import annotations


def reject_reason(p: dict) -> str | None:
    h = p["human"]
    s = p.get("account") or {}
    life = p["life"]
    age, seat, shop, seniority, education = (
        h["age"],
        h["seat"],
        h["shop"],
        h["seniority"],
        h["education"],
    )
    if age == 23 and seat == "boss":
        return "23-boss"
    if age == 23 and seniority == "staff":
        return "23-staff"
    if age == 55 and seniority == "junior" and education == "bootcamp":
        return "55-junior-bootcamp"
    if seat == "founder" and seniority == "junior":
        return "founder-junior"
    if life["stage"] == "trying" and s.get("tenure_months", 0) > 10:
        return "trying-old"
    if life["stage"] == "trying" and s.get("plan") == "enterprise":
        return "trying-enterprise"
    if s.get("deployment") == "self_hosted" and s.get("plan") == "developer":
        return "self-hosted-free"
    if life["stage"] == "gone" and not life["memory"]:
        return "gone-no-memory"
    using = s.get("using") or {}
    extra = _pack_rejects()
    for rule in extra:
        if _pack_reject_matches(p, h, s, using, rule):
            return str(rule.get("id") or "pack-reject")
    return None


def _pack_rejects() -> list[dict]:
    try:
        from swarm.pack import current_pack

        raw = current_pack().constraints or {}
        return list(raw.get("rejects") or [])
    except Exception:
        return []


def _pack_reject_matches(p: dict, h: dict, s: dict, using: dict, rule: dict) -> bool:
    when = rule.get("when") or rule
    caps = using.get("capabilities") or []
    signals = using.get("signals") or []
    if "using" in when and when["using"] not in caps and when["using"] not in signals:
        return False
    if "using_signal" in when and when["using_signal"] not in signals:
        return False
    if "shop" in when and h.get("shop") != when["shop"]:
        return False
    if "geo" in when and h.get("geo") != when["geo"]:
        return False
    if "tenure_lt" in when and int(s.get("tenure_months") or 0) >= int(when["tenure_lt"]):
        return False
    known = {"id", "using", "using_signal", "shop", "geo", "tenure_lt", "when"}
    return True
