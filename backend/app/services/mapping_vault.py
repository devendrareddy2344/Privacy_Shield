"""Request-scoped restoration data. Never serialize or log this object."""
from uuid import UUID, uuid4

from app.services.entity_normalizer import SessionNumbers, entity_key, resolve_names
from app.services.pii_detector import Detection


class MappingVault:
    def __init__(self, numbers: SessionNumbers, session: UUID | None = None, aliases=None):
        self._numbers = numbers
        self._temporary_numbers = SessionNumbers()
        self._temporary_session = uuid4()
        self._session = session or uuid4()
        self._values: dict[str, str] = {}
        self._keys: dict[str, str] = {}
        self._aliases = aliases or {}

    def populate(self, detections: list[Detection]) -> dict[tuple[int, int], str]:
        names = resolve_names([d.value for d in detections if d.type == "PERSON"], self._aliases)
        spans = {}
        for item in detections:
            key = names[normalize_key(item.value)] if item.type == "PERSON" else entity_key(item.type, item.value)
            if item.type.startswith("TEMPORARY_"):
                token = self._temporary_numbers.token(self._temporary_session, item.type, key)
            else:
                token = self._numbers.token(self._session, item.type, key)
            if token in self._keys and self._keys[token] != key:
                raise ValueError("Token collision")
            self._keys[token] = key
            # Prefer the full spelling when an initial is also present.
            if token not in self._values or len(item.value) > len(self._values[token]):
                self._values[token] = item.value
            spans[(item.start, item.end)] = token
        return spans

    def restore(self, token: str) -> str | None:
        return self._values.get(token)

    def values(self) -> tuple[str, ...]:
        return tuple(self._values.values())

    def contains(self, token: str) -> bool:
        return token in self._values

    def verify(self, detections: list[Detection], spans: dict) -> bool:
        names = resolve_names([d.value for d in detections if d.type == "PERSON"], self._aliases)
        allowed: dict[str, set[str]] = {}
        for item in detections:
            token = spans.get((item.start, item.end), "")
            key = names[normalize_key(item.value)] if item.type == "PERSON" else entity_key(item.type, item.value)
            if not token.startswith("[" + item.type + "_") or self._keys.get(token) != key:
                return False
            allowed.setdefault(token, set()).add(item.value)
        return all(self._values.get(token) in values for token, values in allowed.items())

    def clear(self):
        self._values.clear()
        self._keys.clear()


def normalize_key(value: str) -> str:
    from app.services.entity_normalizer import normalize_name
    return normalize_name(value)

