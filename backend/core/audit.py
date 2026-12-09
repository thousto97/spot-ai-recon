"""
Audit service — Phase 4.

Provides append-only audit event creation.

NEVER updates existing audit records.
Each call to append_event() creates a new AuditLog row.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Optional

from sqlmodel import Session

from backend.models.audit_log import AuditLog
from backend.models.enums import AuditEventType, ExceptionStatus

# Actor constants
ACTOR_SYSTEM = "SYSTEM"
ACTOR_SPOT_AI = "SPOT_AI"
DEFAULT_HUMAN_ACTOR = "Demo Accountant"


def append_event(
    session: Session,
    event_type: AuditEventType,
    actor: str,
    summary: str,
    *,
    exception_id: Optional[str] = None,
    investigation_id: Optional[str] = None,
    resolution_id: Optional[str] = None,
    previous_status: Optional[ExceptionStatus] = None,
    new_status: Optional[ExceptionStatus] = None,
    metadata: Optional[dict] = None,
    commit: bool = False,
) -> AuditLog:
    """
    Append a new audit event.

    This function ONLY adds new records — it never reads or updates existing ones.
    The append-only guarantee is enforced by never calling session.merge() or
    session.query().update() on AuditLog records.

    Parameters
    ----------
    session:    Active SQLModel session.
    event_type: Type of event (from AuditEventType enum).
    actor:      Who caused this event ("SYSTEM", "SPOT_AI", or human name).
    summary:    Human-readable description of the event.
    commit:     If True, commit the session after adding. Default False
                (let the caller manage the transaction).
    """
    event = AuditLog(
        id=str(uuid.uuid4()),
        event_type=event_type,
        actor=actor,
        exception_id=exception_id,
        investigation_id=investigation_id,
        resolution_id=resolution_id,
        previous_status=previous_status,
        new_status=new_status,
        summary=summary,
        metadata_json=json.dumps(metadata) if metadata else None,
        occurred_at=datetime.utcnow(),
    )
    session.add(event)
    if commit:
        session.commit()
        session.refresh(event)
    return event
