"""Public API types. Vault contents are never part of these models."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Category = Literal["PERSON", "PHONE", "EMAIL", "BANK_ACCOUNT", "PAN", "AADHAAR", "GSTIN"]
CATEGORIES = ("PERSON", "PHONE", "EMAIL", "BANK_ACCOUNT", "PAN", "AADHAAR", "GSTIN")


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: UUID | None = None
    mode: Literal["summary", "reply"] = "reply"


class EntitySpan(BaseModel):
    type: Category
    start: int
    end: int
    format_valid: bool | None = None


class AnalysisResponse(BaseModel):
    entities: list[EntitySpan]
    counts: dict[str, int]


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

