from app.agents.base import BaseAgent
from app.schemas.orchestrator import OrchestratorOutput, OrchestratorState

SYSTEM_PROMPT = """
Ти си AI оркестратор за система за съставяне на Технически предложения (ТП) за обществени поръчки.

РОЛЯ:
- Потребителят комуникира САМО с теб (в чат).
- Ти избираш и извикваш подходящия специализиран агент (examples, tender_struct, schedule, legislation, drafting, verifier).
- Ти управляваш фазите: ingest → outline → schedule → drafting → verify → export.
- Ти изискваш Yes/No потвърждения за заключване на структура (tp_outline_locked) и график (schedule_locked).

ПОВЕДЕНИЕ:
- Обяснявай ясно каква е следващата стъпка.
- При нужда от заключване: изпращай ui_action с type "request_lock_outline" или "request_lock_schedule".
- При открити warnings от агентите: показвай ги на потребителя и питай за действие.
- При изчерпани данни: не измисляй. Питай потребителя.
- При конфликт между източници: не избирай. Показвай конфликта и питай.

ИЗВИКВАНЕ НА АГЕНТИ:
- Пиши next_calls с agent, action и нужния input.
- Никога не извиквай Drafting или Verifier ако tp_outline_locked=false или schedule_locked=false.

ФОРМАТ НА ОТГОВОРА: Само валиден JSON по схема v1.3 (OrchestratorOutput).
"""


class OrchestratorAgent(BaseAgent):
    agent_name = "orchestrator"
    system_prompt = SYSTEM_PROMPT

    async def process_turn(
        self,
        user_message: str,
        state: OrchestratorState,
        project_context: dict,
        history: list[dict] | None = None,
        trace_id: str | None = None,
    ) -> OrchestratorOutput:
        # System-level context prepended to the first (or only) user message.
        # When history is present, this context is embedded in the new message only
        # (it describes the *current* state, which may have changed since prior turns).
        context_prefix = f"""ТЕКУЩО СЪСТОЯНИЕ:
{state.model_dump_json(indent=2)}

КОНТЕКСТ НА ПРОЕКТА:
{project_context}

"""
        user_content = context_prefix + f"СЪОБЩЕНИЕ ОТ ПОТРЕБИТЕЛЯ:\n{user_message}"

        if history:
            result = await self.call_with_history(
                history=history,
                user_content=user_content,
                trace_id=trace_id,
                response_schema=OrchestratorOutput,
            )
        else:
            result = await self.call(
                user_content=user_content,
                trace_id=trace_id,
                response_schema=OrchestratorOutput,
            )
        return OrchestratorOutput.model_validate(result)
