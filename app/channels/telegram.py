# FILE: app/channels/telegram.py
# PURPOSE: Канал Telegram: отправка сообщений мерчанту.
# INPUT: токен бота, chat_id, текст
# OUTPUT: отправленное сообщение
# DEPENDS: aiogram
# ACCEPTANCE: бот отправляет текст и принимает ответ
# TODO-VERIFY: нет

import httpx

from app.channels.base import ConsoleNotifier


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str = "") -> None:
        self.token = token
        self.chat_id = chat_id

    async def send(self, text: str, chat_id: str = "") -> bool:
        target = chat_id or self.chat_id
        if not self.token or not target:
            return False
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, json={"chat_id": target, "text": text})
            return response.status_code == 200


def build_telegram_notifier(token: str, chat_id: str = ""):
    if not token:
        return ConsoleNotifier()
    return TelegramNotifier(token=token, chat_id=chat_id)