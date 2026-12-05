# FILE: app/settings.py
# PURPOSE: Настройки из переменных окружения.
# INPUT: env-файл
# OUTPUT: объект Settings
# DEPENDS: pydantic-settings
# ACCEPTANCE: get_settings() читает .env; сервисы падают с MCPError при пустом токене
# TODO-VERIFY: нет

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    debug: bool = False
    scheduler_enabled: bool = False
    admin_api_token: str = ""
    admin_session_secret: str = ""
    demo_enabled: bool = False
    app_encryption_key: str = ""
    allowed_hosts: str = "*"
    webhook_ip_allowlist: str = ""
    rate_limit_per_minute: int = 60
    secure_cookies: bool = False

    mcp_base_url: str = "https://mcp.yookassa.ru"
    mcp_token: str = ""
    mcp_token_b: str = ""
    llm_provider: str = "stub"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    llm_client_id: str = ""
    llm_client_secret: str = ""
    llm_folder_id: str = ""
    llm_scope: str = "GIGACHAT_API_PERS"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    email_smtp_host: str = ""
    email_smtp_port: int = 465
    email_user: str = ""
    email_password: str = ""
    email_from: str = ""
    db_path: str = "data/app.db"
    config_dir: str = "config"
    log_level: str = "INFO"

    def model_post_init(self, __context: Any) -> None:  # noqa: PYI063
        if self.app_env == "production":
            missing = [
                name for name in (
                    "admin_api_token", "admin_session_secret", "app_encryption_key",
                ) if not getattr(self, name)
            ]
            if missing:
                raise ValueError(
                    "production требует секреты: " + ", ".join(missing)
                )
            if self.debug:
                raise ValueError("DEBUG=true запрещён в production")
            if self.demo_enabled:
                raise ValueError("DEMO_ENABLED=true запрещён в production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    db_parent = Path(settings.db_path).parent
    if str(db_parent) not in ("", "."):
        db_parent.mkdir(parents=True, exist_ok=True)
    return settings