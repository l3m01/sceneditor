import pytest

from sceneditor.config import OUTPUT_DIR
from sceneditor.jobs import JobManager
from sceneditor.models import Project, RenderSettings, Scene
from sceneditor.pipeline import run_job, run_scene_job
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


def test_scene_by_scene_reuses_clips_and_invalidates_later_scenes() -> None:
    project = make_project(scene_count=2)
    manager = JobManager()

    first = manager.create(project)
    first.status = "running"
    run_scene_job(first, 0)
    assert first.scenes[0]["status"] == "done"
    assert project.scenes[0].clip == "/media/project/clips/scene_01.mp4"
    assert project.scenes[0].last_frame == "/media/project/frames/last_01.png"
    assert first.video is None  # scene 2 not generated yet

    second = manager.create(project)
    second.status = "running"
    run_scene_job(second, 1)
    assert project.scenes[1].clip == "/media/project/clips/scene_02.mp4"
    assert second.video == "/media/project/final.mp4"
    assert (OUTPUT_DIR / "project" / "final.mp4").stat().st_size > 0

    # Regenerating scene 1 invalidates scene 2 (its conditioning frame changed).
    again = manager.create(project)
    again.status = "running"
    run_scene_job(again, 0)
    assert project.scenes[1].clip is None
    assert project.scenes[1].last_frame is None
    assert again.video is None


def test_scene_job_requires_the_previous_clip() -> None:
    project = make_project(scene_count=2)
    job = JobManager().create(project)
    job.status = "running"

    with pytest.raises(ValueError, match="Generate scene 1 first"):
        run_scene_job(job, 1)
