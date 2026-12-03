import json
from collections.abc import Mapping
from dataclasses import dataclass
from threading import BoundedSemaphore
from typing import Protocol

import anyio
import httpx2

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.services.observability import measure

MAX_RESPONSE_BYTES = 65536


@dataclass(frozen=True)
class ProviderCompletion:
    content: str
    load_ms: float | None = None
    decode_ms: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class AnswerProvider(Protocol):
    async def generate(self, system: str, prompt: str, schema: dict) -> ProviderCompletion: ...


class OllamaAnswerProvider:
    def __init__(self, settings: Settings):
        self.origin = str(settings.answer_ollama_origin)
        self.model = settings.answer_model
        self.timeout = settings.answer_timeout_seconds
        self.context_tokens = settings.answer_context_tokens
        self.keep_alive = settings.answer_keep_alive_seconds
        self.slot = BoundedSemaphore(1)

    async def generate(self, system: str, prompt: str, schema: dict) -> ProviderCompletion:
        if not self.slot.acquire(blocking=False):
            with measure("generation"):
                raise ApiError(503, "answer_provider_busy", "The local answer model is busy.")
        try:
            family = "Gemma 3" if (self.model or "").split(":")[0] == "gemma3" else "Other local model"
            with measure("generation", model=family) as span:
                result = await self._generate(system, prompt, schema)
                span.input_tokens = result.input_tokens
                span.output_tokens = result.output_tokens
                return result
        finally:
            self.slot.release()

    async def _generate(self, system: str, prompt: str, schema: dict) -> ProviderCompletion:
        try:
            with anyio.fail_after(self.timeout):
                async with httpx2.AsyncClient(base_url=self.origin, trust_env=False, follow_redirects=False) as client:
                    info = await self._post(client, "/api/show", {"model": self.model})
                    details = info.get("details")
                    if (
                        info.get("remote_host") or info.get("remote_model")
                        or not isinstance(details, dict) or details.get("format") != "gguf"
                        or not info.get("model_info")
                    ):
                        raise self._unavailable()
                    reply = await self._post(client, "/api/chat", {
                        "model": self.model, "stream": False, "format": schema, "keep_alive": self.keep_alive,
                        "options": {"temperature": 0, "num_ctx": self.context_tokens, "num_predict": 240},
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                    })
                    message = reply.get("message")
                    if (
                        reply.get("done") is not True or reply.get("done_reason") == "length"
                        or not isinstance(message, dict) or message.get("tool_calls")
                        or not isinstance(message.get("content"), str)
                    ):
                        raise self._invalid_response()
                    return ProviderCompletion(
                        message["content"], self._milliseconds(reply.get("load_duration")),
                        self._milliseconds(reply.get("eval_duration")),
                        self._tokens(reply.get("prompt_eval_count")), self._tokens(reply.get("eval_count")),
                    )
        except (TimeoutError, httpx2.TimeoutException):
            raise ApiError(504, "answer_provider_timeout", "The local answer model timed out.") from None
        except httpx2.RequestError:
            raise self._unavailable() from None

    async def _post(self, client: httpx2.AsyncClient, path: str, payload: Mapping) -> dict:
        async with client.stream("POST", path, json=payload, timeout=self.timeout) as response:
            if response.status_code != 200:
                raise self._unavailable()
            content = bytearray()
            async for part in response.aiter_bytes():
                if len(content) + len(part) > MAX_RESPONSE_BYTES:
                    raise self._invalid_response()
                content.extend(part)
        try:
            value = json.loads(content)
        except (ValueError, UnicodeError):
            raise self._invalid_response() from None
        if not isinstance(value, dict):
            raise self._invalid_response()
        return value

    @staticmethod
    def _tokens(value: object) -> int | None:
        return value if type(value) is int and 0 <= value <= 1_000_000 else None

    @staticmethod
    def _milliseconds(value: object) -> float | None:
        return round(value / 1_000_000, 2) if type(value) is int and value >= 0 else None

    @staticmethod
    def _invalid_response() -> ApiError:
        return ApiError(502, "invalid_answer_provider_response", "The local answer model returned an invalid response.")

    @staticmethod
    def _unavailable() -> ApiError:
        return ApiError(503, "answer_provider_unavailable", "The local answer model is unavailable.")
