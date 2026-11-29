"""
Exception (Spotlight) routes.

GET /api/v1/exceptions        — list all exceptions for the latest run
GET /api/v1/exceptions/{id}   — get exception detail including linked transactions
"""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.api.schemas import ExceptionDetailSchema, ExceptionListItemSchema, TransactionSchema
from backend.db import get_session
from backend.models import ReconciliationException, ReconciliationRun, Transaction
from backend.models.enums import ExceptionStatus, ExceptionType, Materiality, RunStatus

router = APIRouter(prefix="/exceptions", tags=["exceptions"])


def _enrich_list_item(
    exc: ReconciliationException, session: Session
) -> ExceptionListItemSchema:
    """Add denormalized primary transaction fields for Spotlight list view."""
    primary: Optional[Transaction] = None
    if exc.primary_transaction_id:
        primary = session.get(Transaction, exc.primary_transaction_id)

    return ExceptionListItemSchema(
        id=exc.id,
        run_id=exc.run_id,
        preliminary_type=exc.preliminary_type,
        status=exc.status,
        materiality=exc.materiality,
        total_exposure=exc.total_exposure,
        primary_transaction_id=exc.primary_transaction_id,
        source=primary.source if primary else None,
        transaction_date=primary.transaction_date if primary else None,
        description=primary.description if primary else None,
        reference=primary.reference if primary else None,
        created_at=exc.created_at,
    )


@router.get("", response_model=list[ExceptionListItemSchema])
def list_exceptions(
    run_id: Optional[str] = None,
    status: Optional[ExceptionStatus] = None,
    materiality: Optional[Materiality] = None,
    session: Session = Depends(get_session),
) -> list[ExceptionListItemSchema]:
    """
    List exceptions for a run (defaults to latest completed run).
    Supports optional filtering by status and materiality.
    """
    # Resolve run
    if run_id is None:
        latest_run = session.exec(
            select(ReconciliationRun)
            .where(ReconciliationRun.status == RunStatus.COMPLETE)
            .order_by(ReconciliationRun.created_at.desc())  # type: ignore[arg-type]
        ).first()
        if latest_run is None:
            return []
        run_id = latest_run.id

    query = select(ReconciliationException).where(ReconciliationException.run_id == run_id)
    if status:
        query = query.where(ReconciliationException.status == status)
    if materiality:
        query = query.where(ReconciliationException.materiality == materiality)

    exceptions = session.exec(query).all()
    return [_enrich_list_item(exc, session) for exc in exceptions]


@router.get("/{exception_id}", response_model=ExceptionDetailSchema)
def get_exception(
    exception_id: str, session: Session = Depends(get_session)
) -> ExceptionDetailSchema:
    """Get full exception detail including all linked transaction records."""
    exc = session.get(ReconciliationException, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")

    # Load linked transactions
    txn_ids: list[str] = json.loads(exc.transaction_ids) if exc.transaction_ids else []
    txns = [session.get(Transaction, tid) for tid in txn_ids]
    txns = [t for t in txns if t is not None]

    return ExceptionDetailSchema(
        id=exc.id,
        run_id=exc.run_id,
        preliminary_type=exc.preliminary_type,
        status=exc.status,
        materiality=exc.materiality,
        total_exposure=exc.total_exposure,
        primary_transaction_id=exc.primary_transaction_id,
        created_at=exc.created_at,
        transactions=[
            TransactionSchema(
                id=t.id,
                source=t.source,
                transaction_date=t.transaction_date,
                amount=t.amount,
                reference=t.reference,
                description=t.description,
                account_code=t.account_code,
                entity_id=t.entity_id,
            )
            for t in txns
        ],
    )
