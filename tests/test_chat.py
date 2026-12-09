"""Chat tests with a fake Gemini server response: no key or internet needed."""
import io
import json
from urllib.error import HTTPError

import pytest

from test_api import anon, client  # noqa: F401  (also sets the test environment)

from app import config, gemini


def sse(*chunks):
    return io.BytesIO(b"".join(b"data: " + json.dumps(c).encode() + b"\r\n\r\n" for c in chunks))


def part(text, finish=None, **extra):
    candidate = {"content": {"parts": [{"text": text, **extra}]}}
    if finish:
        candidate["finishReason"] = finish
    return {"candidates": [candidate]}


@pytest.fixture
def fake(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake-key")

    def urlopen(request, timeout):
        sent.append(request)
        return sse(part("hidden", thought=True), part("Hel"), part("lo", "STOP"))

    monkeypatch.setattr(gemini, "urlopen", urlopen)
    return sent


def send(client, message, chat_id=None):
    response = client.post("/api/chat/send", json={"message": message, "chat_id": chat_id})
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


def test_disabled_without_key(client):
    assert client.get("/api/chat/status").json()["enabled"] is False
    assert client.post("/api/chat/send", json={"message": "hi"}).status_code == 503


def test_conversation_is_saved_and_sent_as_history(client, fake):
    events = send(client, "Hi")
    assert [e["delta"] for e in events if "delta" in e] == ["Hel", "lo"]
    chat_id = events[-1]["chat_id"]
    send(client, "Again", chat_id)
    body = json.loads(fake[-1].data)
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert fake[-1].get_header("X-goog-api-key") == "fake-key"
    assert "fake-key" not in fake[-1].full_url
    assert len(client.get(f"/api/chats/{chat_id}/messages").json()) == 4
    assert len(client.get("/api/export").json()["chat_messages"]) == 4
    assert client.delete(f"/api/chats/{chat_id}").status_code == 204
    assert client.get("/api/chats").json() == []


def test_rate_limit_message_and_nothing_saved(client, fake, monkeypatch):
    def limited(request, timeout):
        raise HTTPError(request.full_url, 429, "Too Many", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(gemini, "urlopen", limited)
    events = send(client, "Hi")
    assert "limit" in events[0]["error"]
    assert client.get("/api/chats").json() == []


def test_chat_needs_login(anon):
    assert anon.get("/api/chats").status_code == 401
    assert anon.post("/api/chat/send", json={"message": "hi"}).status_code == 401


def test_thinking_level_is_low_by_default_and_optional(client, fake, monkeypatch):
    send(client, "Hi")
    assert json.loads(fake[-1].data)["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    monkeypatch.setattr(config, "GEMINI_THINKING", "default")
    send(client, "Hi")
    assert "generationConfig" not in json.loads(fake[-1].data)
