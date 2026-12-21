"""Administrative rule management and metadata-only intelligence views."""
import secrets
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api import routes
from app.services.intelligence_store import RuleError

router = APIRouter()
Validator = Literal["code", "digits", "text", "card"]
Risk = Literal["low", "medium", "high", "critical"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Proposal(StrictModel):
    label: str = Field(min_length=3, max_length=60)
    validator: Validator = "code"
    threshold: float = Field(default=0.8, ge=0.5, le=1)
    risk: Risk = "high"


class Decision(StrictModel):
    rule_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class Update(StrictModel):
    validator: Validator | None = None
    threshold: float | None = Field(default=None, ge=0.5, le=1)
    risk: Risk | None = None
    enabled: bool | None = None


class Rollback(StrictModel):
    version: int = Field(ge=1)


class Feedback(StrictModel):
    kind: Literal["false_positive", "missed"]


def admin(x_admin_token: str = Header(default="")):
    expected = routes.gateway.settings.admin_token
    if not expected or not secrets.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Administrator authorization required.")


def execute(operation):
    try:
        return operation()
    except RuleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except (sqlite3.Error, OSError, ValueError):
        raise HTTPException(status_code=503, detail="Local intelligence storage unavailable.") from None


@router.get("/api/rules")
def rules():
    return execute(routes.gateway.intelligence.rules)


@router.post("/api/rules/propose", dependencies=[Depends(admin)])
def propose(request: Proposal):
    return {"rule_id": execute(lambda: routes.gateway.intelligence.propose(**request.model_dump()))}


@router.post("/api/rules/approve", dependencies=[Depends(admin)])
def approve(request: Decision):
    execute(lambda: routes.gateway.intelligence.decide(request.rule_id, True))
    return {"status": "approved"}


@router.post("/api/rules/reject", dependencies=[Depends(admin)])
def reject(request: Decision):
    execute(lambda: routes.gateway.intelligence.decide(request.rule_id, False))
    return {"status": "rejected"}


@router.put("/api/rules/{rule_id}", dependencies=[Depends(admin)])
def update(rule_id: str, request: Update):
    execute(lambda: routes.gateway.intelligence.update(rule_id, **request.model_dump()))
    return {"status": "updated"}


@router.post("/api/rules/{rule_id}/rollback", dependencies=[Depends(admin)])
def rollback(rule_id: str, request: Rollback):
    execute(lambda: routes.gateway.intelligence.rollback(rule_id, request.version))
    return {"status": "rolled_back"}


@router.get("/api/audit")
def audit(limit: int = Query(default=100, ge=1, le=500)):
    return execute(lambda: routes.gateway.intelligence.audit(limit))


@router.get("/api/intelligence/summary")
def summary():
    return execute(routes.gateway.intelligence.summary)


@router.post("/api/intelligence/feedback", dependencies=[Depends(admin)])
def feedback(request: Feedback):
    execute(lambda: routes.gateway.intelligence.feedback(request.kind))
    return {"status": "recorded"}
