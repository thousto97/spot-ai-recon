"""
Data source routes.

GET /api/v1/data/sources  — ingestion summary for all sources in the latest run
GET /api/v1/data/status   — available source files on disk (pre-run state)
GET /api/v1/accounts      — available account codes from loaded financial data
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from backend.api.schemas import AccountOptionSchema, IngestionSourceSchema
from backend.config import settings
from backend.db import get_session
from backend.models import IngestionSummary, ReconciliationRun
from backend.models.enums import RunStatus, SourceSystem
from backend.models.transaction import Transaction

router = APIRouter(prefix="/data", tags=["data"])

SOURCE_FILENAMES = {
    SourceSystem.GL: "gl.csv",
    SourceSystem.BANK: "bank.csv",
    SourceSystem.AP: "ap.csv",
    SourceSystem.PROCESSOR: "processor.csv",
}

SOURCE_LABELS = {
    SourceSystem.GL: "General Ledger",
    SourceSystem.BANK: "Bank Transactions",
    SourceSystem.AP: "AP / Payment Register",
    SourceSystem.PROCESSOR: "Processor Settlements",
}


class DataSourceStatus(BaseModel):
    source: str
    label: str
    filename: str
    available: bool
    row_estimate: int


class DataReadinessSchema(BaseModel):
    period: str
    all_sources_ready: bool
    sources: list[DataSourceStatus]


@router.get("/sources", response_model=list[IngestionSourceSchema])
def get_sources(
    run_id: Optional[str] = None,
    session: Session = Depends(get_session),
) -> list[IngestionSourceSchema]:
    """Return per-source ingestion summaries for the specified (or latest) run."""
    if run_id is None:
        latest_run = session.exec(
            select(ReconciliationRun)
            .where(ReconciliationRun.status == RunStatus.COMPLETE)
            .order_by(ReconciliationRun.created_at.desc())  # type: ignore[arg-type]
        ).first()
        if latest_run is None:
            return []
        run_id = latest_run.id

    summaries = session.exec(
        select(IngestionSummary).where(IngestionSummary.run_id == run_id)
    ).all()

    return [
        IngestionSourceSchema(
            source=s.source,
            filename=s.filename,
            total_rows=s.total_rows,
            valid_rows=s.valid_rows,
            rejected_rows=s.rejected_rows,
            ingested_at=s.ingested_at,
        )
        for s in summaries
    ]


@router.get("/status", response_model=DataReadinessSchema)
def get_data_status(period: str = "2026-11") -> DataReadinessSchema:
    """
    Return whether each source CSV is available on disk.
    Used by the Dashboard pre-run state to show which data sources are ready.
    Does NOT require a completed reconciliation run.
    """
    source_statuses = []
    all_ready = True
    for source, filename in SOURCE_FILENAMES.items():
        filepath = os.path.join(settings.data_dir, filename)
        available = os.path.exists(filepath)
        if not available:
            all_ready = False
        # Estimate rows from file without loading — count newlines
        row_estimate = 0
        if available:
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    row_estimate = max(0, sum(1 for _ in f) - 1)  # subtract header
            except OSError:
                row_estimate = 0
        source_statuses.append(DataSourceStatus(
            source=source.value,
            label=SOURCE_LABELS[source],
            filename=filename,
            available=available,
            row_estimate=row_estimate,
        ))

    return DataReadinessSchema(
        period=period,
        all_sources_ready=all_ready,
        sources=source_statuses,
    )


@router.get("/accounts", response_model=list[AccountOptionSchema])
def get_accounts(session: Session = Depends(get_session)) -> list[AccountOptionSchema]:
    """
    Return distinct account codes from all loaded financial data.

    Account codes come exclusively from persisted Transaction records.
    No chart-of-accounts administration. No invented accounts.
    Sorted by source (GL first) then by account code.

    Used by the Resolution Form reclassification account selectors.
    Source transactions are never modified by this endpoint.
    """
    txns = session.exec(
        select(Transaction.source, Transaction.account_code, Transaction.description)
        .where(Transaction.account_code.is_not(None))  # type: ignore[attr-defined]
        .distinct()
    ).all()

    # Build a deduplicated map: (source, code) → first description seen
    seen: dict[tuple[str, str], str | None] = {}
    for row in txns:
        source_val = row.source.value if hasattr(row.source, "value") else str(row.source)
        code = str(row.account_code)
        key = (source_val, code)
        if key not in seen:
            seen[key] = row.description or None

    # Build output list — GL first, then others; alpha within each source
    source_order = ["GL", "AP", "BANK", "PROCESSOR"]
    items: list[AccountOptionSchema] = []

    for src in source_order:
        codes = sorted(c for (s, c) in seen if s == src)
        for code in codes:
            desc = seen.get((src, code))
            # Use first non-numeric token of description as a short label if available
            label = f"{code} — {desc}" if desc else code
            # Truncate description to keep labels concise
            if desc and len(label) > 60:
                label = f"{code} — {desc[:45]}…"
            items.append(AccountOptionSchema(
                code=code,
                description=desc,
                label=label,
                source=src,
            ))

    # Also add any sources not in the ordered list
    other_sources = {s for (s, _) in seen} - set(source_order)
    for src in sorted(other_sources):
        codes = sorted(c for (s, c) in seen if s == src)
        for code in codes:
            desc = seen.get((src, code))
            label = f"{code} — {desc}" if desc else code
            if desc and len(label) > 60:
                label = f"{code} — {desc[:45]}…"
            items.append(AccountOptionSchema(
                code=code,
                description=desc,
                label=label,
                source=src,
            ))

    return items
