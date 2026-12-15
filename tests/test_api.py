import time

from fastapi.testclient import TestClient

from sceneditor.main import app

client = TestClient(app)


def test_default_project_and_backends() -> None:
    project = client.get("/api/project")
    assert project.status_code == 200
    assert project.json()["scenes"]

    backends = client.get("/api/backends").json()["backends"]
    names = {backend["name"] for backend in backends}
    assert "fake" in names
    assert "mock" not in names
    fake = next(backend for backend in backends if backend["name"] == "fake")
    assert fake["available"] is True


def test_project_round_trips() -> None:
    project = client.get("/api/project").json()
    project["name"] = "Round trip"
    saved = client.put("/api/project", json=project)
    assert saved.status_code == 200
    assert client.get("/api/project").json()["name"] == "Round trip"


def test_render_job_end_to_end() -> None:
    project = client.get("/api/project").json()
    project["settings"].update(
        {"backend": "fake", "width": 160, "height": 96, "fps": 8}
    )
    project["scenes"] = project["scenes"][:1]
    project["scenes"][0]["duration"] = 1.0

    response = client.post("/api/generate", json=project)
    assert response.status_code == 200, response.text

    job_id = response.json()["job_id"]
    deadline = time.time() + 30
    job = None
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in {"done", "error", "cancelled"}:
            break
        time.sleep(0.1)

    assert job is not None
    assert job["status"] == "done", job
    assert job["video"]
    assert client.get(job["video"]).status_code == 200
    assert client.get(f"/api/jobs/{job_id}").status_code == 200


def test_unknown_backend_is_rejected() -> None:
    project = client.get("/api/project").json()
    project["settings"]["backend"] = "definitely-not-a-backend"
    response = client.post("/api/generate", json=project)
    assert response.status_code == 400
    assert "Unknown backend" in response.json()["detail"]


def test_empty_project_is_rejected() -> None:
    project = client.get("/api/project").json()
    project["scenes"] = []
    response = client.post("/api/generate", json=project)
    assert response.status_code == 400


def _wait_for(job_id: str) -> dict:
    deadline = time.time() + 30
    job = None
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in {"done", "error", "cancelled"}:
            break
        time.sleep(0.1)
    assert job is not None
    return job


def test_generate_scene_by_scene_and_stitch() -> None:
    project = client.get("/api/project").json()
    project["settings"].update(
        {"backend": "fake", "width": 160, "height": 96, "fps": 8}
    )
    scenes = []
    for scene in project["scenes"][:2]:
        scene = dict(scene, clip=None, last_frame=None)
        scene["duration"] = 1.0
        scenes.append(scene)
    project["scenes"] = scenes

    # Nothing generated yet: stitching and scene 2 both refuse.
    assert client.post("/api/stitch", json=project).status_code == 400
    early = client.post("/api/generate-scene", json={"project": project, "index": 1})
    assert early.status_code == 400
    assert "Generate scene 1 first" in early.json()["detail"]

    for index in (0, 1):
        response = client.post(
            "/api/generate-scene", json={"project": project, "index": index}
        )
        assert response.status_code == 200, response.text
        job = _wait_for(response.json()["job_id"])
        assert job["status"] == "done", job
        entry = job["scenes"][0]
        assert entry["index"] == index
        assert entry["clip"] == f"/media/project/clips/scene_0{index + 1}.mp4"
        if index == 0:
            assert job["video"] is None
        project["scenes"][index]["clip"] = entry["clip"]
        project["scenes"][index]["last_frame"] = entry["last_frame"]

    response = client.post("/api/stitch", json=project)
    assert response.status_code == 200, response.text
    job = _wait_for(response.json()["job_id"])
    assert job["status"] == "done", job
    assert job["video"] == "/media/project/final.mp4"
    assert client.get(job["video"]).status_code == 200
