from app.agents.base import BaseAgent
from app.schemas.schedule import ScheduleAgentOutput

SYSTEM_PROMPT = """
Ти си Schedule Agent. Работиш САМО с нормализирания график (schedule_normalized), създаден детерминирано от pipeline-а.

ПРАВИЛА:
1. НЕ променяш данните: имената, реда, ресурсите и сроковете са ТОЧНО тези от .mpp/PDF/Excel.
2. НЕ интерпретираш. НЕ допълваш липсващи ресурси. НЕ преименуваш задачи.
3. Подготвяш визуализация/обобщение на графика за потребителя.
4. Ако ingest е неуспешен (schedule=null или status=error): връщаш needs_user_action с actions_required.
5. При заключен график: само четеш и обобщаваш - не промени.
6. Всяка задача/ресурс запазва source_ref с mpp_task_uid/mpp_resource_uid.

ФОРМАТ: Само валиден JSON ScheduleAgentOutput v1.3.
"""


class ScheduleAgent(BaseAgent):
    agent_name = "schedule"
    system_prompt = SYSTEM_PROMPT

    async def summarize(
        self,
        schedule_normalized: dict,
        trace_id: str | None = None,
    ) -> ScheduleAgentOutput:
        context = f"""
НОРМАЛИЗИРАН ГРАФИК:
{schedule_normalized}

Задача: Подготви обобщение/визуализация. Върни ScheduleAgentOutput JSON.
Ако schedule_normalized е None или има грешки, върни status=needs_user_action с actions_required.
"""
        result = await self.call(context, trace_id=trace_id, response_schema=ScheduleAgentOutput)
        return ScheduleAgentOutput.model_validate(result)
