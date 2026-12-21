"""Versioned declarative rules and metadata-only audit storage."""
import json
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path
from uuid import uuid4
from app.services.privacy_errors import UncertainContent


LABEL_FILE = Path(__file__).resolve().parents[2] / "config" / "privacy_labels.json"
SEEDS = ("passport number", "driving licence number", "credit card number",
         "debit card number", "residential address", "employee id", "customer id",
         "medical record id", "insurance policy number", "medical condition",
         "health condition", "birth date", "diagnosis code")
VALIDATORS = {"code", "digits", "text", "card"}
RISK = {"low", "medium", "high", "critical"}
MAX_TEXT_VALUE_LENGTH = 240
SUFFIX = {"number", "id", "code", "identifier", "reference", "address", "licence", "license",
          "condition", "date"}
LABEL_PATTERN = re.compile(r"\b([A-Za-z]+(?:[ \t]{1,3}[A-Za-z]+){0,3})[ \t]{0,3}[:=]")
CONTEXT_LABEL = re.compile(
    r"\b(?:[A-Za-z]+[ \t]{1,3}){1,3}(?:number|id|code|identifier|reference|address|licence|license)\b", re.I)


class RuleError(ValueError):
    pass


def vocabulary() -> set[str]:
    return cached_vocabulary(LABEL_FILE.stat().st_mtime_ns)


@lru_cache(maxsize=4)
def cached_vocabulary(_mtime: int) -> set[str]:
    return set(json.loads(LABEL_FILE.read_text(encoding="utf-8"))["words"])


def clean_label(label: str) -> str:
    label = " ".join(label.lower().split())
    words = label.split()
    if (not 2 <= len(words) <= 4 or not all(re.fullmatch(r"[a-z]{2,20}", word) for word in words)
            or not set(words) <= vocabulary()
            or words[-1] not in SUFFIX or len("_".join(words)) > 48):
        raise RuleError("Use a configured field label ending in an identifier or address term.")
    return label


def category(label: str) -> str:
    return "CUSTOM_" + label.upper().replace(" ", "_")


def matches(label: str, validator: str, message: str):
    # Only escaped, vocabulary-checked labels enter this pattern. Value lengths are bounded.
    pattern = r"(?<!\w)" + r"[ \t]{1,3}".join(map(re.escape, label.split())) + r"(?!\w)"
    for match in re.finditer(pattern, message, re.I):
        tail = message[match.end():]
        separator = re.match(r"[ \t]*(?:[:=#]|\bis\b)[ \t]*", tail, re.I)
        if separator:
            offset = separator.end()
            confidence = 0.99
        else:
            space = re.match(r"[ \t]+", tail)
            if not space or validator == "text":
                continue
            offset = space.end()
            confidence = 0.90
        rest = tail[offset:]
        if validator == "text":
            value = re.match(r"[^;\n\r.!?]+", rest)
            if value and len(value.group().rstrip()) > MAX_TEXT_VALUE_LENGTH:
                raise UncertainContent()
        elif validator in {"digits", "card"}:
            value = re.match(r"[0-9][0-9 -]{3,}[0-9]", rest)
        else:
            value = re.match(r"[A-Za-z0-9][A-Za-z0-9/_-]*", rest)
        if not value:
            continue
        raw = value.group().rstrip()
        if not separator and not (any(c.isdigit() for c in raw) or raw.isupper()):
            continue
        start = match.end() + offset
        yield start, start + len(raw), confidence


def validate_rule(label: str, validator: str, threshold: float, risk: str) -> dict:
    clean_label(label)
    if validator not in VALIDATORS or risk not in RISK or not 0.5 <= threshold <= 1:
        raise RuleError("Invalid validator, risk or threshold.")
    value = {"code": "AX7319", "digits": "98765432", "card": "4111111111111111",
             "text": "17 Sample Lane"}[validator]
    positives = [f"{label}: {value}", f"{label} is {value}"]
    negatives = ["order number: 45678", "please review the request", "price: 120"]
    tp = sum(bool(list(matches(label, validator, text))) for text in positives)
    fp = sum(bool(list(matches(label, validator, text))) for text in negatives)
    return {"true_positives": tp, "false_positives": fp, "missed": len(positives) - tp,
            "passed": tp == len(positives) and fp == 0}


def discover_labels(message: str) -> set[str]:
    labels = set()
    raw = [m.group(1) for m in LABEL_PATTERN.finditer(message)]
    for match in CONTEXT_LABEL.finditer(message):
        tail = message[match.end():]
        value = re.match(r"[ \t]{1,3}(?:is[ \t]{1,3})?([A-Za-z0-9][A-Za-z0-9/_-]{0,63})", tail, re.I)
        if value and (any(c.isdigit() for c in value.group(1)) or value.group(1).isupper()):
            raw.append(match.group())
    for field in raw:
        words = field.split()
        for i in range(len(words)):
            try:
                labels.add(clean_label(" ".join(words[i:])))
                break
            except RuleError:
                continue
    return labels


class IntelligenceStore:
    def __init__(self, path: str):
        self.path = Path(path)

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rules (
                    id TEXT PRIMARY KEY, label TEXT UNIQUE NOT NULL, latest INTEGER NOT NULL,
                    active INTEGER, state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS versions (
                    rule_id TEXT NOT NULL, version INTEGER NOT NULL, validator TEXT NOT NULL,
                    threshold REAL NOT NULL, risk TEXT NOT NULL, decision TEXT NOT NULL,
                    validation TEXT NOT NULL, PRIMARY KEY(rule_id, version));
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY, timestamp INTEGER NOT NULL, event TEXT NOT NULL,
                    category TEXT, method TEXT, confidence REAL, risk TEXT, success INTEGER,
                    allowed INTEGER, rule_id TEXT, version INTEGER, status TEXT);
                CREATE TABLE IF NOT EXISTS feedback (
                    kind TEXT PRIMARY KEY, count INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS evaluation (
                    id INTEGER PRIMARY KEY CHECK(id=1), timestamp INTEGER NOT NULL,
                    true_positives INTEGER NOT NULL, false_positives INTEGER NOT NULL,
                    missed INTEGER NOT NULL);
            """)
            with db:
                # Seed only once. Deleting or disabling a rule never silently re-enables it.
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM rules LIMIT 1").fetchone():
                    for label in SEEDS:
                        validator = ("text" if label.endswith(("address", "condition", "date")) else
                                     "card" if "card number" in label else "code")
                        self._insert(db, label, validator, 0.8, "high", approved=True)
                yield db

    @staticmethod
    def _event(db, event, *, category=None, method=None, confidence=None, risk=None,
               success=None, allowed=None, rule_id=None, version=None, status=None):
        db.execute("INSERT INTO audit(timestamp,event,category,method,confidence,risk,success,allowed,rule_id,version,status) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (int(time.time()), event, category, method, confidence, risk, success,
                    allowed, rule_id, version, status))

    def _insert(self, db, label, validator, threshold, risk, approved=False, source="administrator"):
        label = clean_label(label)
        result = validate_rule(label, validator, threshold, risk)
        if not result["passed"]:
            raise RuleError("Rule failed synthetic validation.")
        rule_id = uuid4().hex
        state, decision = ("active", "approved") if approved else ("pending", "pending")
        db.execute("INSERT INTO rules VALUES(?,?,?,?,?)", (rule_id, label, 1, 1 if approved else None, state))
        db.execute("INSERT INTO versions VALUES(?,?,?,?,?,?,?)",
                   (rule_id, 1, validator, threshold, risk, decision, json.dumps(result)))
        self._event(db, "rule_seeded" if approved else "rule_proposed", rule_id=rule_id,
                    category=category(label), version=1, status=state,
                    method="seed" if approved else source)
        return rule_id

    def propose(self, label, validator="code", threshold=0.8, risk="high"):
        label = clean_label(label)
        with self.connection() as db:
            if db.execute("SELECT 1 FROM rules WHERE label=?", (label,)).fetchone():
                raise RuleError("A rule for this label already exists.")
            return self._insert(db, label, validator, threshold, risk)

    def discover(self, message: str):
        labels = discover_labels(message)
        if not labels:
            return 0
        count = 0
        with self.connection() as db:
            for label in sorted(labels):
                if db.execute("SELECT COUNT(*) FROM rules").fetchone()[0] >= 256:
                    break
                if not db.execute("SELECT 1 FROM rules WHERE label=?", (label,)).fetchone():
                    validator = "text" if label.endswith(("address", "condition", "date")) else "code"
                    self._insert(db, label, validator, 0.8, "high", source="automatic")
                    count += 1
        return count

    def active_rules(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("""
                SELECT r.id,r.label,r.active AS version,v.validator,v.threshold,v.risk
                FROM rules r JOIN versions v ON r.id=v.rule_id AND r.active=v.version
                WHERE r.state='active' ORDER BY length(r.label) DESC
            """)]

    def rules(self):
        with self.connection() as db:
            rows = [dict(row) for row in db.execute("SELECT * FROM rules ORDER BY label")]
            for row in rows:
                row["versions"] = [dict(v) for v in db.execute(
                    "SELECT version,validator,threshold,risk,decision,validation FROM versions "
                    "WHERE rule_id=? ORDER BY version", (row["id"],))]
                for version in row["versions"]:
                    version["validation"] = json.loads(version["validation"])
            return rows

    def decide(self, rule_id, approve: bool):
        with self.connection() as db:
            rule = db.execute("SELECT * FROM rules WHERE id=?", (rule_id,)).fetchone()
            if not rule:
                raise RuleError("Rule not found.")
            v = db.execute("SELECT * FROM versions WHERE rule_id=? AND version=?",
                           (rule_id, rule["latest"])).fetchone()
            if v["decision"] != "pending":
                raise RuleError("No pending version.")
            if approve and not validate_rule(rule["label"], v["validator"], v["threshold"], v["risk"])["passed"]:
                raise RuleError("Validation failed.")
            decision = "approved" if approve else "rejected"
            db.execute("UPDATE versions SET decision=? WHERE rule_id=? AND version=?",
                       (decision, rule_id, rule["latest"]))
            state = "active" if approve else (rule["state"] if rule["active"] else "rejected")
            db.execute("UPDATE rules SET active=?,state=? WHERE id=?",
                       (rule["latest"] if approve else rule["active"], state, rule_id))
            self._event(db, "rule_" + decision, rule_id=rule_id, version=rule["latest"], status=state)

    def update(self, rule_id, *, validator=None, threshold=None, risk=None, enabled=None):
        with self.connection() as db:
            rule = db.execute("SELECT * FROM rules WHERE id=?", (rule_id,)).fetchone()
            if not rule:
                raise RuleError("Rule not found.")
            if enabled is not None:
                if enabled and not rule["active"]:
                    raise RuleError("Approve a version before enabling.")
                state = "active" if enabled else "disabled"
                db.execute("UPDATE rules SET state=? WHERE id=?", (state, rule_id))
                self._event(db, "rule_state_changed", rule_id=rule_id, status=state)
            if any(x is not None for x in (validator, threshold, risk)):
                old = db.execute("SELECT * FROM versions WHERE rule_id=? AND version=?",
                                 (rule_id, rule["latest"])).fetchone()
                validator = old["validator"] if validator is None else validator
                threshold = old["threshold"] if threshold is None else threshold
                risk = old["risk"] if risk is None else risk
                result = validate_rule(rule["label"], validator, threshold, risk)
                if not result["passed"]:
                    raise RuleError("Validation failed.")
                version = rule["latest"] + 1
                db.execute("INSERT INTO versions VALUES(?,?,?,?,?,?,?)",
                           (rule_id, version, validator, threshold, risk, "pending", json.dumps(result)))
                db.execute("UPDATE rules SET latest=? WHERE id=?", (version, rule_id))
                self._event(db, "rule_version_proposed", rule_id=rule_id, version=version, status="pending")

    def rollback(self, rule_id, version):
        with self.connection() as db:
            v = db.execute("SELECT decision FROM versions WHERE rule_id=? AND version=?",
                           (rule_id, version)).fetchone()
            if not v or v["decision"] != "approved":
                raise RuleError("Choose an approved version.")
            db.execute("UPDATE rules SET active=?,state='active' WHERE id=?", (version, rule_id))
            self._event(db, "rule_rollback", rule_id=rule_id, version=version, status="active")

    def record(self, event, **metadata):
        # Callers supply only fixed enums, validated categories and opaque rule IDs.
        with self.connection() as db:
            self._event(db, event, **metadata)

    def record_detections(self, detections):
        with self.connection() as db:
            for item in detections:
                self._event(db, "detection", category=item.type, method=item.method,
                            confidence=item.confidence, risk=item.risk)

    def audit(self, limit=100):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))]

    def feedback(self, kind):
        if kind not in {"false_positive", "missed"}:
            raise RuleError("Invalid feedback.")
        with self.connection() as db:
            db.execute("INSERT INTO feedback VALUES(?,1) ON CONFLICT(kind) DO UPDATE SET count=count+1", (kind,))
            self._event(db, "evaluation_feedback", status=kind)

    def record_evaluation(self, true_positives: int, false_positives: int, missed: int):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO evaluation VALUES(1,?,?,?,?)",
                       (int(time.time()), true_positives, false_positives, missed))
            self._event(db, "evaluation_completed", status="synthetic")

    def summary(self):
        with self.connection() as db:
            events = {r["event"]: r["n"] for r in db.execute("SELECT event,COUNT(*) n FROM audit GROUP BY event")}
            states = {r["state"]: r["n"] for r in db.execute("SELECT state,COUNT(*) n FROM rules GROUP BY state")}
            pending = db.execute("SELECT COUNT(*) FROM versions WHERE decision='pending'").fetchone()[0]
            feedback = {r["kind"]: r["count"] for r in db.execute("SELECT * FROM feedback")}
            detection = {r["category"]: r["n"] for r in db.execute(
                "SELECT category,COUNT(*) n FROM audit WHERE event='detection' GROUP BY category")}
            unknown = db.execute("""SELECT COUNT(*) FROM audit WHERE event='detection'
                AND (category IN ('PRIVATE_INFO','TEMPORARY_PRIVATE') OR method IN ('context','unknown_text','unknown_number','low_confidence'))""").fetchone()[0]
            discovered = [r[0] for r in db.execute("""SELECT DISTINCT category FROM audit
                WHERE event='rule_proposed' AND method='automatic' ORDER BY category""")]
            mask = {r["success"]: r["n"] for r in db.execute(
                "SELECT success,COUNT(*) n FROM audit WHERE event='masking' GROUP BY success")}
            blocked = db.execute("SELECT COUNT(*) FROM audit WHERE event='external_request' AND allowed=0").fetchone()[0]
            evaluation = db.execute("SELECT timestamp,true_positives,false_positives,missed FROM evaluation WHERE id=1").fetchone()
            return {"system_status": "ok", "events": events, "rule_states": states,
                    "pending_versions": pending, "feedback": feedback, "detections": detection,
                    "total_detected": sum(detection.values()), "known_detected": sum(detection.values()) - unknown,
                    "unknown_detected": unknown, "masking_success": mask.get(1, 0),
                    "masking_failure": mask.get(0, 0), "blocked_requests": blocked,
                    "discovered_categories": discovered,
                    "last_synthetic_evaluation": dict(evaluation) if evaluation else None}
