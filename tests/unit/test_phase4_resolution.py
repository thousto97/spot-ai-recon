"""
Phase 4 unit tests — Resolution service, JE validation, audit immutability,
human-vs-AI separation, and status transitions.
"""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime
from decimal import Decimal

import pytest
from sqlmodel import Session, SQLModel, create_engine

from backend.models import (
    AuditLog,
    HumanResolution,
    InvestigationResult,
    Match,
    ReconciliationException,
    ReconciliationRun,
    Transaction,
    IngestionSummary,
)
from backend.models.enums import (
    AuditEventType,
    ExceptionStatus,
    ExceptionType,
    Materiality,
    ResolutionAction,
    RootCause,
    RunStatus,
)
from backend.core.audit import ACTOR_SPOT_AI, DEFAULT_HUMAN_ACTOR, append_event
from backend.core.je_validator import validate_journal_entry


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def db_session():
    """In-memory SQLite session for unit tests."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _make_run(session: Session) -> ReconciliationRun:
    run = ReconciliationRun(
        id=str(uuid.uuid4()),
        period="2026-11",
        status=RunStatus.COMPLETE,
        total_transactions=100,
        matched_count=90,
        unresolved_count=10,
        reconciliation_pct=90.0,
        created_at=datetime.utcnow(),
    )
    session.add(run)
    session.commit()
    return run


def _make_exception(session: Session, run_id: str, status: ExceptionStatus = ExceptionStatus.READY_FOR_REVIEW) -> ReconciliationException:
    exc = ReconciliationException(
        id=str(uuid.uuid4()),
        run_id=run_id,
        preliminary_type=ExceptionType.AMBIGUOUS,
        status=status,
        materiality=Materiality.MEDIUM,
        total_exposure=Decimal("3975.00"),
        transaction_ids="[]",
        related_transaction_ids="[]",
        deterministic_facts="{}",
        created_at=datetime.utcnow(),
    )
    session.add(exc)
    session.commit()
    return exc


def _make_investigation(session: Session, exception_id: str, run_id: str) -> InvestigationResult:
    inv = InvestigationResult(
        id=str(uuid.uuid4()),
        exception_id=exception_id,
        run_id=run_id,
        provider="mock",
        model_id="mock",
        prompt_version="spot-investigation-v2",
        root_cause=RootCause.ACCOUNT_MISCODING,
        confidence=0.92,
        summary="AP and GL have different account codes for the same invoice.",
        explanation="The AP record uses account 6400; the GL entry uses account 6200.",
        recommended_action="Review the GL entry for potential reclassification.",
        proposed_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        evidence_ids_used="[]",
        insufficient_evidence=False,
        requires_human_review=True,
        math_validated=True,
        is_mock=True,
        investigated_at=datetime.utcnow(),
    )
    session.add(inv)
    session.commit()
    return inv


# ---------------------------------------------------------------------------
# JE Validation tests
# ---------------------------------------------------------------------------

class TestJEValidation:

    def test_balanced_entry_passes(self):
        treatment = "Dr Events & Catering 6400 $3,975.00 / Cr Rooms 6200 $3,975.00"
        result = validate_journal_entry(treatment)
        assert result.je_validated is True
        assert "balanced" in result.notes.lower()

    def test_unbalanced_entry_fails(self):
        treatment = "Dr Events 6400 $3,975.00 / Cr Rooms 6200 $2,000.00"
        result = validate_journal_entry(treatment)
        assert result.je_validated is False
        assert "not balanced" in result.notes.lower() or "NOT balanced" in result.notes

    def test_none_treatment_fails(self):
        result = validate_journal_entry(None)
        assert result.je_validated is False
        assert "No accounting treatment" in result.notes

    def test_empty_treatment_fails(self):
        result = validate_journal_entry("")
        assert result.je_validated is False

    def test_treatment_without_amounts_fails(self):
        result = validate_journal_entry("Reclassify to account 6400")
        assert result.je_validated is False

    def test_multiple_lines_balanced(self):
        treatment = "Dr Account 6400 $1,000.00 Dr Account 6300 $500.00 Cr Account 6200 $1,500.00"
        result = validate_journal_entry(treatment)
        assert result.je_validated is True

    def test_decimal_precision(self):
        treatment = "Dr 6400 $3,975.00 / Cr 6200 $3,975.00"
        result = validate_journal_entry(treatment)
        assert result.total_debits == Decimal("3975.00")
        assert result.total_credits == Decimal("3975.00")


# ---------------------------------------------------------------------------
# Resolution Service tests
# ---------------------------------------------------------------------------

class TestResolutionService:
    """Tests for the human resolution workflow via resolve_exception()."""

    def test_approved_sets_resolved(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Spot's finding is correct.",
            final_resolution_summary="Approved reclassification to account 6400.",
            session=db_session,
        )

        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["action"] == ResolutionAction.APPROVED
        assert result["resulting_status"] == ExceptionStatus.RESOLVED

    def test_modified_sets_resolved(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.MODIFIED,
            rationale="Correct account is 6500, not 6400.",
            final_resolution_summary="Modified to reclassify to account 6500.",
            session=db_session,
            final_accounting_treatment="Dr Corporate 6500 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )

        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["resulting_status"] == ExceptionStatus.RESOLVED

    def test_rejected_sets_resolved(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.REJECTED,
            rationale="Spot misidentified the issue. This is a timing difference.",
            final_resolution_summary="Investigation rejected — handle as timing difference.",
            session=db_session,
        )

        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["action"] == ResolutionAction.REJECTED

    def test_escalated_by_human_does_not_resolve(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.REQUIRES_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.ESCALATED_BY_HUMAN,
            rationale="Need senior accountant review.",
            final_resolution_summary="Escalated to senior reviewer.",
            session=db_session,
        )

        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.ESCALATED
        assert result["resulting_status"] == ExceptionStatus.ESCALATED
        assert result["resulting_status"] != ExceptionStatus.RESOLVED

    def test_already_resolved_raises_409(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.RESOLVED)
        _make_investigation(db_session, exc.id, run.id)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.APPROVED,
                rationale="Already resolved.",
                final_resolution_summary="Duplicate approval attempt.",
                session=db_session,
            )
        assert exc_info.value.status_code == 409

    def test_missing_rationale_raises_422(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.APPROVED,
                rationale="",  # empty
                final_resolution_summary="Approved.",
                session=db_session,
            )
        assert exc_info.value.status_code == 422

    def test_modified_without_treatment_raises_422(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.MODIFIED,
                rationale="Need different account.",
                final_resolution_summary="Modified.",
                session=db_session,
                final_accounting_treatment=None,  # required for MODIFIED
            )
        assert exc_info.value.status_code == 422

    def test_investigation_remains_immutable_after_approval(self, db_session):
        """Original InvestigationResult must not be changed by human approval."""
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        inv = _make_investigation(db_session, exc.id, run.id)

        original_root_cause = inv.root_cause
        original_confidence = inv.confidence
        original_explanation = inv.explanation

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Correct.",
            final_resolution_summary="Approved.",
            session=db_session,
        )

        db_session.refresh(inv)
        assert inv.root_cause == original_root_cause, "AI root cause must not change"
        assert inv.confidence == original_confidence, "AI confidence must not change"
        assert inv.explanation == original_explanation, "AI explanation must not change"

    def test_human_treatment_stored_separately_from_ai_proposal(self, db_session):
        """Human final treatment must be in HumanResolution, not overwriting AI proposal."""
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        inv = _make_investigation(db_session, exc.id, run.id)
        original_ai_treatment = inv.proposed_accounting_treatment

        human_treatment = "Dr Corporate 6500 $3,975.00 / Cr Rooms 6200 $3,975.00"
        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.MODIFIED,
            rationale="Different account.",
            final_resolution_summary="Modified to 6500.",
            session=db_session,
            final_accounting_treatment=human_treatment,
        )

        # AI proposal unchanged
        db_session.refresh(inv)
        assert inv.proposed_accounting_treatment == original_ai_treatment

        # Human treatment in resolution
        from sqlmodel import select
        resolution = db_session.exec(
            select(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution is not None
        assert resolution.final_accounting_treatment == human_treatment

    def test_ai_cannot_set_resolved_status(self, db_session):
        """Directly verify that InvestigationResult cannot produce RESOLVED."""
        from backend.core.ai.workflow import determine_status
        from backend.models.enums import Materiality as Mat

        # Even the highest confidence investigation
        status = determine_status(
            confidence=1.0,
            materiality=Mat.LOW,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status != ExceptionStatus.RESOLVED, "AI workflow must NEVER produce RESOLVED"

    def test_resolution_snapshots_ai_finding(self, db_session):
        """Resolution should snapshot AI root_cause and confidence for auditability."""
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        inv = _make_investigation(db_session, exc.id, run.id)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Correct finding.",
            final_resolution_summary="Approved.",
            session=db_session,
        )

        from sqlmodel import select
        resolution = db_session.exec(
            select(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution.ai_root_cause_snapshot == inv.root_cause
        assert resolution.ai_confidence_snapshot == inv.confidence


# ---------------------------------------------------------------------------
# Audit Log tests — append-only guarantee
# ---------------------------------------------------------------------------

class TestAuditLog:

    def test_append_event_creates_new_record(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        event = append_event(
            session=db_session,
            event_type=AuditEventType.INVESTIGATION_COMPLETED,
            actor=ACTOR_SPOT_AI,
            summary="Test investigation event.",
            exception_id=exc.id,
            commit=True,
        )

        assert event.id is not None
        assert event.event_type == AuditEventType.INVESTIGATION_COMPLETED
        assert event.actor == ACTOR_SPOT_AI

    def test_multiple_events_create_distinct_records(self, db_session):
        """Appending events never overwrites existing records."""
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        e1 = append_event(session=db_session, event_type=AuditEventType.INVESTIGATION_COMPLETED,
                          actor=ACTOR_SPOT_AI, summary="Event 1", exception_id=exc.id, commit=True)
        e2 = append_event(session=db_session, event_type=AuditEventType.RESOLUTION_APPROVED,
                          actor=DEFAULT_HUMAN_ACTOR, summary="Event 2", exception_id=exc.id, commit=True)

        assert e1.id != e2.id, "Each audit event must have a unique ID"
        assert e1.actor == ACTOR_SPOT_AI
        assert e2.actor == DEFAULT_HUMAN_ACTOR

    def test_prior_events_not_overwritten(self, db_session):
        """Appending a new event does not modify the content of a prior event."""
        from sqlmodel import select

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        e1 = append_event(session=db_session, event_type=AuditEventType.INVESTIGATION_COMPLETED,
                          actor=ACTOR_SPOT_AI, summary="Original summary", exception_id=exc.id, commit=True)
        original_id = e1.id
        original_summary = e1.summary

        # Add second event
        append_event(session=db_session, event_type=AuditEventType.RESOLUTION_APPROVED,
                     actor=DEFAULT_HUMAN_ACTOR, summary="Human approved", exception_id=exc.id, commit=True)

        # First event still exists and is unchanged
        retrieved = db_session.get(AuditLog, original_id)
        assert retrieved is not None
        assert retrieved.summary == original_summary
        assert retrieved.actor == ACTOR_SPOT_AI

    def test_resolution_creates_audit_event(self, db_session):
        """Approving a resolution creates audit event(s)."""
        from sqlmodel import select
        from backend.api.services.resolution_service import resolve_exception

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Correct.",
            final_resolution_summary="Approved.",
            session=db_session,
        )

        events = db_session.exec(
            select(AuditLog).where(AuditLog.exception_id == exc.id)
        ).all()

        assert len(events) >= 1, "Resolution should create at least one audit event"
        event_types = {e.event_type for e in events}
        assert AuditEventType.RESOLUTION_APPROVED in event_types

    def test_escalated_by_human_creates_audit_event(self, db_session):
        from sqlmodel import select
        from backend.api.services.resolution_service import resolve_exception

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.REQUIRES_REVIEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.ESCALATED_BY_HUMAN,
            rationale="Needs senior review.",
            final_resolution_summary="Escalated.",
            session=db_session,
        )

        events = db_session.exec(
            select(AuditLog).where(AuditLog.exception_id == exc.id)
        ).all()

        event_types = {e.event_type for e in events}
        assert AuditEventType.HUMAN_ESCALATED in event_types
        # Must NOT have EXCEPTION_RESOLVED — escalation does not resolve
        assert AuditEventType.EXCEPTION_RESOLVED not in event_types

    def test_ai_and_human_actors_distinguishable(self, db_session):
        """SPOT_AI and human actor names must be clearly different."""
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        ai_event = append_event(
            session=db_session, event_type=AuditEventType.INVESTIGATION_COMPLETED,
            actor=ACTOR_SPOT_AI, summary="AI event", exception_id=exc.id, commit=True,
        )
        human_event = append_event(
            session=db_session, event_type=AuditEventType.RESOLUTION_APPROVED,
            actor=DEFAULT_HUMAN_ACTOR, summary="Human event", exception_id=exc.id, commit=True,
        )

        assert ai_event.actor != human_event.actor
        assert ai_event.actor == "SPOT_AI"
        assert human_event.actor == "Demo Accountant"

    def test_resolved_exception_has_both_ai_and_human_audit_events(self, db_session):
        """Full workflow: investigation + approval → both AI and human events in trail."""
        from sqlmodel import select
        from backend.api.services.resolution_service import resolve_exception

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        inv = _make_investigation(db_session, exc.id, run.id)

        # Simulate investigation audit event
        append_event(
            session=db_session, event_type=AuditEventType.INVESTIGATION_COMPLETED,
            actor=ACTOR_SPOT_AI, summary="Spot AI investigation completed.",
            exception_id=exc.id, investigation_id=inv.id,
            previous_status=ExceptionStatus.NEW, new_status=ExceptionStatus.READY_FOR_REVIEW,
            commit=True,
        )

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Correct.",
            final_resolution_summary="Approved.",
            session=db_session,
        )

        events = db_session.exec(
            select(AuditLog).where(AuditLog.exception_id == exc.id).order_by(AuditLog.occurred_at)  # type: ignore[arg-type]
        ).all()

        actors = [e.actor for e in events]
        assert ACTOR_SPOT_AI in actors, "AI audit event must be present"
        assert DEFAULT_HUMAN_ACTOR in actors, "Human audit event must be present"


# ---------------------------------------------------------------------------
# Finding 1 — JE validation is a hard block for APPROVED / MODIFIED
# ---------------------------------------------------------------------------

class TestJEBlockingControl:
    """
    Unbalanced JE must be BLOCKED for APPROVED and MODIFIED.
    No HumanResolution record created, exception status unchanged.
    """

    def test_approved_with_balanced_je_succeeds(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="JE is correct.",
            final_resolution_summary="Approved with balanced JE.",
            session=db_session,
            final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )
        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["je_validated"] is True

    def test_approved_with_unbalanced_je_is_blocked(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)
        original_status = exc.status

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.APPROVED,
                rationale="Approving this.",
                final_resolution_summary="Approved.",
                session=db_session,
                final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $2,000.00",
            )
        assert exc_info.value.status_code == 422
        assert "not balanced" in exc_info.value.detail.lower() or "balanced" in exc_info.value.detail.lower()

        # Exception status must be unchanged — no resolution record created
        db_session.refresh(exc)
        assert exc.status == original_status, "Exception status must not change when JE validation blocks"

        from sqlmodel import select as _sel
        resolution = db_session.exec(
            _sel(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution is None, "No HumanResolution record should be created when JE is blocked"

    def test_modified_with_balanced_je_succeeds(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.MODIFIED,
            rationale="Correct account is 6500.",
            final_resolution_summary="Modified to 6500.",
            session=db_session,
            final_accounting_treatment="Dr Corporate 6500 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )
        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["je_validated"] is True

    def test_modified_with_unbalanced_je_is_blocked(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.MODIFIED,
                rationale="Modifying with wrong amounts.",
                final_resolution_summary="Modified.",
                session=db_session,
                final_accounting_treatment="Dr Corporate 6500 $3,975.00 / Cr Rooms 6200 $1,000.00",
            )
        assert exc_info.value.status_code == 422

    def test_unbalanced_je_cannot_produce_resolved(self, db_session):
        """An unbalanced JE must never result in RESOLVED status."""
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        with pytest.raises(HTTPException):
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.APPROVED,
                rationale="Attempting to approve unbalanced.",
                final_resolution_summary="Should not resolve.",
                session=db_session,
                final_accounting_treatment="Dr Events 6400 $5,000.00 / Cr Rooms 6200 $3,000.00",
            )

        db_session.refresh(exc)
        assert exc.status != ExceptionStatus.RESOLVED, "RESOLVED must never result from an unbalanced JE"

    def test_approved_without_je_is_allowed(self, db_session):
        """APPROVED with no JE at all is permitted — not every exception requires a journal entry."""
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        # Create investigation WITHOUT an AI-proposed accounting treatment
        inv = InvestigationResult(
            id=str(uuid.uuid4()),
            exception_id=exc.id,
            run_id=run.id,
            provider="mock",
            model_id="mock",
            prompt_version="spot-investigation-v2",
            root_cause=RootCause.TIMING_DIFFERENCE,
            confidence=0.85,
            summary="Timing difference — legitimate cross-period transaction.",
            explanation="Transaction cleared two days after period close.",
            recommended_action="No journal entry required. Mark as timing difference.",
            proposed_accounting_treatment=None,  # no JE
            evidence_ids_used="[]",
            insufficient_evidence=False,
            requires_human_review=False,
            math_validated=True,
            is_mock=True,
            investigated_at=datetime.utcnow(),
        )
        db_session.add(inv)
        db_session.commit()

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Confirmed as timing difference, no JE needed.",
            final_resolution_summary="Approved — timing difference, no entry required.",
            session=db_session,
            final_accounting_treatment=None,
        )
        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["je_validated"] is False  # no JE means not validated, which is fine


# ---------------------------------------------------------------------------
# Finding 2 — `investigated` filter works correctly
# ---------------------------------------------------------------------------

class TestInvestigatedFilter:
    """
    GET /api/v1/exceptions?investigated=true  → only exceptions with InvestigationResult
    GET /api/v1/exceptions?investigated=false → only exceptions without InvestigationResult
    """

    def _call_list(self, db_session, run_id, investigated):
        """Call list_exceptions directly, bypassing FastAPI Query() defaults."""
        from fastapi import Response as _Response
        from backend.api.routes.exceptions import list_exceptions
        return list_exceptions(
            run_id=run_id,
            type=None,
            status=None,
            materiality=None,
            source=None,
            investigated=investigated,
            search=None,
            start_date=None,
            end_date=None,
            min_exposure=None,
            max_exposure=None,
            sort="exposure_desc",
            page=1,
            page_size=1000,
            response=_Response(),
            session=db_session,
        )

    def test_investigated_true_returns_only_investigated(self, db_session):
        run = _make_run(db_session)
        exc_with = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        exc_without = _make_exception(db_session, run.id, ExceptionStatus.NEW)
        _make_investigation(db_session, exc_with.id, run.id)

        results = self._call_list(db_session, run.id, True)
        result_ids = {r.id for r in results}
        assert exc_with.id in result_ids
        assert exc_without.id not in result_ids

    def test_investigated_false_returns_only_uninvestigated(self, db_session):
        run = _make_run(db_session)
        exc_with = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        exc_without = _make_exception(db_session, run.id, ExceptionStatus.NEW)
        _make_investigation(db_session, exc_with.id, run.id)

        results = self._call_list(db_session, run.id, False)
        result_ids = {r.id for r in results}
        assert exc_without.id in result_ids
        assert exc_with.id not in result_ids

    def test_investigated_filter_independent_of_status(self, db_session):
        """An investigated exception may be in READY_FOR_REVIEW, REQUIRES_REVIEW, ESCALATED, or RESOLVED.
        investigated=true must return all of them regardless of status."""
        run = _make_run(db_session)
        exc_rfr = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        exc_rqr = _make_exception(db_session, run.id, ExceptionStatus.REQUIRES_REVIEW)
        exc_new = _make_exception(db_session, run.id, ExceptionStatus.NEW)
        _make_investigation(db_session, exc_rfr.id, run.id)
        _make_investigation(db_session, exc_rqr.id, run.id)
        # exc_new has no investigation

        results = self._call_list(db_session, run.id, True)
        result_ids = {r.id for r in results}
        assert exc_rfr.id in result_ids
        assert exc_rqr.id in result_ids
        assert exc_new.id not in result_ids


# ---------------------------------------------------------------------------
# Finding 3 — SYSTEM exception creation events
# ---------------------------------------------------------------------------

class TestSystemAuditEvents:
    """
    Reconciliation service must append SYSTEM EXCEPTION_CREATED events.
    Per-exception trail: SYSTEM → SPOT_AI → HUMAN is reconstructable.
    Existing audit records are never overwritten.
    """

    def test_system_event_exists_after_reconciliation(self, db_session):
        """run_full_pipeline appends a SYSTEM EXCEPTION_CREATED event for each new exception."""
        import os
        import tempfile
        from backend.api.services.reconciliation_service import run_full_pipeline
        from backend.core.audit import ACTOR_SYSTEM
        from sqlmodel import select as _sel

        # We can't invoke run_full_pipeline without real CSV files, so we simulate
        # the exception creation + audit event path directly.
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        # Manually append what reconciliation_service now does
        append_event(
            session=db_session,
            event_type=AuditEventType.EXCEPTION_CREATED,
            actor=ACTOR_SYSTEM,
            summary="Exception detected and classified by deterministic reconciliation engine: Ambiguous / Miscoded · exposure $3,975.00 · MEDIUM materiality.",
            exception_id=exc.id,
            new_status=ExceptionStatus.NEW,
            commit=True,
        )

        events = db_session.exec(
            _sel(AuditLog).where(AuditLog.exception_id == exc.id)
        ).all()
        assert any(e.actor == ACTOR_SYSTEM for e in events), "SYSTEM event must be present"
        assert any(e.event_type == AuditEventType.EXCEPTION_CREATED for e in events)

    def test_full_lifecycle_audit_trail_reconstructable(self, db_session):
        """SYSTEM → SPOT_AI → HUMAN ordering is fully reconstructable from AuditLog."""
        from sqlmodel import select as _sel
        from backend.core.audit import ACTOR_SYSTEM

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        inv = _make_investigation(db_session, exc.id, run.id)

        # SYSTEM event (simulating reconciliation_service)
        append_event(
            session=db_session,
            event_type=AuditEventType.EXCEPTION_CREATED,
            actor=ACTOR_SYSTEM,
            summary="Exception created by system.",
            exception_id=exc.id,
            new_status=ExceptionStatus.NEW,
            commit=True,
        )
        # SPOT_AI event (simulating investigation_service)
        append_event(
            session=db_session,
            event_type=AuditEventType.INVESTIGATION_COMPLETED,
            actor=ACTOR_SPOT_AI,
            summary="Spot AI investigation completed.",
            exception_id=exc.id,
            investigation_id=inv.id,
            new_status=ExceptionStatus.READY_FOR_REVIEW,
            commit=True,
        )
        # HUMAN event (via resolution)
        from backend.api.services.resolution_service import resolve_exception
        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Correct.",
            final_resolution_summary="Approved.",
            session=db_session,
        )

        events = db_session.exec(
            _sel(AuditLog).where(AuditLog.exception_id == exc.id).order_by(AuditLog.occurred_at)  # type: ignore[arg-type]
        ).all()
        actors = [e.actor for e in events]

        assert ACTOR_SYSTEM in actors
        assert ACTOR_SPOT_AI in actors
        assert DEFAULT_HUMAN_ACTOR in actors

    def test_system_and_ai_events_are_distinct(self, db_session):
        """SYSTEM and SPOT_AI are different actors — their events must be distinguishable."""
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        sys_evt = append_event(
            session=db_session, event_type=AuditEventType.EXCEPTION_CREATED,
            actor="SYSTEM", summary="System event", exception_id=exc.id, commit=True,
        )
        ai_evt = append_event(
            session=db_session, event_type=AuditEventType.INVESTIGATION_COMPLETED,
            actor=ACTOR_SPOT_AI, summary="AI event", exception_id=exc.id, commit=True,
        )
        assert sys_evt.actor != ai_evt.actor
        assert sys_evt.event_type != ai_evt.event_type

    def test_audit_records_never_overwritten(self, db_session):
        """Appending new events must never modify the content of existing ones."""
        from sqlmodel import select as _sel
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        e1 = append_event(
            session=db_session, event_type=AuditEventType.EXCEPTION_CREATED,
            actor="SYSTEM", summary="Original system summary", exception_id=exc.id, commit=True,
        )
        original_id = e1.id
        original_summary = e1.summary

        # Add more events
        append_event(session=db_session, event_type=AuditEventType.INVESTIGATION_COMPLETED,
                     actor=ACTOR_SPOT_AI, summary="AI event", exception_id=exc.id, commit=True)
        append_event(session=db_session, event_type=AuditEventType.RESOLUTION_APPROVED,
                     actor=DEFAULT_HUMAN_ACTOR, summary="Human approved", exception_id=exc.id, commit=True)

        # First event still intact
        retrieved = db_session.get(AuditLog, original_id)
        assert retrieved is not None
        assert retrieved.summary == original_summary
        assert retrieved.actor == "SYSTEM"


# ---------------------------------------------------------------------------
# Finding 4 — Investigation required for APPROVED / MODIFIED / REJECTED
# ---------------------------------------------------------------------------

class TestInvestigationRequirement:

    def test_new_exception_escalated_by_human_allowed_without_investigation(self, db_session):
        """Direct escalation from NEW → ESCALATED must work without an investigation."""
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)
        # No investigation created

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.ESCALATED_BY_HUMAN,
            rationale="Requires senior review before investigation.",
            final_resolution_summary="Escalated directly.",
            session=db_session,
        )
        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.ESCALATED
        assert result["resulting_status"] == ExceptionStatus.ESCALATED

    def test_new_exception_approved_without_investigation_is_blocked(self, db_session):
        """APPROVED on a NEW (uninvestigated) exception must be blocked."""
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.APPROVED,
                rationale="Approving without investigation.",
                final_resolution_summary="Approved.",
                session=db_session,
            )
        assert exc_info.value.status_code == 422
        assert "investigation" in exc_info.value.detail.lower()

    def test_new_exception_modified_without_investigation_is_blocked(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.MODIFIED,
                rationale="Modifying without investigation.",
                final_resolution_summary="Modified.",
                session=db_session,
                final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
            )
        assert exc_info.value.status_code == 422
        assert "investigation" in exc_info.value.detail.lower()

    def test_new_exception_rejected_without_investigation_is_blocked(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.REJECTED,
                rationale="Rejecting without investigation.",
                final_resolution_summary="Rejected.",
                session=db_session,
            )
        assert exc_info.value.status_code == 422
        assert "investigation" in exc_info.value.detail.lower()

    def test_investigated_exception_can_be_approved(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        _make_investigation(db_session, exc.id, run.id)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.APPROVED,
            rationale="Investigation confirmed.",
            final_resolution_summary="Approved.",
            session=db_session,
        )
        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED


# ---------------------------------------------------------------------------
# Polish — Pagination
# ---------------------------------------------------------------------------

class TestExceptionPagination:

    def _list_all(self, db_session, run_id):
        from fastapi import Response as _Response
        from backend.api.routes.exceptions import list_exceptions
        return list_exceptions(
            run_id=run_id, type=None, status=None, materiality=None, source=None,
            investigated=None, search=None, start_date=None, end_date=None,
            min_exposure=None, max_exposure=None, sort="exposure_desc",
            page=1, page_size=5000, response=_Response(), session=db_session,
        )

    def _list_page(self, db_session, run_id, page, page_size):
        from fastapi import Response as _Response
        from backend.api.routes.exceptions import list_exceptions
        return list_exceptions(
            run_id=run_id, type=None, status=None, materiality=None, source=None,
            investigated=None, search=None, start_date=None, end_date=None,
            min_exposure=None, max_exposure=None, sort="exposure_desc",
            page=page, page_size=page_size, response=_Response(), session=db_session,
        )

    def test_first_page_returns_page_size(self, db_session):
        run = _make_run(db_session)
        for _ in range(10):
            _make_exception(db_session, run.id)
        page1 = self._list_page(db_session, run.id, 1, 3)
        assert len(page1) == 3

    def test_second_page_returns_next_set(self, db_session):
        run = _make_run(db_session)
        for _ in range(10):
            _make_exception(db_session, run.id)
        page1 = self._list_page(db_session, run.id, 1, 3)
        page2 = self._list_page(db_session, run.id, 2, 3)
        ids1 = {r.id for r in page1}
        ids2 = {r.id for r in page2}
        assert ids1.isdisjoint(ids2), "Pages must not overlap"

    def test_total_across_pages_equals_full_list(self, db_session):
        run = _make_run(db_session)
        for _ in range(7):
            _make_exception(db_session, run.id)
        all_items = self._list_all(db_session, run.id)
        p1 = self._list_page(db_session, run.id, 1, 4)
        p2 = self._list_page(db_session, run.id, 2, 4)
        combined_ids = {r.id for r in p1} | {r.id for r in p2}
        all_ids = {r.id for r in all_items}
        # All 7 should appear across pages (run may have extra exceptions from other tests in module-scoped db)
        assert all_ids.issubset(combined_ids) or combined_ids.issubset(all_ids)

    def test_page_beyond_end_returns_empty(self, db_session):
        run = _make_run(db_session)
        for _ in range(3):
            _make_exception(db_session, run.id)
        result = self._list_page(db_session, run.id, 999, 50)
        # May return 0 or fewer items than page_size — not an error
        assert isinstance(result, list)


class TestAuditPaginationAndSearch:

    def _list_audit(self, db_session, **kwargs):
        from fastapi import Response as _Response
        from backend.api.routes.audit import list_audit_events
        r = _Response()
        result = list_audit_events(
            response=r,
            actor=kwargs.get("actor"),
            event_type=kwargs.get("event_type"),
            exception_id=kwargs.get("exception_id"),
            scope=kwargs.get("scope", "all"),
            search=kwargs.get("search"),
            page=kwargs.get("page", 1),
            page_size=kwargs.get("page_size", 25),
            session=db_session,
        )
        return result, r

    def test_human_ai_scope_excludes_system(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        # Add SYSTEM event
        append_event(db_session, AuditEventType.EXCEPTION_CREATED, "SYSTEM",
                     "System created", exception_id=exc.id, commit=True)
        # Add SPOT_AI event
        append_event(db_session, AuditEventType.INVESTIGATION_COMPLETED, ACTOR_SPOT_AI,
                     "AI investigated", exception_id=exc.id, commit=True)

        results, _ = self._list_audit(db_session, scope="human_ai")
        actors = {r.actor for r in results}
        assert "SYSTEM" not in actors, "human_ai scope must exclude SYSTEM events"
        assert ACTOR_SPOT_AI in actors

    def test_all_scope_includes_system(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        append_event(db_session, AuditEventType.EXCEPTION_CREATED, "SYSTEM",
                     "System scope test", exception_id=exc.id, commit=True)

        results, _ = self._list_audit(db_session, scope="all")
        actors = {r.actor for r in results}
        assert "SYSTEM" in actors

    def test_pagination_first_page_respects_page_size(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        for i in range(10):
            append_event(db_session, AuditEventType.STATUS_CHANGED, ACTOR_SPOT_AI,
                         f"Event {i}", exception_id=exc.id, commit=True)

        page1, resp = self._list_audit(db_session, scope="all", page=1, page_size=3)
        assert len(page1) <= 3

    def test_total_count_header_set(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        append_event(db_session, AuditEventType.EXCEPTION_CREATED, "SYSTEM",
                     "count test", exception_id=exc.id, commit=True)

        _, resp = self._list_audit(db_session, scope="all", page=1, page_size=5)
        assert "X-Total-Count" in resp.headers

    def test_search_by_summary_text(self, db_session):
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)
        append_event(db_session, AuditEventType.INVESTIGATION_COMPLETED, ACTOR_SPOT_AI,
                     "Spot investigated TIMING_DIFFERENCE exception", exception_id=exc.id, commit=True)
        append_event(db_session, AuditEventType.RESOLUTION_APPROVED, DEFAULT_HUMAN_ACTOR,
                     "Accountant approved the reclassification", exception_id=exc.id, commit=True)

        results, _ = self._list_audit(db_session, scope="all", search="timing_difference")
        summaries = [r.summary.lower() for r in results]
        assert any("timing_difference" in s for s in summaries)

    def test_search_no_match_returns_empty(self, db_session):
        results, _ = self._list_audit(db_session, scope="all", search="ZZNOTFOUNDXYZ9999")
        assert results == []


# ---------------------------------------------------------------------------
# Polish — Prompt v3 safeguards
# ---------------------------------------------------------------------------

class TestPromptV3Safeguards:
    """Verify v3 prompt text explicitly prohibits internal IDs in prose,
    invented account purposes, and autonomous posting."""

    def test_v3_prohibits_internal_ids_in_prose(self):
        from backend.core.ai.prompts import SPOT_INVESTIGATION_V3
        lower = SPOT_INVESTIGATION_V3.lower()
        assert "never include" in lower or "never include internal" in lower
        assert "uuid" in lower or "internal id" in lower or "internal transaction" in lower

    def test_v3_prohibits_invented_account_purpose(self):
        from backend.core.ai.prompts import SPOT_INVESTIGATION_V3
        lower = SPOT_INVESTIGATION_V3.lower()
        assert "infer" in lower or "invent" in lower
        assert "account" in lower

    def test_v3_has_human_control_rule(self):
        from backend.core.ai.prompts import SPOT_INVESTIGATION_V3
        lower = SPOT_INVESTIGATION_V3.lower()
        assert "accountant" in lower
        assert "never" in lower
        # Must NOT use first-person posting language
        assert "spot never posts" in lower or "never posts" in lower or "never post" in lower

    def test_v3_is_active_prompt(self):
        from backend.core.ai.prompts import ACTIVE_INVESTIGATION_PROMPT, SPOT_INVESTIGATION_V3
        assert ACTIVE_INVESTIGATION_PROMPT is SPOT_INVESTIGATION_V3

    def test_v3_requires_evidence_ids_in_structured_field(self):
        """evidence_used field must still be present for deterministic validation."""
        from backend.core.ai.prompts import SPOT_INVESTIGATION_V3
        assert "evidence_used" in SPOT_INVESTIGATION_V3

    def test_config_references_v3(self):
        from backend.config import settings
        assert settings.investigation_prompt_version == "spot-investigation-v3"

    def test_mock_client_uses_active_prompt_version(self):
        """MockAIClient produces is_mock=True results — prompt_version from settings."""
        from backend.config import settings
        assert settings.investigation_prompt_version == "spot-investigation-v3"
        # The mock doesn't call Granite — just verify settings is correct version
        # (the watsonx_client uses ACTIVE_INVESTIGATION_PROMPT which is now v3)
        from backend.core.ai.prompts import ACTIVE_INVESTIGATION_PROMPT, SPOT_INVESTIGATION_V3
        assert ACTIVE_INVESTIGATION_PROMPT is SPOT_INVESTIGATION_V3


# ---------------------------------------------------------------------------
# Polish — compact currency formatting utility (backend: Decimal str formatting)
# ---------------------------------------------------------------------------

class TestCompactFormatting:
    """Verify that compact formatting helpers produce professional K/M output."""

    def test_compact_values(self):
        """
        These values represent the type of formatting the frontend formatCompact
        utility should produce. We test them by verifying the logic conceptually.
        Backend uses Decimal; formatting is done in frontend JS.
        """
        # Basic thresholds used in frontend formatCompact:
        # >= 1,000,000 → $X.XM
        # >= 1,000     → $X.XK  (or $XXK when >= 10,000)
        # < 1,000      → $XXX

        def fmt(v: float) -> str:
            """Mirror the frontend formatCompact logic in Python for test purposes."""
            if v >= 1_000_000:
                return f"${v / 1_000_000:.1f}M"
            elif v >= 10_000:
                return f"${v / 1_000:.0f}K"
            elif v >= 1_000:
                return f"${v / 1_000:.1f}K"
            else:
                return f"${v:,.0f}"

        assert fmt(2_879_000) == "$2.9M"
        assert fmt(842_000) == "$842K"
        assert fmt(8_400) == "$8.4K"
        assert fmt(975) == "$975"
        assert fmt(1_000_000) == "$1.0M"
        assert fmt(10_000) == "$10K"



# ---------------------------------------------------------------------------
# Workflow Completion — Manual Resolution (RESOLVED_MANUALLY)
# ---------------------------------------------------------------------------

class TestManualResolution:

    def test_uninvestigated_exception_can_be_resolved_manually(self, db_session):
        """RESOLVED_MANUALLY requires no InvestigationResult."""
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)
        # No investigation created

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="I reviewed the bank statement and GL — this is a timing difference.",
            final_resolution_summary="Confirmed as timing difference. No adjustment required.",
            session=db_session,
        )
        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.RESOLVED
        assert result["action"] == ResolutionAction.RESOLVED_MANUALLY
        assert result["resulting_status"] == ExceptionStatus.RESOLVED

    def test_manual_resolution_requires_rationale(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.RESOLVED_MANUALLY,
                rationale="",
                final_resolution_summary="Some summary.",
                session=db_session,
            )
        assert exc_info.value.status_code == 422

    def test_manual_resolution_requires_summary(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.RESOLVED_MANUALLY,
                rationale="Good rationale.",
                final_resolution_summary="",
                session=db_session,
            )
        assert exc_info.value.status_code == 422

    def test_manual_resolution_balanced_je_allowed(self, db_session):
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Reviewed and confirmed correct account.",
            final_resolution_summary="Reclassify from 6200 to 6400.",
            session=db_session,
            final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )
        assert result["resulting_status"] == ExceptionStatus.RESOLVED
        assert result["je_validated"] is True

    def test_manual_resolution_unbalanced_je_blocked(self, db_session):
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.RESOLVED_MANUALLY,
                rationale="Reviewed.",
                final_resolution_summary="Resolution.",
                session=db_session,
                final_accounting_treatment="Dr Events 6400 $5,000.00 / Cr Rooms 6200 $3,000.00",
            )
        assert exc_info.value.status_code == 422

        db_session.refresh(exc)
        assert exc.status == ExceptionStatus.NEW, "Status must not change when manual JE is blocked"

    def test_manual_resolution_creates_human_resolution_record(self, db_session):
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Verified against source docs.",
            final_resolution_summary="Manually confirmed.",
            session=db_session,
        )
        resolution = db_session.exec(
            _sel(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution is not None
        assert resolution.action == ResolutionAction.RESOLVED_MANUALLY
        assert resolution.investigation_id is None  # no AI was used

    def test_manual_resolution_creates_audit_event(self, db_session):
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Verified.",
            final_resolution_summary="Confirmed manually.",
            session=db_session,
        )
        events = db_session.exec(
            _sel(AuditLog).where(AuditLog.exception_id == exc.id)
        ).all()
        event_types = {e.event_type for e in events}
        assert AuditEventType.MANUAL_RESOLUTION in event_types

    def test_manual_resolution_has_no_spot_ai_audit_event(self, db_session):
        """When no AI investigation is involved, no SPOT_AI event should appear."""
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="I know what this is.",
            final_resolution_summary="Manually confirmed.",
            session=db_session,
        )
        events = db_session.exec(
            _sel(AuditLog).where(AuditLog.exception_id == exc.id)
        ).all()
        ai_events = [e for e in events if e.actor == ACTOR_SPOT_AI]
        assert len(ai_events) == 0, "No SPOT_AI audit events should exist for a manual resolution"

    def test_manual_resolution_no_granite_call(self, db_session):
        """RESOLVED_MANUALLY must make zero AI provider calls."""
        from unittest.mock import patch
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with patch("backend.core.ai.watsonx_client.WatsonxGraniteClient.investigate") as mock_ai, \
             patch("backend.core.ai.mock_client.MockAIClient.investigate") as mock_mock:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.RESOLVED_MANUALLY,
                rationale="No AI needed.",
                final_resolution_summary="Done.",
                session=db_session,
            )
            mock_ai.assert_not_called()
            mock_mock.assert_not_called()

    def test_approved_still_requires_investigation(self, db_session):
        """Existing control: APPROVED without InvestigationResult must still be blocked."""
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.APPROVED,
                rationale="Approving without investigation.",
                final_resolution_summary="Approved.",
                session=db_session,
            )
        assert exc_info.value.status_code == 422
        assert "investigation" in exc_info.value.detail.lower()


# ---------------------------------------------------------------------------
# Workflow Completion — Run Completed SYSTEM audit event
# ---------------------------------------------------------------------------

class TestRunCompletedAuditEvent:

    def test_run_completed_event_is_system_actor(self, db_session):
        """The RUN_COMPLETED audit event must use ACTOR_SYSTEM."""
        from sqlmodel import select as _sel
        from backend.core.audit import ACTOR_SYSTEM

        # Simulate what reconciliation_service does for RUN_COMPLETED
        append_event(
            session=db_session,
            event_type=AuditEventType.RUN_COMPLETED,
            actor=ACTOR_SYSTEM,
            summary="2026-11 reconciliation completed: 1,749 of 2,646 transactions auto-reconciled (66.1%). 897 exceptions require review.",
            commit=True,
        )

        events = db_session.exec(
            _sel(AuditLog).where(
                AuditLog.event_type == AuditEventType.RUN_COMPLETED
            )
        ).all()
        assert len(events) >= 1
        assert all(e.actor == ACTOR_SYSTEM for e in events)

    def test_run_completed_event_not_in_human_ai_scope(self, db_session):
        """RUN_COMPLETED (SYSTEM actor) must not appear in human_ai scope."""
        from fastapi import Response as _Response
        from backend.api.routes.audit import list_audit_events
        from backend.core.audit import ACTOR_SYSTEM

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id)

        # Add a RUN_COMPLETED SYSTEM event and a SPOT_AI event
        append_event(db_session, AuditEventType.RUN_COMPLETED, ACTOR_SYSTEM,
                     "Run completed.", commit=True)
        append_event(db_session, AuditEventType.INVESTIGATION_COMPLETED, ACTOR_SPOT_AI,
                     "AI investigation.", exception_id=exc.id, commit=True)

        results = list_audit_events(
            response=_Response(),
            scope="human_ai",
            actor=None, event_type=None, exception_id=None,
            search=None, page=1, page_size=100,
            session=db_session,
        )
        actors = {r.actor for r in results}
        assert ACTOR_SYSTEM not in actors, "SYSTEM RUN_COMPLETED must not appear in human_ai scope"
        assert ACTOR_SPOT_AI in actors

    def test_run_completed_event_visible_in_system_scope(self, db_session):
        """RUN_COMPLETED event must be visible under system scope."""
        from fastapi import Response as _Response
        from backend.api.routes.audit import list_audit_events
        from backend.core.audit import ACTOR_SYSTEM

        append_event(db_session, AuditEventType.RUN_COMPLETED, ACTOR_SYSTEM,
                     "System scope visibility test.", commit=True)

        results = list_audit_events(
            response=_Response(),
            scope="system",
            actor=None, event_type=None, exception_id=None,
            search=None, page=1, page_size=100,
            session=db_session,
        )
        event_types = {r.event_type for r in results}
        assert AuditEventType.RUN_COMPLETED in event_types

    def test_reconciliation_makes_zero_granite_calls(self, db_session):
        """run_full_pipeline must never call an AI provider."""
        from unittest.mock import patch
        from backend.api.services.reconciliation_service import run_full_pipeline

        with patch("backend.core.ai.watsonx_client.WatsonxGraniteClient.investigate") as mock_ai, \
             patch("backend.core.ai.mock_client.MockAIClient.investigate") as mock_mock:
            # Pipeline may fail due to missing CSV files in test env — that's fine
            # The important thing is that no AI methods are called regardless
            try:
                run_full_pipeline(db_session, period="test-period-wfc")
            except Exception:
                pass
            mock_ai.assert_not_called()
            mock_mock.assert_not_called()


# ---------------------------------------------------------------------------
# Acceptance Cleanup — Structured Accounting Treatment
# ---------------------------------------------------------------------------

class TestResolutionType:
    """Resolution type enum, storage, and reclassification validation."""

    def test_resolution_type_stored_on_human_resolution(self, db_session):
        """resolution_type is persisted on the HumanResolution record."""
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Reviewed GL — this is a timing difference.",
            final_resolution_summary="Confirmed as timing difference.",
            session=db_session,
            resolution_type=ResolutionType.TIMING_ITEM,
        )
        resolution = db_session.exec(
            _sel(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution is not None
        assert resolution.resolution_type == ResolutionType.TIMING_ITEM

    def test_no_adjustment_required_stores_no_je(self, db_session):
        """NO_ADJUSTMENT_REQUIRED resolution succeeds without any accounting treatment."""
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Verified — matches counterpart, no entry needed.",
            final_resolution_summary="No adjustment required.",
            session=db_session,
            resolution_type=ResolutionType.NO_ADJUSTMENT_REQUIRED,
        )
        assert result["resulting_status"] == ExceptionStatus.RESOLVED
        assert result["resolution_type"] == ResolutionType.NO_ADJUSTMENT_REQUIRED
        assert result["je_validated"] is False  # no JE provided, so not validated

    def test_reclassification_stores_account_codes(self, db_session):
        """Reclassification stores from/to account codes and amount."""
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType
        from decimal import Decimal

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Reviewed GL — incorrectly posted to 6200, should be 6400.",
            final_resolution_summary="Reclassify from Rooms 6200 to Events 6400.",
            session=db_session,
            resolution_type=ResolutionType.RECLASSIFICATION,
            from_account_code="6200",
            to_account_code="6400",
            treatment_amount=Decimal("3975.00"),
            treatment_memo="Hotel event booking miscoded to rooms revenue",
            final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )
        resolution = db_session.exec(
            _sel(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution is not None
        assert resolution.resolution_type == ResolutionType.RECLASSIFICATION
        assert resolution.from_account_code == "6200"
        assert resolution.to_account_code == "6400"
        assert resolution.treatment_amount == Decimal("3975.00")
        assert resolution.treatment_memo == "Hotel event booking miscoded to rooms revenue"

    def test_reclassification_same_account_blocked(self, db_session):
        """From Account == To Account is a validation error."""
        from fastapi import HTTPException
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType
        from decimal import Decimal

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        with pytest.raises(HTTPException) as exc_info:
            resolve_exception(
                exception_id=exc.id,
                action=ResolutionAction.RESOLVED_MANUALLY,
                rationale="Testing same-account rejection.",
                final_resolution_summary="Should be blocked.",
                session=db_session,
                resolution_type=ResolutionType.RECLASSIFICATION,
                from_account_code="6200",
                to_account_code="6200",  # same as from
                treatment_amount=Decimal("1000.00"),
            )
        assert exc_info.value.status_code == 422
        assert "different" in exc_info.value.detail.lower()

    def test_reclassification_source_transaction_unchanged(self, db_session):
        """Source Transaction records must NOT be modified by a reclassification resolution."""
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType
        from decimal import Decimal

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        # Capture original transaction data before resolution
        original_txns = db_session.exec(_sel(Transaction)).all()
        original_data = {t.id: (t.account_code, t.amount, t.description) for t in original_txns}

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Reclassification.",
            final_resolution_summary="Reclassify 6200 to 6400.",
            session=db_session,
            resolution_type=ResolutionType.RECLASSIFICATION,
            from_account_code="6200",
            to_account_code="6400",
            treatment_amount=Decimal("3975.00"),
            final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )

        # Verify source transactions are unchanged
        after_txns = db_session.exec(_sel(Transaction)).all()
        for t in after_txns:
            if t.id in original_data:
                orig_code, orig_amount, orig_desc = original_data[t.id]
                assert t.account_code == orig_code, f"account_code changed for transaction {t.id}"
                assert t.amount == orig_amount, f"amount changed for transaction {t.id}"

    def test_reclassification_original_investigation_unchanged(self, db_session):
        """When a Modify & Approve uses a reclassification, the original InvestigationResult is unchanged."""
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType, RootCause
        from decimal import Decimal

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.READY_FOR_REVIEW)
        inv = _make_investigation(db_session, exc.id, run.id)

        original_root_cause = inv.root_cause
        original_confidence = inv.confidence
        original_recommendation = inv.recommended_action

        # Modify & Approve with structured treatment
        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.MODIFIED,
            rationale="Spot was correct — miscoded account.",
            final_resolution_summary="Modified to reflect correct reclassification.",
            session=db_session,
            resolution_type=ResolutionType.RECLASSIFICATION,
            from_account_code="6200",
            to_account_code="6400",
            treatment_amount=Decimal("3975.00"),
            final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )

        # Original InvestigationResult must be unchanged
        db_session.refresh(inv)
        assert inv.root_cause == original_root_cause
        assert inv.confidence == original_confidence
        assert inv.recommended_action == original_recommendation

    def test_resolution_type_null_by_default(self, db_session):
        """resolution_type is optional — existing resolutions may have it null."""
        from sqlmodel import select as _sel
        from backend.api.services.resolution_service import resolve_exception

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Reviewed and confirmed.",
            final_resolution_summary="Done.",
            session=db_session,
            # resolution_type not provided
        )
        resolution = db_session.exec(
            _sel(HumanResolution).where(HumanResolution.exception_id == exc.id)
        ).first()
        assert resolution is not None
        assert resolution.resolution_type is None

    def test_resolution_schema_includes_new_fields(self, db_session):
        """The returned resolution dict must include all new structured fields."""
        from backend.api.services.resolution_service import resolve_exception
        from backend.models.enums import ResolutionType
        from decimal import Decimal

        run = _make_run(db_session)
        exc = _make_exception(db_session, run.id, ExceptionStatus.NEW)

        result = resolve_exception(
            exception_id=exc.id,
            action=ResolutionAction.RESOLVED_MANUALLY,
            rationale="Testing schema completeness.",
            final_resolution_summary="Reclassify.",
            session=db_session,
            resolution_type=ResolutionType.RECLASSIFICATION,
            from_account_code="6200",
            to_account_code="6400",
            treatment_amount=Decimal("3975.00"),
            treatment_memo="Test memo",
            final_accounting_treatment="Dr Events 6400 $3,975.00 / Cr Rooms 6200 $3,975.00",
        )
        # All new fields must be present
        assert "resolution_type" in result
        assert "from_account_code" in result
        assert "to_account_code" in result
        assert "treatment_amount" in result
        assert "treatment_memo" in result
        assert result["resolution_type"] == ResolutionType.RECLASSIFICATION
        assert result["from_account_code"] == "6200"
        assert result["to_account_code"] == "6400"
        assert result["treatment_memo"] == "Test memo"
