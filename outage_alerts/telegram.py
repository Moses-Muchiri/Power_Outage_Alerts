"""Sending the message through the Telegram Bot API (plain HTTPS, no library)."""

from __future__ import annotations

import time

import requests

API = "https://api.telegram.org/bot{token}/sendMessage"


def send(token: str, chat_id: str, text: str, tries: int = 3) -> None:
    """Send `text` (Telegram HTML) to `chat_id`; raises if Telegram refuses it every time."""
    last = ""
    for attempt in range(tries):
        try:
            response = requests.post(
                API.format(token=token),
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "link_preview_options": {"is_disabled": True},
                },
                timeout=30,
            )
            body = (
                response.json()
                if response.headers.get("content-type", "").startswith("application/json")
                else {}
            )
            if response.ok and body.get("ok"):
                return
            last = f"HTTP {response.status_code}: {body.get('description', 'no description')}"
            if 400 <= response.status_code < 500 and response.status_code != 429:
                break
        except requests.RequestException as error:
            last = type(error).__name__
        if attempt + 1 < tries:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Telegram refused the message: {last}")
