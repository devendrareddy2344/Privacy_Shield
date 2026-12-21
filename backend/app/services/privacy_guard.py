"""The only path to an AI provider passes through this validation boundary."""
import re
from dataclasses import dataclass
from spacy.lang.en.stop_words import STOP_WORDS

from app.services.anonymizer import TOKEN
from app.services.mapping_vault import MappingVault
from app.services.pii_detector import Detection, PiiDetector, ordinary_number


class PrivacyBlocked(Exception):
    """A safe, non-sensitive error raised before any provider call."""


class PrivacyUncertain(PrivacyBlocked):
    """Content needs broader masking; structural validation failures remain fatal."""

    def __init__(self, spans=()):
        super().__init__("Content needs additional masking")
        self.spans = tuple(spans)


class PrivateDataDetected(PrivacyBlocked):
    """A block-mode warning containing categories only."""

    def __init__(self, categories: list[str]):
        super().__init__("Private data detected")
        self.categories = categories


class PrivateOutputDetected(Exception):
    """A provider response was withheld after local detection."""

    def __init__(self, categories: list[str]):
        super().__init__("Private output withheld")
        self.categories = categories


class AIPrivacyWarning(PrivateOutputDetected):
    """The provider requested a privacy hold without returning the content."""


@dataclass(frozen=True)
class ProtectedMessage:
    text: str


def validate_temporary(message: str, outgoing: str, detections: list[Detection],
                       spans: dict, vault: MappingVault) -> ProtectedMessage:
    """Approve only a single vault-backed token covering the entire input."""
    if len(detections) != 1:
        raise PrivacyBlocked()
    item = detections[0]
    token = spans.get((0, len(message)), "")
    if (item.type != "TEMPORARY_PRIVATE" or item.start != 0 or item.end != len(message)
            or item.value != message or len(spans) != 1 or outgoing != token
            or not TOKEN.fullmatch(token) or not token.startswith("[TEMPORARY_PRIVATE_")
            or not vault.verify(detections, spans) or vault.restore(token) != message):
        raise PrivacyBlocked()
    return ProtectedMessage(token)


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
pf epf epfo uan provident fund universal member id
we you your our they their us me my should can could would must
insurance health healthcare hospital medical patient diagnosis treatment claim
cardiology dermatology gastroenterology neurology oncology orthopedics pediatrics
psychiatry radiology urology
claims policy policies premium coverage benefit benefits provider appointment
loan loans credit debit mortgage repayment installment interest sanction
ticket tickets incident case cases issue service request resolution resolved
customer client account holder reference number status application apply
will follow up your soon also further our team reach out assist assistance
under review received awaiting provide response requested available please
for now next once more than all any here there been being can unable
regards best sincerely appreciate patience inconvenience promptly
verified linked credited registered mobile home loan emi used data made
gb mb kb tb upi payments totaling total device ifsc imei ip dob pan aadhaar
flat apartments address account ac ist am pm
""".split())


def is_safe_word(word: str) -> bool:
    """Allow ordinary lowercase function words without treating names as vocabulary."""
    return word.casefold() in SAFE_WORDS or (word.islower() and word in STOP_WORDS)


def visible_ranges(message: str, detections: list[Detection], spans: dict):
    """Map visible outbound offsets back to the corresponding original text."""
    original = outgoing = 0
    ranges = []
    for item in detections:
        length = item.start - original
        ranges.append((outgoing, outgoing + length, original))
        outgoing += length + len(spans[(item.start, item.end)])
        original = item.end
    ranges.append((outgoing, outgoing + len(message) - original, original))
    return ranges


def original_spans(start: int, end: int, ranges):
    return [(origin + max(start, left) - left, origin + min(end, right) - left)
            for left, right, origin in ranges if max(start, left) < min(end, right)]


def validate(message: str, outgoing: str, detections: list[Detection],
             spans: dict[tuple[int, int], str], vault: MappingVault,
             detector: PiiDetector, external: bool = False, public_prose: bool = False) -> ProtectedMessage:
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
        ranges = visible_ranges(message, detections, spans)
        additional = []
        # Check every occurrence, including alternate spellings in this request.
        # A separator prevents a name rule from matching across a token.
        masked = TOKEN.sub(lambda m: "|" * len(m.group()), outgoing)
        for item in detections:
            value = item.value.strip()
            pattern = re.escape(value)
            if len(value) <= 3 and value.isalnum():
                pattern = r"(?<!\w)" + pattern + r"(?!\w)"
            if value:
                for match in re.finditer(pattern, masked, re.I):
                    additional.extend(original_spans(*match.span(), ranges))
        for residual in detector.detect(masked):
            if "|" in residual.value and not re.search(r"\w", residual.value):
                continue  # A labeled value consists entirely of a protected token.
            if re.fullmatch(r"[\w\s/]+(?:[:=#]|\bis\b)\s*[|\s]+", residual.value, re.I):
                continue  # Only the field label is visible beside the protected value.
            # NER sometimes labels a whole instruction and mask as a person.
            # Only discard that artifact when every visible word is known.
            words = re.findall(r"[A-Za-z]+", residual.value)
            mask_artifact = (residual.type == "PERSON" and "|" in residual.value
                             and words and all(w.casefold() in SAFE_WORDS | {"aadhaar", "pan", "gstin"}
                                               for w in words))
            if not mask_artifact:
                additional.extend(original_spans(residual.start, residual.end, ranges))
        if external:
            # Permit punctuation and contextual business numbers only. Blocking
            # unfamiliar text reduces the risk of an unrecognized name escaping.
            plain = TOKEN.sub("", outgoing)
            # Typographic punctuation is common in pasted email. Other characters
            # are protected individually when their meaning is uncertain.
            for char in re.finditer(r"[^A-Za-z0-9\s.,!?'\-/:#()₹“”‘’–—]", masked):
                additional.extend(original_spans(*char.span(), ranges))
            # Verify visible words against the original's local language analysis.
            # Exact replacement above proves that outgoing text came from these offsets.
            public = (detector.public_prose_spans(message)
                      if public_prose and hasattr(detector, "public_prose_spans") else set())
            for word in re.finditer(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*", message):
                if any(d.start <= word.start() and word.end() <= d.end for d in detections):
                    continue
                if not is_safe_word(word.group()) and word.span() not in public:
                    additional.append(word.span())
            for number in re.finditer(r"[0-9]+(?:[,.\/-][0-9]+)*", masked):
                if (sum(c.isdigit() for c in number.group()) > 8 or
                        not ordinary_number(masked, *number.span())):
                    additional.extend(original_spans(*number.span(), ranges))
        if additional:
            raise PrivacyUncertain(additional)
        return ProtectedMessage(outgoing)
    except PrivacyBlocked:
        raise
    except Exception as exc:
        raise PrivacyBlocked() from exc

