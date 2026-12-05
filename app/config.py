# FILE: app/config.py
# PURPOSE: Загрузка конфигов тенантов из JSON и реестр по tenant_id.
# INPUT: путь к каталогу конфигов
# OUTPUT: словарь тенантов
# DEPENDS: app.domain.errors
# ACCEPTANCE: config/tenant_a.json и tenant_b.json загружаются; пропавший файл — ConfigError
# TODO-VERIFY: нет

import json
from pathlib import Path
from typing import Any

from app.domain.errors import ConfigError


def load_tenants(config_dir: str | Path) -> dict[str, dict[str, Any]]:
    directory = Path(config_dir)
    tenants: dict[str, dict[str, Any]] = {}
    for path in sorted(directory.glob("tenant_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        tenant_id = data.get("tenant_id")
        if not tenant_id:
            raise ConfigError(f"конфиг {path.name} без tenant_id")
        data["_config_path"] = str(path)
        tenants[tenant_id] = data
    return tenants


class TenantRegistry:
    def __init__(self, config_dir: str | Path) -> None:
        self._tenants = load_tenants(config_dir)

    def all(self) -> dict[str, dict[str, Any]]:
        return self._tenants

    def get(self, tenant_id: str) -> dict[str, Any]:
        try:
            return self._tenants[tenant_id]
        except KeyError:
            raise ConfigError(f"неизвестный тенант {tenant_id!r}") from None

    def tenant_ids(self) -> list[str]:
        return list(self._tenants)