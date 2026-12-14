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
