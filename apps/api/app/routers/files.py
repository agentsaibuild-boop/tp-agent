from __future__ import annotations
import uuid
import hashlib
from typing import Literal
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models.project import ProjectFile
from app.core.storage import get_storage
from app.core.queue import enqueue_ingest
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/files", tags=["files"], dependencies=[Depends(verify_project_access)])

# "legislation" is intentionally excluded: normative acts must come from Lex.bg URLs
# via POST /projects/{id}/legislation, not from file uploads.
MODULE_CHOICES = Literal["examples", "tender_docs", "schedule"]


class FileResponse(BaseModel):
    id: str
    module: str
    filename: str
    file_hash: str | None
    ingest_status: str
    ingest_error: str | None = None
    uploaded_at: str


@router.post("/", response_model=FileResponse, status_code=201)
async def upload_file(
    project_id: str,
    module: MODULE_CHOICES = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    file_hash = hashlib.sha256(content).hexdigest()
    file_id = uuid.uuid4()
    storage_key = f"{project_id}/{module}/{file_id}/{file.filename}"

    # Upload to MinIO
    storage = get_storage()
    storage.put_object(storage_key, content, content_type=file.content_type or "application/octet-stream")

    pf = ProjectFile(
        id=file_id,
        project_id=uuid.UUID(project_id),
        module=module,
        filename=file.filename,
        storage_key=storage_key,
        file_hash=file_hash,
        ingest_status="pending",
    )
    db.add(pf)
    await db.commit()
    await db.refresh(pf)

    # Enqueue ingest job
    enqueue_ingest(str(file_id), project_id, module, storage_key, file_hash)

    return FileResponse(
        id=str(pf.id),
        module=pf.module,
        filename=pf.filename,
        file_hash=pf.file_hash,
        ingest_status=pf.ingest_status,
        ingest_error=pf.ingest_error,
        uploaded_at=pf.uploaded_at.isoformat(),
    )


@router.get("/{file_id}/status")
async def get_file_status(project_id: str, file_id: str, db: AsyncSession = Depends(get_db)):
    """Lightweight status check for a single file - used for polling ingest progress."""
    try:
        fid = uuid.UUID(file_id)
        pid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="File not found")
    result = await db.execute(
        select(ProjectFile).where(
            ProjectFile.id == fid,
            ProjectFile.project_id == pid,
        )
    )
    pf = result.scalar_one_or_none()
    if not pf:
        raise HTTPException(status_code=404, detail="File not found")
    return {
        "id": str(pf.id),
        "ingest_status": pf.ingest_status,
        "ingest_error": pf.ingest_error,
    }


@router.get("/", response_model=list[FileResponse])
async def list_files(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ProjectFile)
        .where(ProjectFile.project_id == uuid.UUID(project_id))
        .order_by(ProjectFile.uploaded_at.desc())
    )
    files = result.scalars().all()
    return [
        FileResponse(
            id=str(f.id),
            module=f.module,
            filename=f.filename,
            file_hash=f.file_hash,
            ingest_status=f.ingest_status,
            ingest_error=f.ingest_error,
            uploaded_at=f.uploaded_at.isoformat(),
        )
        for f in files
    ]
