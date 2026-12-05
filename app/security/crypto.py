"""Шифрование секретов тенантов (Fernet)."""

from cryptography.fernet import Fernet, InvalidToken

from app.domain.errors import ConfigError


def _fernet(key: str) -> Fernet:
    if not key:
        raise ConfigError("APP_ENCRYPTION_KEY не задан")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise ConfigError("APP_ENCRYPTION_KEY должен быть Fernet-ключом") from exc


def encrypt_secret(value: str, key: str) -> str:
    if not value:
        raise ConfigError("пустой секрет нельзя зашифровать")
    return _fernet(key).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str, key: str) -> str:
    try:
        return _fernet(key).decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ConfigError("не удалось расшифровать секрет") from exc


def mask_secret(value: str) -> str:
    if not value:
        return "—"
    if len(value) <= 4:
        return "…" + value
    return "…" + value[-4:]


def generate_key() -> str:
    return Fernet.generate_key().decode("ascii")
