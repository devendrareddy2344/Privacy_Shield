from types import SimpleNamespace

from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway
from app.services.pii_detector import PiiDetector


class Echo:
    name = "spy"

    def __init__(self):
        self.sent = []

    def process(self, message, mode):
        self.sent.append(message.text)
        return message.text


def test_spacy_entities_are_request_local_without_rule_proposals(tmp_path):
    def nlp(text):
        entities = []
        if "Acme Labs" in text:
            start = text.index("Acme Labs")
            entities.append(SimpleNamespace(label_="ORG", start_char=start,
                                            end_char=start + 9, text="Acme Labs"))
        return SimpleNamespace(ents=entities)

    spy = Echo()
    gateway = Gateway(detector=PiiDetector(nlp=nlp), provider=spy,
                      settings=Settings(privacy_mode="adaptive", auto_propose=False,
                                        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    before = len(gateway.intelligence.rules())
    result = gateway.run(MessageRequest(message="Acme Labs is pending.", mode="summary"), True)
    assert "[TEMPORARY_ENTITY_1]" in spy.sent[0]
    assert "Acme Labs" not in spy.sent[0]
    assert "Acme Labs" in result.final_response
    gateway.run(MessageRequest(message="Pension identifier: PEN-483921."), True)
    assert len(gateway.intelligence.rules()) == before
    assert "rule_proposed" not in gateway.intelligence.summary()["events"]


def test_public_time_and_workflow_context_survive_masking(tmp_path):
    spy = Echo()
    gateway = Gateway(provider=spy, settings=Settings(
        privacy_mode="adaptive", auto_propose=False,
        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    message = ("Thank you for choosing our digital platform. Scheduled maintenance "
               "will take place this Sunday between 2:00 AM and 4:00 PM. "
               "Contact Ravi Kumar at ravi@example.com.")
    result = gateway.run(MessageRequest(message=message, mode="summary"), True)
    assert "Ravi Kumar" not in spy.sent[0]
    assert "ravi@example.com" not in spy.sent[0]
    assert "2:00 AM" in spy.sent[0]
    assert "4:00 PM" in spy.sent[0]
    assert "Scheduled maintenance" in spy.sent[0]
    assert "Ravi Kumar" in result.final_response


def test_ordinary_phrases_are_not_private_fields(tmp_path):
    spy = Echo()
    gateway = Gateway(provider=spy, settings=Settings(
        privacy_mode="adaptive", auto_propose=False,
        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    message = (
        "Thank you for choosing our digital platform, Ravi Kumar. "
        "Your Home Loan #HL-2026-88412 is available across all desktop browsers. "
        "Maintenance will take place this Sunday and brief interruptions may occur. "
        "Alerts will continue to be sent to ravi.kumar@example.com. "
        "Please visit the help center for feature release notes."
    )
    result = gateway.run(MessageRequest(message=message, mode="summary"), True)
    for phrase in ("Home Loan", "across", "take place", "may occur", "to be sent", "release notes"):
        assert phrase in spy.sent[0]
        assert phrase in result.final_response
    assert "Ravi Kumar" not in spy.sent[0]
    assert "HL-2026-88412" not in spy.sent[0]
    assert "ravi.kumar@example.com" not in spy.sent[0]


def test_generated_prose_is_not_redacted_as_unknown_words(tmp_path):
    class Reply:
        name = "spy"

        def process(self, message, mode):
            return "We will facilitate your onboarding and share release notes. Ref ZXQ-883912."

    gateway = Gateway(provider=Reply(), settings=Settings(
        privacy_mode="adaptive", auto_propose=False,
        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    result = gateway.run(MessageRequest(message="Please review the request."), True)
    assert "facilitate your onboarding" in result.final_response
    assert "release notes" in result.final_response
    assert "ZXQ-883912" not in result.final_response
    assert "PRIVATE_OUTPUT_REDACTED" in result.privacy_flags
