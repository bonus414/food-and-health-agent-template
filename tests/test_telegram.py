import sys, os, base64
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "deploy", "railway-claude"))
import telegram
from core import config

def test_build_user_input_text():
    assert telegram.build_user_input({"text": "hello"}) == "hello"

def test_build_user_input_empty_returns_none():
    assert telegram.build_user_input({}) is None

def test_build_user_input_photo(monkeypatch):
    monkeypatch.setattr(telegram, "_download_file", lambda fid: (b"\x89PNG", "image/png"))
    msg = {"caption": "my lunch", "photo": [{"file_id": "small"}, {"file_id": "big"}]}
    out = telegram.build_user_input(msg)
    assert isinstance(out, list)
    assert any(b["type"] == "text" and b["text"] == "my lunch" for b in out)
    img = [b for b in out if b["type"] == "image"][0]
    assert img["source"]["media_type"] == "image/png"
    assert base64.b64decode(img["source"]["data"]) == b"\x89PNG"

def test_authorization(monkeypatch):
    monkeypatch.setattr(config, "TELEGRAM_ALLOWED_CHAT_ID", "123")
    assert telegram.is_authorized("123") is True
    assert telegram.is_authorized("999") is False
    monkeypatch.setattr(config, "TELEGRAM_ALLOWED_CHAT_ID", "")
    assert telegram.is_authorized("anyone") is True

def test_handle_update_rejects_unauthorized(monkeypatch):
    monkeypatch.setattr(config, "TELEGRAM_ALLOWED_CHAT_ID", "123")
    sent, called = [], []
    monkeypatch.setattr(telegram, "_send", lambda cid, txt: sent.append((cid, txt)))
    monkeypatch.setattr(telegram.runner, "chat", lambda x: called.append(x) or "hi")
    telegram.handle_update({"message": {"chat": {"id": 999}, "text": "hi"}})
    assert called == []
    assert sent == []

def test_handle_update_authorized_calls_runner(monkeypatch):
    monkeypatch.setattr(config, "TELEGRAM_ALLOWED_CHAT_ID", "123")
    sent = []
    monkeypatch.setattr(telegram, "_send", lambda cid, txt: sent.append((cid, txt)))
    monkeypatch.setattr(telegram.runner, "chat", lambda x: "you said: " + x)
    telegram.handle_update({"message": {"chat": {"id": 123}, "text": "log eggs"}})
    assert sent and sent[0][0] == 123 and "log eggs" in sent[0][1]
