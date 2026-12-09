"""
Audit Trail routes — Phase 4 / Polish.

GET /api/v1/audit                  — paginated audit events (Audit Trail page)
GET /api/v1/audit/exception/{id}   — events for a specific exception

Polish additions:
  - `scope` parameter: "human_ai" (default, filters to SPOT_AI + human actors),
    "all", "human", "spot_ai", "system"
  - `search` parameter: matches against reference, exception_id, summary
  - pagination: `page` + `page_size` (default 25)
  - `total` count in response headers (X-Total-Count)
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Response
from sqlmodel import Session, select

from backend.api.schemas import AuditLogEntrySchema
from backend.db import get_session
from backend.models.audit_log import AuditLog
from backend.models.enums import AuditEventType
from backend.models.exception import ReconciliationException
from backend.models.transaction import Transaction

router = APIRouter(prefix="/audit", tags=["audit"])

# ---------------------------------------------------------------------------
# Actor scope helpers
# ---------------------------------------------------------------------------

_HUMAN_AI_ACTORS = {"SPOT_AI"}  # human actors are anything that is not SYSTEM or SPOT_AI
_SYSTEM_ACTOR = "SYSTEM"
_SPOT_AI_ACTOR = "SPOT_AI"


@router.get("", response_model=list[AuditLogEntrySchema])
def list_audit_events(
    response: Response,
    actor: Optional[str] = None,
    event_type: Optional[AuditEventType] = None,
    exception_id: Optional[str] = None,
    scope: str = "human_ai",  # human_ai | all | human | spot_ai | system
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
    session: Session = Depends(get_session),
) -> list[AuditLogEntrySchema]:
    """
    Return paginated audit events, most recent first.

    scope values:
      human_ai  — Spot AI + human decisions (default, hides SYSTEM noise)
      all       — all events including SYSTEM
      human     — human decisions only (not SYSTEM, not SPOT_AI)
      spot_ai   — Spot AI investigations only
      system    — SYSTEM events only

    search: matches against audit summary text (case-insensitive).
    """
    query = select(AuditLog).order_by(AuditLog.occurred_at.desc())  # type: ignore[arg-type]

    # Explicit actor override (from legacy filter) takes precedence over scope
    if actor:
        query = query.where(AuditLog.actor == actor)
    else:
        # Apply scope filter
        if scope == "human_ai":
            query = query.where(AuditLog.actor != _SYSTEM_ACTOR)
        elif scope == "human":
            query = query.where(AuditLog.actor != _SYSTEM_ACTOR).where(AuditLog.actor != _SPOT_AI_ACTOR)
        elif scope == "spot_ai":
            query = query.where(AuditLog.actor == _SPOT_AI_ACTOR)
        elif scope == "system":
            query = query.where(AuditLog.actor == _SYSTEM_ACTOR)
        # scope == "all": no additional filter

    if event_type:
        query = query.where(AuditLog.event_type == event_type)
    if exception_id:
        query = query.where(AuditLog.exception_id == exception_id)

    # Count for pagination header (before slicing)
    all_events = session.exec(query).all()

    # Text search (post-fetch since SQLite has limited text functions)
    if search:
        q = search.lower()
        filtered = []
        for evt in all_events:
            if q in (evt.summary or '').lower():
                filtered.append(evt)
                continue
            # Also match against exception reference (enriched later)
            if evt.exception_id and q in evt.exception_id.lower():
                filtered.append(evt)
                continue
        # Try reference match via transaction lookup for searched events
        # (do it once upfront for efficiency)
        matched_refs = _events_matching_reference(q, all_events, session)
        for evt in matched_refs:
            if evt not in filtered:
                filtered.append(evt)
        all_events = filtered

    total = len(all_events)
    response.headers["X-Total-Count"] = str(total)

    # Paginate
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    start = (page - 1) * page_size
    page_events = all_events[start: start + page_size]

    return [_enrich_event(e, session) for e in page_events]


def _events_matching_reference(search_q: str, events: list, session: Session) -> list:
    """Return events whose enriched reference matches the search query."""
    matched = []
    checked_exc_ids: dict[str, str | None] = {}
    for evt in events:
        if not evt.exception_id:
            continue
        exc_id = evt.exception_id
        if exc_id not in checked_exc_ids:
            exc = session.get(ReconciliationException, exc_id)
            ref = None
            if exc and exc.primary_transaction_id:
                txn = session.get(Transaction, exc.primary_transaction_id)
                if txn:
                    ref = txn.reference
            checked_exc_ids[exc_id] = ref
        ref = checked_exc_ids.get(exc_id)
        if ref and search_q in ref.lower():
            matched.append(evt)
    return matched


@router.get("/exception/{exception_id}", response_model=list[AuditLogEntrySchema])
def get_exception_audit_trail(
    exception_id: str,
    session: Session = Depends(get_session),
) -> list[AuditLogEntrySchema]:
    """Return all audit events for a specific exception, oldest first."""
    from fastapi import HTTPException
    exc = session.get(ReconciliationException, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")

    events = session.exec(
        select(AuditLog)
        .where(AuditLog.exception_id == exception_id)
        .order_by(AuditLog.occurred_at)  # type: ignore[arg-type]
    ).all()

    return [_enrich_event(e, session) for e in events]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _enrich_event(event: AuditLog, session: Session) -> AuditLogEntrySchema:
    """Add denormalized reference/type fields for display."""
    reference: Optional[str] = None
    exception_type = None

    if event.exception_id:
        exc = session.get(ReconciliationException, event.exception_id)
        if exc:
            exception_type = exc.preliminary_type
            if exc.primary_transaction_id:
                txn = session.get(Transaction, exc.primary_transaction_id)
                if txn:
                    reference = txn.reference

    return AuditLogEntrySchema(
        id=event.id,
        event_type=event.event_type,
        actor=event.actor,
        exception_id=event.exception_id,
        investigation_id=event.investigation_id,
        resolution_id=event.resolution_id,
        previous_status=event.previous_status,
        new_status=event.new_status,
        summary=event.summary,
        occurred_at=event.occurred_at,
        reference=reference,
        exception_type=exception_type,
    )
