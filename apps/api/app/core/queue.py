from __future__ import annotations
import redis
from rq import Queue
from app.config import get_settings

settings = get_settings()

_redis_conn = redis.from_url(settings.redis_url)
_queue = Queue("ingest", connection=_redis_conn)
_lex_queue = Queue("legislation", connection=_redis_conn)


def enqueue_ingest(file_id: str, project_id: str, module: str, storage_key: str, file_hash: str):
    _queue.enqueue(
        "worker.tasks.ingest.process_file",
        file_id=file_id,
        project_id=project_id,
        module=module,
        storage_key=storage_key,
        file_hash=file_hash,
        job_timeout=600,
    )


def enqueue_lex_fetch(project_id: str, act_name: str, lex_url: str) -> str:
    job = _lex_queue.enqueue(
        "worker.tasks.legislation.fetch_lex_snapshot",
        project_id=project_id,
        act_name=act_name,
        lex_url=lex_url,
        job_timeout=300,
    )
    return job.id
