from sceneditor.config import OUTPUT_DIR
from sceneditor.jobs import JobManager
from sceneditor.models import Project, RenderSettings, Scene
from sceneditor.pipeline import run_job
from sceneditor.stitch import probe_duration


def make_project(scene_count: int = 2) -> Project:
    return Project(
        name="pipeline test",
        scenes=[
            Scene(prompt=f"A test scene number {index}", duration=1.0)
            for index in range(scene_count)
        ],
        settings=RenderSettings(
            backend="fake", width=160, height=96, fps=8, steps=4
        ),
    )


def test_pipeline_chains_scenes_into_a_final_cut() -> None:
    manager = JobManager()
    job = manager.create(make_project(scene_count=2))
    job.status = "running"

    run_job(job)

    job_dir = OUTPUT_DIR / job.id
    clips = sorted((job_dir / "clips").glob("*.mp4"))
    frames = sorted((job_dir / "frames").glob("*.png"))
    final = job_dir / "final.mp4"

    assert len(clips) == 2
    assert all(clip.stat().st_size > 0 for clip in clips)
    assert len(frames) == 2
    assert all(frame.stat().st_size > 0 for frame in frames)
    assert final.stat().st_size > 0
    assert job.video == f"/media/{job.id}/final.mp4"
    assert job.progress == 1.0

    duration = probe_duration(final)
    assert 1.6 <= duration <= 2.6


def test_pipeline_reports_scene_metadata() -> None:
    manager = JobManager()
    job = manager.create(make_project(scene_count=1))
    job.status = "running"

    run_job(job)

    assert len(job.scenes) == 1
    entry = job.scenes[0]
    assert entry["status"] == "done"
    assert entry["clip"].startswith(f"/media/{job.id}/clips/")
    assert entry["last_frame"].startswith(f"/media/{job.id}/frames/")
