"""
LLM Gateway - единен интерфейс към LLM провайдъри.
MVP: OpenAI. Сменяем без промяна на бизнес логиката.
"""
from __future__ import annotations
import os
import time
import structlog
from gateway.providers.openai import OpenAIProvider

logger = structlog.get_logger()

PROVIDERS = {
    "openai": OpenAIProvider,
}


class LLMGatewayClient:
    """
    Unified gateway. Configured via environment variables:
      LLM_PROVIDER=openai (default)
      LLM_MODEL=gpt-4o (default)
      OPENAI_API_KEY=...
    """

    def __init__(self):
        provider_name = os.getenv("LLM_PROVIDER", "openai")
        self.model = os.getenv("LLM_MODEL", "gpt-4o")

        if provider_name not in PROVIDERS:
            raise ValueError(f"Unknown LLM provider: {provider_name}. Available: {list(PROVIDERS.keys())}")

        self.provider = PROVIDERS[provider_name]()
        self._provider_name = provider_name

    async def complete_with_history(
        self,
        system: str,
        messages: list[dict],
        trace_id: str | None = None,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        """Multi-turn completion. messages = [{"role": ..., "content": ...}, ...]"""
        _model = model or self.model
        log = logger.bind(provider=self._provider_name, model=_model, trace_id=trace_id)
        log.info("llm_multiturn_request_start", turns=len(messages))

        t0 = time.monotonic()
        try:
            result = await self.provider.complete_with_history(
                system=system,
                messages=messages,
                model=_model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            elapsed = time.monotonic() - t0
            log.info("llm_multiturn_request_done", elapsed_s=round(elapsed, 2))
            return result
        except Exception as e:
            elapsed = time.monotonic() - t0
            log.error("llm_multiturn_request_error", error=str(e), elapsed_s=round(elapsed, 2))
            raise

    async def complete(
        self,
        system: str,
        user: str,
        trace_id: str | None = None,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        """
        Send a chat completion request. Returns raw string (expected to be JSON).
        Enforces JSON-only output via response_format where supported.
        """
        _model = model or self.model
        log = logger.bind(provider=self._provider_name, model=_model, trace_id=trace_id)
        log.info("llm_request_start")

        t0 = time.monotonic()
        try:
            result = await self.provider.complete(
                system=system,
                user=user,
                model=_model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            elapsed = time.monotonic() - t0
            log.info("llm_request_done", elapsed_s=round(elapsed, 2))
            return result

        except Exception as e:
            elapsed = time.monotonic() - t0
            log.error("llm_request_error", error=str(e), elapsed_s=round(elapsed, 2))
            raise
