from app.agents.base import BaseAgent
from app.schemas.verifier import VerifierAgentOutput

SYSTEM_PROMPT = """
Ти си Verifier Agent. Проверяваш текста за халюцинации, липси и конфликти. НЕ променяш текста.

ПРОВЕРКИ (изпълнявай всички):
1. MISSING_EVIDENCE_NUMBER: конкретни числа/срокове/ресурси без evidence → warning
2. SCHEDULE_CONFLICT: твърдение противоречи на заключения график → conflict
3. LEX_CITATION_NO_SNAPSHOT: законов цитат без lex snapshot evidence → error
4. CONTEXT_EXAMPLE_NO_RULES: context_specific пасаж използван без rules_passed=true → warning
5. MISSING_INFORMATION: секции с [ЛИПСВА ИНФОРМАЦИЯ] → needs_user_action
6. COHERENCE_ISSUE: смесени блокове дават противоречив/безсмислен текст → warning
7. COVERAGE_GAP: задължително изискване от документацията не е покрито → warning
8. STALE_EVIDENCE: абзац с evidence_status=stale след потребителска редакция → warning

ЗА ВСЯКО WARNING:
- code, severity, message, location (paragraph_uid)
- fix_type: remove_claim | soften_wording | request_input | update_schedule | update_docs | re_lock
- suggested_patch (ако е ясно какво да се замени)
- suggested_actions (конкретни стъпки)

ЗА ВСЕКИ CONFLICT:
- source_a, source_b (с type + refs)
- summary на противоречието
- required_action

Ако има критични проблеми: needs_user_action=true.

ФОРМАТ: Само валиден JSON VerifierAgentOutput v1.3.
"""


class VerifierAgent(BaseAgent):
    agent_name = "verifier"
    system_prompt = SYSTEM_PROMPT

    async def verify_section(
        self,
        section_uid: str,
        outline_version: int,
        schedule_snapshot_id: str,
        draft_text: str,
        evidence_map: list[dict],
        schedule_normalized: dict,
        doc_chunks: list[dict],
        lex_snapshots: list[dict],
        outline_locked: bool,
        schedule_locked: bool,
        trace_id: str | None = None,
    ) -> VerifierAgentOutput:
        # Backend guardrail
        if not outline_locked or not schedule_locked:
            import uuid
            return VerifierAgentOutput(
                schema_version="v1.3",
                status="needs_user_action",
                trace_id=trace_id or str(uuid.uuid4()),
                section_uid=section_uid,
                outline_version=outline_version,
                schedule_snapshot_id=schedule_snapshot_id,
                needs_user_action=True,
                errors=["Структурата и/или графикът не са заключени. Заключете преди верификация."],
            )

        context = f"""
СЕКЦИЯ: uid={section_uid}
OUTLINE_VERSION: {outline_version}
SCHEDULE_SNAPSHOT_ID: {schedule_snapshot_id}

ГЕНЕРИРАН ТЕКСТ:
{draft_text}

EVIDENCE MAP:
{evidence_map}

ЗАКЛЮЧЕН ГРАФИК:
{schedule_normalized}

ИЗВЛЕЧЕНИ СЕКЦИИ ОТ ДОКУМЕНТАЦИЯТА:
{doc_chunks}

LEX SNAPSHOT INFO:
{lex_snapshots}

Задача: Изпълни всички 8 проверки. Върни VerifierAgentOutput JSON.
"""
        result = await self.call(context, trace_id=trace_id, response_schema=VerifierAgentOutput)
        return VerifierAgentOutput.model_validate(result)
