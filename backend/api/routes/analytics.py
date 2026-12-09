"""
Analytics routes — Phase 2 / Phase 3 / Polish.

GET /api/v1/analytics/exceptions — exception type/materiality breakdown, investigation metrics,
                                    and work-queue counts + exposures for the Dashboard.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.api.schemas import ExceptionAnalyticsSchema, ExceptionTypeBreakdown
from backend.db import get_session
from backend.models import ReconciliationException, ReconciliationRun
from backend.models.enums import ExceptionStatus, ExceptionType, RunStatus

router = APIRouter(prefix="/analytics", tags=["analytics"])

_TYPE_LABELS = {
    ExceptionType.PROCESSOR_FEE: "Processor Fee",
    ExceptionType.DUPLICATE: "Duplicate",
    ExceptionType.MISSING_GL: "Missing GL",
    ExceptionType.TIMING_DIFFERENCE: "Timing Difference",
    ExceptionType.AMBIGUOUS: "Ambiguous",
    ExceptionType.UNCLASSIFIED: "Unclassified",
}


@router.get("/exceptions", response_model=ExceptionAnalyticsSchema)
def get_exception_analytics(
    run_id: Optional[str] = None,
    session: Session = Depends(get_session),
) -> ExceptionAnalyticsSchema:
    """
    Return exception breakdown by type and materiality for the Dashboard.
    Defaults to the latest completed run.
    """
    if run_id is None:
        latest_run = session.exec(
            select(ReconciliationRun)
            .where(ReconciliationRun.status == RunStatus.COMPLETE)
            .order_by(ReconciliationRun.created_at.desc())  # type: ignore[arg-type]
        ).first()
        if latest_run is None:
            return ExceptionAnalyticsSchema(
                run_id="",
                period="",
                total_exceptions=0,
                total_exposure=Decimal("0.00"),
                high_materiality_count=0,
                by_type=[],
                by_materiality={"LOW": 0, "MEDIUM": 0, "HIGH": 0},
            )
        active_run = latest_run
    else:
        run_obj = session.get(ReconciliationRun, run_id)
        active_run = run_obj

    all_exceptions = session.exec(
        select(ReconciliationException).where(
            ReconciliationException.run_id == active_run.id
        )
    ).all()

    # Aggregate by type
    type_counts: dict[ExceptionType, int] = {}
    type_exposure: dict[ExceptionType, Decimal] = {}
    for exc in all_exceptions:
        t = exc.preliminary_type
        type_counts[t] = type_counts.get(t, 0) + 1
        type_exposure[t] = type_exposure.get(t, Decimal("0.00")) + exc.total_exposure

    by_type = [
        ExceptionTypeBreakdown(
            exception_type=exc_type,
            label=_TYPE_LABELS.get(exc_type, exc_type.value),
            count=type_counts.get(exc_type, 0),
            total_exposure=type_exposure.get(exc_type, Decimal("0.00")),
        )
        for exc_type in ExceptionType
        if type_counts.get(exc_type, 0) > 0
    ]

    # Sort by count descending
    by_type.sort(key=lambda x: x.count, reverse=True)

    # Aggregate by materiality
    mat_counts: dict[str, int] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    for exc in all_exceptions:
        mat_counts[exc.materiality.value] = mat_counts.get(exc.materiality.value, 0) + 1

    total_exposure = sum(e.total_exposure for e in all_exceptions)
    high_materiality_count = mat_counts.get("HIGH", 0)

    # Phase 3/4 — investigation and resolution status counts
    # "investigated" = any status beyond NEW (status was set by investigation_service)
    investigated_count = sum(
        1 for e in all_exceptions
        if e.status not in (ExceptionStatus.NEW,)
    )
    ready_for_review_count = sum(1 for e in all_exceptions if e.status == ExceptionStatus.READY_FOR_REVIEW)
    requires_review_count = sum(1 for e in all_exceptions if e.status == ExceptionStatus.REQUIRES_REVIEW)
    escalated_count = sum(1 for e in all_exceptions if e.status == ExceptionStatus.ESCALATED)
    resolved_count = sum(1 for e in all_exceptions if e.status == ExceptionStatus.RESOLVED)

    # Polish — work-queue: needs_investigation = active (not RESOLVED) exceptions still in NEW status
    # (These have never had an AI investigation and require accountant attention)
    from backend.models.investigation import InvestigationResult
    investigated_ids = set(
        session.exec(
            select(InvestigationResult.exception_id).where(
                InvestigationResult.exception_id.in_(  # type: ignore[attr-defined]
                    [e.id for e in all_exceptions]
                )
            )
        ).all()
    )

    needs_investigation = [
        e for e in all_exceptions
        if e.id not in investigated_ids and e.status != ExceptionStatus.RESOLVED
    ]
    needs_investigation_count = len(needs_investigation)
    needs_investigation_exposure = sum(e.total_exposure for e in needs_investigation)

    rfr_exc = [e for e in all_exceptions if e.status == ExceptionStatus.READY_FOR_REVIEW]
    rqr_exc = [e for e in all_exceptions if e.status == ExceptionStatus.REQUIRES_REVIEW]
    esc_exc = [e for e in all_exceptions if e.status == ExceptionStatus.ESCALATED]

    return ExceptionAnalyticsSchema(
        run_id=active_run.id,
        period=active_run.period,
        total_exceptions=len(all_exceptions),
        total_exposure=total_exposure,
        high_materiality_count=high_materiality_count,
        by_type=by_type,
        by_materiality=mat_counts,
        investigated_count=investigated_count,
        ready_for_review_count=ready_for_review_count,
        requires_review_count=requires_review_count,
        escalated_count=escalated_count,
        resolved_count=resolved_count,
        needs_investigation_count=needs_investigation_count,
        needs_investigation_exposure=needs_investigation_exposure,
        ready_for_review_exposure=sum(e.total_exposure for e in rfr_exc),
        requires_review_exposure=sum(e.total_exposure for e in rqr_exc),
        escalated_exposure=sum(e.total_exposure for e in esc_exc),
    )
