from swarm.llm import _route, parse_json_list


def test_parse_json_list_from_fence():
    raw = """```json
[{"id": "a", "text": "hello"}]
```"""
    assert parse_json_list(raw)[0]["text"] == "hello"


def test_parse_json_list_bare():
    assert parse_json_list('[{"id":"x","text":"y"}]') == [{"id": "x", "text": "y"}]


def test_openrouter_defaults_to_gemini_flash(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.delenv("SWARM_MODEL", raising=False)
    monkeypatch.delenv("SWARM_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider, _, model = _route()
    assert provider == "openrouter"
    assert model == "google/gemini-3.7-flash"


def test_llm_flag_reads_swarm_env_only(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setenv("SWARM_LLM", "off")
    from swarm.llm import off_reason

    assert off_reason() == "off"
    monkeypatch.delenv("SWARM_LLM", raising=False)
    assert off_reason() is None
