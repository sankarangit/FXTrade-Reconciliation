"""Whitelisted simulated corrections and deterministic re-reconciliation."""

from __future__ import annotations

import json
import uuid

from src.data_service import load_approved_ssi, load_demo_trades
from src.db import Repository
from src.models import CaseStatus, DecisionType, Trade
from src.reconciliation import reconcile

MUTATING_ACTIONS = {"CORRECT_BO_RATE", "CORRECT_BO_NOTIONAL", "CORRECT_BO_VALUE_DATE"}
NON_MUTATING_ACTIONS = {"HOLD_AND_VALIDATE_SSI", "CREATE_MISSING_DEMO_BOOKING", "CANCEL_DUPLICATE_DEMO_BOOKING"}
WHITELISTED_ACTIONS = MUTATING_ACTIONS | NON_MUTATING_ACTIONS


class ResolutionService:
    def __init__(self, repo: Repository):
        self.repo = repo

    def decide(
        self, exception_id: str, decision: DecisionType, user: str, comment: str = "", request_key: str | None = None
    ) -> dict[str, str]:
        if decision in {DecisionType.REJECT, DecisionType.INVESTIGATE_MORE} and not comment.strip():
            raise ValueError(f"A comment is required for {decision}.")
        case = self.repo.get_exception(exception_id)
        if not case or case["status"] != CaseStatus.PENDING_APPROVAL:
            raise ValueError("Case is not pending approval.")
        recommendation = self.repo.latest_recommendation(exception_id)
        recommendation_id = recommendation["recommendation_id"] if recommendation else None
        request_key = request_key or str(uuid.uuid4())
        if not self.repo.record_decision(exception_id, recommendation_id, decision, user, comment, request_key):
            return {"status": case["status"], "message": "Duplicate submission ignored."}
        if decision == DecisionType.REJECT:
            self.repo.transition(exception_id, CaseStatus.REJECTED, user, {"comment": comment})
            return {"status": CaseStatus.REJECTED, "message": "Recommendation rejected; no demo trade was changed."}
        if decision == DecisionType.INVESTIGATE_MORE:
            # The workflow starts the next round immediately after this return.
            self.repo.transition(exception_id, CaseStatus.INVESTIGATING, user, {"comment": comment})
            # Return to a state from which start_investigation can safely increment the version.
            with self.repo.connection() as con:
                con.execute("UPDATE exceptions SET status=? WHERE exception_id=?", (CaseStatus.NEEDS_INVESTIGATION, exception_id))
            return {"status": CaseStatus.NEEDS_INVESTIGATION, "message": "Human feedback recorded; run the next investigation round."}
        self.repo.transition(exception_id, CaseStatus.APPROVED, user, {"comment": comment})
        return self._execute(exception_id, recommendation)

    def _execute(self, exception_id: str, recommendation: dict | None) -> dict[str, str]:
        if not recommendation or recommendation["action_type"] not in WHITELISTED_ACTIONS:
            self.repo.transition(exception_id, CaseStatus.NEEDS_INVESTIGATION, "system", {"reason": "No whitelisted action"})
            return {"status": CaseStatus.NEEDS_INVESTIGATION, "message": "No eligible whitelisted action; returned for investigation."}
        action = recommendation["action_type"]
        case = self.repo.get_exception(exception_id)
        if action in NON_MUTATING_ACTIONS:
            self.repo.audit(
                exception_id,
                "SIMULATED_CONTROL_ACTION",
                "SYSTEM",
                "resolution_service",
                {"action_type": action, "note": "No trade economics changed."},
            )
            self.repo.transition(
                exception_id,
                CaseStatus.NEEDS_INVESTIGATION,
                "system",
                {"reason": "Control action requires additional operational evidence"},
            )
            return {
                "status": CaseStatus.NEEDS_INVESTIGATION,
                "message": "Control action recorded without changing trade data; operational validation is still required.",
            }
        _fo, bo, errors = load_demo_trades(self.repo)
        if errors:
            raise ValueError("; ".join(errors))
        bo_trade = next((item for item in bo if item.trade_id == case["trade_id"]), None)
        if bo_trade is None:
            self.repo.transition(exception_id, CaseStatus.NEEDS_INVESTIGATION, "system", {"reason": "BO trade missing"})
            return {"status": CaseStatus.NEEDS_INVESTIGATION, "message": "BO record is missing; no correction was applied."}
        before = bo_trade.model_dump(mode="json")
        changes = json.loads(recommendation["proposed_changes_json"])
        after = {**before, **changes}
        validated = Trade.model_validate(after)
        self.repo.save_override(exception_id, bo_trade.trade_id, bo_trade.source_system, before, validated.model_dump(mode="json"), action)
        updated_fo, updated_bo, _ = load_demo_trades(self.repo)
        result = next(item for item in reconcile(updated_fo, updated_bo, load_approved_ssi()) if item.trade_id == case["trade_id"])
        if result.status == "MATCHED":
            self.repo.audit(exception_id, "RECONCILIATION_PASSED", "SYSTEM", "reconciliation_engine", {"trade_id": case["trade_id"]})
            self.repo.transition(exception_id, CaseStatus.RESOLVED, "system")
            return {"status": CaseStatus.RESOLVED, "message": "Simulated correction applied and deterministic re-reconciliation passed."}
        self.repo.audit(
            exception_id,
            "RECONCILIATION_FAILED",
            "SYSTEM",
            "reconciliation_engine",
            {"breaks": [item.model_dump() for item in result.breaks]},
        )
        self.repo.transition(exception_id, CaseStatus.NEEDS_INVESTIGATION, "system")
        return {"status": CaseStatus.NEEDS_INVESTIGATION, "message": "Correction was simulated, but another break remains."}
