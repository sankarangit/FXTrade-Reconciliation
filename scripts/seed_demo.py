"""Generate deterministic synthetic FX trades and initialise the demo database."""

from __future__ import annotations

import csv
import json
import random
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import get_settings  # noqa: E402
from src.data_service import load_approved_ssi, load_demo_trades  # noqa: E402
from src.db import Repository  # noqa: E402
from src.reconciliation import reconcile  # noqa: E402
from src.risk import assess_risk  # noqa: E402

PAIRS = {
    "EUR/USD": ("EUR", 1.1652),
    "GBP/USD": ("GBP", 1.3150),
    "USD/JPY": ("USD", 151.25),
    "AUD/USD": ("AUD", 0.6820),
    "USD/SGD": ("USD", 1.2950),
}
COUNTERPARTIES = ["BANK_A", "BANK_B", "BANK_C"]
FIELDS = [
    "trade_id",
    "record_id",
    "source_system",
    "product_type",
    "currency_pair",
    "buy_sell",
    "notional_currency",
    "notional",
    "rate",
    "trade_date",
    "value_date",
    "counterparty",
    "settlement_account",
    "trader_id",
    "booking_timestamp",
]


def seed(reset: bool = True) -> None:
    random.seed(42)
    data_dir = ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    ssi_rows = []
    ssi_lookup: dict[tuple[str, str], str] = {}
    for cp in COUNTERPARTIES:
        for currency in {item[0] for item in PAIRS.values()} | {p.split("/")[1] for p in PAIRS}:
            account = f"SSI-{cp}-{currency}-001"
            ssi_lookup[(cp, currency)] = account
            ssi_rows.append({"counterparty": cp, "currency": currency, "settlement_account": account, "status": "APPROVED"})
    _write_csv(data_dir / "ssi_master.csv", ssi_rows, list(ssi_rows[0]))

    fo_rows: list[dict[str, object]] = []
    bo_rows: list[dict[str, object]] = []
    for number in range(1, 121):
        pair = list(PAIRS)[(number - 1) % len(PAIRS)]
        base, base_rate = PAIRS[pair]
        cp = COUNTERPARTIES[(number - 1) % len(COUNTERPARTIES)]
        notional = random.choice([250_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 10_000_000])
        trade_id = f"FX{number:05d}"
        trade_date = today - timedelta(days=1)
        value_date = today + timedelta(days=1)
        common = {
            "trade_id": trade_id,
            "record_id": f"FO-{number:05d}",
            "source_system": "FO",
            "product_type": "FX_SPOT",
            "currency_pair": pair,
            "buy_sell": "BUY" if number % 2 else "SELL",
            "notional_currency": base,
            "notional": notional,
            "rate": round(base_rate + ((number % 7) - 3) * (0.0001 if pair != "USD/JPY" else 0.01), 5),
            "trade_date": trade_date.isoformat(),
            "value_date": value_date.isoformat(),
            "counterparty": cp,
            "settlement_account": ssi_lookup[(cp, base)],
            "trader_id": f"TRD{number % 8 + 1:02d}",
            "booking_timestamp": datetime.now(UTC).replace(microsecond=0).isoformat(),
        }
        fo_rows.append(common)
        bo = {**common, "record_id": f"BO-{number:05d}", "source_system": "BO"}
        bo_rows.append(bo)

    ground_truth: dict[str, dict[str, str]] = {}

    def tag(trade_id: str, exception: str, root_cause: str) -> None:
        ground_truth[trade_id] = {"expected_exception": exception, "intended_root_cause": root_cause}

    # Required showcase scenarios use stable trade IDs.
    fo_rows[0].update({"currency_pair": "EUR/USD", "notional_currency": "EUR", "notional": 5_000_000, "rate": 1.1652})
    bo_rows[0].update({"currency_pair": "EUR/USD", "notional_currency": "EUR", "notional": 5_000_000, "rate": 1.1625})
    tag("FX00001", "RATE_MISMATCH", "manual BO amendment")
    fo_rows[1].update({"currency_pair": "GBP/USD", "notional_currency": "GBP", "notional": 2_000_000})
    bo_rows[1].update({"currency_pair": "GBP/USD", "notional_currency": "GBP", "notional": 200_000})
    tag("FX00002", "NOTIONAL_MISMATCH", "incorrect notional booking")
    bo_rows[2]["value_date"] = (today + timedelta(days=2)).isoformat()
    tag("FX00003", "VALUE_DATE_MISMATCH", "holiday/value-date error")
    bo_rows[3]["settlement_account"] = "SSI-OUTDATED-ACCOUNT"
    tag("FX00004", "SSI_MISMATCH", "incorrect/outdated SSI")
    bo_rows = [row for row in bo_rows if row["trade_id"] != "FX00005"]
    tag("FX00005", "MISSING_TRADE", "missing downstream booking")
    duplicate = {**bo_rows[5], "record_id": "BO-00006-DUP"}
    bo_rows.append(duplicate)
    tag("FX00006", "DUPLICATE_TRADE", "duplicate booking")
    # Additional breaks keep the dataset close to a 90/10 matched ratio.
    for index in (19, 29, 39, 49):
        bo_rows[index]["rate"] = round(float(bo_rows[index]["rate"]) + (0.001 if bo_rows[index]["currency_pair"] != "USD/JPY" else 0.1), 5)
        tag(str(bo_rows[index]["trade_id"]), "RATE_MISMATCH", "stale/incorrect price")
    for index in (59, 69):
        bo_rows[index]["notional"] = float(bo_rows[index]["notional"]) * 0.9
        tag(str(bo_rows[index]["trade_id"]), "NOTIONAL_MISMATCH", "incorrect notional booking")
    for index in (79, 89):
        bo_rows[index]["value_date"] = (today + timedelta(days=3)).isoformat()
        tag(str(bo_rows[index]["trade_id"]), "VALUE_DATE_MISMATCH", "incorrect value date")

    _write_csv(data_dir / "front_office_trades.csv", fo_rows, FIELDS)
    _write_csv(data_dir / "back_office_trades.csv", bo_rows, FIELDS)
    _write_csv(
        data_dir / "market_prices.csv",
        [
            {
                "currency_pair": pair,
                "mid_rate": rate,
                "as_of": datetime.now(UTC).replace(microsecond=0).isoformat(),
                "source": "SYNTHETIC_DEMO_FEED",
            }
            for pair, (_, rate) in PAIRS.items()
        ],
        ["currency_pair", "mid_rate", "as_of", "source"],
    )
    (data_dir / "ground_truth.json").write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")

    repo = Repository(get_settings().database_path)
    repo.initialize()
    if reset:
        repo.reset()
    fo, bo, errors = load_demo_trades(repo, data_dir)
    if errors:
        raise RuntimeError("; ".join(errors))
    results = reconcile(fo, bo, load_approved_ssi(data_dir / "ssi_master.csv"))
    for result in results:
        if result.status == "BREAK":
            repo.upsert_exception(result, assess_risk(result))
    repo.audit(
        None,
        "DEMO_SEEDED",
        "SYSTEM",
        "seed_script",
        {"fo_count": len(fo), "bo_count": len(bo), "exceptions": sum(r.status == "BREAK" for r in results)},
    )
    print(f"Seeded {len(fo)} FO trades, {len(bo)} BO records and {sum(r.status == 'BREAK' for r in results)} exceptions.")


def _write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    seed()
