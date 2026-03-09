"""
RQ job status endpoint.
Allows the frontend to poll job completion for async operations
(Lex.bg fetch, ingest).
"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from app.config import get_settings
from app.core.auth import get_current_user

router = APIRouter(prefix="/jobs", tags=["jobs"])

settings = get_settings()


@router.get("/{job_id}")
async def get_job_status(job_id: str, _user=Depends(get_current_user)):
    """
    Returns the status of an RQ job.
    Possible statuses: queued | started | deferred | finished | failed | stopped | canceled
    """
    import redis
    from rq.job import Job
    from rq.exceptions import NoSuchJobError

    conn = redis.from_url(settings.redis_url)
    try:
        job = Job.fetch(job_id, connection=conn)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail=f"Job {job_id!r} не е намерен.")

    result = {
        "job_id": job_id,
        "status": job.get_status().value,  # rq JobStatus enum → string
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "ended_at": job.ended_at.isoformat() if job.ended_at else None,
        "exc_info": job.exc_info if job.is_failed else None,
    }
    return result
