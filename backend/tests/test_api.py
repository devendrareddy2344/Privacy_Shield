from fastapi.testclient import TestClient

from app.main import app
from app.api import routes
from app.core.config import Settings
from app.services.gateway import Gateway

client = TestClient(app)


def test_health_and_samples():
    assert client.get("/health").status_code == 200
    samples = client.get("/api/samples").json()
    assert len(samples) >= 10
    assert all("entities" in sample for sample in samples)


def test_workflow():
    message = "Contact Ravi Kumar at 98765 43210."
    for endpoint in ("analyze", "anonymize", "process"):
        response = client.post("/api/" + endpoint, json={"message": message})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        data = response.json()
        assert data["counts"]["PERSON"] == 1
        assert "mapping" not in data
    assert "Ravi Kumar" not in data["sent_message"]
    assert "Ravi Kumar" in data["final_response"]


def test_validation_errors_do_not_echo_input():
    response = client.post("/api/process", json={"message": "secret-value", "mode": "secret-value"})
    assert response.status_code == 422
    assert "secret-value" not in response.text


def test_evaluate():
    response = client.post("/api/evaluate", json={"sample_ids": [1, 2]})
    assert response.status_code == 200
    assert response.json()["true_positives"] > 0
    assert client.post("/api/evaluate", json={"sample_ids": [999]}).status_code == 400


def test_all_synthetic_samples_process():
    for sample in client.get("/api/samples").json():
        response = client.post("/api/process", json={"message": sample["message"]})
        assert response.status_code == 200, sample["id"]
        assert response.json()["status"] == "PROTECTED"


def test_missing_provider_key_is_reported_safely(monkeypatch):
    monkeypatch.setattr(routes, "gateway", Gateway(settings=Settings(privacy_mode="mask", provider="gemini", gemini_key="")))
    assert client.get("/health").json()["provider_ready"] is False
    response = client.post("/api/process", json={"message": "Contact Ravi Kumar."})
    assert response.status_code == 503
    assert response.json()["detail"] == "AI provider configuration is incomplete."

