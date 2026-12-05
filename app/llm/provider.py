# FILE: app/llm/provider.py
# PURPOSE: Провайдеры LLM: OpenAI-совместимый, GigaChat, YandexGPT, Anthropic, custom.
# INPUT: сообщения и имя модели
# OUTPUT: текст ответа и расход токенов
# DEPENDS: httpx
# ACCEPTANCE: адаптеры подменяются фабрикой; ошибки не содержат ключей.

import base64
import importlib
import os
import time
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import httpx

from app.domain.errors import ConfigError


@dataclass
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int


class Provider:
    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        raise NotImplementedError

    async def healthcheck(self, model: str = "") -> bool:
        try:
            await self.complete(
                [{"role": "user", "content": "ping"}], model or "default"
            )
            return True
        except Exception:  # noqa: BLE001
            return False


class StubProvider(Provider):
    """Офлайн-заглушка: возвращает фиксированный ответ, ничего не вызывает."""

    def __init__(self, text: str = "нет данных") -> None:
        self.text = text

    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        return LLMResult(text=self.text, tokens_in=0, tokens_out=0)

    async def healthcheck(self, model: str = "") -> bool:
        return True


class HTTPProvider(Provider):
    """OpenAI-совместимый вызов: base_url с /chat/completions, ключ в заголовке."""

    def __init__(self, api_key: str, base_url: str = "", timeout: float = 60.0) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        url = f"{self.base_url}/chat/completions" if self.base_url else \
            "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if not self.api_key:
            raise ConfigError("LLM_API_KEY не задан")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                url, headers=headers,
                json={"model": model, "messages": messages},
            )
            response.raise_for_status()
            data = response.json()
        usage = data.get("usage", {})
        return LLMResult(
            text=data["choices"][0]["message"]["content"],
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
        )


class GigaChatProvider(Provider):
    """GigaChat: OAuth + /chat/completions. api_key = client_id:client_secret."""

    def __init__(
        self, api_key: str, base_url: str = "", model: str = "GigaChat",
        scope: str = "GIGACHAT_API_PERS", timeout: float = 60.0,
        ca_bundle: str | None = None,
    ) -> None:
        if ":" not in api_key:
            raise ConfigError("GigaChat: ключ должен быть client_id:client_secret")
        self.client_id, self.client_secret = api_key.split(":", 1)
        self.base_url = (base_url or "https://gigachat.devices.sberbank.ru/api/v1").rstrip("/")
        self.oauth_url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
        self.model = model
        self.scope = scope
        self.timeout = timeout
        self.ca_bundle = ca_bundle
        self._token = ""
        self._expires_at = 0.0

    async def _access_token(self) -> str:
        if self._token and time.time() < self._expires_at:
            return self._token
        basic = base64.b64encode(
            f"{self.client_id}:{self.client_secret}".encode()
        ).decode()
        headers = {
            "Authorization": f"Basic {basic}",
            "RqUID": str(uuid4()),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        async with httpx.AsyncClient(
            timeout=self.timeout, verify=self.ca_bundle or True
        ) as client:
            response = await client.post(
                self.oauth_url, headers=headers, data={"scope": self.scope}
            )
            response.raise_for_status()
            data = response.json()
        self._token = data["access_token"]
        self._expires_at = time.time() + int(data.get("expires_in", 1800)) - 60
        return self._token

    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        token = await self._access_token()
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(
            timeout=self.timeout, verify=self.ca_bundle or True
        ) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={"model": model or self.model, "messages": messages},
            )
            response.raise_for_status()
            data = response.json()
        usage = data.get("usage", {})
        return LLMResult(
            text=data["choices"][0]["message"]["content"],
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
        )


class YandexGPTProvider(Provider):
    """YandexGPT: Api-Key + folder_id + model URI."""

    def __init__(
        self, api_key: str, folder_id: str, model: str = "yandexgpt/latest",
        base_url: str = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion",
        timeout: float = 60.0,
    ) -> None:
        if not folder_id:
            raise ConfigError("YandexGPT: не задан folder_id")
        self.api_key = api_key
        self.folder_id = folder_id
        self.model = model
        self.base_url = base_url
        self.timeout = timeout

    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        model_name = model or self.model
        body = {
            "modelUri": f"gpt://{self.folder_id}/{model_name}",
            "completionOptions": {"stream": False, "temperature": 0.1, "maxTokens": 2000},
            "messages": [
                {"role": m.get("role", "user"), "text": m.get("content", "")}
                for m in messages
            ],
        }
        headers = {"Authorization": f"Api-Key {self.api_key}"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(self.base_url, headers=headers, json=body)
            response.raise_for_status()
            data = response.json()
        result = data["result"]
        usage = result.get("usage", {})
        return LLMResult(
            text=result["alternatives"][0]["message"]["text"],
            tokens_in=int(usage.get("inputTextTokens", 0)),
            tokens_out=int(usage.get("completionTokens", 0)),
        )


class AnthropicProvider(Provider):
    """Anthropic Messages API."""

    def __init__(
        self, api_key: str, model: str = "claude-3-5-sonnet-latest",
        base_url: str = "https://api.anthropic.com/v1/messages",
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.timeout = timeout

    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        system = "\n".join(
            str(m.get("content", "")) for m in messages if m.get("role") == "system"
        )
        chat = [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in messages if m.get("role") != "system"
        ]
        body: dict[str, Any] = {
            "model": model or self.model,
            "max_tokens": 2000,
            "messages": chat,
        }
        if system:
            body["system"] = system
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(self.base_url, headers=headers, json=body)
            response.raise_for_status()
            data = response.json()
        usage = data.get("usage", {})
        parts = data.get("content", [])
        text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
        return LLMResult(
            text=text,
            tokens_in=int(usage.get("input_tokens", 0)),
            tokens_out=int(usage.get("output_tokens", 0)),
        )


class CustomProvider(Provider):
    """Плагин из allowlist LLM_CUSTOM_PROVIDERS: module.Class."""

    def __init__(self, class_path: str, config: dict[str, Any]) -> None:
        allowed = {
            part.strip() for part in os.getenv("LLM_CUSTOM_PROVIDERS", "").split(",")
            if part.strip()
        }
        if class_path not in allowed:
            raise ConfigError("custom LLM-провайдер не разрешён")
        module_name, _, class_name = class_path.rpartition(".")
        if not module_name or not class_name:
            raise ConfigError("custom LLM-провайдер: ожидается module.Class")
        module = importlib.import_module(module_name)
        cls = getattr(module, class_name)
        self._impl = cls(**config)

    async def complete(self, messages: list[dict], model: str) -> LLMResult:
        return await self._impl.complete(messages, model)


def build_provider(
    provider_name: str, api_key: str, base_url: str = "",
    model: str = "", extra: dict[str, Any] | None = None,
) -> Provider:
    name = (provider_name or "stub").lower()
    extra = extra or {}
    if name in ("", "stub"):
        return StubProvider()
    if name in ("openai", "openai_compatible", "deepseek", "ollama", "vllm"):
        return HTTPProvider(api_key=api_key, base_url=base_url)
    if name == "gigachat":
        return GigaChatProvider(
            api_key=api_key,
            base_url=base_url,
            model=model or "GigaChat",
            scope=str(extra.get("scope", "GIGACHAT_API_PERS")),
            ca_bundle=extra.get("ca_bundle"),
        )
    if name == "yandexgpt":
        return YandexGPTProvider(
            api_key=api_key,
            folder_id=str(extra.get("folder_id", "")),
            model=model or "yandexgpt/latest",
            base_url=base_url or "https://llm.api.cloud.yandex.net/foundationModels/v1/completion",
        )
    if name == "anthropic":
        return AnthropicProvider(
            api_key=api_key,
            model=model or "claude-3-5-sonnet-latest",
            base_url=base_url or "https://api.anthropic.com/v1/messages",
        )
    if name == "custom":
        return CustomProvider(str(extra.get("class_path", "")), extra.get("config", {}))
    raise ConfigError(f"неизвестный LLM-провайдер: {provider_name}")
