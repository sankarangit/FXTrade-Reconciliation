import pytest

from src.db import Repository
from src.models import CaseStatus, DecisionType
from src.reconciliation import compare_trade_pair
from src.resolution import ResolutionService
from src.risk import assess_risk


def make_case(tmp_path, trade_factory):
    repo = Repository(tmp_path / "test.db")
    repo.initialize()
    result = compare_trade_pair(trade_factory(), trade_factory("BO", rate=1.1625))
    exception_id = repo.upsert_exception(result, assess_risk(result))
    return repo, exception_id


def test_allowed_and_invalid_state_transitions(tmp_path, trade_factory):
    repo, exception_id = make_case(tmp_path, trade_factory)
    repo.transition(exception_id, CaseStatus.INVESTIGATING, "system")
    with pytest.raises(ValueError, match="Invalid state transition"):
        repo.transition(exception_id, CaseStatus.RESOLVED, "system")


def test_reject_requires_comment(tmp_path, trade_factory):
    repo, exception_id = make_case(tmp_path, trade_factory)
    repo.transition(exception_id, CaseStatus.INVESTIGATING, "system")
    repo.transition(exception_id, CaseStatus.PENDING_APPROVAL, "system")
    with pytest.raises(ValueError, match="comment is required"):
        ResolutionService(repo).decide(exception_id, DecisionType.REJECT, "reviewer", "")


def test_decision_request_is_idempotent(tmp_path, trade_factory):
    repo, exception_id = make_case(tmp_path, trade_factory)
    repo.transition(exception_id, CaseStatus.INVESTIGATING, "system")
    repo.transition(exception_id, CaseStatus.PENDING_APPROVAL, "system")
    assert repo.record_decision(exception_id, None, "APPROVE", "reviewer", "", "same-key")
    assert not repo.record_decision(exception_id, None, "APPROVE", "reviewer", "", "same-key")
