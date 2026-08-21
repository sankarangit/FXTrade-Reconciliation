from src.models import ExceptionType
from src.reconciliation import compare_trade_pair, reconcile


def test_rate_mismatch_and_pip_calculation(trade_factory):
    fo = trade_factory()
    bo = trade_factory("BO", rate=1.1625)
    result = compare_trade_pair(fo, bo)
    assert result.primary_exception == ExceptionType.RATE_MISMATCH
    assert result.breaks[0].difference_pips == 27
    assert result.financial_impact == 13_500
    assert result.impact_currency == "USD"


def test_notional_mismatch(trade_factory):
    result = compare_trade_pair(trade_factory(), trade_factory("BO", notional=200_000))
    assert result.primary_exception == ExceptionType.NOTIONAL_MISMATCH


def test_value_date_mismatch(trade_factory):
    fo = trade_factory()
    bo = trade_factory("BO", value_date=fo.value_date.replace(day=fo.value_date.day - 1))
    assert compare_trade_pair(fo, bo).primary_exception == ExceptionType.VALUE_DATE_MISMATCH


def test_ssi_mismatch_has_precedence(trade_factory):
    fo = trade_factory()
    bo = trade_factory("BO", settlement_account="WRONG", rate=1.1)
    result = compare_trade_pair(fo, bo, {("BANK_A", "EUR"): "SSI-BANK_A-EUR-001"})
    assert result.primary_exception == ExceptionType.SSI_MISMATCH
    assert len(result.breaks) == 2


def test_missing_trade(trade_factory):
    result = reconcile([trade_factory()], [])
    assert result[0].primary_exception == ExceptionType.MISSING_TRADE


def test_duplicate_trade(trade_factory):
    fo = trade_factory()
    bo1 = trade_factory("BO", record_id="BO-1")
    bo2 = trade_factory("BO", record_id="BO-2")
    result = reconcile([fo], [bo1, bo2])
    assert result[0].primary_exception == ExceptionType.DUPLICATE_TRADE


def test_exact_match(trade_factory):
    assert compare_trade_pair(trade_factory(), trade_factory("BO")).status == "MATCHED"
