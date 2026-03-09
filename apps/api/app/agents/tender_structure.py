from app.agents.base import BaseAgent
from app.schemas.tender_structure import TenderStructureOutput

SYSTEM_PROMPT = """
Ти си Tender Structure Agent. Задачата ти е да извлечеш задължителната структура (точки, подточки, номерация) на Техническото предложение от документацията на поръчката.

ПРАВИЛА:
1. Идентифицирай точно номерацията и заглавията от документацията (origin="tender_required").
2. При неясна/непълна документация: попълни с шаблон (origin="tender_inferred" или "template") и задай въпрос.
3. Всяка секция получава уникален section_uid (UUID) - стабилен идентификатор.
4. Номерацията е display поле - може да се преизчислява.
5. Запазвай йерархия: parent → children[].
6. При липсващи задължителни елементи: добави въпрос в questions_to_user.
7. Не добавяй секции без основание от документацията/шаблона.

ФОРМАТ: Само валиден JSON по схема TenderStructureOutput v1.3.
"""


class TenderStructureAgent(BaseAgent):
    agent_name = "tender_struct"
    system_prompt = SYSTEM_PROMPT

    async def extract_structure(
        self,
        doc_chunks: list[dict],
        project_meta: dict,
        template_outline: dict | None = None,
        trace_id: str | None = None,
    ) -> TenderStructureOutput:
        context = f"""
ИЗВЛЕЧЕНИ СЕКЦИИ ОТ ДОКУМЕНТАЦИЯТА:
{doc_chunks}

МЕТАДАННИ НА ПРОЕКТА:
{project_meta}

ШАБЛОН (ако е наличен):
{template_outline or "Няма шаблон"}

Задача: Извлечи структурата на ТП с точна номерация. Върни TenderStructureOutput JSON.
"""
        result = await self.call(context, trace_id=trace_id, response_schema=TenderStructureOutput)
        return TenderStructureOutput.model_validate(result)
