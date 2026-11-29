"""
IngestionSummary model — records per-source ingestion stats for one run.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import SourceSystem


class IngestionSummary(SQLModel, table=True):
    """
    Per-source record of ingestion results for a reconciliation run.
    Drives the Data page source status display.
    """

    __tablename__ = "ingestionsummary"

    id: str = Field(primary_key=True)
    run_id: str = Field(foreign_key="reconciliationrun.id", index=True)
    source: SourceSystem
    filename: str
    total_rows: int = Field(default=0)
    valid_rows: int = Field(default=0)
    rejected_rows: int = Field(default=0)
    ingested_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
