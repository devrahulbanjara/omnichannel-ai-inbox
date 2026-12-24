from pydantic import SecretStr

from app.core.config import settings


def test_metrics_need_the_token(client, monkeypatch):
    assert client.get("/health/metrics").status_code == 401
    assert client.get("/health/metrics", headers={"Authorization": "Bearer "}).status_code == 401

    monkeypatch.setattr(settings, "metrics_token", SecretStr("secret"))
    response = client.get("/health/metrics", headers={"Authorization": "Bearer secret"})
    assert response.status_code == 200
    assert "inbox_jobs_failed 0\n" in response.text
