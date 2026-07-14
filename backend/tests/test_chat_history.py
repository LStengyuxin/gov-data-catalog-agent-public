from __future__ import annotations

class TestChatHistory:
    def test_returns_paginated_messages(self, client, auth_headers):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_001",
            headers=auth_headers,
        )

        assert res.status_code == 200
        body = res.json()
        assert len(body["data"]) == 2
        assert body["meta"]["page"] == 1
        assert body["meta"]["total"] == 2

        roles = [m["role"] for m in body["data"]]
        assert "user" in roles
        assert "assistant" in roles

    def test_filters_by_customer_id(self, client, auth_headers):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_002",
            headers=auth_headers,
        )

        assert res.status_code == 200
        body = res.json()
        assert body["meta"]["total"] == 1
        assert body["data"][0]["content"] == "我的订单什么时候发货？"

    def test_no_results(self, client, auth_headers):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_999",
            headers=auth_headers,
        )

        assert res.status_code == 200
        body = res.json()
        assert body["data"] == []
        assert body["meta"]["total"] == 0

    def test_pagination(self, client, auth_headers):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_001&page=1&page_size=1",
            headers=auth_headers,
        )

        assert res.status_code == 200
        body = res.json()
        assert len(body["data"]) == 1
        assert body["meta"]["page"] == 1
        assert body["meta"]["page_size"] == 1
        assert body["meta"]["total"] == 2

    def test_missing_customer_id(self, client, auth_headers):
        res = client.get("/api/v1/chat/history", headers=auth_headers)

        assert res.status_code == 422

    def test_page_less_than_one(self, client, auth_headers):
        res = client.get(
            "/api/v1/chat/history?customer_id=cust_001&page=0",
            headers=auth_headers,
        )

        assert res.status_code == 422
