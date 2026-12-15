"""Job status and cancellation."""

import uuid

from fastapi import APIRouter, HTTPException, status

from creatorstudio_api.deps import QueueDep
from creatorstudio_api.schemas import JobOut
from creatorstudio_core.jobs import JobFinishedError, JobNotFoundError

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", responses={404: {"description": "Job not found"}})
def get_job(job_id: uuid.UUID, queue: QueueDep) -> JobOut:
    try:
        return JobOut.model_validate(queue.get(str(job_id)))
    except JobNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found") from None


@router.post(
    "/{job_id}/cancel",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {"description": "Job not found"},
        409: {"description": "Job already finished"},
    },
)
def cancel_job(job_id: uuid.UUID, queue: QueueDep) -> JobOut:
    """Cancel a job. A queued job is cancelled at once; a running job stops
    at its next heartbeat (state stays ``running`` with ``cancel_requested``)."""
    try:
        return JobOut.model_validate(queue.request_cancel(str(job_id)))
    except JobNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found") from None
    except JobFinishedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
