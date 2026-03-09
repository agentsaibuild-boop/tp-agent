"""
Legislation router - Lex.bg URL submission and snapshot management.

NO caching: every POST triggers a fresh HTTP fetch from Lex.bg,
even if the same URL was fetched before. Snapshots are immutable/append-only.

Endpoints:
  POST   /projects/{id}/legislation                  - submit URL → enqueue fetch
  GET    /projects/{id}/legislation                  - list snapshots (newest first)
  GET    /projects/{id}/legislation/suggest          - detect law citations in project docs
  GET    /projects/{id}/legislation/{snapshot_id}    - snapshot detail
  GET    /projects/{id}/legislation/{snapshot_id}/chunks
  DELETE /projects/{id}/legislation/{snapshot_id}
"""
from __future__ import annotations
import re
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select, func, delete, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.legislation import LexSnapshot, LexChunk
from app.models.chunk import ExtractedChunk
from app.core.queue import enqueue_lex_fetch
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/legislation", tags=["legislation"], dependencies=[Depends(verify_project_access)])


# --------------------------------------------------------------------------
# Known Bulgarian laws commonly cited in public procurement TPs.
# These are used to suggest which acts to fetch.
# URLs are NOT hardcoded - user must supply the correct Lex.bg permalink.
# --------------------------------------------------------------------------
KNOWN_LAWS: list[dict] = [
    {"abbr": "ЗОП",    "full_name": "Закон за обществените поръчки",               "patterns": ["ЗОП", "Закон за обществените поръчки"]},
    {"abbr": "ППЗОП",  "full_name": "Правилник за прилагане на ЗОП",               "patterns": ["ППЗОП", "Правилник за прилагане на закона за обществените поръчки"]},
    {"abbr": "ЗУТ",    "full_name": "Закон за устройство на територията",           "patterns": ["ЗУТ", "Закон за устройство на територията"]},
    {"abbr": "ЗКИР",   "full_name": "Закон за кадастъра и имотния регистър",        "patterns": ["ЗКИР", "Закон за кадастъра"]},
    {"abbr": "ЗЕ",     "full_name": "Закон за енергетиката",                        "patterns": ["ЗЕ", "Закон за енергетиката"]},
    {"abbr": "ЗЕВИ",   "full_name": "Закон за енергията от възобновяеми източници", "patterns": ["ЗЕВИ", "Закон за енергията от възобновяеми"]},
    {"abbr": "ЗВ",     "full_name": "Закон за водите",                              "patterns": ["ЗВ", "Закон за водите"]},
    {"abbr": "ЗООС",   "full_name": "Закон за опазване на околната среда",          "patterns": ["ЗООС", "Закон за опазване на околната среда"]},
    {"abbr": "ЗДП",    "full_name": "Закон за движението по пътищата",              "patterns": ["ЗДП", "Закон за движението по пътищата"]},
    {"abbr": "ЗЖП",    "full_name": "Закон за железопътния транспорт",              "patterns": ["ЗЖП", "Закон за железопътния транспорт"]},
    {"abbr": "ЗМИП",   "full_name": "Закон за мерките срещу изпирането на пари",   "patterns": ["ЗМИП", "Закон за мерките срещу изпирането"]},
    {"abbr": "КТ",     "full_name": "Кодекс на труда",                              "patterns": ["КТ", "Кодекс на труда"]},
    {"abbr": "ЗБУТ",   "full_name": "Закон за здравословни и безопасни условия на труд", "patterns": ["ЗБУТ", "здравословни и безопасни условия"]},
    {"abbr": "ЗНА",    "full_name": "Закон за нормативните актове",                 "patterns": ["ЗНА", "Закон за нормативните актове"]},
    {"abbr": "ЗС",     "full_name": "Закон за собствеността",                       "patterns": ["ЗС", "Закон за собствеността"]},
    {"abbr": "ЗДДС",   "full_name": "Закон за данък върху добавената стойност",    "patterns": ["ЗДДС", "Закон за данък върху добавената стойност"]},
]


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------

class LexFetchRequest(BaseModel):
    act_name: str
    lex_url: str

    @field_validator("lex_url")
    @classmethod
    def must_be_lex_bg(cls, v: str) -> str:
        if "lex.bg" not in v:
            raise ValueError("URL трябва да е от lex.bg")
        if not v.startswith("http"):
            raise ValueError("URL трябва да започва с http/https")
        return v

    @field_validator("act_name")
    @classmethod
    def act_name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("act_name не може да е празно")
        return v


class LexFetchResponse(BaseModel):
    job_id: str
    message: str


class LexSnapshotSummary(BaseModel):
    id: uuid.UUID
    snapshot_id: uuid.UUID
    act_name: str
    lex_url: str
    fetched_at: str
    content_hash: str
    chunk_count: int
    verification_warnings: list[str]


class LexSnapshotDetail(LexSnapshotSummary):
    storage_keys: dict
    parser_version: str


class LexChunkOut(BaseModel):
    id: uuid.UUID
    article_ref: str
    text: str


class DetectedLaw(BaseModel):
    abbr: str
    full_name: str
    citation_count: int
    already_fetched: bool
    lex_search_url: str  # pre-filled search on lex.bg for convenience


class SuggestResponse(BaseModel):
    detected: list[DetectedLaw]
    note: str


# --------------------------------------------------------------------------
# POST /projects/{project_id}/legislation
# Always triggers a fresh fetch - no deduplication, no content-hash check.
# --------------------------------------------------------------------------

@router.post("", response_model=LexFetchResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_lex_url(
    project_id: uuid.UUID,
    body: LexFetchRequest,
    db: AsyncSession = Depends(get_db),
):
    job_id = enqueue_lex_fetch(
        project_id=str(project_id),
        act_name=body.act_name,
        lex_url=body.lex_url,
    )
    return LexFetchResponse(
        job_id=job_id,
        message=(
            f"Заявката за '{body.act_name}' е поставена на опашка. "
            f"Fetch е винаги свеж - без кеш. "
            f"Проверка на H1 и цялостност на страницата ще бъде извършена автоматично."
        ),
    )


# --------------------------------------------------------------------------
# GET /projects/{project_id}/legislation
# List all snapshots, newest first, with chunk counts and warnings.
# --------------------------------------------------------------------------

@router.get("", response_model=list[LexSnapshotSummary])
async def list_snapshots(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(LexSnapshot)
        .where(LexSnapshot.project_id == project_id)
        .order_by(LexSnapshot.fetched_at.desc())
    )
    snapshots = result.scalars().all()

    if not snapshots:
        return []

    snapshot_ids = [s.snapshot_id for s in snapshots]
    counts_result = await db.execute(
        select(LexChunk.snapshot_id, func.count(LexChunk.id).label("cnt"))
        .where(LexChunk.project_id == project_id)
        .where(LexChunk.snapshot_id.in_(snapshot_ids))
        .group_by(LexChunk.snapshot_id)
    )
    counts = {row.snapshot_id: row.cnt for row in counts_result}

    return [
        LexSnapshotSummary(
            id=s.id,
            snapshot_id=s.snapshot_id,
            act_name=s.act_name,
            lex_url=s.lex_url,
            fetched_at=s.fetched_at.isoformat(),
            content_hash=s.content_hash,
            chunk_count=counts.get(s.snapshot_id, 0),
            verification_warnings=s.verification_warnings or [],
        )
        for s in snapshots
    ]


# --------------------------------------------------------------------------
# GET /projects/{project_id}/legislation/suggest
# Scan extracted_chunks for known law citations → suggest which acts to fetch.
# IMPORTANT: must be declared BEFORE /{snapshot_id} to avoid route conflict.
# --------------------------------------------------------------------------

@router.get("/suggest", response_model=SuggestResponse)
async def suggest_laws(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    # Find already-fetched act names for this project
    fetched_result = await db.execute(
        select(LexSnapshot.act_name)
        .where(LexSnapshot.project_id == project_id)
    )
    fetched_names = {row[0].lower() for row in fetched_result}

    # Count citations for each known law in parallel using ILIKE on extracted_chunks
    async def count_citations(law: dict) -> DetectedLaw:
        conditions = [
            ExtractedChunk.text.ilike(f"%{pattern}%")
            for pattern in law["patterns"]
        ]
        result = await db.execute(
            select(func.count(ExtractedChunk.id))
            .where(ExtractedChunk.project_id == project_id)
            .where(or_(*conditions))
        )
        count = result.scalar() or 0

        already = any(
            law["abbr"].lower() in name or law["full_name"].lower() in name
            for name in fetched_names
        )

        return DetectedLaw(
            abbr=law["abbr"],
            full_name=law["full_name"],
            citation_count=count,
            already_fetched=already,
            lex_search_url=f"https://lex.bg/bg/search?q={law['abbr']}",
        )

    results = []
    for law in KNOWN_LAWS:
        results.append(await count_citations(law))

    # Return only laws that have at least 1 citation, sorted by count desc
    detected = sorted(
        [r for r in results if r.citation_count > 0],
        key=lambda x: x.citation_count,
        reverse=True,
    )

    return SuggestResponse(
        detected=detected,
        note=(
            "Списъкът е базиран на цитирания в качените документи. "
            "Открий правилния URL на Lex.bg и го подай ръчно - "
            "системата ще го изтегли свежо без кеш."
        ),
    )


# --------------------------------------------------------------------------
# GET /projects/{project_id}/legislation/{snapshot_id}
# --------------------------------------------------------------------------

@router.get("/{snapshot_id}", response_model=LexSnapshotDetail)
async def get_snapshot(
    project_id: uuid.UUID,
    snapshot_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(LexSnapshot)
        .where(LexSnapshot.project_id == project_id)
        .where(LexSnapshot.snapshot_id == snapshot_id)
    )
    snap = result.scalar_one_or_none()
    if not snap:
        raise HTTPException(status_code=404, detail="Snapshot не е намерен")

    count_result = await db.execute(
        select(func.count(LexChunk.id))
        .where(LexChunk.snapshot_id == snapshot_id)
    )
    chunk_count = count_result.scalar() or 0

    return LexSnapshotDetail(
        id=snap.id,
        snapshot_id=snap.snapshot_id,
        act_name=snap.act_name,
        lex_url=snap.lex_url,
        fetched_at=snap.fetched_at.isoformat(),
        content_hash=snap.content_hash,
        chunk_count=chunk_count,
        verification_warnings=snap.verification_warnings or [],
        storage_keys=snap.storage_keys or {},
        parser_version=snap.parser_version or "1.0",
    )


# --------------------------------------------------------------------------
# GET /projects/{project_id}/legislation/{snapshot_id}/chunks
# --------------------------------------------------------------------------

@router.get("/{snapshot_id}/chunks", response_model=list[LexChunkOut])
async def list_chunks(
    project_id: uuid.UUID,
    snapshot_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(LexChunk)
        .where(LexChunk.project_id == project_id)
        .where(LexChunk.snapshot_id == snapshot_id)
        .order_by(LexChunk.article_ref)
    )
    chunks = result.scalars().all()
    return [
        LexChunkOut(id=c.id, article_ref=c.article_ref, text=c.text)
        for c in chunks
    ]


# --------------------------------------------------------------------------
# DELETE /projects/{project_id}/legislation/{snapshot_id}
# Removes snapshot + chunks from DB.
# MinIO files remain (immutable by design).
# --------------------------------------------------------------------------

@router.delete("/{snapshot_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_snapshot(
    project_id: uuid.UUID,
    snapshot_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(LexSnapshot)
        .where(LexSnapshot.project_id == project_id)
        .where(LexSnapshot.snapshot_id == snapshot_id)
    )
    snap = result.scalar_one_or_none()
    if not snap:
        raise HTTPException(status_code=404, detail="Snapshot не е намерен")

    await db.execute(
        delete(LexChunk).where(LexChunk.snapshot_id == snapshot_id)
    )
    await db.delete(snap)
    await db.commit()
