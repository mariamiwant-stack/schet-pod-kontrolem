# FILE: app/channels/base.py
# PURPOSE: Интерфейс канала уведомлений.
# INPUT: сообщение и адресат
# OUTPUT: факт отправки
# DEPENDS: нет
# ACCEPTANCE: каналы взаимозаменяемы через один интерфейс
# TODO-VERIFY: нет

from typing import Protocol


class Notifier(Protocol):
    async def send(self, text: str, chat_id: str) -> bool: ...


class ConsoleNotifier:
    """Заглушка для офлайн-демо: печатает сообщение в консоль."""

    async def send(self, text: str, chat_id: str = "") -> bool:
        print(f"[notifier:{chat_id or 'console'}] {text}")
        return True