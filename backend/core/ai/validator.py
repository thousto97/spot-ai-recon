"""
AI response validator for Spot investigation results.

Validates the structured JSON returned by an AI client before persistence.
Performs:
  1. Required field presence
  2. confidence range [0.0, 1.0]
  3. root_cause enum membership
  4. evidence_ids_used — all IDs must exist in the evidence package
  5. Math validation where possible (duplicate exposure, processor fee)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.models.enums import RootCause

_REQUIRED_FIELDS = {
    "root_cause",
    "confidence",
    "summary",
    "explanation",
    "evidence_used",
    "recommended_action",
    "requires_human_review",
    "insufficient_evidence",
}

_KNOWN_ROOT_CAUSES = {rc.value for rc in RootCause}


@dataclass
class ValidationResult:
    """Outcome of validating an AI investigation response."""
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    math_validated: bool = False
    math_validation_notes: str | None = None


def _collect_evidence_ids(evidence_package: dict) -> set[str]:
    """Return all transaction IDs present in the evidence package."""
    ids: set[str] = set()
    for txn in evidence_package.get("primary_transactions", []):
        if txn.get("id"):
            ids.add(txn["id"])
    for txn in evidence_package.get("related_transactions", []):
        if txn.get("id"):
            ids.add(txn["id"])
    return ids


def _to_decimal(value: Any) -> Decimal | None:
    """Safely convert a value to Decimal; returns None on failure."""
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def validate_response(raw: dict, evidence_package: dict) -> ValidationResult:
    """
    Validate an AI investigation response against the evidence package.

    Parameters
    ----------
    raw:
        Raw dict returned by an AI client's investigate() method.
    evidence_package:
        The evidence dict that was passed to the client.

    Returns
    -------
    ValidationResult
        is_valid=True only when all checks pass.
    """
    errors: list[str] = []

    # 1. Must be a dict
    if not isinstance(raw, dict):
        return ValidationResult(is_valid=False, errors=["Response is not a JSON object"])

    # 2. Required fields
    for f in _REQUIRED_FIELDS:
        if f not in raw:
            errors.append(f"Missing required field: '{f}'")

    if errors:
        return ValidationResult(is_valid=False, errors=errors)

    # 3. Confidence range
    confidence = raw.get("confidence")
    try:
        conf_float = float(confidence)
    except (TypeError, ValueError):
        conf_float = -1.0

    if not (0.0 <= conf_float <= 1.0):
        errors.append(
            f"confidence must be in [0.0, 1.0], got: {confidence!r}"
        )

    # 4. root_cause enum membership
    root_cause = raw.get("root_cause")
    if root_cause not in _KNOWN_ROOT_CAUSES:
        errors.append(
            f"root_cause '{root_cause}' is not a valid RootCause value. "
            f"Expected one of: {sorted(_KNOWN_ROOT_CAUSES)}"
        )

    # 5. evidence_ids_used — all IDs must be in the evidence package
    evidence_ids = raw.get("evidence_used", [])
    if not isinstance(evidence_ids, list):
        errors.append("evidence_used must be a list")
        evidence_ids = []

    available_ids = _collect_evidence_ids(evidence_package)
    invented_ids = [eid for eid in evidence_ids if eid not in available_ids]
    if invented_ids:
        errors.append(
            f"evidence_used contains IDs not in the evidence package: {invented_ids}"
        )

    # 6. proposed_accounting_treatment — normalize empty string to None, reject non-string
    pat = raw.get("proposed_accounting_treatment")
    if isinstance(pat, str) and not pat.strip():
        # Granite sometimes returns "" instead of null — treat as null
        pat = None
        raw["proposed_accounting_treatment"] = None
    elif pat is not None and not isinstance(pat, str):
        errors.append(
            "proposed_accounting_treatment must be a string or null"
        )

    if errors:
        return ValidationResult(is_valid=False, errors=errors)

    # -------------------------------------------------------------------------
    # Math validation (best-effort — does not invalidate the response)
    # -------------------------------------------------------------------------
    math_validated = False
    math_notes: list[str] = []

    facts = evidence_package.get("arithmetic_summary", {})
    det_facts = evidence_package.get("deterministic_facts", {})
    total_exposure = _to_decimal(evidence_package.get("total_exposure"))

    if root_cause == RootCause.DUPLICATE.value:
        # For duplicates: total_exposure should approximately equal matched_peer_amount
        peer_amount = _to_decimal(
            facts.get("matched_peer_amount") or det_facts.get("matched_peer_amount")
        )
        if peer_amount is not None and total_exposure is not None:
            diff = abs(total_exposure - peer_amount)
            if diff <= Decimal("0.05"):
                math_validated = True
                math_notes.append(
                    f"Duplicate exposure ${total_exposure} matches peer amount ${peer_amount}."
                )
            else:
                math_notes.append(
                    f"Duplicate: exposure ${total_exposure} differs from peer ${peer_amount} "
                    f"by ${diff} — flag for review."
                )
        else:
            math_notes.append("DUPLICATE: peer amount not available for math check.")

    elif root_cause == RootCause.PROCESSOR_FEE.value:
        # gross - fee ≈ net (or exposure ~= fee_amount)
        fee_amount = _to_decimal(
            facts.get("fee_amount") or det_facts.get("fee_amount")
        )
        if fee_amount is not None and total_exposure is not None:
            diff = abs(total_exposure - fee_amount)
            if diff <= Decimal("0.05"):
                math_validated = True
                math_notes.append(
                    f"Processor fee ${fee_amount} matches exposure ${total_exposure}."
                )
            else:
                math_notes.append(
                    f"Processor fee ${fee_amount} vs exposure ${total_exposure}: "
                    f"difference ${diff}."
                )
        else:
            math_notes.append("PROCESSOR_FEE: fee amount not available for math check.")

    else:
        # Other root causes — no domain-specific math rule; mark validated if confidence >= 0.70
        if conf_float >= 0.70:
            math_validated = True
            math_notes.append(
                f"No specific math rule for {root_cause}; "
                f"confidence {conf_float:.2f} >= 0.70."
            )
        else:
            math_notes.append(
                f"No specific math rule for {root_cause}; "
                f"confidence {conf_float:.2f} < 0.70."
            )

    # Proposed JE debit/credit balance check (Phase 4 preparation)
    if pat and "Dr " in pat and "Cr " in pat:
        math_notes.append("Proposed JE debit/credit balance check deferred to Phase 4.")

    return ValidationResult(
        is_valid=True,
        errors=[],
        math_validated=math_validated,
        math_validation_notes="; ".join(math_notes) if math_notes else None,
    )
