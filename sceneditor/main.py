from __future__ import annotations

import importlib.util
import os
import platform

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .backends import get_backend, list_backends
from .config import OUTPUT_DIR, PROJECT_FILE, WEB_DIR, ensure_dirs
from .enhance import EnhancerUnavailable, enhance_prompt
from .jobs import JobManager
from .models import EnhanceRequest, GenerateSceneRequest, Project, RenderSettings, Scene
from .pipeline import run_job, run_scene_job, run_stitch_job

ensure_dirs()

app = FastAPI(title="Scene Editor", version=__version__)
jobs = JobManager()

# Optional shared-secret gate for public deployments (e.g. Modal, where the
# URL alone would otherwise let anyone spend your GPU credits). Unset by
# default: local runs stay open. Clients send X-Scene-Token or the
# scene-token cookie (the web UI stores it from the ?k= URL parameter).
_TOKEN = os.environ.get("SCENEDITOR_TOKEN", "")


@app.middleware("http")
async def _token_gate(request: Request, call_next):
    if _TOKEN and request.url.path.startswith("/api/") and request.url.path != "/api/health":
        provided = request.headers.get("x-scene-token") or request.cookies.get("scene-token")
        if provided != _TOKEN:
            return JSONResponse({"detail": "Invalid token"}, status_code=401)
    return await call_next(request)

if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
app.mount("/media", StaticFiles(directory=OUTPUT_DIR), name="media")


def default_project() -> Project:
    return Project(
        name="My first film",
        scenes=[
            Scene(
                prompt=(
                    "A lone hiker reaches a misty ridge at sunrise. Wide cinematic "
                    "shot, slow push-in, warm light breaking through clouds."
                ),
                duration=6,
            ),
            Scene(
                prompt=(
                    "Close-up of the hiker's face, wind in their hair, golden "
                    "hour light, shallow depth of field."
                ),
                duration=5,
            ),
            Scene(
                prompt=(
                    "The hiker starts down the far side of the ridge as mist rolls "
                    "over the valley below. Sweeping aerial-style crane shot."
                ),
                duration=6,
            ),
        ],
        settings=RenderSettings(),
    )


@app.get("/")
def index() -> FileResponse:
    index_file = WEB_DIR / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Web UI not found")
    return FileResponse(index_file)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"ok": "true", "version": __version__, "python": platform.python_version()}


@app.get("/api/project", response_model=Project)
def get_project() -> Project:
    if PROJECT_FILE.is_file():
        try:
            project = Project.model_validate_json(PROJECT_FILE.read_text(encoding="utf-8"))
            # Older project files may point at backends that no longer exist.
            known = {entry["name"] for entry in list_backends()}
            if project.settings.backend not in known:
                project.settings.backend = RenderSettings().backend
            return project
        except Exception:  # noqa: BLE001 - fall back to the starter project
            pass
    return default_project()


@app.put("/api/project", response_model=Project)
def save_project(project: Project) -> Project:
    PROJECT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECT_FILE.write_text(project.model_dump_json(indent=2), encoding="utf-8")
    return project


@app.get("/api/backends")
def backends() -> dict[str, list[dict[str, object]]]:
    return {"backends": list_backends()}


@app.post("/api/enhance")
def enhance(body: EnhanceRequest) -> dict[str, str]:
    try:
        return {"prompt": enhance_prompt(body.prompt, body.style)}
    except EnhancerUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _require_backend(project: Project):
    try:
        backend = get_backend(project.settings.backend)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not backend.available:
        missing = [
            module
            for module in ("torch", "diffusers")
            if importlib.util.find_spec(module) is None
        ]
        if missing:
            hint = (
                f"missing Python packages: {', '.join(missing)}. "
                "Install the GPU extras with: pip install -e \".[gpu]\""
            )
        else:
            hint = (
                "no CUDA or Apple Silicon GPU was detected. "
                "Real video generation needs a GPU; there is no placeholder backend."
            )
        raise HTTPException(
            status_code=400,
            detail=f"Backend '{backend.name}' is unavailable — {hint}",
        )
    return backend


@app.post("/api/generate")
def generate(project: Project) -> dict[str, object]:
    if not project.scenes:
        raise HTTPException(status_code=400, detail="Add at least one scene first")
    _require_backend(project)
    job = jobs.create(project)
    jobs.start(job, run_job)
    return {"job_id": job.id, "job": job.to_dict()}


@app.post("/api/generate-scene")
def generate_scene(body: GenerateSceneRequest) -> dict[str, object]:
    project = body.project
    index = body.index
    if not project.scenes:
        raise HTTPException(status_code=400, detail="Add at least one scene first")
    if not 0 <= index < len(project.scenes):
        raise HTTPException(status_code=400, detail="Scene index out of range")
    if not project.scenes[index].prompt.strip():
        raise HTTPException(status_code=400, detail=f"Scene {index + 1} needs a prompt")
    if index > 0:
        previous = project.scenes[index - 1]
        if not previous.last_frame:
            raise HTTPException(status_code=400, detail=f"Generate scene {index} first")
        frame = OUTPUT_DIR / previous.last_frame.removeprefix("/media/")
        if not frame.is_file():
            raise HTTPException(
                status_code=400,
                detail=f"Scene {index}'s last frame is missing - generate it again",
            )
    _require_backend(project)
    job = jobs.create(project)
    jobs.start(job, lambda running: run_scene_job(running, index))
    return {"job_id": job.id, "job": job.to_dict()}


@app.post("/api/stitch")
def stitch(project: Project) -> dict[str, object]:
    if not project.scenes:
        raise HTTPException(status_code=400, detail="Add at least one scene first")
    for number, scene in enumerate(project.scenes, start=1):
        clip = OUTPUT_DIR / scene.clip.removeprefix("/media/") if scene.clip else None
        if clip is None or not clip.is_file():
            raise HTTPException(
                status_code=400, detail=f"Generate scene {number} first"
            )
    job = jobs.create(project)
    jobs.start(job, run_stitch_job)
    return {"job_id": job.id, "job": job.to_dict()}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, object]:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, bool]:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    job.cancel()
    return {"ok": True}
