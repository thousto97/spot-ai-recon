"""
Exception (Spotlight) routes — Phase 2.

GET /api/v1/exceptions              — list exceptions with full filtering + sorting
GET /api/v1/exceptions/{id}         — exception detail with related transactions
GET /api/v1/exceptions/{id}/evidence — deterministic evidence bundle for Phase 3
"""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, col, select

from backend.api.schemas import (
    ArithmeticFact,
    EvidenceBundleSchema,
    ExceptionDetailSchema,
    ExceptionListItemSchema,
    TransactionSchema,
)
from backend.db import get_session
from backend.models import ReconciliationException, ReconciliationRun, Transaction
from backend.models.enums import ExceptionStatus, ExceptionType, Materiality, RunStatus, SourceSystem

router = APIRouter(prefix="/exceptions", tags=["exceptions"])

# Human-readable labels for exception types (used in evidence bundles)
_TYPE_LABELS = {
    ExceptionType.PROCESSOR_FEE: "Processor Fee",
    ExceptionType.DUPLICATE: "Duplicate Transaction",
    ExceptionType.MISSING_GL: "Missing GL Entry",
    ExceptionType.TIMING_DIFFERENCE: "Timing Difference",
    ExceptionType.AMBIGUOUS: "Ambiguous / Miscoded",
    ExceptionType.UNCLASSIFIED: "Unclassified",
}


def _txn_to_schema(t: Transaction) -> TransactionSchema:
    return TransactionSchema(
        id=t.id,
        source=t.source,
        transaction_date=t.transaction_date,
        amount=t.amount,
        reference=t.reference,
        description=t.description,
        account_code=t.account_code,
        entity_id=t.entity_id,
    )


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
        entity_id=primary.entity_id if primary else None,
        created_at=exc.created_at,
    )


def _build_arithmetic_facts(
    exc: ReconciliationException,
    primary_txns: list[Transaction],
    related_txns: list[Transaction],
) -> list[ArithmeticFact]:
    """Compute arithmetic facts for the evidence bundle from deterministic data."""
    facts_dict = json.loads(exc.deterministic_facts) if exc.deterministic_facts else {}
    result: list[ArithmeticFact] = []

    all_txns = primary_txns + related_txns
    if all_txns:
        gl_amounts = [t.amount for t in all_txns if t.source == SourceSystem.GL]
        bank_amounts = [t.amount for t in all_txns if t.source == SourceSystem.BANK]
        proc_amounts = [t.amount for t in all_txns if t.source == SourceSystem.PROCESSOR]

        if gl_amounts:
            result.append(ArithmeticFact(
                label="GL Total",
                value=f"${sum(abs(a) for a in gl_amounts):,.2f}",
            ))
        if bank_amounts:
            result.append(ArithmeticFact(
                label="Bank Total",
                value=f"${sum(abs(a) for a in bank_amounts):,.2f}",
            ))
        if gl_amounts and bank_amounts:
            variance = sum(abs(a) for a in gl_amounts) - sum(abs(a) for a in bank_amounts)
            result.append(ArithmeticFact(
                label="GL vs Bank Variance",
                value=f"${abs(variance):,.2f}",
                note="Positive = GL exceeds Bank" if variance > 0 else "Negative = Bank exceeds GL",
            ))

    # Exception-type-specific facts
    exc_type = exc.preliminary_type
    if exc_type == ExceptionType.PROCESSOR_FEE:
        if "fee_amount" in facts_dict:
            result.append(ArithmeticFact(
                label="Processor Fee",
                value=f"${facts_dict['fee_amount']:,.2f}" if isinstance(facts_dict.get("fee_amount"), (int, float)) else str(facts_dict.get("fee_amount", "")),
                note=f"{facts_dict.get('fee_pct', '')}% of gross" if facts_dict.get("fee_pct") else None,
            ))
    elif exc_type == ExceptionType.TIMING_DIFFERENCE:
        if "date_gap_days" in facts_dict:
            result.append(ArithmeticFact(
                label="Date Gap",
                value=f"{facts_dict['date_gap_days']} days",
                note=f"GL: {facts_dict.get('gl_date', '')} → {facts_dict.get('other_source', 'Other')}: {facts_dict.get('other_date', '')}",
            ))
    elif exc_type == ExceptionType.DUPLICATE:
        if "matched_peer_amount" in facts_dict:
            result.append(ArithmeticFact(
                label="Potential Duplicate Amount",
                value=f"${float(facts_dict['matched_peer_amount']):,.2f}",
                note="Amount matches already-reconciled GL entry",
            ))

    return result


@router.get("", response_model=list[ExceptionListItemSchema])
def list_exceptions(
    run_id: Optional[str] = None,
    type: Optional[ExceptionType] = None,
    status: Optional[ExceptionStatus] = None,
    materiality: Optional[Materiality] = None,
    source: Optional[SourceSystem] = None,
    search: Optional[str] = Query(default=None, description="Text search on description, reference, entity_id"),
    start_date: Optional[str] = Query(default=None, description="Filter by primary transaction date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(default=None, description="Filter by primary transaction date (YYYY-MM-DD)"),
    min_exposure: Optional[Decimal] = Query(default=None, description="Minimum total_exposure"),
    max_exposure: Optional[Decimal] = Query(default=None, description="Maximum total_exposure"),
    sort: Literal["exposure_desc", "exposure_asc", "date_desc", "date_asc", "materiality_desc", "type"] = Query(
        default="exposure_desc",
        description="Sort order. Default: exposure high→low",
    ),
    session: Session = Depends(get_session),
) -> list[ExceptionListItemSchema]:
    """
    List exceptions for a run with full filtering and sorting support.
    Defaults to the latest completed run.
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
    if type:
        query = query.where(ReconciliationException.preliminary_type == type)
    if min_exposure is not None:
        query = query.where(ReconciliationException.total_exposure >= min_exposure)
    if max_exposure is not None:
        query = query.where(ReconciliationException.total_exposure <= max_exposure)

    # Apply DB-level sorting
    if sort == "exposure_desc":
        query = query.order_by(ReconciliationException.total_exposure.desc())  # type: ignore[attr-defined]
    elif sort == "exposure_asc":
        query = query.order_by(ReconciliationException.total_exposure.asc())  # type: ignore[attr-defined]
    elif sort in ("date_desc", "date_asc"):
        query = query.order_by(ReconciliationException.created_at.desc() if sort == "date_desc" else ReconciliationException.created_at.asc())  # type: ignore[attr-defined]
    elif sort == "materiality_desc":
        # Sort by materiality: HIGH > MEDIUM > LOW using CASE-like ordering
        # We use the string values in reverse alphabetical order approximation;
        # a simple approach is to do it in Python after fetch
        pass  # handled post-fetch
    elif sort == "type":
        query = query.order_by(ReconciliationException.preliminary_type)  # type: ignore[attr-defined]

    exceptions = session.exec(query).all()

    # Post-fetch filtering and sorting that requires transaction data
    if search or source or start_date or end_date:
        from datetime import date as _date
        start_dt = _date.fromisoformat(start_date) if start_date else None
        end_dt = _date.fromisoformat(end_date) if end_date else None

        filtered = []
        for exc in exceptions:
            primary: Optional[Transaction] = None
            if exc.primary_transaction_id:
                primary = session.get(Transaction, exc.primary_transaction_id)

            if source and (primary is None or primary.source != source):
                continue
            if start_dt and (primary is None or primary.transaction_date < start_dt):
                continue
            if end_dt and (primary is None or primary.transaction_date > end_dt):
                continue
            if search:
                q = search.lower()
                desc_match = primary and primary.description and q in primary.description.lower()
                ref_match = primary and primary.reference and q in primary.reference.lower()
                entity_match = primary and primary.entity_id and q in primary.entity_id.lower()
                id_match = q in exc.id.lower()
                if not (desc_match or ref_match or entity_match or id_match):
                    continue
            filtered.append(exc)
        exceptions = filtered

    # Materiality sort (post-fetch, natural ordering HIGH > MEDIUM > LOW)
    if sort == "materiality_desc":
        _mat_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        exceptions = sorted(exceptions, key=lambda e: _mat_order.get(e.materiality.value, 3))

    return [_enrich_list_item(exc, session) for exc in exceptions]


@router.get("/{exception_id}", response_model=ExceptionDetailSchema)
def get_exception(
    exception_id: str, session: Session = Depends(get_session)
) -> ExceptionDetailSchema:
    """Get full exception detail including primary and related transaction records."""
    exc = session.get(ReconciliationException, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")

    # Load primary cluster transactions
    primary_ids: list[str] = json.loads(exc.transaction_ids) if exc.transaction_ids else []
    primary_txns = [session.get(Transaction, tid) for tid in primary_ids]
    primary_txns = [t for t in primary_txns if t is not None]

    # Load related evidence transactions
    related_ids: list[str] = json.loads(exc.related_transaction_ids) if exc.related_transaction_ids else []
    related_txns = [session.get(Transaction, tid) for tid in related_ids]
    related_txns = [t for t in related_txns if t is not None]

    facts_dict = json.loads(exc.deterministic_facts) if exc.deterministic_facts else {}

    return ExceptionDetailSchema(
        id=exc.id,
        run_id=exc.run_id,
        preliminary_type=exc.preliminary_type,
        status=exc.status,
        materiality=exc.materiality,
        total_exposure=exc.total_exposure,
        primary_transaction_id=exc.primary_transaction_id,
        created_at=exc.created_at,
        related_transaction_ids=related_ids,
        deterministic_facts=facts_dict,
        transactions=[_txn_to_schema(t) for t in primary_txns],
        related_transactions=[_txn_to_schema(t) for t in related_txns],
    )


@router.get("/{exception_id}/evidence", response_model=EvidenceBundleSchema)
def get_evidence_bundle(
    exception_id: str, session: Session = Depends(get_session)
) -> EvidenceBundleSchema:
    """
    Return the deterministic evidence bundle for a classified exception.

    This is entirely deterministic — no AI output is included.
    The bundle is the foundation for Phase 3 AI investigation.
    """
    exc = session.get(ReconciliationException, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")

    # Load run for period context
    run = session.get(ReconciliationRun, exc.run_id)

    # Load primary transactions
    primary_ids: list[str] = json.loads(exc.transaction_ids) if exc.transaction_ids else []
    primary_txns = [session.get(Transaction, tid) for tid in primary_ids]
    primary_txns = [t for t in primary_txns if t is not None]

    # Load related evidence transactions
    related_ids: list[str] = json.loads(exc.related_transaction_ids) if exc.related_transaction_ids else []
    related_txns = [session.get(Transaction, tid) for tid in related_ids]
    related_txns = [t for t in related_txns if t is not None]

    all_txns = primary_txns + related_txns

    # Collect context metadata
    source_systems = list({t.source for t in all_txns})
    references = list({t.reference for t in all_txns if t.reference})
    entities = list({t.entity_id for t in all_txns if t.entity_id})

    dates = [t.transaction_date for t in all_txns]
    date_range = {
        "earliest": str(min(dates)),
        "latest": str(max(dates)),
    } if dates else None

    facts_dict = json.loads(exc.deterministic_facts) if exc.deterministic_facts else {}
    classification_method = facts_dict.get("classification_method", "UNKNOWN")

    # Build arithmetic facts
    arithmetic_facts = _build_arithmetic_facts(exc, primary_txns, related_txns)

    return EvidenceBundleSchema(
        exception_id=exc.id,
        exception_type=exc.preliminary_type,
        materiality=exc.materiality,
        total_exposure=exc.total_exposure,
        status=exc.status,
        primary_transactions=[_txn_to_schema(t) for t in primary_txns],
        related_transactions=[_txn_to_schema(t) for t in related_txns],
        source_systems=source_systems,
        references=references,
        entities=entities,
        date_range=date_range,
        classification_method=classification_method,
        deterministic_facts=facts_dict,
        arithmetic_facts=arithmetic_facts,
        period=run.period if run else None,
    )
