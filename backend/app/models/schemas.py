"""Public API types. Vault contents are never part of these models."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Category = str
CATEGORIES = ("PERSON", "PHONE", "EMAIL", "BANK_ACCOUNT", "PAN", "AADHAAR", "GSTIN", "PF_ACCOUNT",
              "DATE_OF_BIRTH", "ADDRESS", "IFSC", "UPI_ID", "IP_ADDRESS", "DEVICE_ID", "LOAN_ID",
              "TEMPORARY_PRIVATE", "TEMPORARY_ENTITY", "PRIVATE_INFO")
PrivacyFlag = Literal["PF_ACCOUNT_DETECTED", "PF_ACCOUNT_IN_AI_RESPONSE",
                      "PRIVATE_DATA_MASKED", "PRIVATE_OUTPUT_REDACTED", "AI_PRIVACY_WARNING",
                      "TEMPORARY_FULL_MASK", "TEMPORARY_ENTITY_MASKED"]


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: UUID | None = None
    mode: Literal["summary", "reply", "email"] = "reply"


class PreflightResponse(BaseModel):
    allowed: bool
    categories: list[Category] = Field(default_factory=list)


class EntitySpan(BaseModel):
    type: Category
    start: int
    end: int
    format_valid: bool | None = None
    method: str = "local_detector"
    confidence: float = 0.95
    risk: str = "high"


class AnalysisResponse(BaseModel):
    entities: list[EntitySpan]
    counts: dict[str, int]
    privacy_flags: list[PrivacyFlag] = Field(default_factory=list)
    adaptive_field_ids: list[str] = Field(default_factory=list)
    new_field_count: int = 0


class ProcessResponse(AnalysisResponse):
    status: Literal["PROTECTED"] = "PROTECTED"
    sent_message: str
    final_response: str
    provider: str


class AnonymizeResponse(AnalysisResponse):
    anonymized: str
    status: Literal["PROTECTED"] = "PROTECTED"


class EvaluationRequest(BaseModel):
    sample_ids: list[int] | None = None


class EvaluationResponse(BaseModel):
    true_positives: int
    false_positives: int
    missed: int
    precision: float
    recall: float
    f1: float
    categories: dict[str, dict[str, float | int]]
    cases: list[dict]

