import pytest

from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway
from app.services.pii_detector import PiiDetector, find_pf_accounts


@pytest.mark.parametrize("message,value", [
    ("PF account number is 1234 5678 9012.", "1234 5678 9012"),
    ("UAN is 100012345678.", "100012345678"),
    ("UAN number is 100012345678.", "100012345678"),
    ("PF member ID is MH/BNG/1234567/000/0001234.", "MH/BNG/1234567/000/0001234"),
    ("EPF member ID MHBNG12345670000001234.", "MHBNG12345670000001234"),
])
def test_pf_detection(message, value):
    assert [message[a:b] for a, b in find_pf_accounts(message)] == [value]
    assert any(d.type == "PF_ACCOUNT" and d.value == value for d in PiiDetector().detect(message))


@pytest.mark.parametrize("message", [
    "Order number 100012345678 is pending.",
    "Invoice 1234 5678 9012 is paid.",
    "Bank account number 123456789012 is pending.",
])
def test_unrelated_numbers_are_not_pf(message):
    assert find_pf_accounts(message) == []


def test_pf_is_masked_and_flagged():
    result = Gateway(settings=Settings(privacy_mode="mask", provider="mock")).run(
        MessageRequest(message="PF account number is 1234 5678 9012."), True)
    assert result.counts["PF_ACCOUNT"] == 1
    assert "[PF_ACCOUNT_1]" in result.sent_message
    assert "1234 5678 9012" not in result.sent_message
    assert "1234 5678 9012" in result.final_response
    assert result.privacy_flags == ["PF_ACCOUNT_DETECTED"]


def test_external_provider_receives_pf_token_only():
    class Provider:
        name = "test"
        sent = None

        def process(self, message, mode):
            self.sent = message.text
            return "Received [PF_ACCOUNT_1]."

    provider = Provider()
    result = Gateway(settings=Settings(privacy_mode="mask", provider="gemini"), provider=provider).run(
        MessageRequest(message="UAN is 100012345678."), True)
    assert "100012345678" not in provider.sent
    assert "[PF_ACCOUNT_1]" in provider.sent
    assert result.final_response == "Received 100012345678."


def test_unexpected_pf_in_provider_response_is_redacted():
    class Provider:
        name = "test"

        def process(self, message, mode):
            return "Your UAN is 100012345678."

    result = Gateway(settings=Settings(privacy_mode="mask", provider="mock"), provider=Provider()).run(
        MessageRequest(message="Hello."), True)
    assert result.final_response == "Your UAN is [PF_ACCOUNT_REDACTED]."
    assert result.privacy_flags == ["PF_ACCOUNT_IN_AI_RESPONSE"]
