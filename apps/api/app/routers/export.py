from __future__ import annotations
import uuid
import io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.outline import TPOutline
from app.models.generation import Generation
from app.core.docx_export import build_docx
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/export", tags=["export"], dependencies=[Depends(verify_project_access)])


@router.get("/precheck")
async def pre_export_check(project_id: str, db: AsyncSession = Depends(get_db)):
    """
    Pre-export check: scan for [ЛИПСВА ИНФОРМАЦИЯ], stale evidence, unresolved conflicts.
    Returns list of issues. Export is blocked if critical issues exist.
    """
    outline_result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    outline = outline_result.scalar_one_or_none()
    if not outline or not outline.status_locked:
        raise HTTPException(status_code=409, detail="Структурата не е заключена.")

    gens_result = await db.execute(
        select(Generation)
        .where(Generation.project_id == uuid.UUID(project_id))
    )
    gens = gens_result.scalars().all()

    issues = []
    blocking = False

    for gen in gens:
        if "[ЛИПСВА ИНФОРМАЦИЯ]" in gen.text:
            issues.append({
                "type": "missing_info",
                "section_uid": str(gen.section_uid),
                "message": "Секцията съдържа [ЛИПСВА ИНФОРМАЦИЯ]",
                "blocking": True,
            })
            blocking = True

        # Check stale evidence
        for ev in gen.evidence_map_json or []:
            if ev.get("evidence_status") == "stale":
                issues.append({
                    "type": "stale_evidence",
                    "section_uid": str(gen.section_uid),
                    "paragraph_uid": ev.get("paragraph_uid"),
                    "message": "Абзацът е редактиран - необходима е повторна Verifier проверка.",
                    "blocking": False,
                })

        # Check verifier warnings
        for w in (gen.flags_json or {}).get("warnings", []):
            if w.get("severity") in ("error", "critical"):
                issues.append({
                    "type": "verifier_error",
                    "section_uid": str(gen.section_uid),
                    "code": w.get("code"),
                    "message": w.get("message"),
                    "blocking": True,
                })
                blocking = True

    return {
        "can_export": not blocking,
        "blocking": blocking,
        "issues": issues,
        "issue_count": len(issues),
    }


@router.get("/docx")
async def export_docx(
    project_id: str,
    force: bool = False,  # force=true bypasses blocking check
    db: AsyncSession = Depends(get_db),
):
    """Generate and download .docx. Blocked if critical issues exist (unless force=true)."""
    if not force:
        precheck = await pre_export_check(project_id, db)
        if precheck["blocking"]:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Експортът е блокиран поради нерешени проблеми.",
                    "issues": precheck["issues"],
                }
            )

    outline_result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    outline = outline_result.scalar_one_or_none()

    gens_result = await db.execute(
        select(Generation)
        .where(Generation.project_id == uuid.UUID(project_id))
    )
    gens = gens_result.scalars().all()

    # Build generations map: section_uid -> latest generation
    gen_map = {}
    for gen in gens:
        sid = str(gen.section_uid)
        if sid not in gen_map or gen.created_at > gen_map[sid].created_at:
            gen_map[sid] = gen

    docx_bytes = build_docx(
        outline_json=outline.outline_json,
        gen_map={k: {"text": v.text} for k, v in gen_map.items()},
        project_meta={"project_id": project_id, "generated_at": datetime.now(timezone.utc).isoformat()},
    )

    filename = f"TP_{project_id[:8]}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.docx"
    return StreamingResponse(
        io.BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
