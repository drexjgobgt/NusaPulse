"""Telegram alerting. Falls back to stdout when not configured."""
from __future__ import annotations

import logging

import requests

from config import settings

log = logging.getLogger(__name__)


def send(message: str) -> None:
    if not (settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID):
        log.info("alert: %s", message)
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": message},
            timeout=15,
        )
    except requests.RequestException as exc:
        log.warning("telegram alert failed: %s", exc)
