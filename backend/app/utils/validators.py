"""Local format checks. A valid format never proves ownership."""
import re

PAN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]", re.I)
GSTIN = re.compile(r"(?:0[1-9]|[12][0-9]|3[0-8]|97)[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", re.I)
BASE36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Verhoeff tables for Aadhaar checksum validation.
D = (
    (0,1,2,3,4,5,6,7,8,9),(1,2,3,4,0,6,7,8,9,5),
    (2,3,4,0,1,7,8,9,5,6),(3,4,0,1,2,8,9,5,6,7),
    (4,0,1,2,3,9,5,6,7,8),(5,9,8,7,6,0,4,3,2,1),
    (6,5,9,8,7,1,0,4,3,2),(7,6,5,9,8,2,1,0,4,3),
    (8,7,6,5,9,3,2,1,0,4),(9,8,7,6,5,4,3,2,1,0),
)
P = (
    (0,1,2,3,4,5,6,7,8,9),(1,5,7,6,2,8,3,0,9,4),
    (5,8,0,3,7,9,6,1,4,2),(8,9,1,6,0,4,3,5,2,7),
    (9,4,5,3,1,2,6,8,7,0),(4,2,8,6,5,7,3,9,0,1),
    (2,7,9,3,8,0,6,4,1,5),(7,0,4,6,9,1,3,2,5,8),
)


def valid_aadhaar(value: str) -> bool:
    digits = re.sub(r"\s", "", value)
    if not re.fullmatch(r"[2-9][0-9]{11}", digits):
        return False
    checksum = 0
    for i, digit in enumerate(reversed(digits)):
        checksum = D[checksum][P[i % 8][int(digit)]]
    return checksum == 0


def valid_gstin(value: str) -> bool:
    value = value.upper()
    if not GSTIN.fullmatch(value):
        return False
    factor, total = 2, 0
    for char in reversed(value[:-1]):
        product = BASE36.index(char) * factor
        total += product // 36 + product % 36
        factor = 1 if factor == 2 else 2
    return BASE36[(36 - total % 36) % 36] == value[-1]


def valid_phone(value: str) -> bool:
    digits = re.sub(r"[^0-9]", "", value)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    return bool(re.fullmatch(r"[6-9][0-9]{9}", digits))

