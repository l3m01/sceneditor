from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from uuid import uuid4

from .models import Project


class JobCancelled(Exception):
    """Raised by a backend when the user cancels a running render."""


@dataclass
class Job:
    id: str
    project: Project
    status: str = "queued"
    stage: str = "Queued"
    progress: float = 0.0
    scenes: list[dict[str, Any]] = field(default_factory=list)
    video: str | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    _cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "stage": self.stage,
            "progress": round(self.progress, 3),
            "scenes": self.scenes,
            "video": self.video,
            "error": self.error,
            "created": self.created,
        }


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, project: Project) -> Job:
        job = Job(id=uuid4().hex[:12], project=project)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def start(self, job: Job, fn: Callable[[Job], None]) -> None:
        def runner() -> None:
            job.status = "running"
            try:
                fn(job)
                if job.cancelled:
                    job.status = "cancelled"
                    job.stage = "Cancelled"
                else:
                    job.status = "done"
                    job.stage = "Done"
                    job.progress = 1.0
            except JobCancelled:
                job.status = "cancelled"
                job.stage = "Cancelled"
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                job.status = "error"
                job.error = f"{type(exc).__name__}: {exc}"
                job.stage = "Failed"

        thread = threading.Thread(target=runner, daemon=True, name=f"job-{job.id}")
        thread.start()
