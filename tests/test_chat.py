from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APITimeoutError

from app.main import app


def make_ok_create(content="ok"):
    def create(**kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            model="test-model",
        )

    return create


def make_timeout_create():
    request = httpx.Request("POST", "http://test/v1/chat/completions")

    def create(**kwargs):
        raise APITimeoutError(request)

    return create


def make_error_create():
    def create(**kwargs):
        raise RuntimeError("upstream broken")

    return create


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("app.retry.time.sleep", lambda seconds: None)
    with TestClient(app) as c:
        yield c


def test_chat_ok(api, monkeypatch):
    monkeypatch.setattr(api.app.state.client.chat.completions, "create", make_ok_create("你好"))
    resp = api.post("/chat", json={"message": "hi", "model": "test-model"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["reply"] == "你好"
    assert body["model"] == "test-model"
    assert isinstance(body["latency_ms"], int)
    assert resp.headers["x-request-id"]


def test_chat_empty_message_422(api):
    resp = api.post("/chat", json={"message": ""})
    assert resp.status_code == 422


def test_chat_missing_message_422(api):
    resp = api.post("/chat", json={"stream": False})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["body", "message"]


def test_chat_timeout_504(api, monkeypatch):
    monkeypatch.setattr(api.app.state.client.chat.completions, "create", make_timeout_create())
    resp = api.post("/chat", json={"message": "hi"})
    assert resp.status_code == 504
    assert resp.json()["detail"] == "upstream timeout"


def test_chat_upstream_error_502(api, monkeypatch):
    monkeypatch.setattr(api.app.state.client.chat.completions, "create", make_error_create())
    resp = api.post("/chat", json={"message": "hi"})
    assert resp.status_code == 502
    assert resp.json()["detail"] == "upstream error"
