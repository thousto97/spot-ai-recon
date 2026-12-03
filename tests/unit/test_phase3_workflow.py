"""
Unit tests for workflow.py — Phase 3.

Verifies determine_status() logic for all confidence / materiality / flag combinations.
"""
from __future__ import annotations

import pytest

from backend.core.ai.workflow import determine_status
from backend.models.enums import ExceptionStatus, Materiality


class TestHighConfidenceLowMateriality:
    def test_high_confidence_low_materiality_math_validated_gives_ready(self):
        status = determine_status(
            confidence=0.90,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.READY_FOR_REVIEW

    def test_high_confidence_medium_materiality_math_validated_gives_ready(self):
        status = determine_status(
            confidence=0.85,
            materiality=Materiality.MEDIUM,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.READY_FOR_REVIEW

    def test_exactly_at_threshold_math_validated_gives_ready(self):
        status = determine_status(
            confidence=0.80,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.READY_FOR_REVIEW


class TestHighMaterialityOverride:
    def test_high_confidence_high_materiality_requires_review(self):
        status = determine_status(
            confidence=0.95,
            materiality=Materiality.HIGH,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW

    def test_high_confidence_high_materiality_no_math_requires_review(self):
        status = determine_status(
            confidence=0.90,
            materiality=Materiality.HIGH,
            insufficient_evidence=False,
            math_validated=False,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW


class TestModerateConfidence:
    def test_confidence_060_gives_requires_review(self):
        status = determine_status(
            confidence=0.60,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW

    def test_confidence_exactly_050_gives_requires_review(self):
        status = determine_status(
            confidence=0.50,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW

    def test_confidence_just_below_high_threshold_requires_review(self):
        status = determine_status(
            confidence=0.79,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=True,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW


class TestLowConfidenceEscalation:
    def test_confidence_030_gives_escalated(self):
        status = determine_status(
            confidence=0.30,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=False,
        )
        assert status == ExceptionStatus.ESCALATED

    def test_confidence_zero_gives_escalated(self):
        status = determine_status(
            confidence=0.0,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=False,
        )
        assert status == ExceptionStatus.ESCALATED

    def test_confidence_just_below_050_gives_escalated(self):
        status = determine_status(
            confidence=0.49,
            materiality=Materiality.HIGH,
            insufficient_evidence=False,
            math_validated=False,
        )
        assert status == ExceptionStatus.ESCALATED


class TestInsufficientEvidenceFlag:
    def test_insufficient_evidence_always_escalated(self):
        status = determine_status(
            confidence=0.95,  # even very high confidence
            materiality=Materiality.LOW,
            insufficient_evidence=True,
            math_validated=True,
        )
        assert status == ExceptionStatus.ESCALATED

    def test_insufficient_evidence_overrides_all_other_factors(self):
        """insufficient_evidence=True must beat high confidence + low materiality + math_validated."""
        for confidence in [0.99, 0.80, 0.50, 0.10]:
            for materiality in [Materiality.LOW, Materiality.MEDIUM, Materiality.HIGH]:
                status = determine_status(
                    confidence=confidence,
                    materiality=materiality,
                    insufficient_evidence=True,
                    math_validated=True,
                )
                assert status == ExceptionStatus.ESCALATED, (
                    f"Expected ESCALATED for conf={confidence}, mat={materiality} with insufficient_evidence=True"
                )


class TestMathValidatedDowngrade:
    def test_high_confidence_no_math_downgrades_to_requires_review(self):
        status = determine_status(
            confidence=0.90,
            materiality=Materiality.LOW,
            insufficient_evidence=False,
            math_validated=False,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW

    def test_high_confidence_medium_no_math_downgrades(self):
        status = determine_status(
            confidence=0.85,
            materiality=Materiality.MEDIUM,
            insufficient_evidence=False,
            math_validated=False,
        )
        assert status == ExceptionStatus.REQUIRES_REVIEW


class TestNeverResolved:
    def test_determine_status_never_returns_resolved(self):
        """determine_status must never return RESOLVED under any inputs."""
        from itertools import product
        for conf, mat, insuff, math_v in product(
            [0.0, 0.3, 0.5, 0.7, 0.8, 0.9, 1.0],
            list(Materiality),
            [True, False],
            [True, False],
        ):
            status = determine_status(conf, mat, insuff, math_v)
            assert status != ExceptionStatus.RESOLVED, (
                f"determine_status returned RESOLVED for conf={conf}, mat={mat}, "
                f"insuff={insuff}, math_v={math_v}"
            )
