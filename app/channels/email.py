# FILE: app/channels/email.py
# PURPOSE: Канал почты мерчанта (опция конфига).
# INPUT: SMTP-параметры, адрес, текст
# OUTPUT: факт отправки
# DEPENDS: smtplib
# ACCEPTANCE: письмо уходит с домена мерчанта, не с нашего
# TODO-VERIFY: решить, нужен ли канал в MVP; по умолчанию выключен

import smtplib
from email.mime.text import MIMEText

from app.channels.base import ConsoleNotifier


class EmailNotifier:
    def __init__(self, host: str, port: int, user: str, password: str, from_addr: str = "") -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.from_addr = from_addr or user

    async def send(self, text: str, to: str) -> bool:
        message = MIMEText(text, "plain", "utf-8")
        message["Subject"] = "Счёт под контролем — уведомление"
        message["From"] = self.from_addr
        message["To"] = to
        try:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=15) as server:
                server.login(self.user, self.password)
                server.sendmail(self.from_addr, [to], message.as_string())
            return True
        except Exception:  # noqa: BLE001
            return False


def build_email_notifier(host: str, port: int, user: str, password: str, from_addr: str = ""):
    if not host or not user:
        return ConsoleNotifier()
    return EmailNotifier(host=host, port=port, user=user, password=password, from_addr=from_addr)