from src.data_service import load_approved_ssi, load_demo_trades
from src.db import Repository
from src.models import CaseStatus, DecisionType, Recommendation
from src.reconciliation import reconcile
from src.resolution import ResolutionService
from src.risk import assess_risk


def test_approved_rate_correction_reconciles_and_resolves(tmp_path):
    repo = Repository(tmp_path / "approval.db")
    repo.initialize()
    fo, bo, errors = load_demo_trades(repo)
    assert not errors
    break_result = next(
        result
        for result in reconcile(fo, bo, load_approved_ssi())
        if result.trade_id == "FX00001"
    )
    exception_id = repo.upsert_exception(break_result, assess_risk(break_result))
    repo.transition(exception_id, CaseStatus.INVESTIGATING, "system")
    recommendation_id = repo.save_recommendation(
        Recommendation(
            exception_id=exception_id,
            action_type="CORRECT_BO_RATE",
            proposed_changes={"rate": break_result.fo_trade.rate},
            rationale="Validated source and demo market evidence support the FO rate.",
            expected_result="Rate break resolves after deterministic re-reconciliation.",
        )
    )
    repo.transition(exception_id, CaseStatus.PENDING_APPROVAL, "system")

    outcome = ResolutionService(repo).decide(
        exception_id,
        DecisionType.APPROVE,
        "checker_user",
        "Approved for integration test",
        "approval-integration-key",
    )

    assert recommendation_id
    assert outcome["status"] == CaseStatus.RESOLVED
    assert repo.get_exception(exception_id)["status"] == CaseStatus.RESOLVED
    event_types = {event["event_type"] for event in repo.audit_events(exception_id)}
    assert {"HUMAN_APPROVED", "SIMULATED_RESOLUTION_EXECUTED", "RECONCILIATION_PASSED"} <= event_types

