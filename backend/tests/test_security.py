import logging
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services import gateway as gateway_module
from app.services.gateway import Gateway
from app.services.mapping_vault import MappingVault
from app.services.pii_detector import Detection
from app.services.privacy_guard import PrivacyBlocked
from app.services.ai_service import ProviderError
from app.services import ai_service


class FixedDetector:
    def detect(self, message):
        if "Ravi Kumar" in message:
            start = message.index("Ravi Kumar")
            return [Detection("PERSON", start, start + 10, "Ravi Kumar")]
        return []


class SpyAI:
    name = "spy"

    def __init__(self):
        self.calls = []

    def process(self, message, mode):
        self.calls.append(message.text)
        return "Thank you [PERSON_1]."


def test_only_protected_message_reaches_provider(caplog):
    spy = SpyAI()
    gateway = Gateway(detector=FixedDetector(), provider=spy)
    with caplog.at_level(logging.DEBUG):
        result = gateway.run(MessageRequest(message="Contact Ravi Kumar."), True)
    assert spy.calls == ["Contact [PERSON_1]."]
    assert result.final_response == "Thank you Ravi Kumar."
    assert "Ravi Kumar" not in caplog.text
    assert "Ravi Kumar" not in result.sent_message


@pytest.mark.parametrize("failure", ["detection", "anonymization", "mapping", "guard"])
def test_fail_closed_zero_provider_calls(monkeypatch, failure):
    spy = SpyAI()
    detector = FixedDetector()
    gateway = Gateway(detector=detector, provider=spy)

    def fail(*args, **kwargs):
        raise RuntimeError("private data")

    if failure == "detection":
        monkeypatch.setattr(detector, "detect", fail)
    elif failure == "anonymization":
        monkeypatch.setattr(gateway_module, "anonymize", fail)
    elif failure == "mapping":
        monkeypatch.setattr(MappingVault, "verify", lambda *args: False)
    else:
        monkeypatch.setattr(gateway_module, "validate", fail)
    with pytest.raises(PrivacyBlocked):
        gateway.run(MessageRequest(message="Contact Ravi Kumar."), True)
    assert spy.calls == []


def test_tampered_outgoing_blocked(monkeypatch):
    original = gateway_module.anonymize

    def tamper(*args):
        outgoing, spans = original(*args)
        return outgoing + " Ravi Kumar", spans

    monkeypatch.setattr(gateway_module, "anonymize", tamper)
    spy = SpyAI()
    with pytest.raises(PrivacyBlocked):
        Gateway(detector=FixedDetector(), provider=spy).run(MessageRequest(message="Contact Ravi Kumar."), True)
    assert not spy.calls


def test_external_unknown_words_blocked():
    spy = SpyAI()
    gateway = Gateway(detector=FixedDetector(), provider=spy, settings=Settings(privacy_mode="mask", provider="gemini"))
    with pytest.raises(PrivacyBlocked):
        gateway.run(MessageRequest(message="Contact Xylophona."), True)
    assert not spy.calls


def test_external_approved_text_and_unlabeled_numbers():
    spy = SpyAI()
    gateway = Gateway(detector=FixedDetector(), provider=spy, settings=Settings(privacy_mode="mask", provider="gemini"))
    result = gateway.run(MessageRequest(message="Contact Ravi Kumar."), True)
    assert result.status == "PROTECTED"
    assert spy.calls == ["Contact [PERSON_1]."]
    with pytest.raises(PrivacyBlocked):
        gateway.run(MessageRequest(message="Contact Ravi Kumar at 98 76 54."), True)
    assert len(spy.calls) == 1


def test_request_isolation():
    spy = SpyAI()
    gateway = Gateway(detector=FixedDetector(), provider=spy)
    session = uuid4()
    first = gateway.run(MessageRequest(message="Contact Ravi Kumar.", session_id=session), True)
    second = gateway.run(MessageRequest(message="Contact Ravi Kumar.", session_id=session), True)
    assert first.sent_message == second.sent_message
    with pytest.raises(ProviderError):
        gateway.run(MessageRequest(message="Hello.", session_id=session), True)
    # A token from a prior request cannot be restored in the next request.


def test_provider_failure_is_safe():
    class BrokenAI:
        name = "broken"

        def process(self, message, mode):
            raise RuntimeError("provider body")
    with pytest.raises(ProviderError):
        Gateway(detector=FixedDetector(), provider=BrokenAI()).run(
            MessageRequest(message="Contact Ravi Kumar."), True)


def test_gemini_http_payload_contains_only_guarded_text(monkeypatch):
    calls = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Hello [PERSON_1]."}]}}]}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return Response()

    monkeypatch.setattr(ai_service.httpx, "Client", Client)
    gateway = Gateway(detector=FixedDetector(), settings=Settings(privacy_mode="mask", provider="gemini", gemini_key="test-key"))
    result = gateway.run(MessageRequest(message="Contact Ravi Kumar."), True)
    assert result.final_response == "Hello Ravi Kumar."
    assert len(calls) == 1
    url, payload = calls[0]
    assert url.startswith("https://generativelanguage.googleapis.com/")
    assert payload["headers"]["x-goog-api-key"] == "test-key"
    assert "Ravi Kumar" not in str(payload["json"])
    assert "[PERSON_1]" in str(payload["json"])
    assert "[PRIVACY_WARNING]" in payload["json"]["systemInstruction"]["parts"][0]["text"]


def test_reserved_token_blocked():
    spy = SpyAI()
    with pytest.raises(PrivacyBlocked):
        Gateway(detector=FixedDetector(), provider=spy).run(
            MessageRequest(message="Contact [PERSON_1]."), True)
    assert not spy.calls

