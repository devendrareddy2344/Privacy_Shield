import pytest

from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway
from app.services.privacy_guard import PrivacyBlocked


class Echo:
    name = "spy"

    def __init__(self):
        self.sent = []

    def process(self, message, mode):
        self.sent.append(message.text)
        return message.text


@pytest.mark.parametrize("message", [
    "Please review ~unfamiliar private content.",
    "Medical condition: " + "sensitive " * 30,
])
def test_uncertain_content_is_temporarily_masked_and_sent(tmp_path, message):
    spy = Echo()
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="gemini",
                                        intelligence_file=str(tmp_path / "test.sqlite3")),
                      provider=spy)
    assert gateway.preflight(message).allowed
    result = gateway.run(MessageRequest(message=message), True)
    assert spy.sent == ["[TEMPORARY_PRIVATE_1]"]
    assert result.final_response == message
    assert "TEMPORARY_FULL_MASK" in result.privacy_flags


def test_structural_failure_does_not_call_provider(tmp_path, monkeypatch):
    from app.services import gateway as gateway_module

    spy = Echo()
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="gemini",
                                        intelligence_file=str(tmp_path / "test.sqlite3")),
                      provider=spy)

    def broken_guard(*args, **kwargs):
        raise PrivacyBlocked()

    monkeypatch.setattr(gateway_module, "validate", broken_guard)
    with pytest.raises(PrivacyBlocked):
        gateway.run(MessageRequest(message="Please review the request."), True)
    assert spy.sent == []
