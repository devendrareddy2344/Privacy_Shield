"""HTTP routes contain no provider or vault logic."""
from fastapi import APIRouter, HTTPException

from app.models.schemas import (AnalysisResponse, AnonymizeResponse, EvaluationRequest,
                                EvaluationResponse, MessageRequest, PreflightResponse, ProcessResponse)
from app.services.ai_service import ProviderConfigError, ProviderError
from app.services.evaluation_service import evaluate, load_samples
from app.services.gateway import Gateway
from app.services.privacy_guard import (AIPrivacyWarning, PrivacyBlocked, PrivateDataDetected,
                                        PrivateOutputDetected)
from app.services.usage_monitor import usage_store

router = APIRouter()
gateway = Gateway()


def blocked():
    return HTTPException(status_code=422, detail="Privacy checks failed. Nothing was sent.")


@router.get("/health")
def health():
    settings = gateway.settings
    ready = settings.provider == "mock" or (settings.provider == "gemini" and bool(settings.gemini_key))
    return {"status": "ok", "provider": settings.provider, "provider_ready": ready,
            "privacy_mode": settings.privacy_mode if settings.privacy_mode in {"mask", "adaptive"} else "block"}


@router.post("/api/analyze", response_model=AnalysisResponse)
def analyze(request: MessageRequest):
    try:
        return gateway.analyze(request.message)
    except PrivacyBlocked:
        raise blocked() from None


@router.post("/api/preflight", response_model=PreflightResponse)
def preflight(request: MessageRequest):
    try:
        return gateway.preflight(request.message)
    except PrivacyBlocked:
        raise blocked() from None


@router.post("/api/anonymize", response_model=AnonymizeResponse)
def anonymize_message(request: MessageRequest):
    try:
        return gateway.run(request, process=False)
    except PrivateDataDetected as exc:
        raise HTTPException(status_code=422, detail={"code": "PRIVATE_DATA_BLOCKED",
                            "categories": exc.categories}) from None
    except PrivacyBlocked:
        raise blocked() from None


@router.post("/api/process", response_model=ProcessResponse)
def process(request: MessageRequest):
    try:
        return gateway.run(request, process=True)
    except PrivateDataDetected as exc:
        raise HTTPException(status_code=422, detail={"code": "PRIVATE_DATA_BLOCKED",
                            "categories": exc.categories}) from None
    except AIPrivacyWarning as exc:
        raise HTTPException(status_code=422, detail={"code": "PRIVATE_AI_WARNING",
                            "categories": exc.categories}) from None
    except PrivateOutputDetected as exc:
        raise HTTPException(status_code=422, detail={"code": "PRIVATE_OUTPUT_BLOCKED",
                            "categories": exc.categories}) from None
    except PrivacyBlocked:
        raise blocked() from None
    except ProviderConfigError:
        raise HTTPException(status_code=503, detail="AI provider configuration is incomplete.") from None
    except ProviderError as exc:
        status = {"AI_UPSTREAM_UNAVAILABLE": 503, "AI_RATE_LIMITED": 429,
                  "AI_CONFIGURATION_ERROR": 503, "AI_MODEL_UNAVAILABLE": 503}.get(exc.code, 502)
        raise HTTPException(status_code=status, detail={"code": exc.code}) from None


@router.get("/api/samples")
def samples():
    return load_samples()


@router.get("/api/usage")
def usage(days: int = 28):
    if days not in (1, 7, 28):
        raise HTTPException(status_code=400, detail="Choose 1, 7, or 28 days.")
    try:
        return usage_store.summary(gateway.settings.gemini_model, days)
    except Exception:
        raise HTTPException(status_code=503, detail="Local usage metrics are unavailable.") from None


@router.post("/api/evaluate", response_model=EvaluationResponse)
def evaluate_samples(request: EvaluationRequest):
    try:
        result = evaluate(gateway, request.sample_ids)
        gateway.intelligence.record_evaluation(result.true_positives, result.false_positives, result.missed)
        return result
    except ValueError:
        raise HTTPException(status_code=400, detail="Unknown sample ID.") from None
    except Exception:
        raise blocked() from None

