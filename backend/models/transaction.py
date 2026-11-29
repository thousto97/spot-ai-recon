"""
Canonical Transaction model — all financial source records normalize to this.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import SourceSystem


class Transaction(SQLModel, table=True):
    """
    Canonical internal representation of a financial transaction.

    All four source adapters (GL, Bank, AP, Processor) normalize their
    records into this model. The raw source payload is preserved for
    full traceability.

    id: sha256(source + raw primary key) — stable across re-ingestion.
    """

    __tablename__ = "transaction"

    id: str = Field(primary_key=True)
    source: SourceSystem
    transaction_date: date
    amount: Decimal = Field(decimal_places=2, max_digits=18)
    reference: Optional[str] = Field(default=None, index=True)
    description: str
    account_code: Optional[str] = Field(default=None)
    entity_id: Optional[str] = Field(default=None, index=True)
    raw_payload: str = Field(default="{}")  # JSON string — original CSV row
    run_id: Optional[str] = Field(default=None, foreign_key="reconciliationrun.id", index=True)
    ingested_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
