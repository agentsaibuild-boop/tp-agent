from __future__ import annotations
import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models.project import Project, ProjectFile
from app.models.user import User
from app.core.auth import get_current_user

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str
    location: str | None = None
    description: str | None = None
    contracting_authority: str | None = None
    tender_date: str | None = None  # YYYY-MM-DD
    meta_json: dict | None = None


class ProjectResponse(BaseModel):
    id: str
    name: str
    location: str | None
    description: str | None
    contracting_authority: str | None
    tender_date: str | None
    created_at: str

    class Config:
        from_attributes = True


CurrentUser = Annotated[User, Depends(get_current_user)]


def _project_response(p: Project) -> ProjectResponse:
    return ProjectResponse(
        id=str(p.id),
        name=p.name,
        location=p.location,
        description=p.description,
        contracting_authority=p.contracting_authority,
        tender_date=str(p.tender_date) if p.tender_date else None,
        created_at=p.created_at.isoformat(),
    )


@router.post("/", response_model=ProjectResponse, status_code=201)
async def create_project(
    body: ProjectCreate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    project = Project(
        name=body.name,
        location=body.location,
        description=body.description,
        contracting_authority=body.contracting_authority,
        tender_date=body.tender_date,
        meta_json=body.meta_json or {},
        owner_id=current_user.id,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return _project_response(project)


@router.get("/", response_model=list[ProjectResponse])
async def list_projects(current_user: CurrentUser, db: AsyncSession = Depends(get_db)):
    """Returns the current user's projects (admins see all)."""
    query = select(Project).order_by(Project.created_at.desc())
    if not current_user.is_admin:
        query = query.where(Project.owner_id == current_user.id)
    result = await db.execute(query)
    return [_project_response(p) for p in result.scalars().all()]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str, current_user: CurrentUser, db: AsyncSession = Depends(get_db)):
    try:
        pid = uuid.UUID(project_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Project not found")
    result = await db.execute(select(Project).where(Project.id == pid))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not current_user.is_admin and project.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Нямате достъп до този проект.")
    return _project_response(project)
