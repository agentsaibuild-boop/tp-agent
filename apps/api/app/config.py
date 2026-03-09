from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://tp_user:tp_pass@localhost:5432/tp_db"
    redis_url: str = "redis://localhost:6379/0"

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "tp-files"
    minio_secure: bool = False

    openai_api_key: str = ""
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o"

    schema_version: str = "v1.3"
    secret_key: str = "change-me-in-production"

    # Retrieval budgets
    retrieval_top_k: int = 8
    retrieval_max_chars: int = 12000
    token_budget_per_call: int = 4000

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()
