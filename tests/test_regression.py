import logging
import json
from types import SimpleNamespace

import httpx
import pytest
from openai import (
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    UnprocessableEntityError,
)

from app.logging import JsonFormatter, reset_request_id, set_request_id
from app.retry import with_retry
from tests.conftest import FAKE_KEY


def make_request():
    return httpx.Request("POST", "http://test/v1/chat/completions")


def make_status_error(error_cls, code):
    return error_cls("upstream error", response=httpx.Response(code, request=make_request()), body=None)


def make_ok_create(content="ok"):
    def create(**kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            model="test-model",
        )

    return create


def make_error_create(error):
    def create(**kwargs):
        raise error

    return create


def make_stream_create(pieces=("Hello", " world")):
    def create(**kwargs):
        def chunks():
            for piece in pieces:
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content=piece), finish_reason=None)]
                )
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content=None), finish_reason="stop")]
            )

        return chunks()

    return create


def patch_create(api, monkeypatch, fake):
    monkeypatch.setattr(api.app.state.client.chat.completions, "create", fake)


# ---- 1. /chat 正常 ----
def test_chat_ok_200(api, monkeypatch):
    patch_create(api, monkeypatch, make_ok_create("你好"))
    resp = api.post("/chat", json={"message": "hi", "model": "test-model"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["reply"] == "你好"
    assert body["model"] == "test-model"
    assert isinstance(body["latency_ms"], int)
    assert resp.headers["x-request-id"]


# ---- 2/3/4. 422 校验(参数化) ----
@pytest.mark.parametrize(
    "payload",
    [{}, {"message": ""}, {"message": "x" * 2001}],
    ids=["missing", "empty", "overlong"],
)
def test_chat_invalid_message_422(api, payload):
    resp = api.post("/chat", json=payload)
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][0] == "body"


# ---- 5. 上游超时: 重试 3 次后 504 ----
def test_chat_timeout_retries_504(api, monkeypatch):
    calls = []

    def create(**kwargs):
        calls.append(1)
        raise APITimeoutError(make_request())

    patch_create(api, monkeypatch, create)
    resp = api.post("/chat", json={"message": "hi"})
    assert resp.status_code == 504
    assert resp.json()["detail"] == "upstream timeout"
    assert len(calls) == 3


# ---- 6. 上游 5xx: 可重试, 耗尽后 502 ----
def test_chat_upstream_5xx_502(api, monkeypatch):
    calls = []

    def create(**kwargs):
        calls.append(1)
        raise make_status_error(InternalServerError, 500)

    patch_create(api, monkeypatch, create)
    resp = api.post("/chat", json={"message": "hi"})
    assert resp.status_code == 502
    assert resp.json()["detail"] == "upstream error"
    assert len(calls) == 3


# ---- 7. 上游 401: 不重试, 直接 502 ----
def test_chat_401_no_retry_502(api, monkeypatch):
    calls = []

    def create(**kwargs):
        calls.append(1)
        raise make_status_error(AuthenticationError, 401)

    patch_create(api, monkeypatch, create)
    resp = api.post("/chat", json={"message": "hi"})
    assert resp.status_code == 502
    assert resp.json()["detail"] == "upstream error"
    assert len(calls) == 1


# ---- 8. 流式: SSE 帧格式 + [DONE] 收尾 ----
def test_chat_stream_sse(api, monkeypatch):
    patch_create(api, monkeypatch, make_stream_create())
    resp = api.post("/chat/stream", json={"message": "hi"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    body = resp.text
    assert body.endswith("data: [DONE]\n\n")
    events = [event for event in body.split("\n\n") if event]
    assert events[-1] == "data: [DONE]"
    for event in events[:-1]:
        assert event.startswith("data: ")
        json.loads(event[len("data: "):])


# ---- 9. 日志: 合法 JSON + 关联字段 + 不泄 key ----
def test_logs_json_and_no_key_leak(api, monkeypatch, caplog):
    patch_create(api, monkeypatch, make_ok_create("hi"))
    with caplog.at_level(logging.INFO):
        resp = api.post("/chat", json={"message": "hi"})
    assert resp.status_code == 200

    records = [r for r in caplog.records if r.name.startswith("app.")]
    assert records
    rid = resp.headers["x-request-id"]
    token = set_request_id(rid)
    try:
        lines = [JsonFormatter().format(r) for r in records]
    finally:
        reset_request_id(token)

    parsed = [json.loads(line) for line in lines]
    for entry in parsed:
        assert entry["request_id"] == rid
    completed = [entry for entry in parsed if entry["message"] == "chat completed"]
    assert completed and isinstance(completed[0]["latency_ms"], int)
    assert FAKE_KEY not in "\n".join(lines)


# ---- 10. with_retry 单测: 不重试表 / 退避序列 / 封顶 / 耗尽 ----
NON_RETRYABLE = [
    (BadRequestError, 400),
    (AuthenticationError, 401),
    (PermissionDeniedError, 403),
    (NotFoundError, 404),
    (UnprocessableEntityError, 422),
]


@pytest.mark.parametrize(
    "error_cls,code",
    NON_RETRYABLE,
    ids=[str(code) for _, code in NON_RETRYABLE],
)
def test_with_retry_non_retryable_no_retry(error_cls, code):
    calls = []

    def fail():
        calls.append(1)
        raise make_status_error(error_cls, code)

    wrapped = with_retry(fail, sleep_fn=lambda seconds: None)
    with pytest.raises(error_cls):
        wrapped()
    assert len(calls) == 1


def test_with_retry_backoff_sequence():
    sleeps = []
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 4:
            raise APITimeoutError(make_request())
        return "ok"

    wrapped = with_retry(
        flaky, base_delay=1.0, max_attempts=4, sleep_fn=sleeps.append, random_fn=lambda low, high: 0
    )
    assert wrapped() == "ok"
    assert sleeps == [1.0, 2.0, 4.0]


def test_with_retry_backoff_capped():
    sleeps = []
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise APITimeoutError(make_request())
        return "ok"

    wrapped = with_retry(
        flaky, base_delay=5.0, sleep_fn=sleeps.append, random_fn=lambda low, high: 0
    )
    assert wrapped() == "ok"
    assert sleeps == [5.0, 8.0]


def test_with_retry_exhaustion_raises():
    def always_timeout():
        raise APITimeoutError(make_request())

    wrapped = with_retry(always_timeout, sleep_fn=lambda seconds: None)
    with pytest.raises(APITimeoutError):
        wrapped()
