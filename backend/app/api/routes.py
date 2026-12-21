"""HTTP routes contain no provider or vault logic."""
from fastapi import APIRouter, HTTPException

from app.models.schemas import (AnalysisResponse, AnonymizeResponse, EvaluationRequest,
                                EvaluationResponse, MessageRequest, ProcessResponse)
from app.services.ai_service import ProviderConfigError, ProviderError
from app.services.evaluation_service import evaluate, load_samples
from app.services.gateway import Gateway
from app.services.privacy_guard import PrivacyBlocked

router = APIRouter()
gateway = Gateway()


def blocked():
    return HTTPException(status_code=422, detail="Privacy checks failed. Nothing was sent.")


@router.get("/health")
def health():
    settings = gateway.settings
    ready = settings.provider == "mock" or (settings.provider == "gemini" and bool(settings.gemini_key))
    return {"status": "ok", "provider": settings.provider, "provider_ready": ready}


@router.post("/api/analyze", response_model=AnalysisResponse)
def analyze(request: MessageRequest):
    try:
        return gateway.analyze(request.message)
    except PrivacyBlocked:
        raise blocked() from None


@router.post("/api/anonymize", response_model=AnonymizeResponse)
def anonymize_message(request: MessageRequest):
    try:
        return gateway.run(request, process=False)
    except PrivacyBlocked:
        raise blocked() from None


@router.post("/api/process", response_model=ProcessResponse)
def process(request: MessageRequest):
    try:
        return gateway.run(request, process=True)
    except PrivacyBlocked:
        raise blocked() from None
    except ProviderConfigError:
        raise HTTPException(status_code=503, detail="AI provider configuration is incomplete.") from None
    except ProviderError:
        raise HTTPException(status_code=502, detail="AI processing failed safely.") from None


@router.get("/api/samples")
def samples():
    return load_samples()


@router.post("/api/evaluate", response_model=EvaluationResponse)
def evaluate_samples(request: EvaluationRequest):
    try:
        return evaluate(gateway.detector, request.sample_ids)
    except ValueError:
        raise HTTPException(status_code=400, detail="Unknown sample ID.") from None
    except Exception:
        raise blocked() from None

