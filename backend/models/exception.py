"""
ReconciliationException model — one record per unresolved transaction cluster.

Phase 2 additions:
  - related_transaction_ids: JSON array of additional evidence transaction IDs
    (beyond the primary transaction_ids). Used to carry supporting records such as
    the matched GL entry for a duplicate, or the AP/bank evidence for a missing GL.
  - deterministic_facts: JSON object containing arithmetic facts, relationship
    metadata, and classification reasoning assembled by the deterministic engine.
    This is the Phase 2 foundation for the Phase 3 Evidence Trail.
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

    preliminary_type: deterministic exception classification.
      Phase 1: all UNCLASSIFIED (exact-match only).
      Phase 2: PROCESSOR_FEE | DUPLICATE | MISSING_GL | TIMING_DIFFERENCE | AMBIGUOUS.

    transaction_ids: JSON array of Transaction.id values directly involved
      in this exception (the primary cluster — typically the unmatched side).

    related_transaction_ids: JSON array of Transaction.id values that provide
      supporting evidence but are themselves reconciled or related. For example,
      for a DUPLICATE exception the related list includes the matched GL entry
      so the evidence bundle has both GL entries. May be empty.

    deterministic_facts: JSON object with engine-computed facts such as:
      - match_method: how the classification was determined
      - variance: computed amount difference
      - date_gap_days: date difference in timing exceptions
      - fee_amount / fee_pct: for processor-fee exceptions
      - matched_reference / matched_entity: linking evidence
      These facts feed directly into the Phase 3 AI evidence bundle.
    """

    __tablename__ = "reconciliationexception"

    id: str = Field(primary_key=True)
    run_id: str = Field(foreign_key="reconciliationrun.id", index=True)
    preliminary_type: ExceptionType = Field(default=ExceptionType.UNCLASSIFIED)
    transaction_ids: str = Field(default="[]")  # JSON array string — primary cluster
    related_transaction_ids: str = Field(default="[]")  # JSON array — supporting evidence
    deterministic_facts: str = Field(default="{}")  # JSON object — engine-computed facts
    total_exposure: Decimal = Field(decimal_places=2, max_digits=18)
    materiality: Materiality = Field(default=Materiality.LOW)
    status: ExceptionStatus = Field(default=ExceptionStatus.NEW)
    # Primary transaction for display — the "lead" record
    primary_transaction_id: Optional[str] = Field(
        default=None, foreign_key="transaction.id", index=True
    )
    created_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
