"""The only path to an AI provider passes through this validation boundary."""
import re
from dataclasses import dataclass

from app.services.anonymizer import TOKEN
from app.services.mapping_vault import MappingVault
from app.services.pii_detector import Detection, PiiDetector


class PrivacyBlocked(Exception):
    """A safe, non-sensitive error raised before any provider call."""


@dataclass(frozen=True)
class ProtectedMessage:
    text: str


# External egress is deliberately restricted to a small business vocabulary.
# Unknown words are blocked even if local NER did not recognize them.
SAFE_WORDS = frozenset("""
a an the please contact call email send invoice to on at regarding about his her
their customer customers account bank number no savings beneficiary belongs
verify is was are has have needs need update order purchased product for
or and with via by from named name balance outstanding of in this that it
support reply respond summarize summary message request review payment
paid due total price cost quantity items delivery date reference transaction
tracking status shipped scheduled today tomorrow yesterday thank you hello hi
dear regards team help information details confirm confirmed received processing
processed shipped delivered pending check provide regarding regarding
""".split())


def validate(message: str, outgoing: str, detections: list[Detection],
             spans: dict[tuple[int, int], str], vault: MappingVault,
             detector: PiiDetector, external: bool = False) -> ProtectedMessage:
    try:
        expected = message
        previous = len(message)
        if len(spans) != len(detections) or not vault.verify(detections, spans):
            raise PrivacyBlocked()
        for item in reversed(detections):
            token = spans.get((item.start, item.end), "")
            if (not 0 <= item.start < item.end <= previous
                    or message[item.start:item.end] != item.value
                    or not TOKEN.fullmatch(token) or not vault.contains(token)):
                raise PrivacyBlocked()
            expected = expected[:item.start] + token + expected[item.end:]
            previous = item.start
        if expected != outgoing:
            raise PrivacyBlocked()
        # Check every occurrence, including alternate spellings in this request.
        # A separator prevents a name rule from matching across a token.
        masked = TOKEN.sub(lambda m: "|" * len(m.group()), outgoing)
        for item in detections:
            value = item.value.strip()
            if value and re.search(re.escape(value), masked, re.I):
                raise PrivacyBlocked()
        for residual in detector.detect(masked):
            # NER sometimes labels a whole instruction and mask as a person.
            # Only discard that artifact when every visible word is known.
            words = re.findall(r"[A-Za-z]+", residual.value)
            mask_artifact = (residual.type == "PERSON" and "|" in residual.value
                             and words and all(w.casefold() in SAFE_WORDS | {"aadhaar", "pan", "gstin"}
                                               for w in words))
            if not mask_artifact:
                raise PrivacyBlocked()
        if external:
            # Permit punctuation and contextual business numbers only. Blocking
            # unfamiliar text reduces the risk of an unrecognized name escaping.
            plain = TOKEN.sub("", outgoing)
            if re.search(r"[^A-Za-z0-9\s.,!?'\-/:#()₹]", plain):
                raise PrivacyBlocked()
            if any(word.casefold() not in SAFE_WORDS for word in re.findall(r"[A-Za-z]+", masked)):
                raise PrivacyBlocked()
            for number in re.finditer(r"[0-9]+(?:[,.\/-][0-9]+)*", masked):
                prefix = masked[max(0, number.start() - 30):number.start()]
                if (sum(c.isdigit() for c in number.group()) > 8 or not re.search(
                        r"(?:order|invoice|price|cost|total|quantity|reference|tracking|date|₹)"
                        r"(?:\s+(?:number|id|is))?\s*[:#-]?\s*$", prefix, re.I)):
                    raise PrivacyBlocked()
        return ProtectedMessage(outgoing)
    except PrivacyBlocked:
        raise
    except Exception as exc:
        raise PrivacyBlocked() from exc

