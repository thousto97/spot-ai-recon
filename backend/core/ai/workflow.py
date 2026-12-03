"""
Investigation workflow logic for Spot.

Determines the new ExceptionStatus after an AI investigation completes,
based on confidence, materiality, insufficient_evidence flag, and math validation.

Rules (in priority order):
  1. insufficient_evidence=True → ESCALATED
  2. confidence < 0.50 → ESCALATED
  3. 0.50 <= confidence < 0.80 → REQUIRES_REVIEW
  4. confidence >= 0.80 AND materiality == HIGH → REQUIRES_REVIEW (high mat overrides)
  5. confidence >= 0.80 AND math_validated → READY_FOR_REVIEW
  6. confidence >= 0.80 AND NOT math_validated → REQUIRES_REVIEW (downgrade)

Investigation can NEVER set status to RESOLVED.
"""
from __future__ import annotations

from backend.models.enums import ExceptionStatus, Materiality

# Confidence thresholds
_THRESHOLD_HIGH = 0.80
_THRESHOLD_LOW = 0.50


def determine_status(
    confidence: float,
    materiality: Materiality,
    insufficient_evidence: bool,
    math_validated: bool,
) -> ExceptionStatus:
    """
    Determine the ExceptionStatus to apply after AI investigation.

    Parameters
    ----------
    confidence:
        AI-reported confidence in [0.0, 1.0].
    materiality:
        Materiality of the exception (LOW / MEDIUM / HIGH).
    insufficient_evidence:
        True if the AI declared the evidence insufficient.
    math_validated:
        True if post-AI deterministic math validation passed.

    Returns
    -------
    ExceptionStatus
        One of ESCALATED, REQUIRES_REVIEW, or READY_FOR_REVIEW.
        Never RESOLVED.
    """
    # Rule 1: AI declared insufficient evidence
    if insufficient_evidence:
        return ExceptionStatus.ESCALATED

    # Rule 2: Very low confidence
    if confidence < _THRESHOLD_LOW:
        return ExceptionStatus.ESCALATED

    # Rule 3: Moderate confidence — always needs human review
    if confidence < _THRESHOLD_HIGH:
        return ExceptionStatus.REQUIRES_REVIEW

    # At this point confidence >= 0.80

    # Rule 4: High materiality always requires human sign-off
    if materiality == Materiality.HIGH:
        return ExceptionStatus.REQUIRES_REVIEW

    # Rule 5 / 6: High confidence — promote only if math also passed
    if math_validated:
        return ExceptionStatus.READY_FOR_REVIEW

    # Math not validated — downgrade
    return ExceptionStatus.REQUIRES_REVIEW
