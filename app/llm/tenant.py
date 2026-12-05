"""Выбор LLM-провайдера для тенанта: БД → глобальный env → stub (только dev)."""

import json
from typing import Any

from app.domain.errors import ConfigError
from app.llm.provider import Provider, build_provider
from app.security.crypto import decrypt_secret
from app.settings import Settings
from app.storage.repositories import LLMSettingsRepository


def provider_for_tenant(
    settings: Settings, conn, tenant_id: str
) -> tuple[Provider, str]:
    row = LLMSettingsRepository(conn).get(tenant_id)
    if row:
        if not settings.app_encryption_key:
            raise ConfigError("APP_ENCRYPTION_KEY не задан: нельзя расшифровать ключ тенанта")
        api_key = decrypt_secret(row["encrypted_api_key"], settings.app_encryption_key)
        try:
            extra: dict[str, Any] = json.loads(row.get("extra_json") or "{}")
        except ValueError as exc:
            raise ConfigError("Некорректный extra_json LLM-настроек") from exc
        model = row.get("model") or ""
        provider = build_provider(
            row["provider"], api_key, row.get("base_url") or "", model, extra
        )
        return provider, model

    name = (settings.llm_provider or "stub").lower()
    if name != "stub":
        api_key = settings.llm_api_key
        global_extra: dict[str, Any] = {
            "folder_id": settings.llm_folder_id,
            "scope": settings.llm_scope,
        }
        if name == "gigachat":
            api_key = (
                f"{settings.llm_client_id}:{settings.llm_client_secret}"
                if settings.llm_client_id and settings.llm_client_secret
                else settings.llm_api_key
            )
        provider = build_provider(
            name, api_key, settings.llm_base_url, settings.llm_model, global_extra
        )
        return provider, settings.llm_model

    if settings.app_env == "production":
        raise ConfigError("LLM не настроен для production")
    return build_provider("stub", ""), "stub"
