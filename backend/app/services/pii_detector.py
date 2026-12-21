"""Local PII detection with deterministic overlap resolution."""
import re
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import Settings
from app.models.schemas import Category
from app.utils.validators import valid_aadhaar, valid_gstin, valid_phone


@dataclass(frozen=True)
class Detection:
    type: Category
    start: int
    end: int
    value: str
    format_valid: bool | None = None


@lru_cache(maxsize=1)
def local_nlp():
    import spacy

    # Loading never downloads a model. Missing models block processing.
    return spacy.load(Settings().spacy_model)


EMAIL = re.compile(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w-])", re.I)
GST = re.compile(r"(?<!\w)[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9](?!\w)", re.I)
PAN = re.compile(r"(?<!\w)[A-Z]{5}[0-9]{4}[A-Z](?!\w)", re.I)
BANK = re.compile(r"\b(?:bank\s+account(?:\s+(?:number|no\.?))?|(?:savings|beneficiary|customer)\s+account(?:\s+(?:number|no\.?))?|account\s+(?:number|no\.?))\s*(?:is|:|#|=|-)?\s*([0-9](?:[ -]?[0-9]){7,17})(?![0-9])", re.I)
AADHAAR = re.compile(r"(?<!\w)[2-9][0-9]{3}(?:[ -]?[0-9]{4}){2}(?!\w)")
PHONE = re.compile(r"(?<![\w\d])(?:\+?91[ -]?)?[6-9][0-9]{4}[ -]?[0-9]{5}(?![\w\d])")
# Context helps with lowercase and initialed names that general NER may miss.
NAME_CONTEXT = re.compile(
    r"\b(?:contact|call|email|named|customer\s+name|belongs\s+to|hi|dear)\s+"
    r"([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*|\s+[A-Za-z]\.){0,2})", re.I
)
NAME_STOP = set("on at regarding about needs purchased has is was will and or to the a an his her their email call please customer order account support for with regarding via for by".split())
NON_NAMES = set("pan gstin aadhaar tomorrow today yesterday invoice tracking transaction reference email call contact".split())
ORDINARY_CONTEXT = re.compile(
    r"(?:order|invoice|transaction|reference|tracking|price|quantity)(?:\s+(?:number|no\.?|id|reference|is|costs))?\s*[:#=-]?\s*$",
    re.I,
)


class PiiDetector:
    def __init__(self, nlp=None):
        self._nlp = nlp

    def detect(self, message: str) -> list[Detection]:
        nlp = self._nlp if self._nlp is not None else local_nlp()
        candidates: list[tuple[int, Detection]] = []

        def add(kind: Category, start: int, end: int, priority: int, valid=None):
            candidates.append((priority, Detection(kind, start, end, message[start:end], valid)))

        for pattern, kind, priority in ((EMAIL, "EMAIL", 0), (GST, "GSTIN", 1), (PAN, "PAN", 2)):
            for match in pattern.finditer(message):
                context = message[max(0, match.start() - 40):match.start()]
                if kind == "PAN" and ORDINARY_CONTEXT.search(context):
                    continue
                # Even checksum-invalid identifiers are confidential candidates.
                valid = valid_gstin(match.group()) if kind == "GSTIN" else True
                add(kind, *match.span(), priority, valid)
        for match in BANK.finditer(message):
            add("BANK_ACCOUNT", *match.span(1), 3)
        for match in AADHAAR.finditer(message):
            value = match.group()
            context = message[max(0, match.start() - 30):match.start()]
            labeled = re.search(r"\baadhaar\s*[:#=-]?\s*$", context, re.I)
            # A checksum can coincidentally match a tracking number.
            if labeled or (not ORDINARY_CONTEXT.search(context) and valid_aadhaar(value.replace("-", ""))):
                add("AADHAAR", *match.span(), 4, valid_aadhaar(value.replace("-", "")))
        for match in PHONE.finditer(message):
            context = message[max(0, match.start() - 40):match.start()]
            if valid_phone(match.group()) and not ORDINARY_CONTEXT.search(context):
                add("PHONE", *match.span(), 5, True)

        doc = nlp(message)
        for ent in doc.ents:
            if ent.label_ == "PERSON" and ent.text.strip().casefold() not in NON_NAMES:
                add("PERSON", ent.start_char, ent.end_char, 7)
        for match in NAME_CONTEXT.finditer(message):
            words = list(re.finditer(r"[A-Za-z]+(?:['-][A-Za-z]+)*\.?", match.group(1)))
            end = 0
            for word in words:
                if word.group().lower().rstrip(".") in NAME_STOP:
                    break
                end = word.end()
            if end:
                start = match.start(1)
                add("PERSON", start, start + end, 6)

        # Structured identifiers win over overlapping name predictions.
        chosen: list[Detection] = []
        for _, item in sorted(candidates, key=lambda pair: (pair[0], -(pair[1].end - pair[1].start), pair[1].start)):
            if not any(item.start < old.end and old.start < item.end for old in chosen):
                chosen.append(item)
        return sorted(chosen, key=lambda item: item.start)

