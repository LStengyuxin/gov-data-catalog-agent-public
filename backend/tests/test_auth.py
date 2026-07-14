from __future__ import annotations

class TestLogin:
    def test_login_success(self, client):
        res = client.post(
            "/api/v1/auth/login",
            json={"username": "admin@example.com", "password": "admin123"},
        )

        assert res.status_code == 200
        body = res.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"
        assert body["expires_in"] == 86400
        assert len(body["access_token"]) > 20

    def test_login_wrong_password(self, client):
        res = client.post(
            "/api/v1/auth/login",
            json={"username": "admin@example.com", "password": "wrong"},
        )

        assert res.status_code == 401
        detail = res.json()["detail"]
        assert detail["error"]["code"] == "INVALID_CREDENTIALS"

    def test_login_user_not_found(self, client):
        res = client.post(
            "/api/v1/auth/login",
            json={"username": "nobody@example.com", "password": "admin123"},
        )

        assert res.status_code == 401
        assert res.json()["detail"]["error"]["code"] == "INVALID_CREDENTIALS"

    def test_login_disabled_tenant(self, client):
        res = client.post(
            "/api/v1/auth/login",
            json={"username": "disabled@example.com", "password": "admin123"},
        )

        assert res.status_code == 403
        assert res.json()["detail"]["error"]["code"] == "TENANT_DISABLED"

    def test_login_empty_body(self, client):
        res = client.post("/api/v1/auth/login", json={})

        assert res.status_code == 422


class TestAuthDependency:
    def test_missing_token(self, client):
        res = client.get("/api/v1/chat/history?customer_id=cust_001")

        assert res.status_code == 401
        assert res.json()["detail"]["error"]["code"] == "UNAUTHORIZED"

    def test_malformed_header(self, client):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_001",
            headers={"Authorization": "Basic czp3cm9uZw=="},
        )

        assert res.status_code == 401

    def test_garbage_token(self, client):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_001",
            headers={"Authorization": "Bearer garbage"},
        )

        assert res.status_code == 401
