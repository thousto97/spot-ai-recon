"""
ReconciliationRun model — groups all activity for one close period.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import RunStatus


class ReconciliationRun(SQLModel, table=True):
    """
    A single reconciliation run covering one accounting close period.
    One run is created per period (e.g. '2026-11').
    """

    __tablename__ = "reconciliationrun"

    id: str = Field(primary_key=True)
    period: str = Field(index=True)  # e.g. "2026-11"
    total_transactions: int = Field(default=0)
    matched_count: int = Field(default=0)
    unresolved_count: int = Field(default=0)
    status: RunStatus = Field(default=RunStatus.RUNNING)
    created_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[NaiveDatetime] = Field(default=None)
