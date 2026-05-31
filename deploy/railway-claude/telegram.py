"""Level 2 Telegram front door — long-poll (no inbound port needed)."""
from __future__ import annotations
import base64
import logging
import time
import httpx
from core import config
import runner

log = logging.getLogger(__name__)
TG_API = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"
_MIME = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
         "gif": "image/gif", "webp": "image/webp"}


def is_authorized(chat_id) -> bool:
    """1:1 lock to TELEGRAM_ALLOWED_CHAT_ID. Empty value = open to anyone."""
    allowed = config.TELEGRAM_ALLOWED_CHAT_ID
    return (not allowed) or str(chat_id) == str(allowed)


def _send(chat_id, text: str) -> None:
    httpx.post(f"{TG_API}/sendMessage",
               json={"chat_id": chat_id, "text": text}, timeout=15)


def _download_file(file_id: str) -> tuple[bytes, str]:
    meta = httpx.post(f"{TG_API}/getFile", json={"file_id": file_id}, timeout=30)
    meta.raise_for_status()
    file_path = meta.json()["result"]["file_path"]
    ext = file_path.rsplit(".", 1)[-1].lower()
    mime = _MIME.get(ext, "image/jpeg")
    url = f"https://api.telegram.org/file/bot{config.TELEGRAM_BOT_TOKEN}/{file_path}"
    img = httpx.get(url, timeout=30)
    img.raise_for_status()
    return img.content, mime


def build_user_input(message: dict):
    """Telegram message -> runner.chat input (str | list of blocks) or None."""
    text = message.get("text") or message.get("caption") or ""
    photos = message.get("photo")  # list of sizes; last is largest
    if photos:
        try:
            img_bytes, mime = _download_file(photos[-1]["file_id"])
        except Exception:  # noqa: BLE001
            log.exception("photo download failed")
            return text or None
        blocks = []
        if text:
            blocks.append({"type": "text", "text": text})
        blocks.append({"type": "image", "source": {
            "type": "base64", "media_type": mime,
            "data": base64.b64encode(img_bytes).decode()}})
        return blocks
    return text or None


def handle_update(update: dict) -> None:
    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = message["chat"]["id"]
    if not is_authorized(chat_id):
        log.warning("rejected message from chat_id=%s", chat_id)
        return
    user_input = build_user_input(message)
    if not user_input:
        _send(chat_id, "I didn't catch that — send text or a photo.")
        return
    try:
        reply = runner.chat(user_input)
    except Exception:  # noqa: BLE001
        log.exception("agent error")
        reply = "Something went sideways on my end. Try again in a bit."
    _send(chat_id, reply)


def poll_forever() -> None:
    offset = None
    log.info("Telegram long-poll started.")
    while True:
        try:
            params = {"timeout": 30}
            if offset is not None:
                params["offset"] = offset
            resp = httpx.get(f"{TG_API}/getUpdates", params=params, timeout=40)
            resp.raise_for_status()
            for update in resp.json().get("result", []):
                offset = update["update_id"] + 1
                handle_update(update)
        except Exception:  # noqa: BLE001
            log.exception("poll error; backing off")
            time.sleep(3)
