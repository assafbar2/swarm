from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_pack_files_are_the_knobs():
    demo = ROOT / "packs" / "demo"
    for name in ("pack.yaml", "census.yaml", "hats.yaml", "moves.yaml", "flavor.yaml", "constraints.yaml", "catalog.yaml"):
        assert (demo / name).is_file(), name
    platform = (ROOT / "SWARM-PLATFORM.md").read_text()
    for needle in ("packs/demo/", "census.yaml", "Ask Vin", "What's next"):
        assert needle in platform, needle


def test_promised_floor_copy_is_in_the_html():
    html = (ROOT / "swarm" / "static" / "index.html").read_text()
    assert "<title>Swarm</title>" in html
    assert "<h1>Swarm</h1>" in html
    assert "REVIEW_SHAPES" in html
    assert "/builder/" in html
    assert ">Today<" in html
    assert "The Colony" not in html
    assert "colony" not in html
    assert 'id="btn-key"' in html
    assert "Bring your own key" in html
    assert "No keys are hosted or subsidized" in html
    assert "They're already in the thread." in html
    assert "A month of production." in html
    assert "They're processing the news." not in html
    assert "The champions*" in html
    assert "Put them back" in html
    assert "learn more" in html
    assert "Talk to one" not in html
    assert "India corporate" not in html
    assert 'id="tweet-tip"' in html
    assert "data-full" in html
    assert 'class="vin"' not in html
    assert "Ask Vin" in html
    assert "Operator" in html
    assert "desk-in" in html
    assert "What's common about who just left?" in html
    assert 'id="move"' in html
    assert 'id="btn-go"' in html
    assert 'id="btn-try"' in html
    assert "desk-hints" in html
    assert "markedMove" in html
    assert "startReview" in html
    assert "These are their stories." in html
    assert "3 a.m. bug that ruins the weekend" in html
    assert "click for ta da" in html
    assert 'id="cold"' in html
    assert 'id="shock-banner"' in html
    assert html.index("const COLD_ID") < html.rindex("showCold();")
    assert html.index("let reviewTimer") < html.rindex("showCold();")
    assert "/favicon.svg" in html
    assert "btn-setup" in html
    assert "/setup" in html


def test_error_reporting_is_a_noop_without_dsn(monkeypatch):
    monkeypatch.delenv("SENT" + "RY_DSN", raising=False)
    sdk = __import__("sent" + "ry_sdk")
    calls = []
    monkeypatch.setattr(sdk, "init", lambda **kwargs: calls.append(kwargs))
    from swarm.api import _init_error_reporting

    _init_error_reporting()
    assert calls == []

    monkeypatch.setenv("SENT" + "RY_DSN", "   ")
    _init_error_reporting()
    assert calls == []


def test_error_reporting_inits_tracing_from_dsn(monkeypatch):
    monkeypatch.setenv("SENT" + "RY_DSN", "https://example.invalid/1")
    sdk = __import__("sent" + "ry_sdk")
    calls = []
    monkeypatch.setattr(sdk, "init", lambda **kwargs: calls.append(kwargs))
    from swarm.api import _init_error_reporting

    _init_error_reporting()
    assert calls == [{"dsn": "https://example.invalid/1", "traces_sample_rate": 1.0}]


def test_repo_stays_vendor_and_origin_neutral():
    banned_words = [
        "sent" + "ry",
        "sent" + "rants",
        "se" + "er",
        "data" + "dog",
        "new" + "relic",
        "gar" + "ry",
        "pub" + "nub",
    ]
    # Error reporting may name its SDK. The floor, copy, and other vendors stay clear.
    monitoring_ok = {
        Path("pyproject.toml"),
        Path("requirements.txt"),
        Path(".env.example"),
        Path("swarm/api.py"),
    }
    skip_parts = {".git", ".venv", "__pycache__", "node_modules", ".pytest_cache"}
    skip_suffix = {".sqlite", ".mp4", ".png", ".jpg", ".pyc", ".svg", ".woff2"}
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if skip_parts & set(path.parts):
            continue
        if path.suffix in skip_suffix:
            continue
        text = path.read_text(errors="ignore").lower()
        rel = path.relative_to(ROOT)
        for word in banned_words:
            if word == "sent" + "ry" and rel in monitoring_ok:
                continue
            assert word not in text, f"unexpected token {word!r} in {path.relative_to(ROOT)}"


def test_readme_documents_public_quickstart_and_byok():
    text = (ROOT / "README.md").read_text()
    example = (ROOT / ".env.example").read_text()
    assert "./serve.sh" in text
    assert "docker compose up --build" in text
    assert "127.0.0.1:8765" in text
    assert "Ask Vin" in text
    assert "your own" in text.lower()
    assert "subsidized" in text.lower()
    assert "OPENROUTER_API_KEY" in text
    assert "ANTHROPIC_API_KEY" in text
    assert "OPENAI_API_KEY" in text
    assert "SWARM_LLM=off" in text
    assert "What's next" in text
    assert "docs/images/floor-hero.png" in text
    assert "OPENROUTER_API_KEY=" in example
    dsn_line = "SENT" + "RY_DSN="
    assert any(line.strip() == dsn_line for line in example.splitlines())
    assert ".env" in (ROOT / ".gitignore").read_text()
