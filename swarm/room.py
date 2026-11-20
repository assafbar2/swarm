from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone

LINES = {
    "yes_leave_it": [
        "Leave it on. I want the PR.",
        "If it saves me a Friday, yes.",
        "Ship it. I'll revert if it's dumb.",
    ],
    "yes_but_manual": [
        "Fine if I click it. Not auto.",
        "I want the draft. I don't want it in main.",
        "Manual only. This is still my repo.",
    ],
    "hell_no": [
        "Not in my repo.",
        "Who turned this on.",
        "I review code. It doesn't open PRs.",
        "Process exists for a reason.",
    ],
    "not_me": [
        "I don't use Autofix.",
        "Not my stack.",
        "I just wanted errors.",
        "Self-hosted. We were up.",
        "We left. Not my outage.",
    ],
    "leaving": [
        "I'm done.",
        "This is how we leave.",
        "We'll look at a rival vendor.",
    ],
    "wait_it_out": [
        "Status page says 90 minutes. I'm waiting.",
        "It'll come back. It always does.",
        "Don't tweet. Just wait.",
    ],
    "we_were_blind": [
        "Prod is on fire and I can't see it.",
        "Ninety minutes with no issues. That's the issue.",
        "We flew blind the whole morning.",
    ],
    "dual_run": [
        "This is why we still pay a backup vendor.",
        "Dual-run exists for mornings like this.",
        "SaaS is dark. The other one isn't.",
    ],
    "trying": ["Still figuring it out.", "It's on. I haven't opened it much."],
    "in": ["This is how we debug.", "Don't break the SDK."],
    "pissed": ["The bill. The noise. Pick one.", "Fix the quota email."],
    "gone": ["We left.", "Not my problem anymore."],
    "pay_it": [
        "Raise the limit. Don't make me think.",
        "Fine. It's cheaper than an incident.",
        "We'll pay. Stop emailing like that.",
    ],
    "cut_usage": [
        "I'll send less.",
        "Sampling goes up. Coverage goes down.",
        "We'll drop the noisy projects.",
    ],
    "pin_and_wait": [
        "Pinned. We'll move when we have to.",
        "Don't touch the SDK this quarter.",
        "It works on 1.x. Leave it.",
    ],
    "rewrite": [
        "I'll rewrite init. Don't do this again.",
        "Give me the new snippet. I'll do it once.",
        "CI is the assignment now.",
    ],
    "love_it": [
        "Yes. Leave it on.",
        "This is the one I wanted.",
        "Don't take it back.",
    ],
    "try_it": [
        "I'll try it on one repo.",
        "Ok. Don't make it default.",
        "Send the changelog.",
    ],
    "later": [
        "Not this quarter.",
        "Pinned. We'll look later.",
        "Cool. After the freeze.",
    ],
}

RESET_LINES = {
    "love_it": [
        "You wiped it. I'll send more. Thank you.",
        "Free headroom. Sampling goes back down.",
        "CS just gave us usage. We won't forget.",
    ],
    "try_it": [
        "Ok. I'll turn the sample rate back.",
        "Nice. Don't make me earn this twice.",
    ],
    "later": [
        "Noted. I'll remember who reset us.",
        "Cool. After the freeze I'll send more.",
    ],
    "not_me": [
        "I wasn't over. Still, thanks I guess.",
        "Wasn't my overage.",
    ],
    "leaving": [
        "A reset after we already left. Cute.",
        "Too late. We already cut.",
    ],
}

REPLAY_LINES = {
    "hell_no": [
        "You took session replay off my plan.",
        "Session replay was the product. Now it isn't.",
        "Gating session replay to Business is how you lose the free ones.",
    ],
    "cut_usage": [
        "We'll live without the video.",
        "I'll sample. No session replay.",
        "Errors stay. The tape goes.",
    ],
    "pay_it": [
        "Fine. I'll buy Business for session replay.",
        "If session replay is Business, we're Business.",
    ],
    "not_me": [
        "I never had session replay.",
        "Not my feature.",
        "Legal wouldn't let us turn it on anyway.",
    ],
    "leaving": [
        "You took the one thing I opened.",
        "Session replay was why I stayed. I'm gone.",
    ],
}


def _diversify(group: list[dict], n: int) -> list[dict]:
    by_geo: dict[str, list] = defaultdict(list)
    for p in sorted(group, key=lambda x: x["id"]):
        by_geo[p["human"]["geo"]].append(p)
    out: list[dict] = []
    geos = list(by_geo)
    i = 0
    while len(out) < n and geos:
        geo = geos[i % len(geos)]
        if by_geo[geo]:
            out.append(by_geo[geo].pop(0))
        else:
            geos.remove(geo)
            if not geos:
                break
            continue
        i += 1
    return out


def heat_of(p: dict) -> float:
    """Who will dunk. Loud + volume + pissed + drowning + leaving."""
    t, s, life = p["temperament"], p["account"], p["life"]
    h = float(t.get("loud") or 0) * 2.2 + float(life.get("usage") or 0)
    camp = p.get("_camp") or life.get("camp") or life["stage"]
    if life["stage"] == "pissed":
        h += 1.3
    if camp == "leaving":
        h += 1.8
    if life["stage"] == "gone":
        h += 0.35
    if s.get("quota_posture") == "spiked_recently":
        h += 1.15
    if s.get("alert_noise") == "drowning":
        h += 1.4
    elif s.get("alert_noise") == "moderate":
        h += 0.35
    if t.get("loyalty", 1) < 0.4:
        h += 0.4
    return h


def heat_why(p: dict) -> str:
    t, s, life = p["temperament"], p["account"], p["life"]
    bits = []
    if t.get("loud", 0) > 0.62:
        bits.append("loud")
    if float(life.get("usage") or 0) > 0.7:
        bits.append("high volume")
    if s.get("alert_noise") == "drowning":
        bits.append("drowning")
    if s.get("quota_posture") == "spiked_recently":
        bits.append("quota spiked")
    if life["stage"] == "pissed":
        bits.append("pissed")
    if (p.get("_camp") or "") == "leaving":
        bits.append("leaving")
    if t.get("loyalty", 1) < 0.4:
        bits.append("will churn-tweet")
    return " · ".join(bits) or "volume"


def template_line(p: dict) -> str:
    camp = p.get("_camp") or p["life"]["stage"]
    if p.get("_move") == "session.take" and camp in REPLAY_LINES:
        lines = REPLAY_LINES[camp]
    elif p.get("_move") == "quota.reset" and camp in RESET_LINES:
        lines = RESET_LINES[camp]
    else:
        lines = LINES.get(camp, ["…"])
    idx = int(p["id"], 16) % len(lines) if p["id"] else 0
    return lines[idx]


def room_talk(people: list[dict], *, per_camp: int = 10, max_n: int = 60, write_back: bool = True) -> list[dict]:
    """Highlight reel: Twitter assholes first, then a quieter sample.

    Templates first. If a model is on, batches rewrite every line from the card.
    """
    ranked = sorted(people, key=lambda p: (-heat_of(p), p["id"]))
    n = len(people)
    asshole_n = max(8, min(24, n // 12 or 8))
    assholes = ranked[:asshole_n]
    asshole_ids = {p["id"] for p in assholes}

    by_camp: dict[str, list] = defaultdict(list)
    for p in people:
        if p["id"] in asshole_ids:
            continue
        by_camp[p.get("_camp") or p["life"]["stage"]].append(p)
    rest: list[dict] = []
    for group in by_camp.values():
        rest.extend(_diversify(group, max(2, per_camp // 2)))
    rest = rest[: max(0, max_n - len(assholes))]

    picked = list(assholes) + rest
    by_id = {p["id"]: p for p in people}
    quotes = []
    for p in picked:
        if write_back:
            line = template_line(p)
            voice = "template"
        else:
            line = p.get("_quote") or p["life"].get("last_quote") or template_line(p)
            voice = p["life"].get("last_quote_voice") or "template"
        if write_back:
            p["_quote"] = line
            p["life"]["last_quote"] = line
            p["life"]["last_quote_voice"] = voice
        hot = p["id"] in asshole_ids
        quotes.append(
            {
                "id": p["id"],
                "name": p["display_name"],
                "camp": p.get("_camp") or p["life"]["stage"],
                "geo": p["human"]["geo"],
                "shop": p["human"]["shop"],
                "seat": p["human"]["seat"],
                "text": line,
                "asshole": hot,
                "heat": round(heat_of(p), 2),
                "why": heat_why(p) if hot else "",
                "voice": voice,
            }
        )
    if write_back:
        _paint_room(quotes, by_id)
        for q in quotes:
            person = by_id.get(q["id"])
            if person and q.get("text"):
                person["_quote"] = q["text"]
                person["life"]["last_quote"] = q["text"]
                person["life"]["last_quote_voice"] = q.get("voice") or "template"
    quotes.sort(key=lambda q: (not q["asshole"], -q["heat"]))
    return quotes[:max_n]


def _card_for_mouth(p: dict, q: dict) -> dict:
    h, s, t, life = p["human"], p["account"], p["temperament"], p["life"]
    return {
        "id": p["id"],
        "name": p["display_name"],
        "geo": h["geo"],
        "shop": h["shop"],
        "seat": h["seat"],
        "age": h["age"],
        "plan": s.get("plan"),
        "host": s.get("deployment"),
        "stack": (h.get("frameworks") or [""])[0],
        "stage": life["stage"],
        "camp": q.get("camp") or p.get("_camp") or life["stage"],
        "origin": (p.get("origin") or "")[:180],
        "loud": round(float(t.get("loud") or 0), 2),
        "loyalty": round(float(t.get("loyalty") or 0), 2),
        "price": round(float(t.get("price_sensitivity") or 0), 2),
        "change": round(float(t.get("change_appetite") or 0), 2),
        "quota": s.get("quota_posture"),
        "using": ((s.get("using") or {}).get("signals") or [])[:5],
        "why": q.get("why") or "",
        "move": p.get("_move") or "",
        "said": (p.get("_quote") or life.get("last_quote") or "")[:180],
    }


ROOM_SYS = """You write one-line tweets from customers after something just happened.
Play the card. One sentence. No hashtags, no emoji, no invented employer, city, stack, plan, or feature they don't have.
Return JSON only: [{"id":"...","text":"..."}] in the same order. No markdown."""


def _apply_paint(quotes: list[dict], painted: dict[str, str]) -> None:
    for q in quotes:
        text = (painted.get(q["id"]) or "").strip().strip('"').strip("'")
        if text:
            q["text"] = text[:240]
            q["voice"] = "model"


def _paint_cards(cards: list[dict], *, timeout: float = 22.0, max_tokens: int = 1400) -> dict[str, str]:
    from swarm import llm

    if not cards or not llm.available():
        return {}
    try:
        raw = llm.complete(ROOM_SYS, json.dumps(cards), timeout=timeout, max_tokens=max_tokens)
        items = llm.parse_json_list(raw)
    except Exception:
        return {}
    by_id: dict[str, str] = {}
    for i, item in enumerate(items):
        if isinstance(item, str):
            if i < len(cards):
                by_id[cards[i]["id"]] = item
            continue
        if isinstance(item, dict) and item.get("id") and item.get("text"):
            by_id[str(item["id"])] = str(item["text"])
    return by_id


def _paint_room(quotes: list[dict], people_by_id: dict) -> None:
    from swarm import llm

    if not quotes or not llm.available():
        return
    cards = []
    for q in quotes:
        p = people_by_id.get(q["id"])
        if p:
            cards.append(_card_for_mouth(p, q))
    if not cards:
        return
    # One short batch. A full rewrite of the room used to stall Go for minutes.
    painted = _paint_cards(cards[:12], timeout=8.0)
    _apply_paint(quotes, painted)


def _pick(p: dict, opts: list[str]) -> str:
    idx = int(p["id"], 16) % len(opts) if p.get("id") else 0
    return opts[idx]


def talk_reply(p: dict, message: str) -> str:
    """v1: play the card. No model. Same write-back a later LLM would use."""
    msg = (message or "").strip()
    if not msg:
        return p.get("_quote") or template_line(p)
    low = msg.lower()
    t, life, h, s = p["temperament"], p["life"], p["human"], p["account"]
    india_corp = h.get("geo") == "india" and h.get("shop") == "corporate"

    if any(w in low for w in ("autofix", "copilot", "pr")):
        if india_corp:
            return _pick(p, ["Not in my repo until legal says so.", "Who approved Autofix."])
        if t["change_appetite"] > 0.65:
            return _pick(p, ["Leave it on. I'll revert if it's dumb.", "If it saves Friday, yes."])
        return _pick(p, ["Fine if I click it. Not auto.", "I review code. It doesn't open PRs."])

    if any(w in low for w in ("price", "bill", "quota", "invoice", "pay", "logs")):
        if t["price_sensitivity"] > 0.6:
            return _pick(p, ["The bill is the product now.", "Fix the quota email."])
        if s.get("plan") in ("business", "enterprise"):
            return _pick(p, ["We'll pay. Stop the tone.", "Raise the limit. Don't make me think."])
        return _pick(p, ["I don't open the invoice unless someone pings me.", "I'll send less."])

    if any(w in low for w in ("down", "outage", "status", "blind")):
        if s.get("deployment") == "self_hosted":
            return _pick(p, ["Self-hosted. We were up.", "Not my outage."])
        if life["stage"] == "pissed":
            return _pick(p, ["Ninety minutes with no issues. That's the issue.", "This is how we leave."])
        return _pick(p, ["Status page says 90 minutes. I'm waiting.", "Don't tweet. Just wait."])

    if any(w in low for w in ("sdk", "python", "ci", "init", "break")):
        if "python" not in (s.get("platforms") or []) and h["frameworks"][0] not in (
            "django",
            "fastapi",
            "flask",
        ):
            return _pick(p, ["Not my stack.", "Not my SDK."])
        return _pick(p, ["CI is red.", "Pin it. Wait.", "I'll rewrite init. Don't do this again."])

    if any(w in low for w in ("replay", "session replay", "tape", "video")):
        signals = (s.get("using") or {}).get("signals") or []
        has = any(str(x).startswith("session.") for x in signals)
        if india_corp:
            return _pick(p, ["Legal never let us turn session replay on.", "PII. We don't record sessions."])
        if s.get("plan") in ("business", "enterprise"):
            return _pick(p, ["We still have it.", "That's a free-plan problem."])
        if has or s.get("plan") == "developer":
            return _pick(p, ["You took session replay off my plan.", "I'll live without the video. Don't take errors."])
        return _pick(p, ["I never had session replay.", "Not my feature."])

    if any(w in low for w in ("leave", "churn", "competitor", "rival", "gone", "cancel")):
        if life["stage"] == "gone":
            return _pick(p, ["We left.", "Not my problem anymore."])
        if t["loyalty"] < 0.4:
            return _pick(p, ["We'll look at a rival vendor.", "This is how we leave."])
        return _pick(p, ["Not yet. Don't make me say yet.", "Don't break the SDK."])

    if any(w in low for w in ("why", "origin", "start", "install")):
        return p.get("origin") or template_line(p)

    return template_line(p)


def _question_stub(message: str) -> str:
    stub = (message or "").strip().rstrip("?").strip()
    if len(stub) > 52:
        stub = stub[:49] + "…"
    return stub


def ask_reply(p: dict, message: str) -> str:
    """Room fallback: answer THIS question in character. Spread. Sometimes funny."""
    msg = (message or "").strip()
    if not msg:
        return template_line(p)
    h, s, t, life = p["human"], p["account"], p["temperament"], p["life"]
    camp = p.get("_camp") or life["stage"]
    stage = life["stage"]
    seat = h.get("seat") or "coder"
    frame = (h.get("frameworks") or ["code"])[0]
    stub = _question_stub(msg)
    low = msg.lower()
    india_corp = h.get("geo") == "india" and h.get("shop") == "corporate"
    loud = float(t.get("loud") or 0) > 0.62

    if any(w in low for w in ("replay", "session replay", "tape")):
        has = any(str(x).startswith("session.") for x in (s.get("using") or {}).get("signals") or [])
        if india_corp:
            return _pick(p, [
                f"{stub}? Legal never let us turn session replay on.",
                "PII. We don't record sessions. Ask someone else.",
            ])
        if s.get("plan") in ("business", "enterprise"):
            return _pick(p, [
                f"We still have session replay. {stub} is a free-plan problem.",
                f"{stub}? I'm on {s.get('plan')}. Not sweating it.",
            ])
        if has or s.get("plan") == "developer":
            return _pick(p, [
                f"{stub}? You already took the tape. Cute.",
                "Give session replay back and then ask.",
            ])
        return _pick(p, [f"I never had session replay. {stub} isn't me.", "Not my feature."])

    if stage == "gone":
        return _pick(p, [
            f"We left. {stub}? Ask someone who still has a login.",
            f"{stub} — not my circus. I uninstalled.",
            "Cute question for a company we don't pay.",
        ])
    if stage == "pissed" or camp in ("leaving", "hell_no", "we_were_blind"):
        return _pick(p, [
            f"{stub}? After that bill? Hard no.",
            f"I'm pissed. {stub} is not the apology.",
            f"Fix the quota email. Then we can talk about {stub.lower()}.",
        ])
    if india_corp:
        return _pick(p, [
            f"{stub}? Legal first. Then maybe.",
            f"India corporate. {stub} waits on a ticket.",
        ])
    if seat == "founder":
        return _pick(p, [
            f"I write the check. {stub}? Only if it ships this week.",
            f"{stub} — if it saves a Friday, yes.",
        ])
    if loud:
        return _pick(p, [
            f"{stub}? Loud take: do it or don't. Don't workshop it.",
            f"Hot take: {stub.lower()} is the whole product. Act like it.",
        ])
    if camp in ("love_it", "yes_leave_it", "pay_it", "in"):
        return _pick(p, [
            f"Yes. {stub}. I'm the {frame} one who actually wanted this.",
            f"{stub}? Leave it on. Don't take it back.",
        ])
    if camp in ("not_me", "later"):
        return _pick(p, [
            f"Not me. {stub} is someone else's Slack.",
            f"{stub}? Later. After the freeze.",
        ])
    return _pick(p, [
        f"{stub}? {template_line(p)}",
        f"I'm {stage} on {s.get('plan')}. {stub} — that's my answer.",
    ])


TALK_SYS = """You are this customer, texting. Play the card. Short. One to three sentences.
Do not invent an employer, city, stack, plan, feature, or memory that is not on the card.
If they ask about something that isn't you, say so. Stay in character.
Reply with only the customer's words. No markdown, no hashtags, no lists, no labels, no 'Format'."""


def _talk_system(p: dict) -> str:
    from swarm.flavor import compile_voice

    h, s, t, life = p["human"], p["account"], p["temperament"], p["life"]
    mem = []
    for m in (life.get("memory") or [])[-5:]:
        mem.append(
            {
                "kind": m.get("kind"),
                "target": m.get("target"),
                "camp": m.get("camp"),
                "you": (m.get("user") or "")[:120],
                "said": (m.get("quote") or "")[:160],
            }
        )
    card = {
        "name": p["display_name"],
        "geo": h["geo"],
        "shop": h["shop"],
        "seat": h["seat"],
        "age": h["age"],
        "seniority": h.get("seniority"),
        "stack": h.get("frameworks"),
        "plan": s.get("plan"),
        "host": s.get("deployment"),
        "stage": life["stage"],
        "quota": s.get("quota_posture"),
        "using": s.get("using"),
        "temperament": {
            "loud": round(float(t.get("loud") or 0), 2),
            "loyalty": round(float(t.get("loyalty") or 0), 2),
            "price": round(float(t.get("price_sensitivity") or 0), 2),
            "change": round(float(t.get("change_appetite") or 0), 2),
        },
        "origin": p.get("origin") or "",
        "last_line": p.get("_quote") or life.get("last_quote") or "",
        "memory": mem,
    }
    return (
        TALK_SYS
        + "\n\n"
        + compile_voice(p)
        + "\n\nCard (this is who you are — do not leave it):\n"
        + json.dumps(card)
    )


def _mouth_ok(text: str) -> bool:
    """Reject cut-off or markdown model lines. Templates stay the floor."""
    t = (text or "").strip()
    if len(t) < 8 or t[-1] not in ".!?":
        return False
    if any(tok in t for tok in ("**", "```", "# ", "*   ", "Format:", "\n- ")):
        return False
    return True


def speak(p: dict, message: str) -> tuple[str, str]:
    """Talk as this person. Model if a key is on; else the template. Always play the card."""
    from swarm import llm

    fallback = talk_reply(p, message)
    if not llm.available():
        return fallback, "template"
    user = (message or "").strip() or "What do you think."
    try:
        text = llm.complete(_talk_system(p), user, timeout=15.0, max_tokens=180)
    except Exception:
        return fallback, "template"
    text = text.strip().strip('"').strip("'")
    if not _mouth_ok(text):
        return fallback, "template"
    return text[:600], "model"


ASK_SYS = """The operator asked a question. Each person answers THAT question as themselves from their card.
Different people, different takes — do not clone one line. Spread the room.
One or two sentences. Dry humor is welcome when it fits the card (loud, pissed, founder, gone).
Stay relevant to the question. If it isn't them, say so in character.
Do not invent an employer, city, stack, plan, or a feature they don't have.
No hashtags, no emoji, no markdown.
Return JSON only: [{"id":"...","text":"..."}] in the same order."""


def ask_cast(people: list[dict], *, camp: str | None = None, max_n: int = 10) -> list[dict]:
    """A small room, not 2,000 tabs. One camp, or a heat-stratified mix."""
    if camp:
        group = [p for p in people if (p.get("_camp") or p["life"]["stage"]) == camp]
        group.sort(key=lambda p: (-heat_of(p), p["id"]))
        return group[:max_n]
    by_camp: dict[str, list] = defaultdict(list)
    for p in people:
        by_camp[p.get("_camp") or p["life"]["stage"]].append(p)
    out: list[dict] = []
    seen = set()
    for group in by_camp.values():
        group.sort(key=lambda p: (-heat_of(p), p["id"]))
        if group:
            out.append(group[0])
            seen.add(group[0]["id"])
    for p in sorted(people, key=lambda x: (-heat_of(x), x["id"])):
        if p["id"] in seen:
            continue
        out.append(p)
        seen.add(p["id"])
        if len(out) >= max_n:
            break
    return out[:max_n]


def ask_the_room(
    people: list[dict],
    message: str,
    *,
    camp: str | None = None,
    title: str = "",
    labels: dict | None = None,
) -> tuple[list[dict], str]:
    """Operator asks the people on this floor. One batched call. They play the card."""
    from swarm import llm

    picked = ask_cast(people, camp=camp)
    if not picked:
        return [], "template"
    if not llm.available():
        return [], llm.off_reason() or "missing key"
    cards = [_card_for_mouth(p, {"camp": p.get("_camp") or p["life"]["stage"]}) for p in picked]
    painted: dict[str, str] = {}
    source = "template"
    payload = {
        "question": message,
        "instruction": "Answer this question. Different people, different takes. Funny is ok if it fits.",
        "after": title,
        "camp": (labels or {}).get(camp, camp) if camp else "the room",
        "people": cards,
    }
    if llm.available():
        try:
            raw = llm.complete(
                ASK_SYS, json.dumps(payload), timeout=25.0, max_tokens=1400, temperature=0.85
            )
            items = llm.parse_json_list(raw)
            for i, item in enumerate(items):
                if isinstance(item, str) and i < len(cards):
                    painted[cards[i]["id"]] = item
                elif isinstance(item, dict) and item.get("id") and item.get("text"):
                    painted[str(item["id"])] = str(item["text"])
            missed = [c for c in cards if c["id"] not in painted]
            if missed:
                retry = dict(payload)
                retry["people"] = missed
                raw = llm.complete(
                    ASK_SYS, json.dumps(retry), timeout=20.0, max_tokens=900, temperature=0.85
                )
                for i, item in enumerate(llm.parse_json_list(raw)):
                    if isinstance(item, str) and i < len(missed):
                        painted[missed[i]["id"]] = item
                    elif isinstance(item, dict) and item.get("id") and item.get("text"):
                        painted[str(item["id"])] = str(item["text"])
            if painted:
                source = "model"
        except Exception:
            painted = {}
            source = "template"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    replies = []
    for p in picked:
        text = (painted.get(p["id"]) or "").strip().strip('"').strip("'")
        if text:
            voice = "model"
        elif source == "model":
            continue
        else:
            text = ask_reply(p, message)
            voice = "template"
        text = text[:240]
        p["life"].setdefault("memory", []).append(
            {
                "at": now,
                "kind": "ask",
                "target": camp,
                "remember": True,
                "camp": p.get("_camp") or p["life"]["stage"],
                "quote": text,
                "user": message,
                "voice": voice,
            }
        )
        replies.append(
            {
                "id": p["id"],
                "name": p["display_name"],
                "camp": p.get("_camp") or p["life"]["stage"],
                "geo": p["human"]["geo"],
                "shop": p["human"]["shop"],
                "seat": p["human"]["seat"],
                "text": text,
                "asshole": False,
                "heat": round(heat_of(p), 2),
                "why": "",
                "voice": voice,
            }
        )
    return replies, ("model" if any(r["voice"] == "model" for r in replies) else "template")
