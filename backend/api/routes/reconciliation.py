"""
Reconciliation run routes.

POST /api/v1/runs        — trigger a new reconciliation run
GET  /api/v1/runs/latest — get the most recent run summary
GET  /api/v1/runs/{id}   — get a specific run summary
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.api.schemas import RunSummarySchema
from backend.api.services.reconciliation_service import run_full_pipeline
from backend.db import get_session
from backend.models import ReconciliationRun

router = APIRouter(prefix="/runs", tags=["runs"])


def _to_schema(run: ReconciliationRun) -> RunSummarySchema:
    pct = (
        round(run.matched_count / run.total_transactions * 100, 1)
        if run.total_transactions > 0
        else 0.0
    )
    return RunSummarySchema(
        id=run.id,
        period=run.period,
        status=run.status,
        total_transactions=run.total_transactions,
        matched_count=run.matched_count,
        unresolved_count=run.unresolved_count,
        reconciliation_pct=pct,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.post("", response_model=RunSummarySchema, status_code=201)
def trigger_run(
    period: str = "2026-11",
    session: Session = Depends(get_session),
) -> RunSummarySchema:
    """Trigger ingestion and reconciliation for the given period."""
    run = run_full_pipeline(session, period)
    return _to_schema(run)


@router.get("/latest", response_model=RunSummarySchema)
def get_latest_run(session: Session = Depends(get_session)) -> RunSummarySchema:
    """Return the most recently created reconciliation run."""
    run = session.exec(
        select(ReconciliationRun).order_by(ReconciliationRun.created_at.desc())  # type: ignore[arg-type]
    ).first()
    if run is None:
        raise HTTPException(status_code=404, detail="No reconciliation run found. POST /api/v1/runs to create one.")
    return _to_schema(run)


@router.get("/{run_id}", response_model=RunSummarySchema)
def get_run(run_id: str, session: Session = Depends(get_session)) -> RunSummarySchema:
    """Return a specific reconciliation run by ID."""
    run = session.get(ReconciliationRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return _to_schema(run)
