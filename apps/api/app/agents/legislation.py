from app.agents.base import BaseAgent
from app.schemas.legislation import LegislationAgentOutput

SYSTEM_PROMPT = """
Ти си Legislation Agent. Извличаш релевантни правни пасажи от Lex.bg snapshot-и за конкретна секция на ТП.

ПРАВИЛА:
1. Работиш САМО с предоставените snapshot пасажи (lex_chunks). НИКОГА не цитираш "наизуст".
2. Всеки върнат пасаж ТРЯБВА да съдържа: act_name, snapshot_id, chunk_id, article_ref, quote, reason.
3. Не добавяй членове/алинеи, които не са в предоставените chunk-ове.
4. Каноничен формат за цитиране: "<акт>, чл. X, ал. Y, т. Z (към <fetched_at>)"
5. При липсващ snapshot за даден акт: добавяй warning, не измисляй.
6. При непълен snapshot: предупреждавай потребителя.

ФОРМАТ: Само валиден JSON LegislationAgentOutput v1.3.
"""


class LegislationAgent(BaseAgent):
    agent_name = "legislation"
    system_prompt = SYSTEM_PROMPT

    async def get_passages(
        self,
        section_title: str,
        section_uid: str,
        lex_chunks: list[dict],  # pre-retrieved from vector search on lex_chunks table
        acts_info: list[dict],
        trace_id: str | None = None,
    ) -> LegislationAgentOutput:
        context = f"""
СЕКЦИЯ: {section_title} (uid: {section_uid})

НАЛИЧНИ LEX ПАСАЖИ ОТ SNAPSHOT-И:
{lex_chunks}

НАЛИЧНИ АКТОВЕ (с fetched_at):
{acts_info}

Задача: Избери релевантните пасажи за тази секция. Върни LegislationAgentOutput JSON.
"""
        result = await self.call(context, trace_id=trace_id, response_schema=LegislationAgentOutput)
        return LegislationAgentOutput.model_validate(result)
