"""Synthetic regression for a mixed financial, identity and device message."""
from app.core.config import Settings
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway


class EchoProvider:
    name = "spy"

    def __init__(self):
        self.sent = []

    def process(self, message, mode):
        self.sent.append(message.text)
        return message.text


def test_mixed_message_is_masked_and_restored(tmp_path):
    message = (
        "Dear Nikhil Varadarajan (DOB: 19/04/1991), verified with PAN KLMNO4321P "
        "and Aadhaar 5678 1234 9012 at Flat 307, Maple Heights, Pune 411001, "
        "your Home Loan #HL-2025-83219 EMI of ₹42,000 is linked to SBI A/C 20876543219 "
        "(IFSC: SBIN0001234), your PF Account MH/PUN/0123456/000/0001234 "
        "(UAN: 100234567891) has been credited, and your registered mobile "
        "+91 98765 43210 (email: nikhil.test@example.com) used 64.2 GB of data "
        "and made 14 UPI payments totaling ₹18,450 via nikhil.test@okbank "
        "from IP 192.0.2.144 on device IMEI 359102847561092."
    )
    private = [
        "Nikhil Varadarajan", "19/04/1991", "KLMNO4321P", "5678 1234 9012",
        "Flat 307, Maple Heights, Pune 411001", "HL-2025-83219", "20876543219",
        "SBIN0001234", "MH/PUN/0123456/000/0001234", "100234567891",
        "+91 98765 43210", "nikhil.test@example.com", "nikhil.test@okbank",
        "192.0.2.144", "359102847561092",
    ]
    spy = EchoProvider()
    gateway = Gateway(settings=Settings(privacy_mode="adaptive", provider="gemini",
                                       intelligence_file=str(tmp_path / "test.sqlite3")),
                      provider=spy)
    result = gateway.run(MessageRequest(message=message, mode="summary"), True)
    assert len(spy.sent) == 1
    for value in private:
        assert value.casefold() not in spy.sent[0].casefold()
        assert value.casefold() in result.final_response.casefold()
    for ordinary in ("₹42,000", "64.2 GB", "14 UPI payments", "₹18,450"):
        assert ordinary in spy.sent[0]
    assert {"DATE_OF_BIRTH", "ADDRESS", "IFSC", "UPI_ID", "IP_ADDRESS",
            "DEVICE_ID", "LOAN_ID", "BANK_ACCOUNT", "PAN", "AADHAAR",
            "PF_ACCOUNT", "PHONE", "EMAIL", "PERSON"} <= {e.type for e in result.entities}
