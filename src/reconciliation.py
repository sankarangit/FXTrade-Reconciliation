"""Deterministic FX Spot reconciliation. No model calls occur in this module."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from config import get_settings
from src.models import ExceptionType, FieldBreak, ReconciliationResult, Trade

PRECEDENCE = [
    ExceptionType.SSI_MISMATCH,
    ExceptionType.MISSING_TRADE,
    ExceptionType.DUPLICATE_TRADE,
    ExceptionType.NOTIONAL_MISMATCH,
    ExceptionType.VALUE_DATE_MISMATCH,
    ExceptionType.RATE_MISMATCH,
]


def pip_size(pair: str) -> float:
    return 0.01 if pair.endswith("/JPY") else 0.0001


def normalize_ssi(value: str) -> str:
    return "".join(value.upper().split())


def compare_trade_pair(
    fo: Trade,
    bo: Trade,
    approved_ssi: dict[tuple[str, str], str] | None = None,
) -> ReconciliationResult:
    breaks: list[FieldBreak] = []
    settings = get_settings()
    tolerance_pips = settings.rate_tolerance_pips.get(fo.currency_pair, 2.0)
    rate_delta = abs(fo.rate - bo.rate)
    difference_pips = rate_delta / pip_size(fo.currency_pair)
    if difference_pips > tolerance_pips:
        breaks.append(
            FieldBreak(
                field="rate",
                fo_value=fo.rate,
                bo_value=bo.rate,
                difference=rate_delta,
                difference_pips=round(difference_pips, 4),
                tolerance=tolerance_pips,
                explanation=f"Rate difference exceeds {tolerance_pips:g}-pip tolerance.",
            )
        )
    if fo.notional != bo.notional or fo.notional_currency != bo.notional_currency:
        breaks.append(
            FieldBreak(
                field="notional",
                fo_value=f"{fo.notional_currency} {fo.notional:,.2f}",
                bo_value=f"{bo.notional_currency} {bo.notional:,.2f}",
                difference=abs(fo.notional - bo.notional),
                tolerance=0,
                explanation="Notional amount or currency differs; V1 tolerance is zero.",
            )
        )
    if fo.value_date != bo.value_date:
        breaks.append(
            FieldBreak(
                field="value_date",
                fo_value=fo.value_date.isoformat(),
                bo_value=bo.value_date.isoformat(),
                explanation="Value dates must match exactly.",
            )
        )
    expected_ssi = None
    if approved_ssi:
        expected_ssi = approved_ssi.get((fo.counterparty, fo.notional_currency))
    fo_ssi = normalize_ssi(expected_ssi or fo.settlement_account)
    bo_ssi = normalize_ssi(bo.settlement_account)
    if fo_ssi != bo_ssi:
        breaks.append(
            FieldBreak(
                field="settlement_account",
                fo_value=expected_ssi or fo.settlement_account,
                bo_value=bo.settlement_account,
                explanation="BO settlement account does not match the approved SSI.",
            )
        )

    types = {_type_for_field(item.field) for item in breaks}
    primary = next((item for item in PRECEDENCE if item in types), None)
    impact = None
    impact_currency = None
    if any(item.field == "rate" for item in breaks):
        base, quote = fo.currency_pair.split("/")
        if fo.notional_currency == base:
            impact = round(rate_delta * fo.notional, 2)
            impact_currency = quote
    return ReconciliationResult(
        trade_id=fo.trade_id,
        status="BREAK" if breaks else "MATCHED",
        primary_exception=primary,
        breaks=breaks,
        fo_trade=fo,
        bo_trade=bo,
        financial_impact=impact,
        impact_currency=impact_currency,
    )


def reconcile(
    front_office: Iterable[Trade],
    back_office: Iterable[Trade],
    approved_ssi: dict[tuple[str, str], str] | None = None,
) -> list[ReconciliationResult]:
    fo_list, bo_list = list(front_office), list(back_office)
    fo_counts = Counter(t.trade_id for t in fo_list)
    bo_counts = Counter(t.trade_id for t in bo_list)
    fo_by_id = {t.trade_id: t for t in fo_list}
    bo_by_id: dict[str, list[Trade]] = {}
    for trade in bo_list:
        bo_by_id.setdefault(trade.trade_id, []).append(trade)

    results: list[ReconciliationResult] = []
    for trade_id, fo in fo_by_id.items():
        if fo_counts[trade_id] > 1 or bo_counts[trade_id] > 1:
            bo = bo_by_id.get(trade_id, [None])[0]
            results.append(
                ReconciliationResult(
                    trade_id=trade_id,
                    status="BREAK",
                    primary_exception=ExceptionType.DUPLICATE_TRADE,
                    breaks=[
                        FieldBreak(
                            field="trade_id",
                            fo_value=fo_counts[trade_id],
                            bo_value=bo_counts[trade_id],
                            explanation="Trade ID is not unique across source records.",
                        )
                    ],
                    fo_trade=fo,
                    bo_trade=bo,
                )
            )
        elif trade_id not in bo_by_id:
            results.append(
                ReconciliationResult(
                    trade_id=trade_id,
                    status="BREAK",
                    primary_exception=ExceptionType.MISSING_TRADE,
                    breaks=[
                        FieldBreak(
                            field="trade_id",
                            fo_value=trade_id,
                            bo_value=None,
                            explanation="No Back Office trade exists for this Front Office trade ID.",
                        )
                    ],
                    fo_trade=fo,
                )
            )
        else:
            results.append(compare_trade_pair(fo, bo_by_id[trade_id][0], approved_ssi))

    for trade_id, records in bo_by_id.items():
        if trade_id not in fo_by_id:
            results.append(
                ReconciliationResult(
                    trade_id=trade_id,
                    status="BREAK",
                    primary_exception=ExceptionType.MISSING_TRADE,
                    breaks=[
                        FieldBreak(
                            field="trade_id",
                            fo_value=None,
                            bo_value=trade_id,
                            explanation="Back Office trade has no corresponding Front Office record.",
                        )
                    ],
                    bo_trade=records[0],
                )
            )
    return results


def _type_for_field(field: str) -> ExceptionType:
    return {
        "settlement_account": ExceptionType.SSI_MISMATCH,
        "notional": ExceptionType.NOTIONAL_MISMATCH,
        "value_date": ExceptionType.VALUE_DATE_MISMATCH,
        "rate": ExceptionType.RATE_MISMATCH,
    }[field]
