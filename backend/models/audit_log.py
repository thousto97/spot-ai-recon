"""
AuditLog model — Phase 4.

Append-only record of all significant Spot and human events.

Design principles:
  - Records are NEVER updated. Each event is a permanent append.
  - Each event carries actor (SYSTEM / SPOT_AI / <human name>).
  - Events are immutable after creation.
  - Every status change is captured with previous_status → new_status.

Event actors:
  "SYSTEM"      — automated reconciliation engine
  "SPOT_AI"     — IBM Granite AI investigation
  "<name>"      — human accountant (e.g. "Demo Accountant")

Event types are defined in AuditEventType enum.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import AuditEventType, ExceptionStatus


class AuditLog(SQLModel, table=True):
    """Append-only audit event record."""

    __tablename__ = "auditlog"

    id: str = Field(primary_key=True)
    event_type: AuditEventType
    actor: str  # "SYSTEM" | "SPOT_AI" | "Demo Accountant" | ...

    # Optional FK — not all events relate to an exception
    exception_id: Optional[str] = Field(default=None, index=True)

    # Related records (optional)
    investigation_id: Optional[str] = Field(default=None)
    resolution_id: Optional[str] = Field(default=None)

    # Status transition
    previous_status: Optional[ExceptionStatus] = Field(default=None)
    new_status: Optional[ExceptionStatus] = Field(default=None)

    # Human-readable event summary (safe, non-sensitive)
    summary: str

    # Additional context (JSON string — no credentials)
    metadata_json: Optional[str] = Field(default=None)

    # Timestamp (monotonically increasing for ordering)
    occurred_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
