from __future__ import annotations
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models.outline import TPOutline
from app.models.schedule import ScheduleNormalized
from app.models.generation import Generation
from app.agents.drafting import DraftingAgent
from app.agents.verifier import VerifierAgent
from app.agents.examples import ExamplesAgent
from app.agents.legislation import LegislationAgent
from app.core.retrieval import retrieve_chunks, retrieve_lex_chunks, retrieve_example_snippets, get_embedding
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/drafting", tags=["drafting"], dependencies=[Depends(verify_project_access)])


class GenerateRequest(BaseModel):
    section_uid: str
    variant: str = "A"  # A (template) | B (from scratch)


class GenerateAllRequest(BaseModel):
    variant: str = "A"
    force: bool = False  # if False, skip sections that already have a generation


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------

async def _get_locked_sources(project_id: str, db: AsyncSession):
    """Fetch and validate locked outline + schedule. Returns (outline, schedule) or raises 409."""
    outline_result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    outline = outline_result.scalar_one_or_none()
    if not outline or not outline.status_locked:
        raise HTTPException(
            status_code=409,
            detail="Структурата на ТП не е заключена. Заключете преди генериране."
        )

    schedule_result = await db.execute(
        select(ScheduleNormalized)
        .where(ScheduleNormalized.project_id == uuid.UUID(project_id))
        .order_by(ScheduleNormalized.version.desc())
    )
    schedule = schedule_result.scalar_one_or_none()
    if not schedule or not schedule.status_locked:
        raise HTTPException(
            status_code=409,
            detail="Графикът не е заключен. Заключете преди генериране."
        )
    return outline, schedule


# ---------------------------------------------------------------------------
# Core generation logic (shared by single and generate-all)
# ---------------------------------------------------------------------------

async def _generate_one_section(
    *,
    project_id: str,
    section: dict,
    outline: TPOutline,
    schedule: ScheduleNormalized,
    variant: str,
    db: AsyncSession,
) -> dict:
    """
    Run the full pipeline for one section:
      Examples → Legislation → Drafting → Verifier → save Generation.
    Returns the generation result dict.
    """
    section_uid = section["section_uid"]
    trace_id = str(uuid.uuid4())

    # Compute embedding once — reused by all three retrieval functions (3x API call reduction)
    query_embedding = await get_embedding(section["title"])
    doc_chunks = await retrieve_chunks(project_id, module="tender_docs", query=section["title"], top_k=8, db=db, embedding=query_embedding)
    lex_chunks = await retrieve_lex_chunks(project_id, query=section["title"], top_k=5, db=db, embedding=query_embedding)
    example_snippets = await retrieve_example_snippets(project_id, query=section["title"], top_k=5, db=db, embedding=query_embedding)

    examples_agent = ExamplesAgent()
    examples_result = await examples_agent.find_relevant(
        section_title=section["title"],
        section_uid=section_uid,
        candidate_snippets=example_snippets,
        project_profile=outline.outline_json.get("project_profile", {}),
        trace_id=trace_id,
    )

    leg_agent = LegislationAgent()
    leg_result = await leg_agent.get_passages(
        section_title=section["title"],
        section_uid=section_uid,
        lex_chunks=lex_chunks,
        acts_info=[],
        trace_id=trace_id,
    )

    drafting_agent = DraftingAgent()
    draft = await drafting_agent.generate_section(
        section_uid=section_uid,
        section_title=section["title"],
        outline_version=outline.version,
        schedule_locked=schedule.status_locked,
        outline_locked=outline.status_locked,
        schedule_normalized=schedule.schedule_json,
        schedule_snapshot_id=str(schedule.schedule_snapshot_id),
        doc_chunks=doc_chunks,
        example_blocks=examples_result.get("candidates", []),
        lex_passages=leg_result.relevant_passages if hasattr(leg_result, "relevant_passages") else [],
        variant=variant,
        trace_id=trace_id,
    )

    verifier_agent = VerifierAgent()
    # Build lex_snapshots from the retrieved lex_chunks so the verifier can check
    # LEX_CITATION_NO_SNAPSHOT: each entry carries act_name + article_ref + snapshot_id.
    lex_snapshots_for_verifier = [
        {
            "act_name": chunk["act_name"],
            "article_ref": chunk["article_ref"],
            "snapshot_id": chunk["snapshot_id"],
        }
        for chunk in lex_chunks
    ]
    verification = await verifier_agent.verify_section(
        section_uid=section_uid,
        outline_version=outline.version,
        schedule_snapshot_id=str(schedule.schedule_snapshot_id),
        draft_text=draft.text,
        evidence_map=draft.evidence_map,
        schedule_normalized=schedule.schedule_json,
        doc_chunks=doc_chunks,
        lex_snapshots=lex_snapshots_for_verifier,
        outline_locked=outline.status_locked,
        schedule_locked=schedule.status_locked,
        trace_id=trace_id,
    )

    gen = Generation(
        project_id=uuid.UUID(project_id),
        section_uid=uuid.UUID(section_uid),
        variant=variant,
        text=draft.text,
        evidence_map_json=[e.model_dump() for e in draft.evidence_map],
        used_sources_json=[s.model_dump() for e in draft.evidence_map for s in e.used_sources],
        flags_json={"warnings": [w.model_dump() for w in verification.warnings]},
        outline_version=outline.version,
        schedule_snapshot_id=schedule.schedule_snapshot_id,
        trace_id=uuid.UUID(trace_id),
    )
    db.add(gen)
    await db.commit()

    return {
        "generation_id": str(gen.id),
        "trace_id": trace_id,
        "section_uid": section_uid,
        "text": draft.text,
        "evidence_map": [e.model_dump() for e in draft.evidence_map],
        "verifier": {
            "warnings": [w.model_dump() for w in verification.warnings],
            "conflicts": [c.model_dump() for c in verification.conflicts],
            "questions_to_user": [q.model_dump() for q in verification.questions_to_user],
            "needs_user_action": verification.needs_user_action,
        },
    }


# ---------------------------------------------------------------------------
# Flatten outline tree → leaf sections only
# ---------------------------------------------------------------------------

def _flatten_leaf_sections(outline_json: dict) -> list[dict]:
    """
    Return all leaf sections (sections without children).
    Parent headings are structural - their text is generated at the section level.
    """
    results = []
    for section in outline_json.get("sections", []):
        children = section.get("children", [])
        if not children:
            if section.get("section_uid"):
                results.append(section)
        else:
            results.extend(_flatten_leaf_sections({"sections": children}))
    return results


def _find_section(outline_json: dict, section_uid: str) -> dict | None:
    """Recursively find a section by section_uid."""
    for section in outline_json.get("sections", []):
        if section.get("section_uid") == section_uid:
            return section
        found = _find_section({"sections": section.get("children", [])}, section_uid)
        if found:
            return found
    return None


# ---------------------------------------------------------------------------
# POST /generate  (single section)
# ---------------------------------------------------------------------------

@router.post("/generate")
async def generate_section(project_id: str, body: GenerateRequest, db: AsyncSession = Depends(get_db)):
    """Generate text for a single section."""
    outline, schedule = await _get_locked_sources(project_id, db)

    section = _find_section(outline.outline_json, body.section_uid)
    if not section:
        raise HTTPException(status_code=404, detail=f"Section {body.section_uid} not found in outline.")

    result = await _generate_one_section(
        project_id=project_id,
        section=section,
        outline=outline,
        schedule=schedule,
        variant=body.variant,
        db=db,
    )
    return result


# ---------------------------------------------------------------------------
# POST /generate-all  (all leaf sections, streaming NDJSON)
# ---------------------------------------------------------------------------

@router.post("/generate-all")
async def generate_all_sections(
    project_id: str,
    body: GenerateAllRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate all leaf sections of the locked outline sequentially.
    Returns a streaming NDJSON response so the frontend can show real-time progress.

    Each line is one JSON object:
      {"type": "start",    "total": N}
      {"type": "progress", "section_uid": "...", "title": "...", "status": "generating|done|skipped|error",
                           "warnings": [...], "error": "..." (only on error)}
      {"type": "summary",  "total": N, "generated": N, "skipped": N, "errors": N,
                           "all_warnings": [...]}

    force=false (default): sections that already have a generation are skipped.
    force=true: regenerate everything.
    """
    # Validate locked sources BEFORE opening stream - raises 409 synchronously if not ready
    outline, schedule = await _get_locked_sources(project_id, db)
    sections = _flatten_leaf_sections(outline.outline_json)

    async def _stream():
        all_warnings: list[dict] = []
        stats = {"total": len(sections), "generated": 0, "skipped": 0, "errors": 0}

        yield json.dumps({"type": "start", "total": len(sections)}) + "\n"

        for section in sections:
            section_uid = section.get("section_uid", "")
            title = section.get("title", section_uid)

            # Skip check
            if not body.force:
                existing_result = await db.execute(
                    select(Generation)
                    .where(
                        Generation.project_id == uuid.UUID(project_id),
                        Generation.section_uid == uuid.UUID(section_uid),
                        Generation.outline_version == outline.version,
                    )
                    .limit(1)
                )
                if existing_result.scalar_one_or_none():
                    stats["skipped"] += 1
                    yield json.dumps({
                        "type": "progress",
                        "section_uid": section_uid,
                        "title": title,
                        "status": "skipped",
                        "warnings": [],
                    }) + "\n"
                    continue

            # Signal generating
            yield json.dumps({
                "type": "progress",
                "section_uid": section_uid,
                "title": title,
                "status": "generating",
                "warnings": [],
            }) + "\n"

            try:
                result = await _generate_one_section(
                    project_id=project_id,
                    section=section,
                    outline=outline,
                    schedule=schedule,
                    variant=body.variant,
                    db=db,
                )
                section_warnings = result["verifier"]["warnings"]
                all_warnings.extend(section_warnings)
                stats["generated"] += 1

                yield json.dumps({
                    "type": "progress",
                    "section_uid": section_uid,
                    "title": title,
                    "status": "done",
                    "generation_id": result["generation_id"],
                    "warnings": section_warnings,
                    "warnings_count": len(section_warnings),
                }) + "\n"

            except Exception as exc:
                stats["errors"] += 1
                yield json.dumps({
                    "type": "progress",
                    "section_uid": section_uid,
                    "title": title,
                    "status": "error",
                    "warnings": [],
                    "error": str(exc),
                }) + "\n"

        # Final summary with all consolidated warnings
        yield json.dumps({
            "type": "summary",
            **stats,
            "all_warnings": all_warnings,
        }) + "\n"

    return StreamingResponse(_stream(), media_type="application/x-ndjson")


# ---------------------------------------------------------------------------
# GET /{section_uid}  (latest generation for section)
# ---------------------------------------------------------------------------

@router.get("/{section_uid}")
async def get_generation(project_id: str, section_uid: str, db: AsyncSession = Depends(get_db)):
    try:
        suid = uuid.UUID(section_uid)
    except ValueError:
        raise HTTPException(status_code=404, detail="No generation found for this section.")
    result = await db.execute(
        select(Generation)
        .where(
            Generation.project_id == uuid.UUID(project_id),
            Generation.section_uid == suid,
        )
        .order_by(Generation.created_at.desc())
    )
    gen = result.scalar_one_or_none()
    if not gen:
        raise HTTPException(status_code=404, detail="No generation found for this section.")
    return {
        "generation_id": str(gen.id),
        "section_uid": str(gen.section_uid),
        "variant": gen.variant,
        "text": gen.text,
        "evidence_map": gen.evidence_map_json,
        "flags": gen.flags_json,
        "trace_id": str(gen.trace_id),
        "created_at": gen.created_at.isoformat(),
    }
