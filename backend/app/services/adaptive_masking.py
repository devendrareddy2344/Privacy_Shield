"""Conservative local fallback for unfamiliar fields and vocabulary."""
import re

from app.services.pii_detector import Detection, PiiDetector, ordinary_number
from app.services.privacy_guard import is_safe_word
from app.services.privacy_errors import UncertainContent

# Whole labeled fields are masked because even the field name can contain private data.
FIELD = re.compile(r"(?:^|[;\n])\s*([A-Za-z][A-Za-z0-9 _-]{0,48}\s*[:=]\s*[^;\n]+)")
ASSIGNMENT = re.compile(r"\b[A-Za-z][A-Za-z0-9_-]*\s*=\s*[^\s;,]+")
INLINE_FIELD = re.compile(r"(?=\b([^\W\d_][\w-]{0,40})[ \t]{0,3}[:=][ \t]{0,3}([^;,\n\r.!?)]{1,120}))")
FIELD_VALUE = re.compile(r"[^;,\n\r.!?:=)]+")
NUMBERED_FIELD = re.compile(
    r"\b([A-Za-z][A-Za-z_-]{1,30})\s+(?:number|id|no|reference)\b\.?"
    r"(?:\s+(?:is\s+)?|\s*[:=#-]\s*)([A-Za-z0-9][A-Za-z0-9/_-]{2,})", re.I
)
WORDS = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*", re.UNICODE)
NUMBERS = re.compile(r"\d+(?:[,.\/-]\d+)*")
OPAQUE_ID = re.compile(r"(?<!\w)(?=[A-Za-z0-9/_-]{0,63}[A-Za-z])(?=[A-Za-z0-9/_-]{0,63}\d)"
                       r"[A-Za-z0-9][A-Za-z0-9/_-]{5,63}(?!\w)")
ORDINARY_FIELDS = {"order", "invoice", "tracking", "transaction", "price", "quantity", "cost", "total"}


def detect_adaptive(message: str, detector: PiiDetector, residual: bool = True,
                    rules: list[dict] | None = None) -> list[Detection]:
    """Mask unknown structured fields; optionally mask unfamiliar free-text words too."""
    candidates: list[Detection] = []

    def add(start, end):
        candidates.append(Detection("PRIVATE_INFO", start, end, message[start:end],
                                    method="context", confidence=0.75, risk="high"))

    from app.services.intelligence_store import category, discover_labels, matches

    dynamic = []
    for rule in rules or []:
        for start, end, confidence in matches(rule["label"], rule["validator"], message):
            if confidence >= rule["threshold"]:
                dynamic.append(Detection(category(rule["label"]), start, end, message[start:end],
                                         method="approved_rule", confidence=confidence, risk=rule["risk"]))
            else:
                dynamic.append(Detection("PRIVATE_INFO", start, end, message[start:end],
                                         method="low_confidence", confidence=confidence, risk="high"))
    active_labels = {rule["label"] for rule in rules or []}
    for label in discover_labels(message) - active_labels:
        values = list(matches(label, "text", message)) or list(matches(label, "code", message))
        for start, end, confidence in values:
            dynamic.append(Detection("PRIVATE_INFO", start, end, message[start:end],
                                     method="context", confidence=confidence, risk="high"))

    for match in FIELD.finditer(message):
        field = match.group(1)
        label = re.split(r"[:=]", field, maxsplit=1)[0].strip().casefold()
        if not re.fullmatch(r"(?:order|invoice|tracking|transaction|price|quantity|cost|total|summary|reply|response)"
                            r"(?:\s+(?:number|id|no))?", label):
            add(*match.span(1))
    for match in INLINE_FIELD.finditer(message):
        context = message[max(0, match.start() - 20):match.end(1)]
        ordinary = re.search(r"\b(?:order|invoice|tracking|transaction|price|quantity|cost|total)"
                             r"(?:\s+(?:number|id|no))?$", context, re.I)
        if not ordinary and match.group(1).casefold() not in {"summary", "reply", "response"}:
            if len(match.group(2)) == 120 and message[match.end(2):match.end(2) + 1] not in {"", ";", "\n", "\r", ".", "!", "?"}:
                # Mask the complete field locally, even when its value is unusually long.
                value = FIELD_VALUE.match(message, match.start(2))
                if not value:
                    raise UncertainContent()
                add(match.start(1), value.end())
            else:
                add(match.start(1), match.end(2))
    for match in ASSIGNMENT.finditer(message):
        if match.group().split("=", 1)[0].strip().casefold() not in ORDINARY_FIELDS:
            add(*match.span())
    for match in NUMBERED_FIELD.finditer(message):
        if match.group(1).casefold() not in ORDINARY_FIELDS:
            add(*match.span())

    selected: list[Detection] = []

    def take(item):
        if not any(item.start < old.end and old.start < item.end for old in selected):
            selected.append(item)

    # Approved rules and exact identifiers take precedence over generic field spans.
    base_detections = detector.detect(message)
    for item in sorted(dynamic, key=lambda d: -(d.end - d.start)):
        take(item)
    for item in base_detections:
        if item.method == "regex":
            take(item)
    for item in sorted(candidates, key=lambda d: -(d.end - d.start)):
        overlaps = [old for old in selected if item.start < old.end and old.start < item.end]
        if overlaps:
            # A labeled value may contain additional words after a code match.
            # Keep the approved span and protect the rest of that field as well.
            end = max(old.end for old in overlaps)
            tail = re.match(r"[^;\n\r.!?]*", message[end:item.end]).group()
            if re.search(r"\w", tail):
                take(Detection("PRIVATE_INFO", end, end + len(tail), tail,
                               method="context", confidence=0.75, risk="high"))
            continue
        take(item)
    for item in base_detections:
        take(item)
    if hasattr(detector, "context_entities"):
        for item in detector.context_entities(message):
            take(item)
    if residual:
        public = detector.public_prose_spans(message) if hasattr(detector, "public_prose_spans") else set()
        # Keep locally recognized ordinary prose. Mask unfamiliar words and names.
        for match in WORDS.finditer(message):
            if not is_safe_word(match.group()) and match.span() not in public:
                take(Detection("PRIVATE_INFO", *match.span(), match.group(),
                               method="unknown_text", confidence=0.55, risk="high"))
        for match in NUMBERS.finditer(message):
            ordinary = ordinary_number(message, *match.span())
            if not ordinary or sum(c.isdigit() for c in match.group()) > 8:
                take(Detection("PRIVATE_INFO", *match.span(), match.group(),
                               method="unknown_number", confidence=0.60, risk="high"))
    else:
        # Provider replies contain free prose. Look for opaque identifiers instead
        # of redacting every unfamiliar English word in the generated text.
        for match in OPAQUE_ID.finditer(message):
            take(Detection("PRIVATE_INFO", *match.span(), match.group(),
                           method="opaque_id", confidence=0.65, risk="high"))
        for match in NUMBERS.finditer(message):
            if sum(c.isdigit() for c in match.group()) >= 8 and not ordinary_number(message, *match.span()):
                take(Detection("PRIVATE_INFO", *match.span(), match.group(),
                               method="unknown_number", confidence=0.60, risk="high"))
    return sorted(selected, key=lambda d: d.start)
