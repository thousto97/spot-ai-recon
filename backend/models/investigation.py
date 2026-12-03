"""
InvestigationResult model — one AI investigation record per exception.

Phase 3 addition:
  Stores the structured output of an AI investigation run, including:
  - provider and model used
  - root cause classification and confidence
  - summary, explanation, and recommended action
  - evidence IDs consumed from the deterministic bundle
  - math validation outcome
  - escalation / review flags
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from backend.models.enums import RootCause


class InvestigationResult(SQLModel, table=True):
    """
    AI investigation result for a ReconciliationException.

    One record per exception investigation. If force=True re-investigation
    is requested in the future, the existing record is replaced.

    evidence_ids_used: JSON array of transaction IDs from the evidence bundle
        that the AI cited. All IDs are validated against the supplied bundle
        before persistence — no invented IDs can appear here.

    raw_response_meta: JSON object with provider metadata only (model, usage
        tokens, latency). Never contains credentials or raw prompt text.
    """

    __tablename__ = "investigationresult"

    id: str = Field(primary_key=True)
    exception_id: str = Field(foreign_key="reconciliationexception.id", index=True)
    run_id: str = Field(foreign_key="reconciliationrun.id", index=True)
    provider: str  # "watsonx" | "mock"
    model_id: str  # "ibm/granite-4-h-small" | "mock"
    prompt_version: str  # "spot-investigation-v1"
    root_cause: RootCause
    confidence: float
    summary: str
    explanation: str
    recommended_action: str
    proposed_accounting_treatment: Optional[str] = Field(default=None)
    evidence_ids_used: str = Field(default="[]")  # JSON array string
    insufficient_evidence: bool = Field(default=False)
    requires_human_review: bool = Field(default=False)
    math_validated: bool = Field(default=False)
    math_validation_notes: Optional[str] = Field(default=None)
    is_mock: bool = Field(default=False)
    raw_response_meta: Optional[str] = Field(default=None)  # JSON — provider metadata only
    investigated_at: NaiveDatetime = Field(default_factory=datetime.utcnow)
