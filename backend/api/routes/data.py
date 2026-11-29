"""
Data source routes.

GET /api/v1/data/sources  — ingestion summary for all sources in the latest run
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.api.schemas import IngestionSourceSchema
from backend.db import get_session
from backend.models import IngestionSummary, ReconciliationRun
from backend.models.enums import RunStatus

router = APIRouter(prefix="/data", tags=["data"])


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
