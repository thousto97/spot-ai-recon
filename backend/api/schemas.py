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
    ExceptionStatus,
    ExceptionType,
    Materiality,
    MatchType,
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
    """Summary analytics for the Dashboard exception chart."""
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
