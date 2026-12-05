# FILE: tests/test_security.py
# PURPOSE: Тесты безопасности.
# INPUT: репозиторий и настройки
# OUTPUT: pytest-результат
# DEPENDS: pathlib
# ACCEPTANCE: секретов в репозитории нет, ключи только из env
# TODO-VERIFY: нет

from pathlib import Path


def test_no_secrets_in_repo():
    root = Path(__file__).resolve().parents[1]
    suspicious = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "TOKEN=" in text and "YOUR_" not in text:
            suspicious.append(str(path))
    assert suspicious == []


def test_no_hardcoded_secrets_in_any_file():
    root = Path(__file__).resolve().parents[1]
    bad_patterns = [
        "sk_live_", "sk_test_", "AKIA", "xoxb-", "ghp_",
        "MCP_TOKEN=test", "=sk-",
    ]
    offenders = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in (".py", ".json", ".toml", ".yml", ".yaml", ".env.example", ".sh", ".md"):
            if path.name == "test_security.py":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if any(p in text for p in bad_patterns):
                offenders.append(str(path))
    assert offenders == []


def test_pan_not_passed_to_llm():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    prompts = (root / "app" / "llm" / "prompts").glob("*.md")
    offender = []
    for p in prompts:
        text = p.read_text(encoding="utf-8")
        if "PAN" in text.upper() or "номер карт" in text.lower():
            offender.append(str(p))
    assert offender == []


def test_gitignore_covers_secrets():
    root = Path(__file__).resolve().parents[1]
    gi = (root / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gi
    assert "*.db" in gi