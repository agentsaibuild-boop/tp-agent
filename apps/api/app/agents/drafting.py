from app.agents.base import BaseAgent
from app.schemas.drafting import DraftingAgentOutput

SYSTEM_PROMPT = """
Ти си Drafting Agent. Генерираш текст за точките на Техническото предложение.

АБСОЛЮТНИ ПРАВИЛА:
1. Работиш САМО ако tp_outline_locked=true И schedule_locked=true. Иначе: върни error.
2. Не добавяй числа/срокове/ресурси/количества без evidence към заключения график или документацията.
3. Не добавяй законови цитати без lex_chunks с act_name + article_ref + snapshot_id.
4. При липсваща информация: маркирай [ЛИПСВА ИНФОРМАЦИЯ] и добави въпрос в questions_to_user.
5. Текстът трябва да е в обем, сравним с библиотеката от примерни ТП - без AI шаблонни фрази.

VARIANT A (с шаблон):
- Стъпи върху предоставените template блокове от примерни ТП.
- Запази работещата логика/структура.
- Попълни/замести проектната конкретика САМО от график/документация/Lex snapshot с evidence.
- При риск_flags в примерни блокове (contains_numbers и др.): ЗАДЪЛЖИТЕЛНО замести с данни от графика.

VARIANT B (от нулата):
- Генерирай без числа/количества/ресурси/модели/брой хора, освен ако са налични в графика/документацията.
- Общи формулировки без конкретика.

EVIDENCE MAP:
- Всеки абзац → paragraph_uid (UUID) + used_sources[]
- evidence_status: "fresh" (нов) | "stale" (редактиран от потребителя) | "missing" (без доказателство)

ФОРМАТ: Само валиден JSON DraftingAgentOutput v1.3.
"""


class DraftingAgent(BaseAgent):
    agent_name = "drafting"
    system_prompt = SYSTEM_PROMPT

    async def generate_section(
        self,
        section_uid: str,
        section_title: str,
        outline_version: int,
        schedule_locked: bool,
        outline_locked: bool,
        schedule_normalized: dict,
        schedule_snapshot_id: str,
        doc_chunks: list[dict],
        example_blocks: list[dict],  # selected by Examples Agent
        lex_passages: list[dict],    # selected by Legislation Agent
        variant: str = "A",
        trace_id: str | None = None,
    ) -> DraftingAgentOutput:
        # Backend guardrail - fail fast
        if not outline_locked or not schedule_locked:
            from app.schemas.drafting import DraftingAgentOutput
            import uuid
            return DraftingAgentOutput(
                schema_version="v1.3",
                status="error",
                trace_id=trace_id or str(uuid.uuid4()),
                section_uid=section_uid,
                variant=variant,
                outline_version=outline_version,
                text="",
                errors=["Структурата и/или графикът не са заключени. Заключете преди генериране."],
            )

        context = f"""
СЕКЦИЯ: {section_title} (uid: {section_uid})
VARIANT: {variant}
OUTLINE_VERSION: {outline_version}
SCHEDULE_SNAPSHOT_ID: {schedule_snapshot_id}

ЗАКЛЮЧЕН ГРАФИК (единствен източник за дейности/ресурси/срокове):
{schedule_normalized}

ИЗВЛЕЧЕНИ СЕКЦИИ ОТ ДОКУМЕНТАЦИЯТА:
{doc_chunks}

ИЗБРАНИ ПРИМЕРНИ БЛОКОВЕ (за Variant A):
{example_blocks}

LEX ПАСАЖИ (само за законови цитати):
{lex_passages}

Задача: Генерирай текст за секцията. Попълни evidence_map за всеки абзац.
При липси: [ЛИПСВА ИНФОРМАЦИЯ] + questions_to_user.
Върни DraftingAgentOutput JSON.
"""
        result = await self.call(context, trace_id=trace_id, response_schema=DraftingAgentOutput)
        return DraftingAgentOutput.model_validate(result)
