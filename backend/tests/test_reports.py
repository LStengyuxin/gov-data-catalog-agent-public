from __future__ import annotations


class TestReports:
    def test_summarize_report_success(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr("backend.report.service.DEEPSEEK_API_KEY", "")
        session = client.post(
            "/api/v1/chat/sessions",
            json={"customer_id": "cust_001"},
            headers=auth_headers,
        ).json()

        res = client.post(
            "/api/v1/reports/summarize",
            json={
                "session_id": session["session_id"],
                "template_type": "customer_service_summary",
            },
            headers=auth_headers,
        )

        assert res.status_code == 200
        body = res.json()
        assert body["report_id"].startswith("rep_")
        assert body["title"]
        assert body["summary"]
        assert len(body["key_actions"]) > 0
        assert "created_at" in body

    def test_summarize_missing_session(self, client, auth_headers):
        res = client.post(
            "/api/v1/reports/summarize",
            json={
                "session_id": "sess_missing",
                "template_type": "customer_service_summary",
            },
            headers=auth_headers,
        )

        assert res.status_code == 404
        assert res.json()["detail"]["error"]["code"] == "SESSION_NOT_FOUND"

    def test_export_report_success(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr("backend.report.service.DEEPSEEK_API_KEY", "")
        session = client.post(
            "/api/v1/chat/sessions",
            json={"customer_id": "cust_001"},
            headers=auth_headers,
        ).json()
        summary = client.post(
            "/api/v1/reports/summarize",
            json={
                "session_id": session["session_id"],
                "template_type": "customer_service_summary",
            },
            headers=auth_headers,
        ).json()

        res = client.get(
            f"/api/v1/reports/{summary['report_id']}/export",
            headers=auth_headers,
        )

        assert res.status_code == 200
        assert res.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        assert res.content.startswith(b"PK")

    def test_export_report_not_found(self, client, auth_headers):
        res = client.get("/api/v1/reports/rep_missing/export", headers=auth_headers)

        assert res.status_code == 404
        assert res.json()["detail"]["error"]["code"] == "REPORT_NOT_FOUND"

    def test_report_requires_auth(self, client):
        summarize = client.post(
            "/api/v1/reports/summarize",
            json={
                "session_id": "sess_missing",
                "template_type": "customer_service_summary",
            },
        )
        export = client.get("/api/v1/reports/rep_missing/export")

        assert summarize.status_code == 401
        assert export.status_code == 401
