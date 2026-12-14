from __future__ import annotations

from pathlib import Path

from . import stitch
from .backends import get_backend
from .backends.base import GenerationRequest
from .config import OUTPUT_DIR
from .jobs import Job
from .models import Project


def run_job(job: Job) -> None:
    """Render every scene in order, chaining each one from the previous last frame."""
    project: Project = job.project
    settings = project.settings
    backend = get_backend(settings.backend)

    job_dir = OUTPUT_DIR / job.id
    clips_dir = job_dir / "clips"
    frames_dir = job_dir / "frames"
    clips_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    if not project.scenes:
        raise ValueError("Project has no scenes")

    start_image: Path | None = None
    if project.start_image:
        start_image = Path(project.start_image)
        if not start_image.is_absolute():
            start_image = (OUTPUT_DIR.parent / start_image).resolve()

    total = len(project.scenes)
    clips: list[Path] = []
    previous_last_frame: Path | None = None

    for index, scene in enumerate(project.scenes):
        if job.cancelled:
            return

        job.stage = f"Generating scene {index + 1} of {total}"
        prompt = scene.prompt.strip() or "a calm cinematic establishing shot"

        if settings.enhance_prompts:
            try:
                from .enhance import enhance_prompt

                prompt = enhance_prompt(prompt)
            except Exception:  # noqa: BLE001 - enhancement is best-effort
                pass

        seed = scene.seed if scene.seed is not None else settings.base_seed + index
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

        def on_progress(fraction: float, scene_index: int = index) -> None:
            fraction = min(max(fraction, 0.0), 1.0)
            job.progress = (scene_index + fraction) / total * 0.95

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
                progress_cb=on_progress,
                cancelled=lambda: job.cancelled,
            )
        )

        entry["status"] = "done"
        entry["clip"] = f"/media/{job.id}/clips/{clip_path.name}"
        clips.append(clip_path)

        last_frame = frames_dir / f"last_{index + 1:02d}.png"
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
