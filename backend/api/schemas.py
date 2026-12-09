"""
Pydantic response schemas for the Spot API.

Phase 1: Runs, matches, transactions.
Phase 2: Exceptions (Spotlight), evidence bundles, analytics.
Phase 3: InvestigationResult, updated ExceptionDetailSchema.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, NaiveDatetime

from backend.models.enums import (
    AuditEventType,
    ExceptionStatus,
    ExceptionType,
    Materiality,
    MatchType,
    ResolutionAction,
    ResolutionType,
    RootCause,
    RunStatus,
    SourceSystem,
)


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------

class RunSummarySchema(BaseModel):
    id: str
    period: str
    status: RunStatus
    total_transactions: int
    matched_count: int
    unresolved_count: int
    reconciliation_pct: float
    created_at: NaiveDatetime
    completed_at: Optional[NaiveDatetime]


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

class IngestionSourceSchema(BaseModel):
    source: SourceSystem
    filename: str
    total_rows: int
    valid_rows: int
    rejected_rows: int
    ingested_at: NaiveDatetime


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------

class TransactionSchema(BaseModel):
    id: str
    source: SourceSystem
    transaction_date: date
    amount: Decimal
    reference: Optional[str]
    description: str
    account_code: Optional[str]
    entity_id: Optional[str]


# ---------------------------------------------------------------------------
# Exceptions (Spotlight)
# ---------------------------------------------------------------------------

class ExceptionListItemSchema(BaseModel):
    id: str
    run_id: str
    preliminary_type: ExceptionType
    status: ExceptionStatus
    materiality: Materiality
    total_exposure: Decimal
    primary_transaction_id: Optional[str]
    # Denormalized fields from primary transaction for list display
    source: Optional[SourceSystem]
    transaction_date: Optional[date]
    description: Optional[str]
    reference: Optional[str]
    entity_id: Optional[str]
    created_at: NaiveDatetime


class ExceptionDetailSchema(BaseModel):
    id: str
    run_id: str
    preliminary_type: ExceptionType
    status: ExceptionStatus
    materiality: Materiality
    total_exposure: Decimal
    primary_transaction_id: Optional[str]
    created_at: NaiveDatetime
    # Phase 2 additions
    related_transaction_ids: list[str]
    deterministic_facts: dict[str, Any]
    transactions: list[TransactionSchema]            # primary cluster
    related_transactions: list[TransactionSchema]    # supporting evidence
    # Phase 3 addition
    investigation: Optional["InvestigationResultSchema"] = None
    # Phase 4 addition
    resolution: Optional["HumanResolutionSchema"] = None


# ---------------------------------------------------------------------------
# Evidence Bundle  — GET /exceptions/{id}/evidence
# ---------------------------------------------------------------------------

class ArithmeticFact(BaseModel):
    label: str
    value: str
    note: Optional[str] = None


class EvidenceBundleSchema(BaseModel):
    """
    Deterministic evidence bundle for one exception.
    Contains all structured information needed for Phase 3 AI investigation.
    No AI output is included here.
    """
    exception_id: str
    exception_type: ExceptionType
    materiality: Materiality
    total_exposure: Decimal
    status: ExceptionStatus

    # Transactions
    primary_transactions: list[TransactionSchema]
    related_transactions: list[TransactionSchema]

    # Context
    source_systems: list[SourceSystem]
    references: list[str]
    entities: list[str]
    date_range: Optional[dict[str, str]]  # {earliest, latest}

    # Deterministic relationships
    classification_method: str
    deterministic_facts: dict[str, Any]
    arithmetic_facts: list[ArithmeticFact]

    # Period
    period: Optional[str]


# ---------------------------------------------------------------------------
# Phase 3 — Investigation
# ---------------------------------------------------------------------------

class InvestigationResultSchema(BaseModel):
    id: str
    exception_id: str
    provider: str
    model_id: str
    prompt_version: str
    root_cause: RootCause
    confidence: float
    summary: str
    explanation: str
    recommended_action: str
    proposed_accounting_treatment: Optional[str]
    evidence_ids_used: list[str]
    insufficient_evidence: bool
    requires_human_review: bool
    math_validated: bool
    math_validation_notes: Optional[str]
    is_mock: bool
    investigated_at: datetime


# ---------------------------------------------------------------------------
# Analytics — GET /analytics/exceptions
# ---------------------------------------------------------------------------

class ExceptionTypeBreakdown(BaseModel):
    exception_type: ExceptionType
    label: str
    count: int
    total_exposure: Decimal


class ExceptionAnalyticsSchema(BaseModel):
    """Summary analytics for the Dashboard and work-queue summary."""
    run_id: str
    period: str
    total_exceptions: int
    total_exposure: Decimal
    high_materiality_count: int
    by_type: list[ExceptionTypeBreakdown]
    by_materiality: dict[str, int]  # LOW/MEDIUM/HIGH → count
    # Phase 3 investigation metrics (counts from persisted status)
    investigated_count: int = 0       # exceptions that have been AI-investigated
    ready_for_review_count: int = 0   # READY_FOR_REVIEW status
    requires_review_count: int = 0    # REQUIRES_REVIEW status
    escalated_count: int = 0          # ESCALATED status
    # Phase 4
    resolved_count: int = 0           # RESOLVED status
    # Polish — work-queue counts + exposures
    needs_investigation_count: int = 0    # active exceptions without an InvestigationResult
    needs_investigation_exposure: Decimal = Decimal("0.00")
    ready_for_review_exposure: Decimal = Decimal("0.00")
    requires_review_exposure: Decimal = Decimal("0.00")
    escalated_exposure: Decimal = Decimal("0.00")


# ---------------------------------------------------------------------------
# Phase 4 — Resolution
# ---------------------------------------------------------------------------

class ResolveRequestSchema(BaseModel):
    """Request body for POST /exceptions/{id}/resolve."""
    action: ResolutionAction
    rationale: str
    final_resolution_summary: str
    final_accounting_treatment: Optional[str] = None
    actor: str = "Demo Accountant"
    # Structured accounting treatment fields
    resolution_type: Optional[ResolutionType] = None
    from_account_code: Optional[str] = None
    to_account_code: Optional[str] = None
    treatment_amount: Optional[Decimal] = None
    treatment_memo: Optional[str] = None


class HumanResolutionSchema(BaseModel):
    """Human resolution decision — returned by resolve endpoint and Resolutions page."""
    id: str
    exception_id: str
    investigation_id: Optional[str]
    actor: str
    action: ResolutionAction
    resolution_type: Optional[ResolutionType] = None
    rationale: str
    final_resolution_summary: str
    final_accounting_treatment: Optional[str]
    # Structured reclassification fields
    from_account_code: Optional[str] = None
    to_account_code: Optional[str] = None
    treatment_amount: Optional[Decimal] = None
    treatment_memo: Optional[str] = None
    je_validated: bool
    je_validation_notes: Optional[str]
    ai_root_cause_snapshot: Optional[RootCause]
    ai_confidence_snapshot: Optional[float]
    previous_status: ExceptionStatus
    resulting_status: ExceptionStatus
    resolved_at: datetime

    # Denormalized fields for Resolutions page display (populated from join)
    exception_type: Optional[ExceptionType] = None
    reference: Optional[str] = None
    entity_id: Optional[str] = None
    total_exposure: Optional[Decimal] = None


# ---------------------------------------------------------------------------
# Accounts — GET /api/v1/accounts
# ---------------------------------------------------------------------------

class AccountOptionSchema(BaseModel):
    """An account code available from loaded financial data."""
    code: str
    description: Optional[str] = None
    label: str  # "{code} — {description}" or just "{code}"
    source: str  # "GL" / "AP" / etc.


# ---------------------------------------------------------------------------
# Phase 4 — Audit Log
# ---------------------------------------------------------------------------

class AuditLogEntrySchema(BaseModel):
    """Single audit log entry — returned by GET /audit endpoint."""
    id: str
    event_type: AuditEventType
    actor: str
    exception_id: Optional[str]
    investigation_id: Optional[str]
    resolution_id: Optional[str]
    previous_status: Optional[ExceptionStatus]
    new_status: Optional[ExceptionStatus]
    summary: str
    occurred_at: datetime

    # Denormalized for display
    reference: Optional[str] = None
    exception_type: Optional[ExceptionType] = None
