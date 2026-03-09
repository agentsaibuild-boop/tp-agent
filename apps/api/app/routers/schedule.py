from __future__ import annotations
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models.schedule import ScheduleNormalized, ScheduleSnapshot
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/schedule", tags=["schedule"], dependencies=[Depends(verify_project_access)])


class LockRequest(BaseModel):
    approved_by: str = "user"


@router.get("/")
async def get_schedule(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ScheduleNormalized)
        .where(ScheduleNormalized.project_id == uuid.UUID(project_id))
        .order_by(ScheduleNormalized.version.desc())
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Няма наличен нормализиран график. Качете .mpp файл и изчакайте обработка.",
                "actions_required": [
                    "Качете .mpp файл в Модул 3 - Линеен график",
                    "Или качете PDF/Excel export като fallback",
                    "Изчакайте инgest pipeline да завърши",
                ]
            }
        )
    return {
        "schedule_id": str(schedule.id),
        "schedule_snapshot_id": str(schedule.schedule_snapshot_id),
        "version": schedule.version,
        "status_locked": schedule.status_locked,
        "approved_at": schedule.approved_at.isoformat() if schedule.approved_at else None,
        "schedule": schedule.schedule_json,
    }


@router.post("/lock")
async def lock_schedule(project_id: str, body: LockRequest, db: AsyncSession = Depends(get_db)):
    """Lock the schedule after user confirmation (Yes)."""
    result = await db.execute(
        select(ScheduleNormalized)
        .where(ScheduleNormalized.project_id == uuid.UUID(project_id))
        .order_by(ScheduleNormalized.version.desc())
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(status_code=404, detail="Няма график за заключване.")
    if schedule.status_locked:
        return {"status": "already_locked", "schedule_snapshot_id": str(schedule.schedule_snapshot_id)}

    schedule.status_locked = True
    schedule.approved_at = datetime.now(timezone.utc)
    schedule.approved_by = body.approved_by
    await db.commit()
    return {
        "status": "locked",
        "schedule_snapshot_id": str(schedule.schedule_snapshot_id),
        "approved_at": schedule.approved_at.isoformat(),
    }
