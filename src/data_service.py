"""CSV ingestion, validation and application of non-destructive demo overrides."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from config import BASE_DIR
from src.db import Repository
from src.models import Trade


def load_trade_file(path: str | Path) -> tuple[list[Trade], list[str]]:
    path = Path(path)
    if not path.exists():
        return [], [f"Missing data file: {path}"]
    frame = pd.read_csv(path)
    trades: list[Trade] = []
    errors: list[str] = []
    for index, record in frame.iterrows():
        try:
            trades.append(Trade.model_validate(record.where(pd.notna(record), None).to_dict()))
        except ValidationError as exc:
            errors.append(f"Row {index + 2}: {exc.errors()[0]['msg']}")
    return trades, errors


def load_demo_trades(repo: Repository, data_dir: Path | None = None) -> tuple[list[Trade], list[Trade], list[str]]:
    data_dir = data_dir or BASE_DIR / "data"
    fo, fo_errors = load_trade_file(data_dir / "front_office_trades.csv")
    bo, bo_errors = load_trade_file(data_dir / "back_office_trades.csv")
    return _apply_overrides(fo, repo), _apply_overrides(bo, repo), fo_errors + bo_errors


def load_approved_ssi(path: Path | None = None) -> dict[tuple[str, str], str]:
    path = path or BASE_DIR / "data" / "ssi_master.csv"
    if not path.exists():
        return {}
    frame = pd.read_csv(path)
    return {(row.counterparty, row.currency): row.settlement_account for row in frame.itertuples()}


def market_snapshot(pair: str, path: Path | None = None) -> dict[str, object] | None:
    path = path or BASE_DIR / "data" / "market_prices.csv"
    if not path.exists():
        return None
    frame = pd.read_csv(path)
    row = frame[frame["currency_pair"] == pair]
    return row.iloc[0].to_dict() if not row.empty else None


def _apply_overrides(trades: list[Trade], repo: Repository) -> list[Trade]:
    result: list[Trade] = []
    for trade in trades:
        override = repo.latest_override(trade.trade_id, trade.source_system)
        result.append(Trade.model_validate(override) if override else trade)
    return result
