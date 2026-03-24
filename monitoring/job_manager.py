from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from api.schemas import EvaluationReport


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class EvalJob:
    job_id: str
    status: str
    created_at: datetime
    completed_at: datetime | None = None
    error: str | None = None
    report: dict[str, Any] | None = None
    payload: dict[str, Any] = field(default_factory=dict)


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, EvalJob] = {}
        self._lock = Lock()

    def create(self, payload: dict[str, Any]) -> str:
        job_id = str(uuid4())
        with self._lock:
            self._jobs[job_id] = EvalJob(
                job_id=job_id,
                status="queued",
                created_at=_now(),
                payload=payload,
            )
        return job_id

    def set_running(self, job_id: str) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = "running"

    def set_done(self, job_id: str, report: dict[str, Any]) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = "completed"
                self._jobs[job_id].completed_at = _now()
                self._jobs[job_id].report = report

    def set_failed(self, job_id: str, error: str) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = "failed"
                self._jobs[job_id].completed_at = _now()
                self._jobs[job_id].error = error

    def get(self, job_id: str) -> EvalJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def to_response(self, job_id: str) -> dict[str, Any]:
        job = self.get(job_id)
        if not job:
            return {}
        report = EvaluationReport.model_validate(job.report) if job.report else None
        return {
            "job_id": job.job_id,
            "status": job.status,
            "created_at": job.created_at,
            "completed_at": job.completed_at,
            "error": job.error,
            "evaluation_report": report,
        }
