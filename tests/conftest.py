import pytest
from fastapi.testclient import TestClient

from app.main import app

FAKE_KEY = "sk-test-secret-1234"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr("app.retry.time.sleep", lambda seconds: None)
    with TestClient(app) as c:
        yield c
