"""
HumanResolution model — Phase 4 + Structured Accounting Treatment.

Records a human accountant's decision on a reconciliation exception.

Design principles:
  - A HumanResolution represents a HUMAN decision only. AI output is never stored here.
  - The original InvestigationResult is never modified by a human decision.
  - Only a persisted HumanResolution can transition an exception to RESOLVED.
  - ESCALATED_BY_HUMAN action does NOT set RESOLVED — exception remains in work queue.
  - Source transactions are NEVER modified by this record.

Structured accounting treatment fields (all optional):
  resolution_type       Controlled vocabulary for what accounting action is intended.
  from_account_code     Source account for reclassification (read-only from loaded data).
  to_account_code       Destination account for reclassification.
  treatment_amount      Amount involved in the accounting treatment (Decimal string).
  treatment_memo        Optional memo/description for the treatment.

  These fields document the accountant's intended treatment for downstream action/export.
  They do not modify source transactions or post to any ERP.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import ExceptionStatus, ResolutionAction, ResolutionType, RootCause


class HumanResolution(SQLModel, table=True):
    """Human accountant decision on a reconciliation exception."""

    __tablename__ = "humanresolution"

    id: str = Field(primary_key=True)
    exception_id: str = Field(foreign_key="reconciliationexception.id", index=True)
    investigation_id: Optional[str] = Field(
        default=None, foreign_key="investigationresult.id"
    )

    # Human actor (V1: default actor; production: from SSO)
    actor: str = Field(default="Demo Accountant")

    # Decision
    action: ResolutionAction

    # Structured resolution type (what accounting action is intended)
    resolution_type: Optional[ResolutionType] = Field(default=None)

    # Human rationale (required for all actions)
    rationale: str

    # Human-authored final resolution (may copy AI recommendation for APPROVED)
    final_resolution_summary: str

    # Final accounting treatment (human-approved; separate from AI proposal)
    # Free-text Dr/Cr journal entry lines (derived or manually entered)
    final_accounting_treatment: Optional[str] = Field(default=None)

    # Structured reclassification fields (populated for RECLASSIFICATION type)
    # These reference account codes from the loaded financial data only.
    # They do NOT modify source transactions.
    from_account_code: Optional[str] = Field(default=None)
    to_account_code: Optional[str] = Field(default=None)
    treatment_amount: Optional[Decimal] = Field(default=None)
    treatment_memo: Optional[str] = Field(default=None)

    # Deterministic JE validation of final_accounting_treatment
    je_validated: bool = Field(default=False)
    je_validation_notes: Optional[str] = Field(default=None)

    # Snapshot of AI finding at time of resolution (AI record stays immutable)
    ai_root_cause_snapshot: Optional[RootCause] = Field(default=None)
    ai_confidence_snapshot: Optional[float] = Field(default=None)

    # Status transition
    previous_status: ExceptionStatus
    resulting_status: ExceptionStatus

    # Timestamp
    resolved_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
