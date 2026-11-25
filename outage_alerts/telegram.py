"""Sending through the Telegram Bot API (plain HTTPS, no library): the message, then the pictures."""

from __future__ import annotations

import json
import time
from typing import Any

import requests

API = "https://api.telegram.org/bot{token}/{method}"
CAPTION = 1024  # Telegram's longest photo caption
ALBUM = 10  # and the most photos in one album


def _post(token: str, method: str, tries: int = 3, **kwargs: Any) -> None:
    """Call `method`, retried with a pause; raises if Telegram refuses it every time."""
    last = ""
    for attempt in range(tries):
        try:
            response = requests.post(API.format(token=token, method=method), timeout=60, **kwargs)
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
    raise RuntimeError(f"Telegram refused the {method}: {last}")


def send(token: str, chat_id: str, text: str, tries: int = 3) -> None:
    """Send `text` (Telegram HTML) to `chat_id`; raises if Telegram refuses it every time."""
    _post(
        token,
        "sendMessage",
        tries,
        json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        },
    )


def send_photos(token: str, chat_id: str, photos: list[tuple[bytes, str]], tries: int = 3) -> None:
    """Send PNG pictures with HTML captions, silently, as albums of up to ten (one alone as a photo)."""
    for first in range(0, len(photos), ALBUM):
        batch = photos[first : first + ALBUM]
        if len(batch) == 1:
            png, caption = batch[0]
            _post(
                token,
                "sendPhoto",
                tries,
                data={
                    "chat_id": chat_id,
                    "caption": caption[:CAPTION],
                    "parse_mode": "HTML",
                    "disable_notification": "true",
                },
                files={"photo": ("notice.png", png, "image/png")},
            )
            continue
        media = [
            {"type": "photo", "media": f"attach://p{k}", "caption": caption[:CAPTION], "parse_mode": "HTML"}
            for k, (_, caption) in enumerate(batch)
        ]
        _post(
            token,
            "sendMediaGroup",
            tries,
            data={"chat_id": chat_id, "media": json.dumps(media), "disable_notification": "true"},
            files={f"p{k}": (f"notice{k}.png", png, "image/png") for k, (png, _) in enumerate(batch)},
        )
