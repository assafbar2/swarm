"""Every control the floor had before the HUD keeps a home in the HUD.

CONTROLS is the old control → new home table. Each row names the element (or the
markup the script renders) and the HUD region it must live in. A region is either
always on screen or one labeled click away (a menu, a panel tab, or the person card).
"""

from html.parser import HTMLParser
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "swarm" / "static" / "index.html").read_text()

# region id → how you get there. None = always on screen.
REGIONS = {
    "hud-top": None,
    "views": None,
    "deck": None,
    "legend": None,
    "side": None,
    "pane-brief": "Brief tab",
    "pane-room": "Room tab",
    "job-menu": "Playing chip",
    "clock": "Time menu",
    "more": "More menu",
    "census": "More → Who's here",
    "card": "click a person or a champion",
    "c": "the floor itself",
}

# (old control, where it lives in the HUD, element id or None, region, rendered markup or None)
CONTROLS = [
    ("Job dropdown", "Playing chip (top left) → job list", "btn-job", "hud-top", None),
    ("Job list (all jobs, product, eng…)", "Playing chip → job list", "job-menu", "job-menu", 'role="menuitem" data-hat='),
    ("Move dropdown (Pick a move)", "Move cards in the deck (bottom)", "deck-cards", "deck", 'class="mcard" role="option"'),
    ("Move hint on hover", "Card hover tip; the picked card opens with its hint", "move-tip", None, None),
    ("More moves than fit", "“More moves →” at the end of the card row", "deck-more", "deck", None),
    ("Typed activity (Or type a new activity)", "“+ new move” card in the deck", "invent-in", "deck", None),
    ("Go", "Big round GO (bottom right of the deck)", "btn-go", "deck", None),
    ("Rehearsal checkbox", "“Try it” button next to GO", "btn-try", "deck", None),
    ("Hide the picked card's details", "“Hide details” above Try it", "deck-fold", "deck", None),
    ("Time menu (clock icon + Time)", "“Time ▾” next to the month line", "btn-clock", "hud-top", None),
    ("Jump a month", "Time → Next month (also: click a month ahead on the line)", "btn-jump", "clock", None),
    ("Month text click → month 24", "Time → Skip to month 24", "btn-end", "clock", None),
    ("Month / day text", "Scoreboard: “Month N / 24” and the month line", "day", "hud-top", None),
    ("Month line (new)", "Scoreboard month line with save flags", "timeline", "hud-top", None),
    ("Save now", "Time → Save now (shows as a flag on the line)", "btn-copy", "clock", None),
    ("Pick a save (restore list)", "Time → Saved moments (also: click a flag)", "restore", "clock", None),
    ("Rewind", "Time → Rewind", "btn-restore", "clock", None),
    ("Clear saves", "Time → Clear saves", "btn-clear-copies", "clock", None),
    ("Start over", "More → Start over", "btn-reset", "more", None),
    ("Setup", "More → Setup", "btn-setup", "more", None),
    ("Color dropdown", "More → Color marks", "color", "more", None),
    ("Who's here (census button, hover/click)", "More → Who's here opens the census panel", "btn-census", "more", None),
    ("Census panel", "Census panel with a Close button", "census-close", "census", None),
    ("Keyboard shortcuts (undocumented)", "More → Keyboard shortcuts", "btn-keys", "more", None),
    ("Today button", "Today tab on the floor", "btn-life", "views", None),
    ("Last move reaction (was the floor after Go)", "Reaction tab on the floor", "btn-reaction", "views", None),
    ("Group: what they pay for", "Plan tab", None, "views", 'data-group="plan"'),
    ("Group: where they are", "Region tab", None, "views", 'data-group="geo"'),
    ("Group: who buys / company size / age", "“Other groups” picker after the tabs", "group-more", "views", None),
    ("Scoreboard (builders, ARR)", "Scoreboard, top right", "tally", "hud-top", None),
    ("Legend and posture key", "Strip above the deck", "legend", None, "posture-key"),
    ("You're on … / trends / notes", "Brief tab: Where you are", "here", "pane-brief", None),
    ("Trends line", "Brief tab", "trends", "pane-brief", None),
    ("Month 24 banner", "Brief tab", "over", "pane-brief", None),
    ("Job context line", "Brief tab", "brief", "pane-brief", None),
    ("Operator input", "Brief tab: Ask about the numbers", "desk-in", "pane-brief", None),
    ("Operator Ask", "Brief tab", "desk-go", "pane-brief", None),
    ("Operator chips", "Brief tab, under the Operator", "desk-hints", "pane-brief", 'class="hint-q"'),
    ("Operator answer", "Brief tab", "desk-out", "pane-brief", None),
    ("Ask Vin input", "Room tab", "ask-in", "pane-room", None),
    ("Ask Vin button", "Room tab", "ask-go", "pane-room", None),
    ("Door-sign click scopes Ask Vin", "Room tab: “Ask [the whole room ▾]” (door-sign click still works)", "ask-scope", "pane-room", None),
    ("Ask Vin thread", "Room tab", "ask-thread", "pane-room", None),
    ("The champions (tweets, Learn more)", "Room tab", "quotes", "pane-room", '<span class="do">Learn more</span>'),
    ("Champions info (i)", "Room tab header tooltip", "room-hd", "pane-room", None),
    ("Person card", "Room tab (the panel switches to Room)", "card", "pane-room", None),
    ("Talk", "Person card", None, "card", 'id="talk-go"'),
    ("learn more", "Person card", None, "card", "<summary>learn more</summary>"),
    ("Put them back", "Person card", None, "card", 'id="card-fold"'),
    ("Click a figure to talk", "Floor (hover says “Click to talk to them”)", "c", None, "Click to talk to them."),
    ("Key note (.env)", "Room tab", "key-note", "pane-room", None),
    ("Keys 2 then 4 → month 24", "Still works; listed in More → Keyboard shortcuts", "keys", "more", "<kbd>2</kbd> then <kbd>4</kbd>"),
    ("Control+R / Option+R: line up by color", "Still works; listed in shortcuts and on Color marks", "keys", "more", "<kbd>Control+R</kbd>"),
    ("Space: skip the hand", "Still works; listed in shortcuts", "keys", "more", "<kbd>Space</kbd>"),
    ("Esc: skip the animation, put the person back", "Still works (also closes menus and folds the deck); listed", "keys", "more", "<kbd>Esc</kbd>"),
    ("Click the floor during the hand: skip", "Still works; listed in shortcuts", "keys", "more", "<dt>Click the floor</dt>"),
    ("Enter in a text box", "Still works; listed in shortcuts", "keys", "more", "<kbd>Enter</kbd>"),
    ("Hover a figure, a tweet, a door sign", "Unchanged tips", "hover-tip", None, None),
    ("Stop waiting (overlay)", "Unchanged: click the overlay", "wait", None, None),
    ("Cold open (click for ta da)", "Unchanged", "cold", None, None),
]

# Keys the script listens for → the words in More → Keyboard shortcuts.
SHORTCUTS = [
    ('clockBuf.endsWith("24")', "<kbd>2</kbd> then <kbd>4</kbd>"),
    ('e.key === "r"', "<kbd>Control+R</kbd>"),
    ('e.key === " "', "<kbd>Space</kbd>"),
    ('e.key === "Escape"', "<kbd>Esc</kbd>"),
    ('e.key === "Enter"', "<kbd>Enter</kbd>"),
    ("if (skipAnim()) return;", "<dt>Click the floor</dt>"),
]


class Tree(HTMLParser):
    VOID = {"meta", "link", "input", "br", "img", "hr", "source", "wbr", "col", "area", "base", "embed", "param", "track"}

    def __init__(self):
        super().__init__()
        self.stack: list[dict] = []
        self.nodes: dict[str, dict] = {}
        self.buttons: list[dict] = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.in_script = True
        if self.in_script:
            return
        a = dict(attrs)
        node = {"tag": tag, "attrs": a, "parents": [n["attrs"].get("id") for n in self.stack if n["attrs"].get("id")], "text": ""}
        if a.get("id"):
            self.nodes[a["id"]] = node
        if tag == "button":
            self.buttons.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False
            return
        if self.in_script or tag in self.VOID:
            return
        while self.stack:
            if self.stack.pop()["tag"] == tag:
                break

    def handle_data(self, data):
        if self.in_script:
            return
        for n in self.stack:
            n["text"] += data


def _tree() -> Tree:
    t = Tree()
    t.feed(HTML)
    return t


def _script() -> str:
    return "\n".join(re.findall(r"<script>([\s\S]*?)</script>", HTML))


def test_every_old_control_has_a_home_in_the_hud():
    tree = _tree()
    script = _script()
    missing = []
    for old, home, el, region, rendered in CONTROLS:
        if region is not None:
            assert region in REGIONS, f"{old}: unknown region {region}"
        if el is not None:
            node = tree.nodes.get(el)
            if node is None:
                missing.append(f"{old} → #{el} is gone")
                continue
            if region is not None and region != el and region not in node["parents"]:
                if not (region == "card" and el == "card"):
                    missing.append(f"{old} → #{el} is not inside #{region} ({home})")
        elif region not in ("card",) and rendered and rendered not in HTML:
            missing.append(f"{old} → nothing renders {rendered!r}")
        if rendered and rendered not in HTML:
            missing.append(f"{old} → {rendered!r} is not in the page")
    for region in REGIONS:
        if region not in tree.nodes:
            missing.append(f"region #{region} is gone")
    assert not missing, "\n".join(missing)
    assert "function showFullCard" in script and 'showPane("room")' in script


def test_tucked_regions_are_one_labeled_click_away():
    tree = _tree()
    for menu in ("job-menu", "clock", "more"):
        wrap_id = tree.nodes[menu]["parents"][-1]
        wrap = tree.nodes[wrap_id]
        assert "menu-wrap" in wrap["attrs"].get("class", ""), menu
        toggles = [b for b in tree.buttons if wrap_id in b["parents"] and menu not in b["parents"]]
        assert toggles, f"#{menu} has no toggle"
        words = re.sub(r"[▾\s]+", " ", toggles[0]["text"]).strip()
        assert re.search(r"[A-Za-z]{3,}", words), f"#{menu} opens from an unlabeled button: {words!r}"
    assert "Time" in tree.nodes["btn-clock"]["text"]
    assert "More" in tree.nodes["btn-more"]["text"]
    assert "Playing" in tree.nodes["btn-job"]["text"]
    for tab, label in (("tab-brief", "Brief"), ("tab-room", "Room")):
        assert label in tree.nodes[tab]["text"]
    assert "Who's here" in tree.nodes["btn-census"]["text"]
    assert "Close" in tree.nodes["census-close"]["text"]


def test_no_action_hides_behind_an_unlabeled_icon():
    tree = _tree()
    bare = []
    for b in tree.buttons:
        text = re.sub(r"[\s▾→×·]+", " ", b["text"]).strip()
        if not re.search(r"[A-Za-z]{2,}", text):
            bare.append(b["attrs"].get("id") or b["attrs"])
    assert not bare, f"buttons without words: {bare}"


def test_every_shortcut_is_written_down():
    script = _script()
    keys = HTML[HTML.index('<dl id="keys"'):HTML.index("</dl>")]
    for handler, words in SHORTCUTS:
        assert handler in script, handler
        assert words in keys, words


def test_the_hud_drops_the_old_rows():
    assert 'id="chrome"' not in HTML
    assert 'id="rehearsal"' not in HTML
    assert "Uncheck rehearsal" not in HTML
    assert 'document.getElementById("day").onclick' not in HTML
    assert "Try it" in HTML and "GO<small>for real</small>" in HTML
    assert "Next month" in HTML and ">More<" in HTML


def control_table() -> str:
    rows = ["| Old control | Where it lives in the HUD |", "| --- | --- |"]
    rows += [f"| {old} | {home} |" for old, home, *_ in CONTROLS]
    return "\n".join(rows)
