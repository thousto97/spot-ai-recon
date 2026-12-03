"""
Unit tests for InvestigationResult persistence — Phase 3.

Verifies that all Phase 3 fields are correctly stored and retrieved:
  - model_id
  - prompt_version
  - is_mock
  - investigated_at
  - run_id, provider, root_cause, confidence, etc.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

# Import all models to register with SQLModel.metadata
from backend.models import (  # noqa: F401
    IngestionSummary,
    InvestigationResult,
    Match,
    ReconciliationException,
    ReconciliationRun,
    Transaction,
)
from backend.models.enums import (
    ExceptionStatus,
    ExceptionType,
    Materiality,
    RootCause,
    RunStatus,
)


@pytest.fixture
def db_session():
    """In-memory SQLite session for persistence tests."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _make_run(session: Session) -> ReconciliationRun:
    run = ReconciliationRun(
        id=str(uuid.uuid4()),
        period="2026-11",
        status=RunStatus.COMPLETE,
        total_transactions=10,
        matched_count=8,
        unresolved_count=2,
        reconciliation_pct=80.0,
    )
    session.add(run)
    session.flush()
    return run


def _make_exception(session: Session, run_id: str) -> ReconciliationException:
    exc = ReconciliationException(
        id=str(uuid.uuid4()),
        run_id=run_id,
        preliminary_type=ExceptionType.DUPLICATE,
        total_exposure=1500.00,
        materiality=Materiality.LOW,
        status=ExceptionStatus.NEW,
    )
    session.add(exc)
    session.flush()
    return exc


def _make_investigation_result(exception_id: str, run_id: str) -> InvestigationResult:
    return InvestigationResult(
        id=str(uuid.uuid4()),
        exception_id=exception_id,
        run_id=run_id,
        provider="mock",
        model_id="mock",
        prompt_version="spot-investigation-v1",
        root_cause=RootCause.DUPLICATE,
        confidence=0.92,
        summary="Duplicate transaction detected.",
        explanation="Both entries share amount and reference.",
        recommended_action="Void the duplicate.",
        proposed_accounting_treatment=None,
        evidence_ids_used=json.dumps(["txn-001", "txn-002"]),
        insufficient_evidence=False,
        requires_human_review=False,
        math_validated=True,
        math_validation_notes="Peer amount matches exposure.",
        is_mock=True,
        raw_response_meta=json.dumps({"provider": "mock", "model_id": "mock", "usage": {}}),
        investigated_at=datetime(2026, 11, 15, 10, 30, 0),
    )


class TestInvestigationResultPersistence:
    def test_model_id_stored_and_retrieved(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved is not None
        assert retrieved.model_id == "mock"

    def test_prompt_version_stored_and_retrieved(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.prompt_version == "spot-investigation-v1"

    def test_is_mock_stored_and_retrieved(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.is_mock is True

    def test_investigated_at_stored_and_retrieved(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.investigated_at == datetime(2026, 11, 15, 10, 30, 0)

    def test_root_cause_stored_as_enum(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.root_cause == RootCause.DUPLICATE

    def test_evidence_ids_used_serialized_as_json(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        ids = json.loads(retrieved.evidence_ids_used)
        assert ids == ["txn-001", "txn-002"]

    def test_provider_stored(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.provider == "mock"

    def test_confidence_stored(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert abs(retrieved.confidence - 0.92) < 1e-9

    def test_math_validated_stored(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.math_validated is True

    def test_query_by_exception_id(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        db_session.add(inv)
        db_session.commit()

        found = db_session.exec(
            select(InvestigationResult).where(InvestigationResult.exception_id == exc.id)
        ).first()
        assert found is not None
        assert found.id == inv.id

    def test_proposed_accounting_treatment_nullable(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        inv.proposed_accounting_treatment = None
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.proposed_accounting_treatment is None

    def test_proposed_accounting_treatment_stored_when_set(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        inv = _make_investigation_result(exc.id, run.id)
        inv.proposed_accounting_treatment = "Dr Cash / Cr AR $1500"
        db_session.add(inv)
        db_session.commit()

        retrieved = db_session.get(InvestigationResult, inv.id)
        assert retrieved.proposed_accounting_treatment == "Dr Cash / Cr AR $1500"
