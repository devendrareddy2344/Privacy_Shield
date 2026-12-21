import pytest

from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway


class Spy:
    name = "spy"

    def __init__(self, reply="Thank you for the update."):
        self.sent = []
        self.reply = reply

    def process(self, message, mode):
        self.sent.append(message.text)
        return self.reply


@pytest.mark.parametrize("message,private", [
    ("Health insurance claim number CLM-98123 is pending.", "CLM-98123"),
    ("Loan account number LN123456 is pending.", "LN123456"),
    ("Ticket ID TKT998877 is pending.", "TKT998877"),
    ("UnfamiliarField: ZQ-763829", "ZQ-763829"),
    ("Please review Xylophona.", "Xylophona"),
    ("Contact Ravi Kumar at 98765 43210.", "Ravi Kumar"),
])
def test_adaptive_masks_before_external_provider(message, private):
    spy = Spy()
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="gemini"), provider=spy)
    result = gateway.run(MessageRequest(message=message), True)
    assert len(spy.sent) == 1
    assert private not in spy.sent[0]
    assert result.sent_message == spy.sent[0]
    assert "PRIVATE_DATA_MASKED" in result.privacy_flags


def test_ordinary_order_number_preserved():
    spy = Spy()
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="gemini"), provider=spy)
    result = gateway.run(MessageRequest(message="Order number 45678 is pending."), True)
    assert "45678" in result.sent_message


def test_unexpected_private_output_is_redacted():
    spy = Spy("Your claim number CLM-98123 is pending.")
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="mock"), provider=spy)
    result = gateway.run(MessageRequest(message="Please provide an update."), True)
    assert "CLM-98123" not in result.final_response
    assert "PRIVATE_OUTPUT_REDACTED" in result.privacy_flags


def test_medical_specialty_in_reply_is_not_redacted(tmp_path):
    spy = Spy("We received your request for a Cardiology consultation.")
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="mock",
                                       intelligence_file=str(tmp_path / "intelligence.sqlite3")),
                      provider=spy)
    result = gateway.run(MessageRequest(message="Please book a Cardiology appointment."), True)
    assert "Cardiology" in result.final_response
    assert "PRIVATE_OUTPUT_REDACTED" not in result.privacy_flags


def test_new_field_requires_approval_and_survives_restart(tmp_path):
    path = str(tmp_path / "intelligence.sqlite3")
    settings = Settings(privacy_mode="adaptive", provider="mock", intelligence_file=path, auto_propose=True)
    spy = Spy()
    gateway = Gateway(settings=settings, provider=spy)
    result = gateway.run(MessageRequest(message="Pension identifier: AX-77331"), True)
    assert result.new_field_count == 1
    assert "AX-77331" not in spy.sent[-1]
    rule = next(r for r in gateway.intelligence.rules() if r["label"] == "pension identifier")
    assert rule["state"] == "pending"
    gateway.intelligence.decide(rule["id"], True)
    result = Gateway(settings=settings, provider=spy).run(
        MessageRequest(message="Please review pension identifier ZX-99112."), True)
    assert "ZX-99112" not in spy.sent[-1]
    assert "[CUSTOM_PENSION_IDENTIFIER_" in result.sent_message
