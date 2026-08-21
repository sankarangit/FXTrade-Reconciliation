from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from src.models import Trade


@pytest.fixture
def trade_factory():
    def factory(source: str = "FO", **changes) -> Trade:
        values = {
            "trade_id": "FXTEST01",
            "record_id": f"{source}-FXTEST01",
            "source_system": source,
            "product_type": "FX_SPOT",
            "currency_pair": "EUR/USD",
            "buy_sell": "BUY",
            "notional_currency": "EUR",
            "notional": 5_000_000,
            "rate": 1.1652,
            "trade_date": date.today() - timedelta(days=1),
            "value_date": date.today() + timedelta(days=2),
            "counterparty": "BANK_A",
            "settlement_account": "SSI-BANK_A-EUR-001",
            "trader_id": "TRD01",
            "booking_timestamp": datetime.now(UTC),
        }
        values.update(changes)
        return Trade(**values)

    return factory
