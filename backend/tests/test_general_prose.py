import pytest

from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway


class Echo:
    name = "spy"

    def __init__(self):
        self.sent = []

    def process(self, message, mode):
        self.sent.append(message.text)
        return message.text


@pytest.mark.parametrize(("message", "public"), [
    ("The quarterly reconciliation is scheduled for Tuesday. Contact Neha Verma at neha@example.com.",
     "quarterly reconciliation"),
    ("The warehouse will dispatch replacement components after the inventory audit. Call Neha Verma.",
     "dispatch replacement components"),
    ("The engineering team will deploy a patch across regional clusters. Contact Neha Verma.",
     "deploy a patch across regional clusters"),
    ("Our workflow improvements enhance readability and simplify troubleshooting. "
     "Contact Neha Verma at neha@example.com.",
     "workflow improvements enhance readability and simplify troubleshooting"),
])
def test_unrelated_prose_and_identifiers(tmp_path, message, public):
    spy = Echo()
    gateway = Gateway(provider=spy, settings=Settings(
        privacy_mode="adaptive", provider="gemini", auto_propose=False,
        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    result = gateway.run(MessageRequest(message=message, mode="summary"), True)
    assert public in spy.sent[0]
    assert public in result.final_response
    assert "Neha Verma" not in spy.sent[0]
    assert "neha@example.com" not in spy.sent[0]


def test_personal_health_context_is_masked(tmp_path):
    spy = Echo()
    gateway = Gateway(provider=spy, settings=Settings(
        privacy_mode="adaptive", provider="gemini", auto_propose=False,
        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    gateway.run(MessageRequest(message="Neha Verma was diagnosed with diabetes.", mode="summary"), True)
    assert "Neha Verma" not in spy.sent[0]
    assert "diabetes" not in spy.sent[0]


@pytest.mark.parametrize(("message", "value"), [
    ("Ravi has diabetes.", "diabetes"),
    ("Ravi is diabetic.", "diabetic"),
    ("Ravi takes insulin daily.", "insulin"),
    ("The patient has diabetes and requires treatment.", "diabetes"),
    ("she is allergic to peanuts.", "peanuts"),
    ("The service is ready and Ravi has diabetes.", "diabetes"),
])
def test_attributes_with_missed_single_names_are_masked(tmp_path, message, value):
    spy = Echo()
    gateway = Gateway(provider=spy, settings=Settings(
        privacy_mode="adaptive", auto_propose=False,
        intelligence_file=str(tmp_path / "intelligence.sqlite3")))
    gateway.run(MessageRequest(message=message, mode="summary"), True)
    assert value not in spy.sent[0].casefold()
