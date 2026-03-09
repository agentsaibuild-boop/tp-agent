from __future__ import annotations
import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.database import get_db
from app.models.project import Project
from app.models.outline import TPOutline
from app.models.schedule import ScheduleNormalized
from app.models.chat import ChatMessage
from app.agents.orchestrator import OrchestratorAgent
from app.schemas.orchestrator import OrchestratorState
from app.core.auth import verify_project_access

router = APIRouter(prefix="/projects/{project_id}/chat", tags=["chat"], dependencies=[Depends(verify_project_access)])

# Maximum previous turns sent to the LLM (user + assistant = 2 messages per turn)
MAX_HISTORY_TURNS = 20


class ChatTurn(BaseModel):
    message: str
    trace_id: str | None = None


class ChatHistoryItem(BaseModel):
    id: str
    role: str
    content: str
    ui_actions: list
    warnings: list
    created_at: str


@router.get("/history", response_model=list[ChatHistoryItem])
async def get_chat_history(
    project_id: str,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """Return the last N messages for the project, oldest first (for UI replay)."""
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.project_id == uuid.UUID(project_id))
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
    )
    messages = result.scalars().all()
    return [
        ChatHistoryItem(
            id=str(m.id),
            role=m.role,
            content=m.content,
            ui_actions=m.ui_actions_json or [],
            warnings=m.warnings_json or [],
            created_at=m.created_at.isoformat(),
        )
        for m in reversed(messages)
    ]


@router.post("/")
async def chat(
    project_id: str,
    body: ChatTurn,
    db: AsyncSession = Depends(get_db),
    project: Project = Depends(verify_project_access),
):
    """
    Send a message to the Orchestrator Agent.
    Loads conversation history from DB and passes it to the LLM.
    Persists both the user message and the assistant response.
    """

    outline_result = await db.execute(
        select(TPOutline)
        .where(TPOutline.project_id == uuid.UUID(project_id))
        .order_by(TPOutline.version.desc())
    )
    outline = outline_result.scalar_one_or_none()

    schedule_result = await db.execute(
        select(ScheduleNormalized)
        .where(ScheduleNormalized.project_id == uuid.UUID(project_id))
        .order_by(ScheduleNormalized.version.desc())
    )
    schedule = schedule_result.scalar_one_or_none()

    if not outline:
        phase = "ingest"
    elif not outline.status_locked:
        phase = "outline"
    elif not schedule or not schedule.status_locked:
        phase = "schedule"
    else:
        phase = "drafting"

    state = OrchestratorState(
        phase=phase,
        tp_outline_locked=outline.status_locked if outline else False,
        schedule_locked=schedule.status_locked if schedule else False,
        outline_version=outline.version if outline else 0,
        schedule_snapshot_id=str(schedule.schedule_snapshot_id) if schedule else None,
    )

    project_context = {
        "project_id": project_id,
        "name": project.name,
        "location": project.location,
        "description": project.description,
        "tender_date": str(project.tender_date) if project.tender_date else None,
    }

    # Load recent history from DB (most recent MAX_HISTORY_TURNS turns)
    history_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.project_id == uuid.UUID(project_id))
        .order_by(ChatMessage.created_at.desc())
        .limit(MAX_HISTORY_TURNS * 2)
    )
    history_rows = list(reversed(history_result.scalars().all()))
    llm_history: list[dict] = [
        {"role": row.role, "content": row.content}
        for row in history_rows
    ]

    trace_id = body.trace_id or str(uuid.uuid4())

    # Persist user message before LLM call (ensures record even on LLM failure)
    user_msg = ChatMessage(
        id=uuid.uuid4(),
        project_id=uuid.UUID(project_id),
        role="user",
        content=body.message,
        trace_id=uuid.UUID(trace_id),
    )
    db.add(user_msg)
    await db.commit()

    agent = OrchestratorAgent()
    output = await agent.process_turn(
        user_message=body.message,
        state=state,
        project_context=project_context,
        history=llm_history,
        trace_id=trace_id,
    )

    # Persist assistant response
    assistant_msg = ChatMessage(
        id=uuid.uuid4(),
        project_id=uuid.UUID(project_id),
        role="assistant",
        content=output.assistant_message,
        ui_actions_json=[a.model_dump() for a in output.ui_actions],
        warnings_json=[w.model_dump() for w in output.warnings],
        trace_id=uuid.UUID(trace_id),
    )
    db.add(assistant_msg)
    await db.commit()

    return output.model_dump()
