"""Replace spans from right to left so original offsets stay valid."""
import re

from app.services.mapping_vault import MappingVault
from app.services.pii_detector import Detection

TOKEN = re.compile(r"\[(?:PERSON|PHONE|EMAIL|BANK_ACCOUNT|PAN|AADHAAR|GSTIN|PF_ACCOUNT|DATE_OF_BIRTH|ADDRESS|IFSC|UPI_ID|IP_ADDRESS|DEVICE_ID|LOAN_ID|TEMPORARY_PRIVATE|TEMPORARY_ENTITY|PRIVATE_INFO|CUSTOM_[A-Z_]{1,48})_[1-9][0-9]*\]")
RESERVED_TOKEN = re.compile(r"\[[A-Z][A-Z_]*_[0-9]+\]")


def anonymize(message: str, detections: list[Detection], vault: MappingVault):
    if RESERVED_TOKEN.search(message):
        raise ValueError("Input contains reserved tokens")
    spans = vault.populate(detections)
    output = message
    previous = len(message)
    for item in reversed(detections):
        if not (0 <= item.start < item.end <= previous) or message[item.start:item.end] != item.value:
            raise ValueError("Invalid detection span")
        output = output[:item.start] + spans[(item.start, item.end)] + output[item.end:]
        previous = item.start
    return output, spans

