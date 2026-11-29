"""
Match model — links two or more transactions as reconciled.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import MatchType


class Match(SQLModel, table=True):
    """
    Records that two or more transactions have been successfully reconciled.

    transaction_ids: JSON array string of Transaction.id values.
    variance: residual amount after matching (should be 0.00 for EXACT).
    confidence: 0.0–1.0, determined by matching pass (1.0 for exact match).
    """

    __tablename__ = "match"

    id: str = Field(primary_key=True)
    run_id: str = Field(foreign_key="reconciliationrun.id", index=True)
    match_type: MatchType
    confidence: float = Field(default=1.0)
    transaction_ids: str = Field(default="[]")  # JSON array string
    variance: Decimal = Field(default=Decimal("0.00"), decimal_places=2, max_digits=18)
    matched_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
