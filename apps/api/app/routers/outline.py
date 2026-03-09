from __future__ import annotations
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models.outline import TPOutline
from app.models.project import ProjectFile
from app.agents.tender_structure import TenderStructureAgent
from app.core.retrieval import retrieve_chunks
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/outline", tags=["outline"], dependencies=[Depends(verify_project_access)])


class LockRequest(BaseModel):
    approved_by: str = "user"


@router.post("/generate")
async def generate_outline(project_id: str, db: AsyncSession = Depends(get_db)):
    """Run Tender Structure Agent to extract TP outline from tender documentation."""
    # Retrieve tender_docs chunks
    chunks = await retrieve_chunks(project_id, module="tender_docs", top_k=20, db=db)
    project_meta = {"project_id": project_id}

    agent = TenderStructureAgent()
    trace_id = str(uuid.uuid4())
    output = await agent.extract_structure(
        doc_chunks=[c["text"] for c in chunks],
        project_meta=project_meta,
        trace_id=trace_id,
    )

    # Save to DB (new version)
    existing = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    last = existing.scalar_one_or_none()
    version = (last.version + 1) if last else 1

    outline_record = TPOutline(
        project_id=uuid.UUID(project_id),
        outline_json=output.outline.model_dump(),
        version=version,
    )
    db.add(outline_record)
    await db.commit()

    return {
        "outline_id": str(outline_record.id),
        "version": version,
        "trace_id": trace_id,
        "outline": output.outline.model_dump(),
        "warnings": [w.model_dump() for w in output.warnings],
        "questions_to_user": [q.model_dump() for q in output.questions_to_user],
    }


@router.get("/")
async def get_outline(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    outline = result.scalar_one_or_none()
    if not outline:
        raise HTTPException(status_code=404, detail="No outline found. Generate first.")
    return {
        "outline_id": str(outline.id),
        "version": outline.version,
        "status_locked": outline.status_locked,
        "approved_at": outline.approved_at.isoformat() if outline.approved_at else None,
        "outline": outline.outline_json,
    }


@router.post("/lock")
async def lock_outline(project_id: str, body: LockRequest, db: AsyncSession = Depends(get_db)):
    """Lock the current outline (user confirmed Yes)."""
    result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    outline = result.scalar_one_or_none()
    if not outline:
        raise HTTPException(status_code=404, detail="No outline to lock.")
    if outline.status_locked:
        return {"status": "already_locked", "version": outline.version}

    outline.status_locked = True
    outline.approved_at = datetime.now(timezone.utc)
    outline.approved_by = body.approved_by
    await db.commit()
    return {"status": "locked", "version": outline.version, "approved_at": outline.approved_at.isoformat()}


@router.patch("/")
async def update_outline(project_id: str, outline_json: dict, db: AsyncSession = Depends(get_db)):
    """Manual outline edit - creates new version, unlocked."""
    result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    last = result.scalar_one_or_none()
    version = (last.version + 1) if last else 1

    new_outline = TPOutline(
        project_id=uuid.UUID(project_id),
        outline_json=outline_json,
        version=version,
        status_locked=False,
    )
    db.add(new_outline)
    await db.commit()
    return {"status": "updated", "version": version}
