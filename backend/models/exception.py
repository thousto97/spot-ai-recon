"""
ReconciliationException model — one record per unresolved transaction cluster.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import ExceptionStatus, ExceptionType, Materiality


class ReconciliationException(SQLModel, table=True):
    """
    An unresolved exception produced by the reconciliation engine.

    preliminary_type: the engine's best guess at the exception category.
      At Phase 1 (exact-match only), all unresolved items are UNCLASSIFIED.
    transaction_ids: JSON array string of related Transaction.id values.
    total_exposure: sum of absolute amounts of related transactions.
    """

    __tablename__ = "reconciliationexception"

    id: str = Field(primary_key=True)
    run_id: str = Field(foreign_key="reconciliationrun.id", index=True)
    preliminary_type: ExceptionType = Field(default=ExceptionType.UNCLASSIFIED)
    transaction_ids: str = Field(default="[]")  # JSON array string
    total_exposure: Decimal = Field(decimal_places=2, max_digits=18)
    materiality: Materiality = Field(default=Materiality.LOW)
    status: ExceptionStatus = Field(default=ExceptionStatus.NEW)
    # Primary transaction for display — the "lead" record
    primary_transaction_id: Optional[str] = Field(
        default=None, foreign_key="transaction.id", index=True
    )
    created_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
