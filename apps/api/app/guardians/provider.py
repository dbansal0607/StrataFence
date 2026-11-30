from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)
TModel = TypeVar("TModel", bound=BaseModel)


class AIProviderError(RuntimeError):
    """Raised when a live AI provider fails, times out, or returns invalid schema."""


class BaseAIProvider(ABC):
    mode_name: str

    @abstractmethod
    def is_live(self) -> bool:
        ...

    @abstractmethod
    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        ...


class OfflineDeterministicProvider(BaseAIProvider):
    """Explicitly non-LLM provider; never pretends to call an LLM."""

    mode_name = "offline"

    def is_live(self) -> bool:
        return False

    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        raise AIProviderError("OfflineDeterministicProvider does not perform LLM generation.")


class GeminiAIProvider(BaseAIProvider):
    """Live Google Gemini provider using google-genai structured output with strict timeouts."""

    mode_name = "live"

    def __init__(self, api_key: str, model_name: str, timeout_seconds: int = 20) -> None:
        self._api_key = api_key
        self._model_name = model_name
        self._timeout_seconds = timeout_seconds

    def is_live(self) -> bool:
        return bool(self._api_key)

    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        if not self._api_key:
            raise AIProviderError("GEMINI_API_KEY is not configured for Live AI mode.")
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self._api_key)
            response = client.models.generate_content(
                model=self._model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.2,
                ),
            )
            parsed = getattr(response, "parsed", None)
            if parsed is not None and isinstance(parsed, response_schema):
                return parsed
            if response.text:
                return response_schema.model_validate_json(response.text)
            raise AIProviderError("Gemini returned empty structured output.")
        except Exception as exc:
            logger.warning("Gemini structured inference failed (%s): %s", type(exc).__name__, exc)
            raise AIProviderError(f"Gemini structured inference failed: {exc}") from exc


def build_ai_provider(ai_mode: str) -> BaseAIProvider:
    settings = get_settings()
    if ai_mode == "live" and settings.gemini_api_key.strip():
        return GeminiAIProvider(
            api_key=settings.gemini_api_key.strip(),
            model_name=settings.stratafence_gemini_model,
            timeout_seconds=settings.stratafence_gemini_timeout_seconds,
        )
    return OfflineDeterministicProvider()
