"""Conservative identity normalization and bounded session token numbering."""
import hashlib
import hmac
import secrets
import threading
import time
import unicodedata
from collections import OrderedDict
from uuid import UUID


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in value).split())


def entity_key(kind: str, value: str) -> str:
    if kind == "PERSON":
        return normalize_name(value)
    if kind == "PF_ACCOUNT":
        return "".join(c for c in value.upper() if c.isalnum())
    if kind in {"PHONE", "BANK_ACCOUNT", "AADHAAR"}:
        digits = "".join(c for c in value if c.isdigit())
        return digits[2:] if kind == "PHONE" and len(digits) == 12 and digits.startswith("91") else digits
    return value.casefold()


def resolve_names(names: list[str], aliases: dict[str, str] | None = None) -> dict[str, str]:
    """Only resolve initials when one full name in this message matches."""
    keys = {normalize_name(name) for name in names}
    explicit = {normalize_name(k): normalize_name(v) for k, v in (aliases or {}).items()}
    result = {}
    for key in keys:
        if key in explicit:
            result[key] = explicit[key]
            continue
        parts = key.split()
        matches = set()
        if len(parts) == 2 and len(parts[1]) == 1:
            matches = {other for other in keys if len(other.split()) == 2
                       and other.split()[0] == parts[0] and len(other.split()[1]) > 1
                       and other.split()[1].startswith(parts[1])}
        result[key] = next(iter(matches)) if len(matches) == 1 else key
    return result


class SessionNumbers:
    """Store keyed digests and counters only. Eviction starts a new numbering scope."""
    def __init__(self, capacity: int = 256, ttl: int = 1800):
        self.capacity, self.ttl = capacity, ttl
        self._secret = secrets.token_bytes(32)
        self._sessions = OrderedDict()
        self._lock = threading.Lock()

    def token(self, session: UUID, kind: str, key: str) -> str:
        digest = hmac.new(self._secret, (kind + "\0" + key).encode(), hashlib.sha256).digest()
        now = time.monotonic()
        with self._lock:
            for sid in list(self._sessions):
                if now - self._sessions[sid][0] > self.ttl:
                    del self._sessions[sid]
            if session not in self._sessions:
                if len(self._sessions) >= self.capacity:
                    self._sessions.popitem(last=False)
                self._sessions[session] = (now, {}, {})
            _, keys, counts = self._sessions[session]
            if len(keys) >= 1000 and digest not in keys:
                raise ValueError("Session capacity exceeded")
            if digest not in keys:
                counts[kind] = counts.get(kind, 0) + 1
                keys[digest] = f"[{kind}_{counts[kind]}]"
            self._sessions[session] = (now, keys, counts)
            self._sessions.move_to_end(session)
            return keys[digest]

