from __future__ import annotations
import os
from openai import AsyncOpenAI


class OpenAIProvider:
    """OpenAI provider - supports chat completions with JSON mode."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))

    async def complete(
        self,
        system: str,
        user: str,
        model: str = "gpt-4o",
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        response = await self.client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},  # enforce JSON output
        )
        return response.choices[0].message.content or ""

    async def complete_with_history(
        self,
        system: str,
        messages: list[dict],  # [{"role": "user"|"assistant", "content": str}, ...]
        model: str = "gpt-4o",
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        """Multi-turn completion. Conversation history is passed as messages array."""
        response = await self.client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system}] + messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or ""
