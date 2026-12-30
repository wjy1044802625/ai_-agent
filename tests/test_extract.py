import json
from types import SimpleNamespace

import httpx
import pytest
from openai import APITimeoutError

ENTRY_JSON = json.dumps(
    {
        "timestamp": "2026-12-28 10:15:32",
        "level": "INFO",
        "service": "order-service",
        "message": "Order 10086 created",
        "error_type": None,
        "user_id": None,
    },
    ensure_ascii=False,
)
LOG_INPUT = "2026-12-28 10:15:32 INFO [order-service] Order 10086 created"


def make_content_create(content):
    def create(**kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            model="test-model",
        )

    return create


def patch_create(api, monkeypatch, fake):
    monkeypatch.setattr(api.app.state.client.chat.completions, "create", fake)


def test_extract_ok_200(api, monkeypatch):
    patch_create(api, monkeypatch, make_content_create(ENTRY_JSON))
    resp = api.post("/extract", json={"log": LOG_INPUT})
    assert resp.status_code == 200
    body = resp.json()
    assert body["entry"]["level"] == "INFO"
    assert body["entry"]["service"] == "order-service"
    assert body["entry"]["error_type"] is None
    assert body["entry"]["user_id"] is None
    assert isinstance(body["latency_ms"], int)
    assert resp.headers["x-request-id"]


def test_extract_invalid_model_output_502(api, monkeypatch):
    bad = ENTRY_JSON.replace('"INFO"', '"DEBUG"')
    patch_create(api, monkeypatch, make_content_create(bad))
    resp = api.post("/extract", json={"log": LOG_INPUT})
    assert resp.status_code == 502
    assert resp.json()["detail"] == "model output invalid"


@pytest.mark.parametrize(
    "payload",
    [{"log": ""}, {"log": "x" * 8001}],
    ids=["empty", "overlong"],
)
def test_extract_invalid_log_422(api, payload):
    resp = api.post("/extract", json=payload)
    assert resp.status_code == 422


def test_extract_timeout_504(api, monkeypatch):
    request = httpx.Request("POST", "http://test/v1/chat/completions")

    def create(**kwargs):
        raise APITimeoutError(request)

    patch_create(api, monkeypatch, create)
    resp = api.post("/extract", json={"log": LOG_INPUT})
    assert resp.status_code == 504
    assert resp.json()["detail"] == "upstream timeout"
