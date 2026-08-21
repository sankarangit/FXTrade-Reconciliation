"""Deterministic risk and evidence-confidence scoring."""

from __future__ import annotations

from datetime import date

from src.models import ConfidenceAssessment, ExceptionType, ReconciliationResult, RiskAssessment, Severity

BASE_RISK = {
    ExceptionType.RATE_MISMATCH: 25,
    ExceptionType.NOTIONAL_MISMATCH: 40,
    ExceptionType.VALUE_DATE_MISMATCH: 35,
    ExceptionType.SSI_MISMATCH: 65,
    ExceptionType.MISSING_TRADE: 55,
    ExceptionType.DUPLICATE_TRADE: 55,
}


def assess_risk(result: ReconciliationResult, as_of: date | None = None) -> RiskAssessment:
    as_of = as_of or date.today()
    exception_type = result.primary_exception
    score = BASE_RISK.get(exception_type, 10)
    drivers = [f"Base score for {exception_type or 'unknown'}: {score}"]
    trade = result.fo_trade or result.bo_trade
    if trade:
        if trade.notional >= 10_000_000:
            score += 20
            drivers.append("Notional at least 10 million: +20")
        elif trade.notional >= 2_000_000:
            score += 10
            drivers.append("Notional at least 2 million: +10")
        days_to_value = (trade.value_date - as_of).days
        if days_to_value <= 1:
            score += 15
            drivers.append("Value date within one day or overdue: +15")
    if result.financial_impact is not None:
        if result.financial_impact >= 100_000:
            score += 20
            drivers.append("Illustrative impact at least 100,000: +20")
        elif result.financial_impact >= 10_000:
            score += 10
            drivers.append("Illustrative impact at least 10,000: +10")
    score = min(score, 100)
    severity = Severity.LOW if score < 30 else Severity.MEDIUM if score < 55 else Severity.HIGH if score < 80 else Severity.CRITICAL
    return RiskAssessment(score=score, severity=severity, drivers=drivers)


def calculate_confidence(
    *, deterministic: float, market_or_ssi: float, audit_history: float, rag_support: float, specialist_completeness: float
) -> ConfidenceAssessment:
    components = {
        "deterministic_trade_evidence": deterministic,
        "market_or_ssi_evidence": market_or_ssi,
        "audit_history_evidence": audit_history,
        "rag_support": rag_support,
        "specialist_completeness": specialist_completeness,
    }
    weights = [0.30, 0.25, 0.20, 0.15, 0.10]
    score = sum(max(0.0, min(1.0, value)) * weight for value, weight in zip(components.values(), weights, strict=True))
    return ConfidenceAssessment(score=round(score, 3), components=components)
