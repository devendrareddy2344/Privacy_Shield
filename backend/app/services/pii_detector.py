"""Local PII detection with deterministic overlap resolution."""
import re
import calendar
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
    method: str = "local_detector"
    confidence: float = 0.95
    risk: str = "high"


_MODEL_WORDS: frozenset[str] = frozenset()


def known_lexeme(word: str, lemma: str) -> bool:
    if word in _MODEL_WORDS or lemma in _MODEL_WORDS:
        return True
    # Recognize inflections and compounds made from locally known words.
    # Limit the search to keep processing bounded for arbitrary input.
    if not 5 <= len(word) <= 32:
        return False
    forms = {word}
    for suffix in ("s", "es", "ed", "ing"):
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            stem = word[:-len(suffix)]
            forms.update((stem, stem + "e"))
    for form in forms:
        if form in _MODEL_WORDS:
            return True
        if any(form[:i] in _MODEL_WORDS and form[i:] in _MODEL_WORDS
               for i in range(4, len(form) - 3)):
            return True
    return False


@lru_cache(maxsize=1)
def local_nlp():
    import spacy

    # Loading never downloads a model. Missing models block processing.
    global _MODEL_WORDS
    model = spacy.load(Settings().spacy_model)
    # Snapshot before processing messages. spaCy's string store grows as it sees text.
    _MODEL_WORDS = frozenset(s for s in model.vocab.strings if s.isascii() and s.isalpha() and s.islower())
    return model


EMAIL = re.compile(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w-])", re.I)
GST = re.compile(r"(?<!\w)[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9](?!\w)", re.I)
PAN = re.compile(r"(?<!\w)[A-Z]{5}[0-9]{4}[A-Z](?!\w)", re.I)
BANK = re.compile(r"\b(?:bank\s+account(?:\s+(?:number|no\.?))?|(?:savings|beneficiary|customer)\s+account(?:\s+(?:number|no\.?))?|account\s+(?:number|no\.?)|a\s*/\s*c(?:\s+(?:number|no\.?))?)\s*(?:is|:|#|=|-)?\s*([0-9](?:[ -]?[0-9]){7,17})(?![0-9])", re.I)
AADHAAR = re.compile(r"(?<!\w)[2-9][0-9]{3}(?:[ -]?[0-9]{4}){2}(?!\w)")
PHONE = re.compile(r"(?<![\w\d])(?:\+?91[ -]?)?[6-9][0-9]{4}[ -]?[0-9]{5}(?![\w\d])")
# Explicit labels help catch other private details without guessing from ordinary text.
SECRET_VALUE = re.compile(
    r"\b(?:password|passcode|api[\s_-]*key|access[\s_-]*token|otp|pin|secret)"
    r"\s*(?:is|:|=|#)\s*([^\s,;]+)", re.I
)
PRIVATE_VALUE = re.compile(
    r"\b(?:date\s+of\s+birth|dob|(?:home|residential|mailing|street)\s+address|address|"
    r"diagnosis|medical\s+condition|health\s+condition|blood\s+group|salary|income|religion|caste)"
    r"\s*(?:is|:|=|#)\s*([^;,\n.!?)]+)", re.I
)
SENSITIVE_RELATION = re.compile(
    r"\b(?:diagnosed\s+with|suffers?\s+from|suffering\s+from|allergic\s+to|"
    r"treated\s+for|medical\s+history\s+of|salary\s+of|income\s+of|earns)\s+"
    r"([^;,\n.!?)]{1,100})", re.I
)
PATIENT_ATTRIBUTE = re.compile(r"\bpatient\s+(?:has|had|is|was)\s+([^;,\n.!?)]{1,100})", re.I)
PERSON_ATTRIBUTE = re.compile(r"\s+(?:has|had|takes|is taking|suffers from|is allergic to|is diagnosed with|is|was)\s+"
                              r"([^;,\n.!?)]{1,100})", re.I)
PERSONAL_PREDICATE = re.compile(
    r"(?=\b(?P<subject>[A-Za-z]{2,31})"
    r"\s+(?i:is taking|takes|has|had|is|was)\s+(?P<value>[^;,\n.!?)]{1,100}))")
DATE_OF_BIRTH = re.compile(
    r"\b(?:dob|date\s+of\s+birth|birth\s+date)\s*(?:is|:|=|#)\s*"
    r"(\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}[/.-]\d{1,2}[/.-]\d{1,2})\b", re.I)
IFSC = re.compile(r"(?<!\w)[A-Z]{4}0[A-Z0-9]{6}(?!\w)", re.I)
UPI = re.compile(r"(?<![\w.+-])[A-Z0-9][A-Z0-9._-]{0,63}@[A-Z][A-Z0-9-]{1,30}(?!\w|[.-][A-Z0-9])", re.I)
IP_ADDRESS = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)")
DEVICE_ID = re.compile(r"\b(?:imei|device\s+(?:id|identifier|number))\s*(?:is|:|=|#)?\s*(\d{10,20})(?!\d)", re.I)
LOAN_ID = re.compile(r"\b(?:home\s+|personal\s+|housing\s+)?loan\s*(?:id|number|no\.?)?\s*"
                     r"(?:is|:|=|#)\s*([A-Z0-9][A-Z0-9/-]{3,39})(?![A-Z0-9/-])", re.I)
ADDRESS = re.compile(
    r"\b(?:(?:(?:home|residential|mailing|street)\s+)?address\s*(?:is|:|=|#)\s*|"
    r"(?:flat|door|plot|house|apartment)\s+(?=\d))"
    r"(?:(?!,\s*(?:your|and|the|our)\b)[^;\n.!?)]){1,150}", re.I)
PRIVATE_TOPIC = re.compile(
    r"\b(?:personal\s+(?:data|information|details)|private\s+(?:data|information|details)|"
    r"confidential\s+(?:data|information)|medical\s+history|health\s+condition|"
    r"bank\s+account|(?:credit|debit)\s+card|(?:phone\s+number|email\s+address)|"
    r"(?:pf|epf)\s+account|password|passcode|api[\s_-]*key|access[\s_-]*token|"
    r"date\s+of\s+birth|home\s+address|passport\s+number|social\s+security\s+number|salary)\b", re.I
)


def has_private_topic(message: str) -> bool:
    """Block sensitive topics in strict mode even when no value was supplied."""
    return bool(PRIVATE_TOPIC.search(message))
# EPFO member IDs often contain a state, office, establishment and member number.
PF_MEMBER = re.compile(r"(?<![A-Z0-9])[A-Z]{2}/[A-Z0-9]{2,5}/[0-9]{5,7}/[0-9]{3}/[0-9]{7}(?![A-Z0-9])", re.I)
PF_COMPACT = re.compile(r"(?<!\w)[A-Z]{2}[A-Z0-9]{3}[0-9]{7}[0-9]{3}[0-9]{7}(?!\w)", re.I)
PF_UAN = re.compile(r"(?<!\w)[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}(?!\w)")
PF_LABEL = re.compile(
    r"\b(?:uan|universal\s+account\s+number|(?:pf|epf|epfo|provident\s+fund)"
    r"(?:\s+(?:account|member|uan))?)(?:\s+(?:number|no\.?|id))?"
    r"\s*(?:is|:|#|=|-)?\s*$", re.I
)


def find_pf_accounts(message: str) -> list[tuple[int, int]]:
    """Identify member IDs and context-labeled UANs without treating every 12 digits as PF."""
    spans = {match.span() for match in PF_MEMBER.finditer(message)}
    for pattern in (PF_COMPACT, PF_UAN):
        for match in pattern.finditer(message):
            if PF_LABEL.search(message[max(0, match.start() - 60):match.start()]):
                spans.add(match.span())
    return sorted(spans)
# Context helps with lowercase and initialed names that general NER may miss.
NAME_CONTEXT = re.compile(
    r"\b(?:contact|call|email|named|customer\s+name|belongs\s+to|hi|dear)\s+"
    r"([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*|\s+[A-Za-z]\.){0,2})", re.I
)
NAME_STOP = set("on at regarding about needs purchased has is was will and or to the a an his her their email call please customer order account support for with regarding via for by".split())
NON_NAMES = set("pan gstin aadhaar tomorrow today yesterday invoice tracking transaction reference email call contact".split())
ORDINARY_CONTEXT = re.compile(
    r"(?:order|invoice|transaction|reference|tracking|price|quantity|cost|total|date)(?:\s+(?:number|no\.?|id|reference|is|costs))?\s*[:#=-]?\s*$",
    re.I,
)


def ordinary_number(message: str, start: int, end: int) -> bool:
    """Keep contextual amounts, usage measurements and payment counts."""
    prefix = message[max(0, start - 40):start]
    suffix = message[end:end + 35]
    clock_hour = re.match(r":\d{2}\s*(?:AM|PM)\b", suffix, re.I)
    clock_minute = re.search(r"\b\d{1,2}:$", prefix) and re.match(r"\s*(?:AM|PM)\b", suffix, re.I)
    return bool(ORDINARY_CONTEXT.search(prefix) or prefix.rstrip().endswith("₹")
                or clock_hour or clock_minute
                or re.match(r"\s*(?:GB|MB|KB|TB|USD|INR)\b", suffix, re.I)
                or re.match(r"\s+(?:UPI\s+)?payments?\b", suffix, re.I))


class PiiDetector:
    def __init__(self, nlp=None):
        self._nlp = nlp

    def public_prose_spans(self, message: str) -> set[tuple[int, int]]:
        """Recognize ordinary English words using the local model, excluding named entities."""
        if self._nlp is not None:
            return set()  # Injected detectors can supply their own policy.
        model = local_nlp()
        allowed_pos = {"NOUN", "VERB", "ADJ", "ADV", "AUX", "ADP", "DET", "CCONJ",
                       "SCONJ", "PART", "PRON", "INTJ"}
        private_entities = {"PERSON", "GPE", "LOC", "FAC", "ORG", "NORP"}
        calendar_words = {w.casefold() for w in (*calendar.day_name, *calendar.month_name) if w}
        return {(t.idx, t.idx + len(t.text)) for t in model(message)
                if t.is_alpha and t.text.isascii() and known_lexeme(t.lower_, t.lemma_.lower())
                and t.ent_type_ not in private_entities
                and ((t.pos_ in allowed_pos and
                      (t.text.islower() or (t.is_sent_start and t.text.istitle())))
                     or (t.ent_type_ == "DATE" and t.lower_ in calendar_words))}

    def context_entities(self, message: str) -> list[Detection]:
        """Use request-local tokens for additional spaCy entities without creating rules."""
        nlp = self._nlp if self._nlp is not None else local_nlp()
        public_labels = {"upi", "pf", "uan", "pan", "ifsc", "imei", "emi", "sbi",
                 "cardiology", "dermatology", "gastroenterology", "neurology",
                 "oncology", "orthopedics", "pediatrics", "psychiatry",
                 "radiology", "urology"}
        public_heads = {"loan", "account", "card", "report", "notes", "center",
                        "platform", "management", "tracking", "mode"}

        def generic_org_phrase(text: str) -> bool:
            # A model can label ordinary title-cased product terms as organizations.
            # Exempt only short, locally parsed noun phrases with a generic head.
            words = text.split()
            if self._nlp is not None or not 2 <= len(words) <= 4 or words[-1].casefold() not in public_heads:
                return False
            from app.services.privacy_guard import SAFE_WORDS
            doc = nlp(text.lower())
            return all(t.is_alpha and known_lexeme(t.lower_, t.lemma_.lower())
                       and t.ent_type_ not in {"PERSON", "ORG", "GPE", "LOC", "FAC", "NORP"}
                       and (t.pos_ in {"NOUN", "ADJ", "ADP", "DET"} or t.lower_ in SAFE_WORDS)
                       for t in doc)

        return [Detection("TEMPORARY_ENTITY", ent.start_char, ent.end_char, ent.text,
                          method="local_nlp", confidence=0.70, risk="high")
                for ent in nlp(message).ents
                if ent.label_ in {"GPE", "LOC", "FAC", "ORG", "NORP"}
                and ent.text.strip().casefold() not in public_labels
                and not (ent.label_ == "ORG" and generic_org_phrase(ent.text))]

    def detect(self, message: str) -> list[Detection]:
        nlp = self._nlp if self._nlp is not None else local_nlp()
        candidates: list[tuple[int, Detection]] = []

        def add(kind: Category, start: int, end: int, priority: int, valid=None, method="regex"):
            candidates.append((priority, Detection(kind, start, end, message[start:end], valid, method)))

        for pattern, kind, group in ((DATE_OF_BIRTH, "DATE_OF_BIRTH", 1),
                                     (IFSC, "IFSC", 0), (IP_ADDRESS, "IP_ADDRESS", 0),
                                     (DEVICE_ID, "DEVICE_ID", 1), (LOAN_ID, "LOAN_ID", 1),
                                     (ADDRESS, "ADDRESS", 0)):
            for match in pattern.finditer(message):
                add(kind, *match.span(group), -4)
        for match in UPI.finditer(message):
            add("UPI_ID", *match.span(), -1)
        for start, end in find_pf_accounts(message):
            add("PF_ACCOUNT", start, end, -1)
        for pattern in (SECRET_VALUE, PRIVATE_VALUE, SENSITIVE_RELATION, PATIENT_ATTRIBUTE):
            for match in pattern.finditer(message):
                add("PRIVATE_INFO", *match.span(1), -2)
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
                add("PERSON", ent.start_char, ent.end_char, 7, method="local_nlp")
        for match in NAME_CONTEXT.finditer(message):
            words = list(re.finditer(r"[A-Za-z]+(?:['-][A-Za-z]+)*\.?", match.group(1)))
            end = 0
            for word in words:
                if word.group().lower().rstrip(".") in NAME_STOP:
                    break
                end = word.end()
            if end:
                start = match.start(1)
                add("PERSON", start, start + end, 6, method="name_context")

        # A named person's following attribute can contain an unfamiliar condition
        # or identifier. Skip auxiliary uses such as "Ravi has completed ...".
        for _, person in list(candidates):
            if person.type != "PERSON":
                continue
            match = PERSON_ATTRIBUTE.match(message, person.end)
            if not match:
                continue
            first = next((t for t in doc if t.idx >= match.start(1) and not t.is_space), None)
            if first is not None and first.pos_ in {"NOUN", "PROPN", "ADJ", "DET", "NUM"}:
                add("PRIVATE_INFO", *match.span(1), -2, method="person_context")

        # NER can miss a single name. Protect attributes following a probable
        # personal subject even when no PERSON span was returned.
        tokens = {t.idx: t for t in doc} if self._nlp is None else {}
        for match in PERSONAL_PREDICATE.finditer(message):
            subject = match.group("subject")
            token = tokens.get(match.start("subject"))
            role = subject.casefold() in {"he", "she", "patient", "customer", "employee", "client"}
            if not role and not (token and (token.pos_ == "PROPN" or token.ent_type_ == "PERSON"
                                            or not known_lexeme(token.lower_, token.lemma_.lower()))):
                continue
            value_token = tokens.get(match.start("value"))
            if value_token and value_token.pos_ in {"NOUN", "PROPN", "ADJ", "DET", "NUM"}:
                add("PRIVATE_INFO", *match.span("value"), 8, method="person_context")

        # Structured identifiers win over overlapping name predictions.
        chosen: list[Detection] = []
        for _, item in sorted(candidates, key=lambda pair: (pair[0], -(pair[1].end - pair[1].start), pair[1].start)):
            if not any(item.start < old.end and old.start < item.end for old in chosen):
                chosen.append(item)
        return sorted(chosen, key=lambda item: item.start)

