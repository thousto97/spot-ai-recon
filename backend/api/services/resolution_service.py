"""
Resolution service — Phase 4 + Structured Accounting Treatment.

Orchestrates the human resolution workflow:

  1. Validate the exception is in a resolvable state
  2. Validate action-specific requirements
  3. Require InvestigationResult for APPROVED / MODIFIED / REJECTED
  4. Validate reclassification fields (from ≠ to for RECLASSIFICATION type)
  5. Run deterministic JE validation if accounting treatment provided
     - APPROVED, MODIFIED, or RESOLVED_MANUALLY with a parseable but unbalanced JE → HTTP 422 (blocked)
     - No JE provided → allowed (not every exception requires a journal entry)
  6. Create HumanResolution record
  7. Update exception status
  8. Append audit event(s)
  9. Return resolution schema

Status transitions:
  APPROVED          → RESOLVED
  MODIFIED          → RESOLVED
  REJECTED          → RESOLVED (with human-authored rationale)
  ESCALATED_BY_HUMAN → ESCALATED (NOT resolved)

Human override principle:
  Only a HumanResolution record can produce RESOLVED status.
  AI investigations can NEVER set RESOLVED.
  Audit log captures both AI and human events separately.

JE validation control:
  If APPROVED or MODIFIED supplies an accounting treatment that the deterministic
  validator can parse but determines is unbalanced, the resolution is BLOCKED
  (HTTP 422). The exception status is not changed, and no HumanResolution record
  is created. The accountant must correct the entry or escalate instead.

  If no accounting treatment is supplied at all, this is permitted — not every
  exception requires a journal entry. The resolution proceeds without JE
  validation.

Actor:
  V1 uses a default "Demo Accountant" actor.
  Production implementations would supply actor from authentication/SSO context.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime

from fastapi import HTTPException
from sqlmodel import Session, select

from backend.core.audit import ACTOR_SPOT_AI, DEFAULT_HUMAN_ACTOR, append_event
from backend.core.je_validator import validate_journal_entry
from backend.models.audit_log import AuditLog
from backend.models.enums import (
    AuditEventType,
    ExceptionStatus,
    ResolutionAction,
)
from backend.models.exception import ReconciliationException
from backend.models.investigation import InvestigationResult
from backend.models.resolution import HumanResolution

# Statuses from which a human resolution is allowed
_RESOLVABLE_STATUSES = {
    ExceptionStatus.INVESTIGATED,
    ExceptionStatus.READY_FOR_REVIEW,
    ExceptionStatus.REQUIRES_REVIEW,
    ExceptionStatus.ESCALATED,
    ExceptionStatus.NEW,  # allow direct escalation before investigation
}

# Actions that explicitly reference a Spot investigation (require InvestigationResult)
_INVESTIGATION_REQUIRED_ACTIONS = {
    ResolutionAction.APPROVED,
    ResolutionAction.MODIFIED,
    ResolutionAction.REJECTED,
}

# Actions that do NOT require an AI investigation (direct human actions)
_NO_INVESTIGATION_ACTIONS = {
    ResolutionAction.ESCALATED_BY_HUMAN,
    ResolutionAction.RESOLVED_MANUALLY,
}

# Actions that require deterministic JE validation when treatment is supplied
_JE_BLOCKING_ACTIONS = {
    ResolutionAction.APPROVED,
    ResolutionAction.MODIFIED,
    ResolutionAction.RESOLVED_MANUALLY,  # JE blocking applies to manual resolutions too
}


def _get_exception(exception_id: str, session: Session) -> ReconciliationException:
    exc = session.get(ReconciliationException, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")
    return exc


def _get_investigation(
    exception_id: str, session: Session
) -> InvestigationResult | None:
    return session.exec(
        select(InvestigationResult).where(
            InvestigationResult.exception_id == exception_id
        )
    ).first()


def _status_for_action(action: ResolutionAction) -> ExceptionStatus:
    """Determine resulting exception status from action type."""
    if action == ResolutionAction.ESCALATED_BY_HUMAN:
        return ExceptionStatus.ESCALATED
    # APPROVED, MODIFIED, REJECTED, RESOLVED_MANUALLY all close the exception
    return ExceptionStatus.RESOLVED


def _audit_event_for_action(action: ResolutionAction) -> AuditEventType:
    mapping = {
        ResolutionAction.APPROVED: AuditEventType.RESOLUTION_APPROVED,
        ResolutionAction.MODIFIED: AuditEventType.RESOLUTION_MODIFIED,
        ResolutionAction.REJECTED: AuditEventType.FINDING_REJECTED,
        ResolutionAction.ESCALATED_BY_HUMAN: AuditEventType.HUMAN_ESCALATED,
        ResolutionAction.RESOLVED_MANUALLY: AuditEventType.MANUAL_RESOLUTION,
    }
    return mapping[action]


def resolve_exception(
    exception_id: str,
    action: ResolutionAction,
    rationale: str,
    final_resolution_summary: str,
    session: Session,
    final_accounting_treatment: str | None = None,
    actor: str = DEFAULT_HUMAN_ACTOR,
    resolution_type=None,          # Optional[ResolutionType]
    from_account_code: str | None = None,
    to_account_code: str | None = None,
    treatment_amount=None,         # Optional[Decimal]
    treatment_memo: str | None = None,
) -> dict:
    """
    Apply a human resolution decision to a reconciliation exception.

    Parameters
    ----------
    exception_id:               ID of the exception.
    action:                     APPROVED / MODIFIED / REJECTED / ESCALATED_BY_HUMAN.
    rationale:                  Human justification (required for all actions).
    final_resolution_summary:   Human-authored summary of the final decision.
    session:                    Active SQLModel session.
    final_accounting_treatment: Human-approved final treatment (optional).
    actor:                      Human actor name. V1 defaults to "Demo Accountant".

    Returns
    -------
    dict  Matching HumanResolutionSchema.

    Raises
    ------
    HTTPException 404: exception not found
    HTTPException 409: exception already resolved
    HTTPException 422: validation failure (including unbalanced JE for APPROVED/MODIFIED)
    """
    # 1. Load exception
    exc = _get_exception(exception_id, session)

    # 2. Check already resolved
    if exc.status == ExceptionStatus.RESOLVED:
        raise HTTPException(
            status_code=409,
            detail="This exception is already resolved. Use the Audit Trail to review the decision.",
        )

    # 3. Validate it's in a resolvable state
    if exc.status not in _RESOLVABLE_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"Exception status '{exc.status.value}' does not allow resolution.",
        )

    # 4. Validate action-specific requirements
    if not rationale or not rationale.strip():
        raise HTTPException(
            status_code=422,
            detail="A rationale is required for all resolution actions.",
        )

    if not final_resolution_summary or not final_resolution_summary.strip():
        raise HTTPException(
            status_code=422,
            detail="A final resolution summary is required.",
        )

    if action == ResolutionAction.MODIFIED and not final_accounting_treatment:
        raise HTTPException(
            status_code=422,
            detail="MODIFIED resolution requires a final_accounting_treatment.",
        )

    # Validate reclassification fields
    if resolution_type is not None:
        from backend.models.enums import ResolutionType
        if resolution_type == ResolutionType.RECLASSIFICATION:
            if from_account_code and to_account_code and from_account_code == to_account_code:
                raise HTTPException(
                    status_code=422,
                    detail="From Account and To Account must be different for a reclassification.",
                )

    # 5. Load related investigation
    investigation = _get_investigation(exception_id, session)

    # 6. Enforce investigation requirement for APPROVED / MODIFIED / REJECTED
    #    These actions explicitly operate on Spot's finding/recommendation.
    #    ESCALATED_BY_HUMAN can proceed without an investigation (direct human escalation).
    if action in _INVESTIGATION_REQUIRED_ACTIONS and investigation is None:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Action '{action.value}' requires a completed Spot investigation. "
                "Investigate this exception with Spot first, or escalate directly instead."
            ),
        )

    # 7. Validate accounting treatment JE if provided
    #    For APPROVED / MODIFIED: a parseable but unbalanced entry BLOCKS the resolution.
    #    For REJECTED / ESCALATED_BY_HUMAN: JE validation is advisory only (not blocking).
    je_validated = False
    je_notes: str | None = None

    treatment_to_validate = final_accounting_treatment

    # For APPROVED without an explicit treatment, snapshot and validate AI's proposal
    if (
        action == ResolutionAction.APPROVED
        and not treatment_to_validate
        and investigation
        and investigation.proposed_accounting_treatment
    ):
        treatment_to_validate = investigation.proposed_accounting_treatment

    if treatment_to_validate:
        je_result = validate_journal_entry(treatment_to_validate)
        je_validated = je_result.je_validated
        je_notes = je_result.notes

        # BLOCK unbalanced JE for APPROVED / MODIFIED — this is a hard accounting control
        if action in _JE_BLOCKING_ACTIONS and not je_validated:
            # Only block if the validator actually parsed debit/credit structure
            # (je_notes will indicate "not balanced" vs "unverifiable")
            if je_result.total_debits > 0 or je_result.total_credits > 0:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"The proposed accounting treatment is not balanced and cannot be approved. "
                        f"{je_result.notes} "
                        "Correct the journal entry or choose Escalate instead."
                    ),
                )
            # Unverifiable structure (no parseable Dr/Cr amounts): allow with warning note

        # Assign the validated treatment back for storage
        if action == ResolutionAction.APPROVED and not final_accounting_treatment:
            final_accounting_treatment = treatment_to_validate

    # 8. Determine status transition
    previous_status = exc.status
    resulting_status = _status_for_action(action)

    # 9. Create HumanResolution record
    resolution = HumanResolution(
        id=str(uuid.uuid4()),
        exception_id=exception_id,
        investigation_id=investigation.id if investigation else None,
        actor=actor,
        action=action,
        resolution_type=resolution_type,
        rationale=rationale.strip(),
        final_resolution_summary=final_resolution_summary.strip(),
        final_accounting_treatment=final_accounting_treatment,
        from_account_code=from_account_code,
        to_account_code=to_account_code,
        treatment_amount=treatment_amount,
        treatment_memo=treatment_memo,
        je_validated=je_validated,
        je_validation_notes=je_notes,
        ai_root_cause_snapshot=investigation.root_cause if investigation else None,
        ai_confidence_snapshot=investigation.confidence if investigation else None,
        previous_status=previous_status,
        resulting_status=resulting_status,
        resolved_at=datetime.utcnow(),
    )
    session.add(resolution)

    # 10. Update exception status
    exc.status = resulting_status
    session.add(exc)

    # 11. Append audit events
    audit_event_type = _audit_event_for_action(action)
    action_label = {
        ResolutionAction.APPROVED: "approved Spot's recommendation",
        ResolutionAction.MODIFIED: "modified and approved the resolution",
        ResolutionAction.REJECTED: "rejected Spot's finding",
        ResolutionAction.ESCALATED_BY_HUMAN: "escalated for further review",
        ResolutionAction.RESOLVED_MANUALLY: "resolved manually without AI investigation",
    }[action]

    append_event(
        session=session,
        event_type=audit_event_type,
        actor=actor,
        summary=f"{actor} {action_label}. {final_resolution_summary[:200]}",
        exception_id=exception_id,
        investigation_id=investigation.id if investigation else None,
        resolution_id=resolution.id,
        previous_status=previous_status,
        new_status=resulting_status,
        metadata={
            "action": action.value,
            "je_validated": je_validated,
            "ai_root_cause": investigation.root_cause.value if investigation else None,
            "ai_confidence": investigation.confidence if investigation else None,
        },
    )

    if resulting_status == ExceptionStatus.RESOLVED:
        _action_resolved_labels = {
            ResolutionAction.APPROVED: "approved Spot's recommendation",
            ResolutionAction.MODIFIED: "modified and approved the resolution",
            ResolutionAction.REJECTED: "rejected Spot's finding and closed the exception",
            ResolutionAction.RESOLVED_MANUALLY: "resolved manually without AI investigation",
        }
        resolved_label = _action_resolved_labels.get(action, action.value)
        append_event(
            session=session,
            event_type=AuditEventType.EXCEPTION_RESOLVED,
            actor=actor,
            summary=f"Exception closed — {actor} {resolved_label}.",
            exception_id=exception_id,
            resolution_id=resolution.id,
            previous_status=previous_status,
            new_status=resulting_status,
        )

    session.commit()
    session.refresh(resolution)

    return _build_resolution_schema(resolution)


def _build_resolution_schema(resolution: HumanResolution) -> dict:
    """Serialize HumanResolution to a dict matching HumanResolutionSchema."""
    return {
        "id": resolution.id,
        "exception_id": resolution.exception_id,
        "investigation_id": resolution.investigation_id,
        "actor": resolution.actor,
        "action": resolution.action,
        "resolution_type": resolution.resolution_type,
        "rationale": resolution.rationale,
        "final_resolution_summary": resolution.final_resolution_summary,
        "final_accounting_treatment": resolution.final_accounting_treatment,
        "from_account_code": resolution.from_account_code,
        "to_account_code": resolution.to_account_code,
        "treatment_amount": resolution.treatment_amount,
        "treatment_memo": resolution.treatment_memo,
        "je_validated": resolution.je_validated,
        "je_validation_notes": resolution.je_validation_notes,
        "ai_root_cause_snapshot": resolution.ai_root_cause_snapshot,
        "ai_confidence_snapshot": resolution.ai_confidence_snapshot,
        "previous_status": resolution.previous_status,
        "resulting_status": resolution.resulting_status,
        "resolved_at": resolution.resolved_at,
    }
