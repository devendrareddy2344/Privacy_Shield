"""Orchestrate detection, validation, provider invocation and local restoration."""
from app.core.config import Settings
from app.models.schemas import (CATEGORIES, AnalysisResponse, EntitySpan, ProcessResponse,
                                AnonymizeResponse, PreflightResponse)
from app.services.ai_service import AI_PRIVACY_MARKER, make_provider, ProviderError
from app.services.adaptive_masking import detect_adaptive
from app.services.anonymizer import TOKEN
from app.services.anonymizer import anonymize
from app.services.deanonymizer import restore
from app.services.entity_normalizer import SessionNumbers
from app.services.intelligence_store import IntelligenceStore, category
from app.services.mapping_vault import MappingVault
from app.services.pii_detector import PiiDetector, find_pf_accounts, has_private_topic
from app.services.pii_detector import Detection
from app.services.privacy_errors import UncertainContent
from app.services.privacy_guard import (AIPrivacyWarning, PrivacyBlocked, PrivateDataDetected,
                                        PrivateOutputDetected, PrivacyUncertain, validate, validate_temporary)


class Gateway:
    def __init__(self, detector=None, provider=None, settings=None, aliases=None):
        self.settings = settings or Settings()
        self.detector = detector or PiiDetector()
        self.provider = provider
        self.numbers = SessionNumbers()
        self.intelligence = IntelligenceStore(self.settings.intelligence_file)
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
            detections = self._detect(message)
            return self._analysis(detections)
        except Exception as exc:
            raise PrivacyBlocked() from exc

    def _blocked_categories(self, message, detections):
        if self.settings.privacy_mode in {"mask", "adaptive"}:
            return []
        categories = {item.type for item in detections}
        if has_private_topic(message):
            categories.add("PRIVATE_INFO")
        return sorted(categories)

    def _detect(self, message):
        if self.settings.privacy_mode == "adaptive":
            try:
                return detect_adaptive(message, self.detector, rules=self.intelligence.active_rules())
            except UncertainContent:
                return self._temporary_detection(message)
        return self.detector.detect(message)

    @staticmethod
    def _temporary_detection(message):
        # The complete value exists only in the request-local vault.
        return [Detection("TEMPORARY_PRIVATE", 0, len(message), message,
                          method="temporary_full_mask", confidence=0.0, risk="high")]

    def detect(self, message):
        """Adapter for local synthetic evaluation using the current rule versions."""
        return self._detect(message)

    def preflight(self, message: str) -> PreflightResponse:
        try:
            detections = self._detect(message)
            categories = self._blocked_categories(message, detections)
            if self.settings.privacy_mode == "adaptive":
                return PreflightResponse(allowed=True, categories=sorted({d.type for d in detections}))
            return PreflightResponse(allowed=not categories, categories=categories)
        except Exception as exc:
            raise PrivacyBlocked() from exc

    @staticmethod
    def _analysis(detections):
        counts = dict.fromkeys(CATEGORIES, 0)
        for item in detections:
            counts[item.type] = counts.get(item.type, 0) + 1
        return AnalysisResponse(privacy_flags=["PF_ACCOUNT_DETECTED"] if counts["PF_ACCOUNT"] else [],
                                entities=[EntitySpan(type=d.type, start=d.start, end=d.end,
                                                    format_valid=d.format_valid, method=d.method,
                                                    confidence=d.confidence, risk=d.risk)
                                          for d in detections], counts=counts)

    def run(self, request, process: bool):
        try:
            return self._run(request, process)
        except (PrivacyBlocked, ProviderError, PrivateOutputDetected):
            raise
        except Exception as exc:
            raise PrivacyBlocked() from exc

    def _run(self, request, process: bool):
        vault = MappingVault(self.numbers, request.session_id, self.aliases)
        sent = False
        validated = False
        try:
            detections = self._detect(request.message)
            # Unknown modes block. Mask and adaptive modes allow validated substitution.
            categories = self._blocked_categories(request.message, detections)
            if categories:
                raise PrivateDataDetected(categories)
            temporary = any(d.type == "TEMPORARY_PRIVATE" for d in detections)
            if temporary:
                vault.clear()
                vault = MappingVault(SessionNumbers())
            outgoing, spans = anonymize(request.message, detections, vault)
            try:
                if temporary:
                    protected = validate_temporary(request.message, outgoing, detections, spans, vault)
                else:
                    protected = validate(request.message, outgoing, detections, spans, vault,
                                         self.detector, external=self.settings.provider == "gemini"
                                         or self.settings.privacy_mode == "adaptive",
                                         public_prose=self.settings.privacy_mode == "adaptive")
            except PrivacyUncertain:
                if self.settings.privacy_mode != "adaptive":
                    raise
                # If any boundary remains uncertain, do not send a partial mask.
                protected = None
            if protected is None:
                # Replace all content when field boundaries cannot be trusted. Never send
                # the original as a fallback. Revalidate the new, token-only message.
                vault.clear()
                vault = MappingVault(SessionNumbers())
                detections = self._temporary_detection(request.message)
                outgoing, spans = anonymize(request.message, detections, vault)
                protected = validate_temporary(request.message, outgoing, detections, spans, vault)
                temporary = True
            validated = True
            self.intelligence.record_detections(detections)
            if self.settings.privacy_mode == "adaptive" and self.settings.auto_propose and not temporary:
                new_count = self.intelligence.discover(request.message)
            else:
                new_count = 0
            self.intelligence.record("masking", success=True, status="validated")
            analysis = self._analysis(detections)
            if self.settings.privacy_mode == "adaptive":
                analysis.adaptive_field_ids = sorted({d.type for d in detections if d.type.startswith("CUSTOM_")})
                analysis.new_field_count = new_count
            if self.settings.privacy_mode == "adaptive" and detections:
                analysis.privacy_flags.append("PRIVATE_DATA_MASKED")
            if temporary:
                analysis.privacy_flags.append("TEMPORARY_FULL_MASK")
            if any(d.type == "TEMPORARY_ENTITY" for d in detections):
                analysis.privacy_flags.append("TEMPORARY_ENTITY_MASKED")
            if not process:
                return AnonymizeResponse(**analysis.model_dump(), anonymized=protected.text)
            # Provider construction and invocation happen only after validation.
            provider = self.provider or make_provider(self.settings)
            self.intelligence.record("external_request", allowed=True, status="approved")
            sent = True
            try:
                reply = provider.process(protected, request.mode)
                if not isinstance(reply, str) or not reply or len(reply) > 24000:
                    raise ProviderError()
            except ProviderError:
                raise
            except Exception as exc:
                raise ProviderError() from exc
            if AI_PRIVACY_MARKER in reply.upper():
                if self.settings.privacy_mode != "adaptive":
                    raise AIPrivacyWarning(["PRIVATE_INFO"])
                import re
                reply = re.sub(re.escape(AI_PRIVACY_MARKER), "", reply, flags=re.I).strip()
                analysis.privacy_flags.append("AI_PRIVACY_WARNING")
                if not reply:
                    reply = "The AI flagged possible private information and provided no reply."
            if self.settings.privacy_mode == "adaptive":
                # Inspect raw provider text while preserving offsets around approved tokens.
                masked_reply = TOKEN.sub(lambda m: "|" * len(m.group()), reply)
                try:
                    found = detect_adaptive(masked_reply, self.detector, residual=False,
                                            rules=self.intelligence.active_rules())
                except UncertainContent:
                    # Keep only placeholders for local restoration when output boundaries are unclear.
                    reply = " ".join(TOKEN.findall(reply)) or "[PRIVATE_INFO_REDACTED]"
                    analysis.privacy_flags.append("PRIVATE_OUTPUT_REDACTED")
                    found = []
                except Exception as exc:
                    raise ProviderError() from exc
                # Raw values from this request must only reappear through vault tokens.
                for value in vault.values():
                    if len(value.strip()) < 4:
                        continue
                    import re
                    for match in re.finditer(re.escape(value.strip()), masked_reply, re.I):
                        overlaps = [d for d in found if match.start() < d.end and d.start < match.end()]
                        start = min([match.start()] + [d.start for d in overlaps])
                        end = max([match.end()] + [d.end for d in overlaps])
                        found = [d for d in found if d not in overlaps]
                        found.append(Detection("PRIVATE_INFO", start, end, masked_reply[start:end],
                                               method="vault_match"))
                found.sort(key=lambda d: d.start)
                if found:
                    import re
                    spans = []
                    for item in found:
                        # Preserve approved placeholders when a local field rule spans one.
                        for part in re.finditer(r"[^|]+", item.value):
                            if re.search(r"\w", part.group()):
                                spans.append((item.start + part.start(), item.start + part.end()))
                    for start, end in reversed(spans):
                        reply = reply[:start] + "[PRIVATE_INFO_REDACTED]" + reply[end:]
                    if spans:
                        analysis.privacy_flags.append("PRIVATE_OUTPUT_REDACTED")
            elif self.settings.privacy_mode != "mask":
                try:
                    output_detections = self.detector.detect(reply)
                except Exception as exc:
                    # A provider call already happened. Withhold the response on scan failure.
                    raise ProviderError() from exc
                output_categories = {item.type for item in output_detections}
                if has_private_topic(reply):
                    output_categories.add("PRIVATE_INFO")
                if output_categories:
                    raise PrivateOutputDetected(sorted(output_categories))
            # A provider may invent a raw PF identifier. Remove it before restoration.
            unexpected_pf = find_pf_accounts(reply)
            for start, end in reversed(unexpected_pf):
                reply = reply[:start] + "[PF_ACCOUNT_REDACTED]" + reply[end:]
            final, unknown = restore(reply, vault)
            if unknown:
                raise ProviderError()
            if unexpected_pf:
                analysis.privacy_flags.append("PF_ACCOUNT_IN_AI_RESPONSE")
            return ProcessResponse(**analysis.model_dump(), sent_message=protected.text,
                                   final_response=final, provider=provider.name)
        except (PrivacyBlocked, ProviderError, PrivateOutputDetected) as exc:
            if not validated:
                self.intelligence.record("masking", success=False, status="failed")
            self.intelligence.record("processing_failed", success=False, status="failed")
            if not sent and not isinstance(exc, ProviderError):
                self.intelligence.record("external_request", allowed=False, status="blocked")
            raise
        except Exception as exc:
            if not validated:
                self.intelligence.record("masking", success=False, status="failed")
            if not sent:
                self.intelligence.record("external_request", allowed=False, status="blocked")
            raise PrivacyBlocked() from exc
        finally:
            vault.clear()

