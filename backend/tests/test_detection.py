import pytest
from uuid import uuid4

from app.services.entity_normalizer import SessionNumbers, normalize_name, resolve_names
from app.services.mapping_vault import MappingVault
from app.services.anonymizer import anonymize
from app.services.deanonymizer import restore
from app.services.pii_detector import Detection, PiiDetector
from app.services.evaluation_service import evaluate, load_samples
from app.utils.validators import valid_aadhaar, valid_gstin, valid_phone


@pytest.fixture(scope="module")
def detector():
    return PiiDetector()


@pytest.mark.parametrize("message,kind,value", [
    ("Contact Ravi Kumar at 98765 43210.", "PERSON", "Ravi Kumar"),
    ("Call 98765 43210.", "PHONE", "98765 43210"),
    ("Email priya@example.com.", "EMAIL", "priya@example.com"),
    ("Bank account number 123456789012.", "BANK_ACCOUNT", "123456789012"),
    ("PAN ABCDE1234F.", "PAN", "ABCDE1234F"),
    ("Aadhaar 2345 6789 0123.", "AADHAAR", "2345 6789 0123"),
    ("GSTIN 29ABCDE1234F1Z5.", "GSTIN", "29ABCDE1234F1Z5"),
])
def test_categories(detector, message, kind, value):
    assert any(d.type == kind and d.value == value for d in detector.detect(message))


@pytest.mark.parametrize("message", [
    "Order 9876543210 costs ₹2,500.",
    "Invoice 784512 and transaction reference 987654321012 are pending.",
    "Tracking number 987654321012 is scheduled for tomorrow.",
    "Delivery is on 12/05/2026 for 3 items.",
    "Order ABCDE1234F is pending.",
])
def test_ordinary_numbers(detector, message):
    assert not [d for d in detector.detect(message) if d.type != "PERSON"]


def test_normalization_and_aliases():
    assert normalize_name("  RAVI   KUMAR. ") == "ravi kumar"
    names = resolve_names(["Ravi Kumar", "RAVI KUMAR", "Ravi K.", "Ravi Kapur"])
    assert names["ravi k"] == "ravi k"  # Ambiguous initials stay separate.
    assert resolve_names(["Ravi Kumar", "Ravi K."])["ravi k"] == "ravi kumar"
    assert resolve_names(["R. Kumar"], {"R. Kumar": "Ravi Kumar"})["r kumar"] == "ravi kumar"
    assert resolve_names(["Ravi Kumar", "Ravi Kumari"])["ravi kumari"] == "ravi kumari"


def test_confirmed_aliases_share_session_number():
    numbers, session = SessionNumbers(), uuid4()
    aliases = {"R. Kumar": "Ravi Kumar"}
    first = MappingVault(numbers, session, aliases)
    second = MappingVault(numbers, session, aliases)
    _, a = anonymize("R. Kumar", [Detection("PERSON", 0, 8, "R. Kumar")], first)
    _, b = anonymize("Ravi Kumar", [Detection("PERSON", 0, 10, "Ravi Kumar")], second)
    assert a[(0, 8)] == b[(0, 10)]
    assert first.restore(a[(0, 8)]) == "R. Kumar"
    assert second.restore(b[(0, 10)]) == "Ravi Kumar"


def test_tokens_and_restoration():
    message = "Ravi Kumar / RAVI KUMAR / 9876543210 / 98765 43210 / 45678"
    values = [("PERSON", "Ravi Kumar"), ("PERSON", "RAVI KUMAR"),
              ("PHONE", "9876543210"), ("PHONE", "98765 43210")]
    ds = [Detection(kind, message.index(value), message.index(value) + len(value), value)
          for kind, value in values]
    vault = MappingVault(SessionNumbers())
    outgoing, _ = anonymize(message, ds, vault)
    assert outgoing.count("[PERSON_1]") == 2
    assert outgoing.count("[PHONE_1]") == 2
    assert "45678" in outgoing
    reply, unknown = restore("[PERSON_1] [PHONE_1] [PERSON_1]", vault)
    assert reply == "Ravi Kumar 98765 43210 Ravi Kumar"
    assert not unknown
    assert restore("[FOO_99]", vault) == ("[FOO_99]", True)
    vault.clear()
    assert restore("[PERSON_1]", vault)[1]


def test_validators():
    assert valid_phone("+91 98765 43210")
    assert not valid_phone("1234567890")
    assert not valid_aadhaar("2345 6789 0123")
    assert not valid_gstin("29ABCDE1234F1Z5")
    # Exactly one final checksum digit is valid for a fixed prefix.
    assert sum(valid_aadhaar("23456789012" + str(i)) for i in range(10)) == 1
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    assert sum(valid_gstin("29ABCDE1234F1Z" + c) for c in alphabet) == 1


def test_evaluation_uses_independent_labels(detector):
    class EmptyDetector:
        def detect(self, message):
            return []
    report = evaluate(EmptyDetector(), [1])
    assert report.missed == len(load_samples()[0]["entities"])
    assert report.recall == 0
    assert report.precision == 0
    real = evaluate(detector)
    assert len(real.cases) >= 10
    assert real.true_positives > 0

