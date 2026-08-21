"""SQLite repository with append-only audit events and controlled state changes."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.models import AgentFinding, CaseStatus, Recommendation, ReconciliationResult, RiskAssessment

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    CaseStatus.NEW: {CaseStatus.INVESTIGATING},
    CaseStatus.INVESTIGATING: {CaseStatus.PENDING_APPROVAL, CaseStatus.NEEDS_INVESTIGATION},
    CaseStatus.PENDING_APPROVAL: {CaseStatus.APPROVED, CaseStatus.REJECTED, CaseStatus.ESCALATED, CaseStatus.INVESTIGATING},
    CaseStatus.APPROVED: {CaseStatus.RESOLVED, CaseStatus.NEEDS_INVESTIGATION},
    CaseStatus.NEEDS_INVESTIGATION: {CaseStatus.INVESTIGATING},
    CaseStatus.REJECTED: {CaseStatus.INVESTIGATING},
    CaseStatus.ESCALATED: {CaseStatus.INVESTIGATING},
    CaseStatus.RESOLVED: set(),
}


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


class Repository:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connection() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS exceptions (
                    exception_id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    primary_type TEXT NOT NULL,
                    currency_pair TEXT,
                    notional REAL,
                    break_details_json TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    risk_score INTEGER NOT NULL,
                    risk_drivers_json TEXT NOT NULL,
                    confidence_score REAL NOT NULL DEFAULT 0,
                    confidence_components_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    investigation_version INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS agent_findings (
                    finding_id TEXT PRIMARY KEY,
                    exception_id TEXT NOT NULL,
                    investigation_version INTEGER NOT NULL,
                    agent_name TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    structured_output_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(exception_id) REFERENCES exceptions(exception_id)
                );
                CREATE TABLE IF NOT EXISTS rag_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exception_id TEXT NOT NULL,
                    investigation_version INTEGER NOT NULL,
                    chunk_id TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(exception_id) REFERENCES exceptions(exception_id)
                );
                CREATE TABLE IF NOT EXISTS recommendations (
                    recommendation_id TEXT PRIMARY KEY,
                    exception_id TEXT NOT NULL,
                    investigation_version INTEGER NOT NULL,
                    action_type TEXT NOT NULL,
                    proposed_changes_json TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    expected_result TEXT NOT NULL,
                    evidence_ids_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(exception_id) REFERENCES exceptions(exception_id)
                );
                CREATE TABLE IF NOT EXISTS human_decisions (
                    decision_id TEXT PRIMARY KEY,
                    exception_id TEXT NOT NULL,
                    recommendation_id TEXT,
                    decision TEXT NOT NULL,
                    decided_by TEXT NOT NULL,
                    comment TEXT NOT NULL,
                    decided_at TEXT NOT NULL,
                    request_key TEXT UNIQUE NOT NULL,
                    FOREIGN KEY(exception_id) REFERENCES exceptions(exception_id)
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    exception_id TEXT,
                    event_type TEXT NOT NULL,
                    actor_type TEXT NOT NULL,
                    actor_name TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_trade_overrides (
                    override_id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    source_system TEXT NOT NULL,
                    before_json TEXT,
                    after_json TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    exception_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_exceptions_status ON exceptions(status);
                CREATE INDEX IF NOT EXISTS idx_findings_exception ON agent_findings(exception_id, investigation_version);
                CREATE INDEX IF NOT EXISTS idx_audit_exception ON audit_events(exception_id, created_at);
                """
            )

    def upsert_exception(self, result: ReconciliationResult, risk: RiskAssessment) -> str:
        exception_id = f"EXC-{result.trade_id}"
        trade = result.fo_trade or result.bo_trade
        timestamp = now_iso()
        with self.connection() as con:
            existing = con.execute("SELECT exception_id FROM exceptions WHERE exception_id=?", (exception_id,)).fetchone()
            if existing:
                con.execute(
                    "UPDATE exceptions SET break_details_json=?, severity=?, risk_score=?, risk_drivers_json=?, updated_at=? WHERE exception_id=?",
                    (result.model_dump_json(), risk.severity, risk.score, json.dumps(risk.drivers), timestamp, exception_id),
                )
            else:
                con.execute(
                    """INSERT INTO exceptions
                    (exception_id, trade_id, primary_type, currency_pair, notional, break_details_json,
                     severity, risk_score, risk_drivers_json, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        exception_id,
                        result.trade_id,
                        result.primary_exception,
                        trade.currency_pair if trade else None,
                        trade.notional if trade else None,
                        result.model_dump_json(),
                        risk.severity,
                        risk.score,
                        json.dumps(risk.drivers),
                        CaseStatus.NEW,
                        timestamp,
                        timestamp,
                    ),
                )
                self._audit_with_connection(
                    con,
                    exception_id,
                    "EXCEPTION_CREATED",
                    "SYSTEM",
                    "reconciliation_engine",
                    {"primary_type": result.primary_exception, "risk_score": risk.score},
                )
        return exception_id

    def list_exceptions(self, **filters: str) -> list[dict[str, Any]]:
        sql = "SELECT * FROM exceptions WHERE 1=1"
        params: list[Any] = []
        mapping = {
            "status": "status",
            "severity": "severity",
            "primary_type": "primary_type",
            "currency_pair": "currency_pair",
            "trade_id": "trade_id",
        }
        for key, column in mapping.items():
            value = filters.get(key)
            if value and value != "All":
                sql += f" AND {column}=?"
                params.append(value)
        sql += " ORDER BY CASE severity WHEN 'CRITICAL' THEN 1 WHEN 'HIGH' THEN 2 WHEN 'MEDIUM' THEN 3 ELSE 4 END, created_at"
        with self.connection() as con:
            return [dict(row) for row in con.execute(sql, params).fetchall()]

    def get_exception(self, exception_id: str) -> dict[str, Any] | None:
        with self.connection() as con:
            row = con.execute("SELECT * FROM exceptions WHERE exception_id=?", (exception_id,)).fetchone()
            return dict(row) if row else None

    def transition(self, exception_id: str, new_status: CaseStatus | str, actor: str, details: dict[str, Any] | None = None) -> None:
        new_status = CaseStatus(new_status)
        with self.connection() as con:
            row = con.execute("SELECT status FROM exceptions WHERE exception_id=?", (exception_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown exception: {exception_id}")
            old_status = CaseStatus(row["status"])
            if new_status not in ALLOWED_TRANSITIONS[old_status]:
                raise ValueError(f"Invalid state transition: {old_status} -> {new_status}")
            con.execute("UPDATE exceptions SET status=?, updated_at=? WHERE exception_id=?", (new_status, now_iso(), exception_id))
            payload = {"from": old_status, "to": new_status, **(details or {})}
            self._audit_with_connection(con, exception_id, "STATUS_CHANGED", "HUMAN" if actor != "system" else "SYSTEM", actor, payload)

    def start_investigation(self, exception_id: str, feedback: str = "") -> int:
        with self.connection() as con:
            row = con.execute("SELECT status, investigation_version FROM exceptions WHERE exception_id=?", (exception_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown exception: {exception_id}")
            old_status = CaseStatus(row["status"])
            if CaseStatus.INVESTIGATING not in ALLOWED_TRANSITIONS[old_status]:
                raise ValueError(f"Cannot investigate a case in {old_status} state")
            version = int(row["investigation_version"]) + 1
            con.execute(
                "UPDATE exceptions SET status=?, investigation_version=?, updated_at=? WHERE exception_id=?",
                (CaseStatus.INVESTIGATING, version, now_iso(), exception_id),
            )
            self._audit_with_connection(
                con, exception_id, "INVESTIGATION_STARTED", "SYSTEM", "supervisor", {"version": version, "human_feedback": feedback}
            )
            return version

    def save_finding(self, finding: AgentFinding) -> None:
        with self.connection() as con:
            con.execute(
                "INSERT INTO agent_findings VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    finding.exception_id,
                    finding.investigation_version,
                    finding.agent_name,
                    finding.summary,
                    finding.model_dump_json(),
                    finding.created_at.isoformat(),
                ),
            )
            self._audit_with_connection(
                con,
                finding.exception_id,
                "AGENT_COMPLETED",
                "AGENT",
                finding.agent_name,
                {"version": finding.investigation_version, "evidence_ids": finding.evidence_ids},
            )

    def save_evidence(self, exception_id: str, version: int, chunks: list[dict[str, Any]]) -> None:
        with self.connection() as con:
            for chunk in chunks:
                con.execute(
                    "INSERT INTO rag_evidence (exception_id, investigation_version, chunk_id, evidence_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (exception_id, version, chunk["chunk_id"], json.dumps(chunk), now_iso()),
                )
            self._audit_with_connection(
                con,
                exception_id,
                "RAG_RETRIEVED",
                "SYSTEM",
                "rag_service",
                {"version": version, "chunk_ids": [c["chunk_id"] for c in chunks]},
            )

    def save_recommendation(self, recommendation: Recommendation) -> str:
        recommendation_id = str(uuid.uuid4())
        with self.connection() as con:
            con.execute(
                """INSERT INTO recommendations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    recommendation_id,
                    recommendation.exception_id,
                    recommendation.investigation_version,
                    recommendation.action_type,
                    json.dumps(recommendation.proposed_changes),
                    recommendation.rationale,
                    recommendation.expected_result,
                    json.dumps(recommendation.evidence_ids),
                    "PENDING",
                    now_iso(),
                ),
            )
            self._audit_with_connection(
                con,
                recommendation.exception_id,
                "RECOMMENDATION_CREATED",
                "AGENT",
                "resolution_agent",
                {"recommendation_id": recommendation_id, "action_type": recommendation.action_type},
            )
        return recommendation_id

    def complete_investigation(self, exception_id: str, confidence_score: float, components: dict[str, float]) -> None:
        with self.connection() as con:
            row = con.execute("SELECT status FROM exceptions WHERE exception_id=?", (exception_id,)).fetchone()
            if not row or row["status"] != CaseStatus.INVESTIGATING:
                raise ValueError("Investigation is not active")
            con.execute(
                "UPDATE exceptions SET status=?, confidence_score=?, confidence_components_json=?, updated_at=? WHERE exception_id=?",
                (CaseStatus.PENDING_APPROVAL, confidence_score, json.dumps(components), now_iso(), exception_id),
            )
            self._audit_with_connection(
                con, exception_id, "INVESTIGATION_COMPLETED", "SYSTEM", "supervisor", {"confidence_score": confidence_score}
            )

    def record_decision(
        self, exception_id: str, recommendation_id: str | None, decision: str, decided_by: str, comment: str, request_key: str
    ) -> bool:
        with self.connection() as con:
            try:
                con.execute(
                    "INSERT INTO human_decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(uuid.uuid4()), exception_id, recommendation_id, decision, decided_by, comment, now_iso(), request_key),
                )
            except sqlite3.IntegrityError:
                return False
            event = {"APPROVE": "HUMAN_APPROVED", "REJECT": "HUMAN_REJECTED", "INVESTIGATE_MORE": "REINVESTIGATION_REQUESTED"}[decision]
            self._audit_with_connection(
                con, exception_id, event, "HUMAN", decided_by, {"comment": comment, "recommendation_id": recommendation_id}
            )
            return True

    def latest_recommendation(self, exception_id: str) -> dict[str, Any] | None:
        with self.connection() as con:
            row = con.execute(
                "SELECT * FROM recommendations WHERE exception_id=? ORDER BY investigation_version DESC, created_at DESC LIMIT 1",
                (exception_id,),
            ).fetchone()
            return dict(row) if row else None

    def findings(self, exception_id: str, version: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM agent_findings WHERE exception_id=?"
        params: list[Any] = [exception_id]
        if version is not None:
            sql += " AND investigation_version=?"
            params.append(version)
        sql += " ORDER BY investigation_version DESC, created_at"
        with self.connection() as con:
            return [dict(row) for row in con.execute(sql, params).fetchall()]

    def evidence(self, exception_id: str, version: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM rag_evidence WHERE exception_id=?"
        params: list[Any] = [exception_id]
        if version is not None:
            sql += " AND investigation_version=?"
            params.append(version)
        with self.connection() as con:
            rows = con.execute(sql + " ORDER BY investigation_version DESC, id", params).fetchall()
            return [{**dict(row), **json.loads(row["evidence_json"])} for row in rows]

    def audit_events(self, exception_id: str | None = None) -> list[dict[str, Any]]:
        with self.connection() as con:
            if exception_id:
                rows = con.execute("SELECT * FROM audit_events WHERE exception_id=? ORDER BY created_at", (exception_id,)).fetchall()
            else:
                rows = con.execute("SELECT * FROM audit_events ORDER BY created_at DESC LIMIT 500").fetchall()
            return [dict(row) for row in rows]

    def save_override(
        self, exception_id: str, trade_id: str, source: str, before: dict[str, Any] | None, after: dict[str, Any], action_type: str
    ) -> None:
        with self.connection() as con:
            con.execute(
                "INSERT INTO demo_trade_overrides VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    trade_id,
                    source,
                    json.dumps(before, default=str),
                    json.dumps(after, default=str),
                    action_type,
                    exception_id,
                    now_iso(),
                ),
            )
            self._audit_with_connection(
                con,
                exception_id,
                "SIMULATED_RESOLUTION_EXECUTED",
                "SYSTEM",
                "resolution_service",
                {"action_type": action_type, "before": before, "after": after},
            )

    def latest_override(self, trade_id: str, source: str) -> dict[str, Any] | None:
        with self.connection() as con:
            row = con.execute(
                "SELECT after_json FROM demo_trade_overrides WHERE trade_id=? AND source_system=? ORDER BY created_at DESC LIMIT 1",
                (trade_id, source),
            ).fetchone()
            return json.loads(row["after_json"]) if row else None

    def counts(self) -> dict[str, int]:
        with self.connection() as con:
            rows = con.execute("SELECT status, COUNT(*) count FROM exceptions GROUP BY status").fetchall()
            result = {row["status"]: row["count"] for row in rows}
            result["total"] = sum(result.values())
            return result

    def reset(self) -> None:
        with self.connection() as con:
            for table in (
                "rag_evidence",
                "agent_findings",
                "human_decisions",
                "recommendations",
                "audit_events",
                "demo_trade_overrides",
                "exceptions",
            ):
                con.execute(f"DELETE FROM {table}")

    def audit(self, exception_id: str | None, event_type: str, actor_type: str, actor_name: str, details: dict[str, Any]) -> None:
        with self.connection() as con:
            self._audit_with_connection(con, exception_id, event_type, actor_type, actor_name, details)

    @staticmethod
    def _audit_with_connection(
        con: sqlite3.Connection, exception_id: str | None, event_type: str, actor_type: str, actor_name: str, details: dict[str, Any]
    ) -> None:
        con.execute(
            "INSERT INTO audit_events VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), exception_id, event_type, actor_type, actor_name, json.dumps(details, default=str), now_iso()),
        )
