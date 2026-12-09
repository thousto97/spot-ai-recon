"""
Resolution routes — Phase 4.

POST /api/v1/exceptions/{id}/resolve   — human resolution action
GET  /api/v1/resolutions               — list all resolutions (Resolutions page)
GET  /api/v1/resolutions/{id}          — single resolution detail
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.api.schemas import HumanResolutionSchema, ResolveRequestSchema
from backend.api.services.resolution_service import resolve_exception
from backend.db import get_session
from backend.models import HumanResolution, ReconciliationException
from backend.models.enums import ExceptionType

router = APIRouter(tags=["resolutions"])


@router.post(
    "/exceptions/{exception_id}/resolve",
    response_model=HumanResolutionSchema,
    status_code=200,
)
def post_resolve_exception(
    exception_id: str,
    body: ResolveRequestSchema,
    session: Session = Depends(get_session),
) -> HumanResolutionSchema:
    """
    Apply a human resolution decision to an investigated exception.

    - APPROVED: accepts Spot's recommendation → RESOLVED
    - MODIFIED: human modifies the resolution → RESOLVED
    - REJECTED: human rejects Spot's finding → RESOLVED
    - ESCALATED_BY_HUMAN: escalate for further review → ESCALATED (not resolved)
    """
    result = resolve_exception(
        exception_id=exception_id,
        action=body.action,
        rationale=body.rationale,
        final_resolution_summary=body.final_resolution_summary,
        session=session,
        final_accounting_treatment=body.final_accounting_treatment,
        actor=body.actor,
        resolution_type=body.resolution_type,
        from_account_code=body.from_account_code,
        to_account_code=body.to_account_code,
        treatment_amount=body.treatment_amount,
        treatment_memo=body.treatment_memo,
    )
    return HumanResolutionSchema(**result)


@router.get("/resolutions", response_model=list[HumanResolutionSchema])
def list_resolutions(
    session: Session = Depends(get_session),
) -> list[HumanResolutionSchema]:
    """
    Return all human resolutions for the Resolutions page.
    Newest first. Includes denormalized exception context.
    """
    resolutions = session.exec(
        select(HumanResolution).order_by(HumanResolution.resolved_at.desc())  # type: ignore[arg-type]
    ).all()

    result = []
    for res in resolutions:
        exc = session.get(ReconciliationException, res.exception_id)
        schema = HumanResolutionSchema(
            id=res.id,
            exception_id=res.exception_id,
            investigation_id=res.investigation_id,
            actor=res.actor,
            action=res.action,
            resolution_type=res.resolution_type,
            rationale=res.rationale,
            final_resolution_summary=res.final_resolution_summary,
            final_accounting_treatment=res.final_accounting_treatment,
            from_account_code=res.from_account_code,
            to_account_code=res.to_account_code,
            treatment_amount=res.treatment_amount,
            treatment_memo=res.treatment_memo,
            je_validated=res.je_validated,
            je_validation_notes=res.je_validation_notes,
            ai_root_cause_snapshot=res.ai_root_cause_snapshot,
            ai_confidence_snapshot=res.ai_confidence_snapshot,
            previous_status=res.previous_status,
            resulting_status=res.resulting_status,
            resolved_at=res.resolved_at,
            # Denormalized
            exception_type=exc.preliminary_type if exc else None,
            reference=_get_primary_ref(exc, session) if exc else None,
            entity_id=_get_primary_entity(exc, session) if exc else None,
            total_exposure=exc.total_exposure if exc else None,
        )
        result.append(schema)
    return result


@router.get("/resolutions/{resolution_id}", response_model=HumanResolutionSchema)
def get_resolution(
    resolution_id: str,
    session: Session = Depends(get_session),
) -> HumanResolutionSchema:
    """Return a single resolution by ID."""
    from fastapi import HTTPException
    res = session.get(HumanResolution, resolution_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Resolution not found")
    exc = session.get(ReconciliationException, res.exception_id)
    return HumanResolutionSchema(
        id=res.id,
        exception_id=res.exception_id,
        investigation_id=res.investigation_id,
        actor=res.actor,
        action=res.action,
        resolution_type=res.resolution_type,
        rationale=res.rationale,
        final_resolution_summary=res.final_resolution_summary,
        final_accounting_treatment=res.final_accounting_treatment,
        from_account_code=res.from_account_code,
        to_account_code=res.to_account_code,
        treatment_amount=res.treatment_amount,
        treatment_memo=res.treatment_memo,
        je_validated=res.je_validated,
        je_validation_notes=res.je_validation_notes,
        ai_root_cause_snapshot=res.ai_root_cause_snapshot,
        ai_confidence_snapshot=res.ai_confidence_snapshot,
        previous_status=res.previous_status,
        resulting_status=res.resulting_status,
        resolved_at=res.resolved_at,
        exception_type=exc.preliminary_type if exc else None,
        reference=_get_primary_ref(exc, session) if exc else None,
        entity_id=_get_primary_entity(exc, session) if exc else None,
        total_exposure=exc.total_exposure if exc else None,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_primary_ref(exc: ReconciliationException, session: Session) -> str | None:
    """Get reference from the primary transaction of an exception."""
    if not exc or not exc.primary_transaction_id:
        return None
    from backend.models.transaction import Transaction
    txn = session.get(Transaction, exc.primary_transaction_id)
    return txn.reference if txn else None


def _get_primary_entity(exc: ReconciliationException, session: Session) -> str | None:
    """Get entity_id from the primary transaction of an exception."""
    if not exc or not exc.primary_transaction_id:
        return None
    from backend.models.transaction import Transaction
    txn = session.get(Transaction, exc.primary_transaction_id)
    return txn.entity_id if txn else None
