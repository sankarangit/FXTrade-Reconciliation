from datetime import date

from src.models import ExceptionType, ReconciliationResult, Severity
from src.risk import assess_risk, calculate_confidence


def test_ssi_break_is_high_or_critical(trade_factory):
    result = ReconciliationResult(
        trade_id="FXTEST01", status="BREAK", primary_exception=ExceptionType.SSI_MISMATCH, fo_trade=trade_factory(value_date=date.today())
    )
    risk = assess_risk(result)
    assert risk.severity == Severity.CRITICAL
    assert risk.human_approval_required


def test_confidence_is_weighted_and_bounded():
    confidence = calculate_confidence(deterministic=1, market_or_ssi=1, audit_history=1, rag_support=1, specialist_completeness=1)
    assert confidence.score == 1
    assert len(confidence.components) == 5
