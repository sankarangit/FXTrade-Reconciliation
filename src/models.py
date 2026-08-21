"""Validated domain models used across deterministic and AI components."""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


class ExceptionType(StrEnum):
    RATE_MISMATCH = "RATE_MISMATCH"
    NOTIONAL_MISMATCH = "NOTIONAL_MISMATCH"
    VALUE_DATE_MISMATCH = "VALUE_DATE_MISMATCH"
    SSI_MISMATCH = "SSI_MISMATCH"
    MISSING_TRADE = "MISSING_TRADE"
    DUPLICATE_TRADE = "DUPLICATE_TRADE"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class CaseStatus(StrEnum):
    NEW = "NEW"
    INVESTIGATING = "INVESTIGATING"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"
    NEEDS_INVESTIGATION = "NEEDS_INVESTIGATION"
    RESOLVED = "RESOLVED"


class DecisionType(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    INVESTIGATE_MORE = "INVESTIGATE_MORE"


class Trade(BaseModel):
    trade_id: str = Field(min_length=1)
    source_system: str
    product_type: str
    currency_pair: str
    buy_sell: str
    notional_currency: str
    notional: float = Field(gt=0)
    rate: float = Field(gt=0)
    trade_date: date
    value_date: date
    counterparty: str
    settlement_account: str
    trader_id: str
    booking_timestamp: datetime
    record_id: str | None = None

    @field_validator("currency_pair")
    @classmethod
    def normalize_pair(cls, value: str) -> str:
        return value.strip().upper().replace("-", "/")


class FieldBreak(BaseModel):
    field: str
    fo_value: Any = None
    bo_value: Any = None
    difference: float | None = None
    difference_pips: float | None = None
    tolerance: float | None = None
    explanation: str


class ReconciliationResult(BaseModel):
    trade_id: str
    status: str
    primary_exception: ExceptionType | None = None
    breaks: list[FieldBreak] = Field(default_factory=list)
    fo_trade: Trade | None = None
    bo_trade: Trade | None = None
    financial_impact: float | None = None
    impact_currency: str | None = None


class RiskAssessment(BaseModel):
    score: int = Field(ge=0, le=100)
    severity: Severity
    drivers: list[str]
    human_approval_required: bool = True


class ConfidenceAssessment(BaseModel):
    score: float = Field(ge=0, le=1)
    components: dict[str, float]


class EvidenceChunk(BaseModel):
    chunk_id: str
    document_name: str
    section: str
    document_type: str
    exception_tags: list[str] = Field(default_factory=list)
    text: str
    score: float = 0.0


class AgentFinding(BaseModel):
    exception_id: str
    agent_name: str
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    confidence_contribution: float = Field(default=0.0, ge=0, le=1)
    missing_information: list[str] = Field(default_factory=list)
    recommended_next_step: str = ""
    investigation_version: int = 1
    created_at: datetime = Field(default_factory=utc_now)


class Recommendation(BaseModel):
    exception_id: str
    action_type: str
    proposed_changes: dict[str, Any] = Field(default_factory=dict)
    rationale: str
    expected_result: str
    approval_required: bool = True
    evidence_ids: list[str] = Field(default_factory=list)
    investigation_version: int = 1
