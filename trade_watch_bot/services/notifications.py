from __future__ import annotations

from typing import Protocol

import httpx


class Notifier(Protocol):
    def send_message(self, chat_id: int, text: str) -> None:
        """Send one text message to a Telegram chat."""


class TelegramNotifier:
    def __init__(self, token: str, timeout_seconds: float = 10.0) -> None:
        if not token:
            raise ValueError("telegram bot token is required")
        self.token = token
        self.timeout_seconds = timeout_seconds

    def send_message(self, chat_id: int, text: str) -> None:
        response = httpx.post(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
