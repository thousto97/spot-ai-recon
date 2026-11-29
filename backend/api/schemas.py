"""
Pydantic response schemas for Phase 1 API.

These are separate from SQLModel table models so the API contract
is explicit and stable regardless of internal model changes.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, NaiveDatetime

from backend.models.enums import (
    ExceptionStatus,
    ExceptionType,
    Materiality,
    RunStatus,
    SourceSystem,
)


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


class IngestionSourceSchema(BaseModel):
    source: SourceSystem
    filename: str
    total_rows: int
    valid_rows: int
    rejected_rows: int
    ingested_at: NaiveDatetime


class TransactionSchema(BaseModel):
    id: str
    source: SourceSystem
    transaction_date: date
    amount: Decimal
    reference: Optional[str]
    description: str
    account_code: Optional[str]
    entity_id: Optional[str]


class ExceptionListItemSchema(BaseModel):
    id: str
    run_id: str
    preliminary_type: ExceptionType
    status: ExceptionStatus
    materiality: Materiality
    total_exposure: Decimal
    primary_transaction_id: Optional[str]
    # Denormalized fields from the primary transaction for list display
    source: Optional[SourceSystem]
    transaction_date: Optional[date]
    description: Optional[str]
    reference: Optional[str]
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
    transactions: list[TransactionSchema]
