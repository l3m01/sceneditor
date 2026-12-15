from __future__ import annotations

from pathlib import Path

from . import stitch
from .backends import get_backend
from .backends.base import GenerationRequest
from .config import OUTPUT_DIR
from .jobs import Job
from .models import Project, RenderSettings, Scene

# Scene-by-scene renders live in a stable folder (not per-job), so a clip
# generated for one scene is reused - and only re-rendered when the user
# regenerates that scene - instead of being thrown away with its job.
PROJECT_DIR = OUTPUT_DIR / "project"


def _resolve_media(url: str) -> Path:
    return OUTPUT_DIR / url.removeprefix("/media/")


def _start_image(project: Project) -> Path | None:
    if not project.start_image:
        return None
    path = Path(project.start_image)
    if not path.is_absolute():
        path = (OUTPUT_DIR.parent / path).resolve()
    return path


def _prompt_for(scene: Scene, settings: RenderSettings) -> str:
    prompt = scene.prompt.strip() or "a calm cinematic establishing shot"
    if settings.enhance_prompts:
        try:
            from .enhance import enhance_prompt

            prompt = enhance_prompt(prompt)
        except Exception:  # noqa: BLE001 - enhancement is best-effort
            pass
    return prompt


def _render_one_scene(
    *,
    scene: Scene,
    settings: RenderSettings,
    prompt: str,
    index: int,
    conditioning: Path | None,
    clip_path: Path,
    last_frame_path: Path,
    progress_cb,
    cancelled,
) -> None:
    backend = get_backend(settings.backend)
    seed = scene.seed if scene.seed is not None else settings.base_seed + index
    backend.generate(
        GenerationRequest(
            prompt=prompt,
            negative_prompt=settings.negative_prompt,
            duration=scene.duration,
            fps=settings.fps,
            width=settings.width,
            height=settings.height,
            conditioning_image=conditioning,
            seed=seed,
            steps=settings.steps,
            guidance=settings.guidance,
            cpu_offload=settings.cpu_offload,
            out_path=clip_path,
            progress_cb=progress_cb,
            cancelled=cancelled,
        )
    )
    stitch.extract_last_frame(clip_path, last_frame_path)


def _project_paths(index: int) -> tuple[Path, Path, str, str]:
    clip_path = PROJECT_DIR / "clips" / f"scene_{index + 1:02d}.mp4"
    frame_path = PROJECT_DIR / "frames" / f"last_{index + 1:02d}.png"
    return clip_path, frame_path, f"/media/project/clips/{clip_path.name}", f"/media/project/frames/{frame_path.name}"


def stitch_project(project: Project) -> Path | None:
    """Stitch the per-scene clips into the final film, if every scene has one."""
    clips: list[Path] = []
    for scene in project.scenes:
        if not scene.clip:
            return None
        path = _resolve_media(scene.clip)
        if not path.is_file():
            return None
        clips.append(path)
    final_path = PROJECT_DIR / "final.mp4"
    final_path.parent.mkdir(parents=True, exist_ok=True)
    stitch.stitch_clips(clips, final_path)
    return final_path


def run_job(job: Job) -> None:
    """Render every scene in order, chaining each one from the previous last frame."""
    project: Project = job.project
    settings = project.settings

    job_dir = OUTPUT_DIR / job.id
    clips_dir = job_dir / "clips"
    frames_dir = job_dir / "frames"
    clips_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    if not project.scenes:
        raise ValueError("Project has no scenes")

    start_image = _start_image(project)

    total = len(project.scenes)
    clips: list[Path] = []
    previous_last_frame: Path | None = None

    for index, scene in enumerate(project.scenes):
        if job.cancelled:
            return

        job.stage = f"Generating scene {index + 1} of {total}"
        prompt = _prompt_for(scene, settings)
        conditioning = previous_last_frame if index > 0 else start_image

        entry: dict[str, object] = {
            "index": index,
            "prompt": prompt,
            "status": "running",
            "clip": None,
            "last_frame": None,
            "duration": scene.duration,
        }
        job.scenes.append(entry)

        clip_path = clips_dir / f"scene_{index + 1:02d}.mp4"
        last_frame = frames_dir / f"last_{index + 1:02d}.png"

        def on_progress(fraction: float, scene_index: int = index) -> None:
            fraction = min(max(fraction, 0.0), 1.0)
            job.progress = (scene_index + fraction) / total * 0.95

        _render_one_scene(
            scene=scene,
            settings=settings,
            prompt=prompt,
            index=index,
            conditioning=conditioning,
            clip_path=clip_path,
            last_frame_path=last_frame,
            progress_cb=on_progress,
            cancelled=lambda: job.cancelled,
        )

        entry["status"] = "done"
        entry["clip"] = f"/media/{job.id}/clips/{clip_path.name}"
        clips.append(clip_path)

        stitch.extract_last_frame(clip_path, last_frame)
        previous_last_frame = last_frame
        entry["last_frame"] = f"/media/{job.id}/frames/{last_frame.name}"

    if job.cancelled:
        return

    job.stage = "Stitching the final cut"
    job.progress = 0.97
    final_path = job_dir / "final.mp4"
    stitch.stitch_clips(clips, final_path)
    job.video = f"/media/{job.id}/final.mp4"
    job.progress = 1.0


def run_scene_job(job: Job, index: int) -> None:
    """Generate a single scene, chained from the previous scene's last frame.

    Earlier clips are reused as-is; later scenes are invalidated because
    their conditioning frame is about to change.
    """
    project: Project = job.project
    settings = project.settings

    if not 0 <= index < len(project.scenes):
        raise ValueError("Scene index out of range")
    scene = project.scenes[index]

    if index > 0:
        previous = project.scenes[index - 1]
        if not previous.last_frame:
            raise ValueError(f"Generate scene {index} first")
        conditioning = _resolve_media(previous.last_frame)
        if not conditioning.is_file():
            raise ValueError(f"Scene {index}'s last frame is missing - generate it again")
    else:
        conditioning = _start_image(project)

    if job.cancelled:
        return

    prompt = _prompt_for(scene, settings)
    job.stage = f"Generating scene {index + 1}"

    entry: dict[str, object] = {
        "index": index,
        "prompt": prompt,
        "status": "running",
        "clip": None,
        "last_frame": None,
        "duration": scene.duration,
    }
    job.scenes.append(entry)

    clip_path, last_frame, clip_url, frame_url = _project_paths(index)
    clip_path.parent.mkdir(parents=True, exist_ok=True)
    last_frame.parent.mkdir(parents=True, exist_ok=True)

    def on_progress(fraction: float) -> None:
        job.progress = min(max(fraction, 0.0), 1.0) * 0.95

    _render_one_scene(
        scene=scene,
        settings=settings,
        prompt=prompt,
        index=index,
        conditioning=conditioning,
        clip_path=clip_path,
        last_frame_path=last_frame,
        progress_cb=on_progress,
        cancelled=lambda: job.cancelled,
    )

    if job.cancelled:
        return

    entry["status"] = "done"
    entry["clip"] = clip_url
    entry["last_frame"] = frame_url
    scene.clip = clip_url
    scene.last_frame = frame_url

    # Later scenes were conditioned on the old last frame: stale now.
    for later in project.scenes[index + 1 :]:
        later.clip = None
        later.last_frame = None

    final_path = stitch_project(project)
    if final_path is not None:
        job.video = "/media/project/final.mp4"
    job.progress = 1.0


def run_stitch_job(job: Job) -> None:
    """Stitch already-generated scene clips into the final film."""
    job.stage = "Stitching the final cut"
    job.progress = 0.97
    final_path = stitch_project(job.project)
    if final_path is None:
        raise ValueError("Generate every scene first")
    job.video = "/media/project/final.mp4"
    job.progress = 1.0
