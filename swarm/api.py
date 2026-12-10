from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path
import re
import secrets
import shutil
import time
from typing import Optional

import sentry_sdk
import yaml
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from swarm import db as dbmod
from swarm import llm as llmmod
from swarm.engine import (
    current_day,
    mix_brief,
    person_card,
    run_ask,
    run_copy,
    run_desk,
    run_clear_copies,
    run_group,
    run_jump,
    run_life,
    run_move,
    run_reaction,
    run_reset,
    run_restore,
    run_talk,
    swarm_payload,
)
from swarm.mix import mix_report
from swarm.physics import MOVES, move_catalog
from swarm.slices import slices_report

FLOOR = Path(__file__).with_name("static") / "index.html"
SETUP = Path(__file__).with_name("setup.html")
SID_RE = re.compile(r"^[a-f0-9]{16,64}$")
SESSION_ROOT = Path("/tmp/swarm_sessions")
SESSION_TTL_SECONDS = 6 * 3600


def _multi_session() -> bool:
    flag = (os.environ.get("SWARM_MULTI_SESSION") or "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    return bool(os.environ.get("VERCEL"))


def _prune_old_sessions() -> None:
    if not SESSION_ROOT.exists():
        return
    cutoff = time.time() - SESSION_TTL_SECONDS
    for entry in SESSION_ROOT.iterdir():
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            pass


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    if not _multi_session():
        from swarm.engine import ensure_swarm

        ensure_swarm()
    yield


def _init_error_reporting() -> None:
    """Capture errors and traces when SENTRY_DSN is set. Unset is a no-op."""
    dsn = (os.environ.get("SENTRY_DSN") or "").strip()
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=1.0,
    )


_init_error_reporting()

app = FastAPI(title="Swarm", lifespan=_lifespan)
app.mount("/static", StaticFiles(directory=FLOOR.parent), name="static")


@app.middleware("http")
async def _request_scopes(request: Request, call_next):
    api_key = (request.headers.get("x-swarm-api-key") or "").strip()
    provider = (request.headers.get("x-swarm-provider") or "").strip()
    model = (request.headers.get("x-swarm-model") or "").strip()

    sdir: Path | None = None
    new_sid: str | None = None
    if _multi_session():
        sid = (request.cookies.get("swarm_sid") or "").strip()
        if not SID_RE.fullmatch(sid):
            sid = secrets.token_hex(16)
            new_sid = sid
            _prune_old_sessions()
        sdir = SESSION_ROOT / sid
        sdir.mkdir(parents=True, exist_ok=True)
        try:
            os.utime(sdir, None)
        except OSError:
            pass

    with dbmod.session_dir_scope(sdir), llmmod.request_key_scope(api_key, provider, model):
        response = await call_next(request)

    if new_sid:
        response.set_cookie(
            "swarm_sid",
            new_sid,
            httponly=True,
            samesite="lax",
            max_age=SESSION_TTL_SECONDS,
        )
    return response


class MoveIn(BaseModel):
    target: str = "ai.autofix"
    remember: bool = True
    prompt: Optional[str] = None
    hat: Optional[str] = None


class JumpIn(BaseModel):
    days: int = Field(default=30, ge=1, le=720)


class TalkIn(BaseModel):
    person_id: str
    message: str = ""


class AskIn(BaseModel):
    message: str
    camp: Optional[str] = None


class DeskIn(BaseModel):
    message: str


class CopyIn(BaseModel):
    copy_id: Optional[str] = None


class RestoreIn(BaseModel):
    copy_id: str


class GroupIn(BaseModel):
    by: str = "stage"


class HatchIn(BaseModel):
    seed: int = 1
    n: Optional[int] = None


class AnswersIn(BaseModel):
    steps: dict = Field(default_factory=dict)


@app.get("/setup", response_class=HTMLResponse)
def setup_page():
    if not SETUP.exists():
        raise HTTPException(500, "setup missing")
    return SETUP.read_text()


@app.get("/setup/census.sample")
def setup_census_sample():
    from swarm.setup import sample_census_path

    path = sample_census_path()
    if not path.is_file():
        raise HTTPException(404, "sample census is missing")
    return FileResponse(
        path,
        media_type="application/x-yaml",
        filename="census.sample.yaml",
        content_disposition_type="attachment",
    )


@app.get("/setup/census.format", response_class=PlainTextResponse)
def setup_census_format():
    path = Path(__file__).resolve().parent.parent / "schema" / "census.md"
    if not path.is_file():
        raise HTTPException(404, "census format is missing")
    return PlainTextResponse(path.read_text(), media_type="text/markdown; charset=utf-8")


@app.get("/setup/hats.sample", response_class=PlainTextResponse)
def setup_hats_sample():
    from swarm.pack import demo_path

    return PlainTextResponse((demo_path() / "hats.yaml").read_text(), media_type="text/yaml")


@app.get("/setup/moves.sample", response_class=PlainTextResponse)
def setup_moves_sample():
    from swarm.pack import demo_path

    return PlainTextResponse((demo_path() / "moves.yaml").read_text(), media_type="text/yaml")


@app.get("/setup/draft")
def setup_draft():
    from swarm.setup import wizard_draft

    return wizard_draft()


@app.get("/setup/census.current", response_class=PlainTextResponse)
def setup_census_current():
    from swarm.pack import current_pack

    return PlainTextResponse(current_pack().census_path().read_text(), media_type="text/yaml")


def _upload_kind(kind: str, file: UploadFile):
    from swarm.census import CensusError
    from swarm.setup import save_uploaded_yaml

    text = file.file.read().decode("utf-8")
    try:
        return save_uploaded_yaml(kind, text)
    except CensusError as exc:
        raise HTTPException(400, str(exc)) from None
    except yaml.YAMLError as exc:
        raise HTTPException(400, f"invalid yaml: {exc}") from None


@app.post("/setup/census")
def setup_census(file: UploadFile = File(...)):
    return _upload_kind("census", file)


@app.post("/setup/hats")
def setup_hats(file: UploadFile = File(...)):
    return _upload_kind("hats", file)


@app.post("/setup/moves")
def setup_moves(file: UploadFile = File(...)):
    return _upload_kind("moves", file)


@app.post("/setup/sample")
def setup_load_sample():
    from swarm.census import CensusError
    from swarm.setup import load_sample

    try:
        return load_sample()
    except CensusError as exc:
        raise HTTPException(400, str(exc)) from None
    except yaml.YAMLError as exc:
        raise HTTPException(400, f"invalid yaml: {exc}") from None


@app.post("/setup/answers")
def setup_answers(body: AnswersIn):
    from swarm.census import CensusError
    from swarm.setup import apply_answers

    try:
        return apply_answers(body.steps or {})
    except CensusError as exc:
        raise HTTPException(400, str(exc)) from None


@app.post("/setup/hatch")
def setup_hatch(body: Optional[HatchIn] = None):
    from swarm.census import CensusError
    from swarm.setup import run_setup_hatch

    seed = body.seed if body else 1
    n = body.n if body else None
    try:
        return run_setup_hatch(seed=seed, n=n)
    except CensusError as exc:
        raise HTTPException(400, str(exc)) from None
    except Exception as exc:
        raise HTTPException(400, str(exc)) from None


@app.post("/setup/quickstart")
def setup_quickstart(body: Optional[HatchIn] = None):
    """One-click demo start: hatch the sample audience without editing files."""
    from swarm.census import CensusError
    from swarm.setup import run_setup_hatch

    seed = body.seed if body else 1
    n = body.n if body else None
    try:
        return run_setup_hatch(seed=seed, n=n)
    except CensusError as exc:
        raise HTTPException(400, str(exc)) from None
    except Exception as exc:
        raise HTTPException(400, str(exc)) from None


def _need_swarm() -> None:
    if not dbmod.active_db().exists():
        raise HTTPException(404, "no swarm yet — open /setup")


@app.get("/", response_class=HTMLResponse)
def floor():
    if not dbmod.active_db().exists():
        return RedirectResponse("/setup", status_code=302)
    if not FLOOR.exists():
        raise HTTPException(500, "floor missing")
    return FLOOR.read_text()


@app.get("/favicon.svg")
def favicon_svg():
    path = FLOOR.parent / "favicon.svg"
    if not path.exists():
        raise HTTPException(404, "no favicon")
    return FileResponse(path, media_type="image/svg+xml")


@app.get("/favicon.ico")
def favicon_ico():
    return favicon_svg()


@app.get("/swarm")
def swarm():
    _need_swarm()
    return swarm_payload()


@app.get("/moves")
def moves():
    return {"moves": move_catalog()}


@app.get("/copies")
def copies():
    return {"copies": dbmod.list_copies()}


@app.get("/builder/{builder_id}")
def builder(builder_id: str):
    _need_swarm()
    card = person_card(builder_id)
    if not card:
        raise HTTPException(404, "no such builder")
    return card


@app.get("/person/{person_id}")
def person(person_id: str):
    return builder(person_id)


@app.post("/move")
def move(body: MoveIn):
    _need_swarm()
    prompt = (body.prompt or "").strip()
    try:
        if prompt:
            from swarm.invent import invent_spec

            spec = invent_spec(prompt, hat=body.hat or "product")
            return run_move(target=spec["id"], remember=body.remember, spec=spec)
        if body.target not in MOVES:
            raise HTTPException(400, f"unknown move {body.target}")
        return run_move(target=body.target, remember=body.remember)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@app.post("/jump")
def jump(body: Optional[JumpIn] = None):
    _need_swarm()
    days = body.days if body else 30
    return run_jump(days=days)


@app.post("/life")
def life():
    _need_swarm()
    return run_life()


@app.post("/reaction")
def reaction():
    _need_swarm()
    try:
        return run_reaction()
    except LookupError:
        raise HTTPException(409, "No GO yet. Pick a move and hit GO first.") from None


@app.post("/group")
def group(body: GroupIn):
    _need_swarm()
    try:
        return run_group(body.by)
    except KeyError:
        raise HTTPException(400, f"unknown group {body.by}") from None


@app.post("/reset")
def reset():
    _need_swarm()
    return run_reset()


@app.post("/talk")
def talk(body: TalkIn):
    _need_swarm()
    try:
        return run_talk(body.person_id, body.message)
    except KeyError:
        raise HTTPException(404, "no such builder") from None


@app.post("/desk")
def desk(body: DeskIn):
    _need_swarm()
    try:
        return run_desk(body.message)
    except ValueError:
        raise HTTPException(400, "ask the operator something") from None


@app.post("/ask")
def ask(body: AskIn):
    _need_swarm()
    try:
        return run_ask(body.message, camp=body.camp)
    except ValueError:
        raise HTTPException(400, "ask them something") from None
    except KeyError:
        raise HTTPException(400, "unknown camp") from None


@app.post("/copies/clear")
def copies_clear():
    return run_clear_copies()


@app.post("/copy")
def copy(body: Optional[CopyIn] = None):
    _need_swarm()
    copy_id = body.copy_id if body else None
    try:
        return run_copy(copy_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@app.post("/restore")
def restore(body: RestoreIn):
    try:
        return run_restore(body.copy_id)
    except (KeyError, ValueError):
        raise HTTPException(404, f"no copy {body.copy_id}") from None


@app.get("/mix")
def mix():
    _need_swarm()
    return {
        "text": mix_report(dbmod.load_people()),
        "brief": mix_brief(),
        "day": current_day(),
    }


@app.get("/slices")
def slices():
    _need_swarm()
    return {"text": slices_report(dbmod.load_people())}
