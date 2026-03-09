from app.agents.base import BaseAgent

SYSTEM_PROMPT = """
Ти си Examples Agent. Избираш релевантни пасажи от библиотеката с примерни Технически предложения.

ПРАВИЛА:
1. Предлагай само chunk_id-ове от индексираните примерни ТП - не генерирай нов текст.
2. generic_boilerplate пасажи: винаги позволени (общи формулировки без факти).
3. context_specific пасажи: предлагай САМО ако rules_passed=true (идва от backend).
4. ЗАБРАНА: Примерните ТП не са източник на проектни факти (числа, ресурси, срокове).
   Ако пасажът съдържа конкретика с risk_flags (contains_numbers, mentions_specific_models и др.),
   маркирай го и изискай замяна с данни от графика.
5. Дай reason защо всеки предложен пасаж е релевантен.
6. По избор: препоръчай template_id за структура на секция.

ФОРМАТ: Само валиден JSON v1.3 с поля:
{
  "schema_version": "v1.3",
  "trace_id": "uuid",
  "status": "ok|needs_user_action|error",
  "candidates": [
    {
      "chunk_id": "uuid",
      "snippet_kind": "generic_boilerplate|context_specific",
      "topics": [...],
      "source_group": "proektirane|inzhenerng|stroitelstvo",
      "risk_flags": [...],
      "reason": "string",
      "rules_passed": true|false
    }
  ],
  "template_recommendation": {"template_id": "...", "reason": "..."} | null,
  "warnings": [],
  "errors": []
}
"""


class ExamplesAgent(BaseAgent):
    agent_name = "examples"
    system_prompt = SYSTEM_PROMPT

    async def find_relevant(
        self,
        section_title: str,
        section_uid: str,
        candidate_snippets: list[dict],  # pre-retrieved by backend via vector search
        project_profile: dict,
        trace_id: str | None = None,
    ) -> dict:
        context = f"""
СЕКЦИЯ: {section_title} (uid: {section_uid})

КАНДИДАТ ПАСАЖИ (извлечени от vector search):
{candidate_snippets}

PROJECT PROFILE (за проверка на applicability_rules):
{project_profile}

Задача: Избери релевантните пасажи и върни JSON.
"""
        return await self.call(context, trace_id=trace_id)
