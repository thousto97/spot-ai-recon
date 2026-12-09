"""
Investigation service — orchestrates the full AI investigation flow.

Responsibilities:
  1. Load exception and check for existing investigation
  2. Load primary + related transactions
  3. Build evidence package (evidence_builder)
  4. Select AI client from config (WatsonxGraniteClient or MockAIClient)
  5. Call client.investigate(evidence_package)
  6. Validate response (validator)
  7. Determine new exception status (workflow)
  8. Persist InvestigationResult and update exception status
  9. Return InvestigationResultSchema

Error contract:
  - Exception not found → HTTPException 404
  - AI failure → HTTPException 502 (safe message, no credentials)
  - Validation failure → HTTPException 422 with field-level errors
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, select

from backend.config import settings
from backend.core.ai.client import AIClientError
from backend.core.ai.evidence_builder import build_evidence_package
from backend.core.ai.mock_client import MockAIClient
from backend.core.ai.validator import validate_response
from backend.core.ai.workflow import determine_status
from backend.core.audit import ACTOR_SPOT_AI, append_event
from backend.models.enums import AuditEventType, ExceptionStatus, Materiality, RootCause
from backend.models.exception import ReconciliationException
from backend.models.investigation import InvestigationResult
from backend.models.run import ReconciliationRun
from backend.models.transaction import Transaction


def _get_ai_client():
    """Return the configured AI client based on spot_ai_provider setting."""
    provider = settings.spot_ai_provider.lower()
    if provider == "watsonx":
        from backend.core.ai.watsonx_client import WatsonxGraniteClient

        if not settings.watsonx_api_key or not settings.watsonx_project_id:
            raise HTTPException(
                status_code=503,
                detail="watsonx.ai is configured but credentials are missing. "
                       "Set WATSONX_API_KEY and WATSONX_PROJECT_ID.",
            )
        return WatsonxGraniteClient(
            api_key=settings.watsonx_api_key,
            project_id=settings.watsonx_project_id,
            url=settings.watsonx_url,
            model_id=settings.watsonx_model_id,
            iam_url=settings.watsonx_iam_url,
            max_tokens=settings.investigation_max_tokens,
        )
    # Default: mock
    return MockAIClient()


def _existing_investigation(
    exception_id: str, session: Session
) -> Optional[InvestigationResult]:
    """Return an existing InvestigationResult for this exception, or None."""
    return session.exec(
        select(InvestigationResult).where(
            InvestigationResult.exception_id == exception_id
        )
    ).first()


def _build_result_schema(result: InvestigationResult) -> dict:
    """Convert InvestigationResult to a dict matching InvestigationResultSchema."""
    return {
        "id": result.id,
        "exception_id": result.exception_id,
        "provider": result.provider,
        "model_id": result.model_id,
        "prompt_version": result.prompt_version,
        "root_cause": result.root_cause,
        "confidence": result.confidence,
        "summary": result.summary,
        "explanation": result.explanation,
        "recommended_action": result.recommended_action,
        "proposed_accounting_treatment": result.proposed_accounting_treatment,
        "evidence_ids_used": json.loads(result.evidence_ids_used),
        "insufficient_evidence": result.insufficient_evidence,
        "requires_human_review": result.requires_human_review,
        "math_validated": result.math_validated,
        "math_validation_notes": result.math_validation_notes,
        "is_mock": result.is_mock,
        "investigated_at": result.investigated_at,
    }


def investigate_exception(
    exception_id: str,
    session: Session,
    force: bool = False,
) -> dict:
    """
    Run (or return existing) AI investigation for a reconciliation exception.

    Parameters
    ----------
    exception_id:
        ID of the ReconciliationException to investigate.
    session:
        Active SQLModel session.
    force:
        If True, re-run even if an investigation already exists.

    Returns
    -------
    dict
        Fields matching InvestigationResultSchema.

    Raises
    ------
    HTTPException 404: exception not found
    HTTPException 502: AI provider error
    HTTPException 422: AI response failed validation
    """
    # 1. Load exception
    exc = session.get(ReconciliationException, exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")

    # 2. Return existing unless force re-investigation
    if not force:
        existing = _existing_investigation(exception_id, session)
        if existing is not None:
            return _build_result_schema(existing)

    # 3. Load run for period context
    run = session.get(ReconciliationRun, exc.run_id)

    # 4. Load primary + related transactions
    primary_ids: list[str] = json.loads(exc.transaction_ids) if exc.transaction_ids else []
    primary_txns = [t for t in (session.get(Transaction, tid) for tid in primary_ids) if t]

    related_ids: list[str] = json.loads(exc.related_transaction_ids) if exc.related_transaction_ids else []
    related_txns = [t for t in (session.get(Transaction, tid) for tid in related_ids) if t]

    # 5. Build evidence package
    facts_dict = json.loads(exc.deterministic_facts) if exc.deterministic_facts else {}
    evidence_package = build_evidence_package(
        exception=exc,
        primary_txns=primary_txns,
        related_txns=related_txns,
        run=run,
        facts_dict=facts_dict,
    )

    # 6. Get AI client and call investigate
    client = _get_ai_client()
    try:
        raw_response = client.investigate(evidence_package)
    except AIClientError as exc_err:
        raise HTTPException(
            status_code=502,
            detail=f"AI investigation failed: {exc_err}",
        ) from exc_err

    # 7. Validate response
    validation = validate_response(raw_response, evidence_package)
    if not validation.is_valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "AI response failed validation",
                "errors": validation.errors,
            },
        )

    # 8. Determine new exception status
    materiality = exc.materiality if isinstance(exc.materiality, Materiality) else Materiality(exc.materiality)
    new_status = determine_status(
        confidence=float(raw_response["confidence"]),
        materiality=materiality,
        insufficient_evidence=bool(raw_response.get("insufficient_evidence", False)),
        math_validated=validation.math_validated,
    )

    # Safety check: investigation can never set RESOLVED
    if new_status == ExceptionStatus.RESOLVED:
        new_status = ExceptionStatus.REQUIRES_REVIEW

    # 9. Extract provider metadata safely
    provider_meta = raw_response.get("_provider_meta", {})
    provider = provider_meta.get("provider", settings.spot_ai_provider)
    model_id = provider_meta.get("model_id", settings.watsonx_model_id)
    is_mock = bool(raw_response.get("is_mock", provider == "mock"))

    evidence_ids_used: list[str] = raw_response.get("evidence_used", [])
    if not isinstance(evidence_ids_used, list):
        evidence_ids_used = []

    # 10. Build and persist InvestigationResult
    result = InvestigationResult(
        id=str(uuid.uuid4()),
        exception_id=exception_id,
        run_id=exc.run_id,
        provider=provider,
        model_id=model_id,
        prompt_version=settings.investigation_prompt_version,
        root_cause=RootCause(raw_response["root_cause"]),
        confidence=float(raw_response["confidence"]),
        summary=raw_response["summary"],
        explanation=raw_response["explanation"],
        recommended_action=raw_response["recommended_action"],
        proposed_accounting_treatment=raw_response.get("proposed_accounting_treatment"),
        evidence_ids_used=json.dumps(evidence_ids_used),
        insufficient_evidence=bool(raw_response.get("insufficient_evidence", False)),
        requires_human_review=bool(raw_response.get("requires_human_review", True)),
        math_validated=validation.math_validated,
        math_validation_notes=validation.math_validation_notes,
        is_mock=is_mock,
        raw_response_meta=json.dumps(provider_meta) if provider_meta else None,
        investigated_at=datetime.utcnow(),
    )

    # 11. Update exception status
    prev_status = exc.status
    exc.status = new_status

    # If force re-investigation, delete existing record first
    if force:
        old = _existing_investigation(exception_id, session)
        if old is not None:
            session.delete(old)
            session.flush()

    session.add(result)
    session.add(exc)

    # 12. Append audit event for this investigation
    audit_type = AuditEventType.INVESTIGATION_REFRESHED if force else AuditEventType.INVESTIGATION_COMPLETED
    conf_pct = int(float(raw_response["confidence"]) * 100)
    append_event(
        session=session,
        event_type=audit_type,
        actor=ACTOR_SPOT_AI,
        summary=(
            f"Spot AI investigation completed using {model_id}. "
            f"Root cause: {raw_response['root_cause']} (confidence: {conf_pct}%)."
        ),
        exception_id=exception_id,
        investigation_id=result.id,
        previous_status=prev_status,
        new_status=new_status,
        metadata={
            "model_id": model_id,
            "prompt_version": settings.investigation_prompt_version,
            "root_cause": raw_response["root_cause"],
            "confidence": float(raw_response["confidence"]),
            "is_mock": is_mock,
        },
    )

    session.commit()
    session.refresh(result)

    # 13. Return schema dict
    return _build_result_schema(result)
