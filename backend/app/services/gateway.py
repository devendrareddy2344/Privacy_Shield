"""Orchestrate detection, validation, provider invocation and local restoration."""
from app.core.config import Settings
from app.models.schemas import CATEGORIES, AnalysisResponse, EntitySpan, ProcessResponse, AnonymizeResponse
from app.services.ai_service import make_provider, ProviderError
from app.services.anonymizer import anonymize
from app.services.deanonymizer import restore
from app.services.entity_normalizer import SessionNumbers
from app.services.mapping_vault import MappingVault
from app.services.pii_detector import PiiDetector
from app.services.privacy_guard import PrivacyBlocked, validate


class Gateway:
    def __init__(self, detector=None, provider=None, settings=None, aliases=None):
        self.settings = settings or Settings()
        self.detector = detector or PiiDetector()
        self.provider = provider
        self.numbers = SessionNumbers()
        self.aliases = aliases or {}
        if self.settings.aliases_file and aliases is None:
            import json
            from pathlib import Path

            values = json.loads(Path(self.settings.aliases_file).read_text(encoding="utf-8"))
            if not isinstance(values, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) for k, v in values.items()):
                raise ValueError("Invalid local alias configuration")
            self.aliases = values

    def analyze(self, message: str):
        try:
            detections = self.detector.detect(message)
            return self._analysis(detections)
        except Exception as exc:
            raise PrivacyBlocked() from exc

    @staticmethod
    def _analysis(detections):
        counts = dict.fromkeys(CATEGORIES, 0)
        for item in detections:
            counts[item.type] += 1
        return AnalysisResponse(entities=[EntitySpan(type=d.type, start=d.start, end=d.end,
                                                    format_valid=d.format_valid)
                                          for d in detections], counts=counts)

    def run(self, request, process: bool):
        vault = MappingVault(self.numbers, request.session_id, self.aliases)
        try:
            detections = self.detector.detect(request.message)
            outgoing, spans = anonymize(request.message, detections, vault)
            protected = validate(request.message, outgoing, detections, spans, vault,
                                 self.detector, external=self.settings.provider == "gemini")
            analysis = self._analysis(detections)
            if not process:
                return AnonymizeResponse(**analysis.model_dump(), anonymized=protected.text)
            # Provider construction and invocation happen only after validation.
            provider = self.provider or make_provider(self.settings)
            try:
                reply = provider.process(protected, request.mode)
                if not isinstance(reply, str) or not reply:
                    raise ProviderError()
            except Exception as exc:
                raise ProviderError() from exc
            final, unknown = restore(reply, vault)
            if unknown:
                raise ProviderError()
            return ProcessResponse(**analysis.model_dump(), sent_message=protected.text,
                                   final_response=final, provider=provider.name)
        except (PrivacyBlocked, ProviderError):
            raise
        except Exception as exc:
            raise PrivacyBlocked() from exc
        finally:
            vault.clear()

