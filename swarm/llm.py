"""One port: complete(system, user) -> str.

Hatch, jump, and scoring never call this.
Ask Vin requires your own API key (BYOK) via .env or per-request browser headers.
Operator and 1:1 Talk work deterministically out of the box and upgrade to LLM
when you supply your own key. No keys are hosted or subsidized.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

_REQ_KEY: ContextVar[str] = ContextVar("swarm_req_key", default="")
_REQ_PROVIDER: ContextVar[str] = ContextVar("swarm_req_provider", default="")
_REQ_MODEL: ContextVar[str] = ContextVar("swarm_req_model", default="")


def _load_dotenv() -> None:
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, val = raw.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()


@contextmanager
def request_key_scope(key: str = "", provider: str = "", model: str = ""):
    """Temporarily bind a caller-supplied BYOK key for this HTTP request only."""
    t1 = _REQ_KEY.set((key or "").strip())
    t2 = _REQ_PROVIDER.set((provider or "").strip().lower())
    t3 = _REQ_MODEL.set((model or "").strip())
    try:
        yield
    finally:
        _REQ_KEY.reset(t1)
        _REQ_PROVIDER.reset(t2)
        _REQ_MODEL.reset(t3)


def available() -> bool:
    return off_reason() is None


def off_reason() -> str | None:
    flag = (os.environ.get("SWARM_LLM") or "").strip().lower()
    if flag in ("0", "off", "false", "no") and not _REQ_KEY.get():
        return "off"
    if not _key():
        return "missing key"
    return None


def off_line() -> str:
    if off_reason() == "missing key":
        return "Bring your own API key (OpenRouter, Anthropic, or OpenAI) to talk to Vin."
    return "LLM is off."


def complete(
    system: str,
    user: str,
    *,
    timeout: float = 20.0,
    max_tokens: int = 1024,
    temperature: float = 0.5,
) -> str:
    if not available():
        raise RuntimeError("llm off")
    provider, key, model = _route()
    if provider == "anthropic":
        text = _anthropic(
            key, model, system, user, timeout=timeout, max_tokens=max_tokens, temperature=temperature
        )
    else:
        text = _openai_compat(
            provider, key, model, system, user, timeout=timeout, max_tokens=max_tokens, temperature=temperature
        )
    text = (text or "").strip()
    if not text:
        raise RuntimeError("empty llm")
    return text


def parse_json_list(text: str) -> list:
    raw = (text or "").strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1] if len(parts) > 1 else raw
        if raw.lstrip().startswith("json"):
            raw = raw.lstrip()[4:]
    start, end = raw.find("["), raw.rfind("]")
    if start < 0 or end < 0 or end <= start:
        raise ValueError("no json list")
    data = json.loads(raw[start : end + 1])
    if not isinstance(data, list):
        raise ValueError("not a list")
    return data


def _key() -> str:
    req_k = _REQ_KEY.get()
    if req_k:
        return req_k
    return (
        (os.environ.get("OPENROUTER_API_KEY") or "").strip()
        or (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
        or (os.environ.get("OPENAI_API_KEY") or "").strip()
    )


def _infer_provider(key: str, forced: str) -> str:
    if forced in ("openrouter", "anthropic", "openai"):
        return forced
    if key.startswith("sk-ant-"):
        return "anthropic"
    if key.startswith("sk-or-"):
        return "openrouter"
    if key.startswith("sk-"):
        return "openai"
    return "openrouter"


def _route() -> tuple[str, str, str]:
    req_k = _REQ_KEY.get()
    if req_k:
        provider = _infer_provider(req_k, _REQ_PROVIDER.get())
        model = _REQ_MODEL.get() or (os.environ.get("SWARM_MODEL") or "").strip()
        defaults = {
            "anthropic": "claude-3-5-haiku-20241022",
            "openai": "gpt-4o-mini",
            "openrouter": "google/gemini-3.7-flash",
        }
        return provider, req_k, model or defaults[provider]
    forced = (os.environ.get("SWARM_LLM_PROVIDER") or "").strip().lower()
    model = (os.environ.get("SWARM_MODEL") or "").strip()
    if forced == "anthropic" or (not forced and os.environ.get("ANTHROPIC_API_KEY") and not os.environ.get("OPENROUTER_API_KEY")):
        key = (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
        return "anthropic", key, model or "claude-3-5-haiku-20241022"
    if forced == "openai" or (not forced and os.environ.get("OPENAI_API_KEY") and not os.environ.get("OPENROUTER_API_KEY")):
        key = (os.environ.get("OPENAI_API_KEY") or "").strip()
        return "openai", key, model or "gpt-4o-mini"
    key = (os.environ.get("OPENROUTER_API_KEY") or _key()).strip()
    return "openrouter", key, model or "google/gemini-3.7-flash"


def _anthropic(
    key: str, model: str, system: str, user: str, *, timeout: float, max_tokens: int, temperature: float = 0.5
) -> str:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    data = _post(
        "https://api.anthropic.com/v1/messages",
        payload,
        {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        timeout=timeout,
    )
    blocks = data.get("content") or []
    texts = [b.get("text") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
    return "\n".join(t for t in texts if t)


def _openai_compat(
    provider: str,
    key: str,
    model: str,
    system: str,
    user: str,
    *,
    timeout: float,
    max_tokens: int,
    temperature: float = 0.5,
) -> str:
    url = (
        "https://openrouter.ai/api/v1/chat/completions"
        if provider == "openrouter"
        else "https://api.openai.com/v1/chat/completions"
    )
    headers = {
        "authorization": f"Bearer {key}",
        "content-type": "application/json",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://github.com/assafbar2/swarm"
        headers["X-Title"] = "Swarm"
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    data = _post(url, payload, headers, timeout=timeout)
    choices = data.get("choices") or []
    if not choices:
        return ""
    return ((choices[0].get("message") or {}).get("content")) or ""


def _post(url: str, payload: dict, headers: dict, *, timeout: float) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"llm http {exc.code}") from None
    except Exception as exc:
        raise RuntimeError(f"llm failed: {type(exc).__name__}") from None
    return json.loads(body)
