from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def client(monkeypatch) -> TestClient:
    from backend.knowledge import provider

    monkeypatch.setattr(provider, "KNOWLEDGE_PROVIDER", "local")
    return TestClient(app)


@pytest.fixture
def auth_headers(client: TestClient) -> dict:
    """登录 admin@example.com 并返回 Authorization header。"""
    res = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@example.com", "password": "admin123"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
