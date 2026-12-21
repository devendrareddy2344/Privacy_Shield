import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.core.config import Settings
from app.main import app
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway
from app.services.intelligence_store import RuleError, validate_rule
from app.services.privacy_guard import PrivacyBlocked


class Echo:
    name = "spy"

    def __init__(self):
        self.sent = []

    def process(self, message, mode):
        self.sent.append(message.text)
        return message.text


@pytest.fixture
def adaptive(tmp_path):
    spy = Echo()
    settings = Settings(privacy_mode="adaptive", provider="gemini",
                        auto_propose=True,
                        intelligence_file=str(tmp_path / "intelligence.sqlite3"),
                        admin_token="test-admin")
    return Gateway(settings=settings, provider=spy), spy


def test_unknown_is_masked_proposed_then_approved(adaptive):
    gateway, spy = adaptive
    original = "Pension identifier: PEN-483921."
    result = gateway.run(MessageRequest(message=original, mode="summary"), True)
    assert "PEN-483921" not in spy.sent[0]
    assert "PEN-483921" in result.final_response
    assert result.new_field_count == 1
    rule = next(r for r in gateway.intelligence.rules() if r["label"] == "pension identifier")
    assert rule["state"] == "pending"
    gateway.intelligence.decide(rule["id"], True)
    result = gateway.run(MessageRequest(message="Please review pension identifier PEN-734829."), True)
    assert "[CUSTOM_PENSION_IDENTIFIER_1]" in result.sent_message
    assert "PEN-734829" in result.final_response
    assert result.new_field_count == 0


def test_versions_disable_reject_and_rollback(adaptive):
    gateway, _ = adaptive
    store = gateway.intelligence
    rule = next(r for r in store.rules() if r["label"] == "employee id")
    rid = rule["id"]
    store.update(rid, threshold=0.95)
    assert next(r for r in store.rules() if r["id"] == rid)["active"] == 1
    store.decide(rid, True)
    store.update(rid, enabled=False)
    assert not any(r["id"] == rid for r in store.active_rules())
    store.update(rid, enabled=True)
    store.rollback(rid, 1)
    store.update(rid, risk="critical")
    store.decide(rid, False)
    current = next(r for r in store.rules() if r["id"] == rid)
    assert current["active"] == 1
    assert current["versions"][-1]["decision"] == "rejected"
    with pytest.raises(RuleError):
        store.rollback(rid, 3)


def test_validation_rejects_unsafe_configuration(adaptive):
    store = adaptive[0].intelligence
    assert validate_rule("pension identifier", "code", 0.8, "high")["passed"]
    for label in ["(a+)+$", "Ravi Kumar", "customer id.*", "number"]:
        with pytest.raises(RuleError):
            store.propose(label)
    with pytest.raises(RuleError):
        store.propose("pension identifier", "arbitrary")
    with pytest.raises(RuleError):
        store.propose("pension identifier", threshold=1.5)


def test_failed_positive_or_negative_validation_never_activates(monkeypatch, adaptive):
    from app.services import intelligence_store

    store = adaptive[0].intelligence
    store.rules()
    monkeypatch.setattr(intelligence_store, "matches", lambda *args: iter(()))
    with pytest.raises(RuleError):
        store.propose("pension identifier")
    monkeypatch.setattr(intelligence_store, "matches", lambda *args: iter([(0, 1, 0.99)]))
    with pytest.raises(RuleError):
        store.propose("pension identifier")


def test_unknown_inline_field_does_not_escape(adaptive):
    gateway, spy = adaptive
    result = gateway.run(MessageRequest(message="Please review. Mysteryfield: health."), True)
    assert "Mysteryfield: health" not in spy.sent[0]
    assert "health" not in spy.sent[0].lower()
    assert "PRIVATE_DATA_MASKED" in result.privacy_flags


def test_audit_has_no_values_or_message(adaptive):
    gateway, _ = adaptive
    secret = "PEN-948271"
    gateway.run(MessageRequest(message=f"Pension identifier: {secret}."), True)
    gateway.intelligence.feedback("missed")
    with sqlite3.connect(gateway.settings.intelligence_file) as db:
        persisted = "\n".join(db.iterdump())
    assert secret not in persisted
    assert "Pension identifier:" not in persisted
    assert "PRIVATE_INFO_1" not in persisted
    summary = gateway.intelligence.summary()
    assert summary["total_detected"] > 0
    assert summary["masking_success"] == 1
    assert summary["feedback"]["missed"] == 1


def test_failure_never_calls_provider(adaptive, monkeypatch):
    gateway, spy = adaptive
    def fail(_):
        raise RuntimeError("local detector failed")
    monkeypatch.setattr(gateway, "_detect", fail)
    with pytest.raises(PrivacyBlocked):
        gateway.run(MessageRequest(message="Private value"), True)
    assert spy.sent == []
    assert gateway.intelligence.summary()["blocked_requests"] == 1


def test_admin_endpoints_require_authorization(adaptive, monkeypatch):
    gateway, _ = adaptive
    monkeypatch.setattr(routes, "gateway", gateway)
    client = TestClient(app)
    payload = {"label": "pension identifier", "validator": "code"}
    assert client.post("/api/rules/propose", json=payload).status_code == 403
    headers = {"X-Admin-Token": "test-admin"}
    response = client.post("/api/rules/propose", json=payload, headers=headers)
    assert response.status_code == 200
    rid = response.json()["rule_id"]
    assert client.post("/api/rules/approve", json={"rule_id": rid}, headers=headers).status_code == 200
    assert client.put(f"/api/rules/{rid}", json={"enabled": False}, headers=headers).status_code == 200
    assert client.post(f"/api/rules/{rid}/rollback", json={"version": 1}, headers=headers).status_code == 200
    assert client.get("/api/audit").status_code == 200
    assert client.get("/api/intelligence/summary").status_code == 200
    assert client.post("/api/rules/propose", json={"label": "x" * 100}, headers=headers).status_code == 422


@pytest.mark.parametrize(("message", "secret", "token"), [
    ("Passport number: PZ4839201.", "PZ4839201", "CUSTOM_PASSPORT_NUMBER"),
    ("Credit card number: 4111 1111 1111 1111.", "4111 1111 1111 1111", "CUSTOM_CREDIT_CARD_NUMBER"),
    ("Residential address: 17 Sample Lane.", "17 Sample Lane", "CUSTOM_RESIDENTIAL_ADDRESS"),
    ("Medical record id: MR-827361.", "MR-827361", "CUSTOM_MEDICAL_RECORD_ID"),
])
def test_seeded_rules_mask_and_restore(adaptive, message, secret, token):
    gateway, spy = adaptive
    result = gateway.run(MessageRequest(message=message, mode="summary"), True)
    assert secret not in spy.sent[0]
    assert token in result.sent_message
    assert secret in result.final_response
