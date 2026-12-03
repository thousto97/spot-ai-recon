"""
Unit tests for MockAIClient — Phase 3.

Verifies:
  - returns a valid structured dict
  - is_mock=True always set
  - AMBIGUOUS exception → ACCOUNT_MISCODING
  - UNCLASSIFIED → INSUFFICIENT_EVIDENCE
  - evidence_used contains only IDs from evidence package
  - all mandatory fields present
"""
from __future__ import annotations

import pytest

from backend.core.ai.mock_client import MockAIClient

_REQUIRED_FIELDS = {
    "root_cause", "confidence", "summary", "explanation",
    "evidence_used", "recommended_action", "requires_human_review",
    "insufficient_evidence", "is_mock",
}


def _make_package(exception_type: str, txn_ids: list[str] | None = None) -> dict:
    ids = txn_ids or ["txn-001", "txn-002"]
    return {
        "exception_id": "exc-test",
        "exception_type": exception_type,
        "primary_transactions": [{"id": ids[0]}],
        "related_transactions": [{"id": ids[1]}] if len(ids) > 1 else [],
    }


class TestMockClientBasicBehavior:
    def test_returns_dict(self):
        client = MockAIClient()
        result = client.investigate(_make_package("DUPLICATE"))
        assert isinstance(result, dict)

    def test_is_mock_always_true(self):
        client = MockAIClient()
        for exc_type in ["DUPLICATE", "MISSING_GL", "TIMING_DIFFERENCE", "AMBIGUOUS", "UNCLASSIFIED"]:
            result = client.investigate(_make_package(exc_type))
            assert result["is_mock"] is True, f"Expected is_mock=True for {exc_type}"

    def test_all_required_fields_present(self):
        client = MockAIClient()
        result = client.investigate(_make_package("DUPLICATE"))
        for field in _REQUIRED_FIELDS:
            assert field in result, f"Missing field: {field}"

    def test_confidence_in_valid_range(self):
        client = MockAIClient()
        for exc_type in ["DUPLICATE", "MISSING_GL", "TIMING_DIFFERENCE", "AMBIGUOUS", "UNCLASSIFIED"]:
            result = client.investigate(_make_package(exc_type))
            assert 0.0 <= result["confidence"] <= 1.0, (
                f"Confidence {result['confidence']} out of range for {exc_type}"
            )

    def test_root_cause_is_valid_string(self):
        from backend.models.enums import RootCause
        valid_causes = {rc.value for rc in RootCause}
        client = MockAIClient()
        for exc_type in ["DUPLICATE", "MISSING_GL", "TIMING_DIFFERENCE", "AMBIGUOUS", "UNCLASSIFIED"]:
            result = client.investigate(_make_package(exc_type))
            assert result["root_cause"] in valid_causes, (
                f"root_cause '{result['root_cause']}' is not a valid RootCause for {exc_type}"
            )


class TestExceptionTypeMappings:
    def test_duplicate_gives_duplicate_root_cause(self):
        result = MockAIClient().investigate(_make_package("DUPLICATE"))
        assert result["root_cause"] == "DUPLICATE"
        assert result["confidence"] >= 0.85

    def test_missing_gl_gives_missing_gl_root_cause(self):
        result = MockAIClient().investigate(_make_package("MISSING_GL"))
        assert result["root_cause"] == "MISSING_GL"
        assert result["confidence"] >= 0.85

    def test_timing_difference_gives_timing_root_cause(self):
        result = MockAIClient().investigate(_make_package("TIMING_DIFFERENCE"))
        assert result["root_cause"] == "TIMING_DIFFERENCE"
        # Moderate confidence for timing
        assert 0.60 <= result["confidence"] < 0.90

    def test_ambiguous_gives_account_miscoding(self):
        result = MockAIClient().investigate(_make_package("AMBIGUOUS"))
        assert result["root_cause"] == "ACCOUNT_MISCODING"

    def test_unclassified_gives_insufficient_evidence(self):
        result = MockAIClient().investigate(_make_package("UNCLASSIFIED"))
        assert result["root_cause"] == "INSUFFICIENT_EVIDENCE"
        assert result["insufficient_evidence"] is True

    def test_processor_fee_gives_processor_fee_root_cause(self):
        result = MockAIClient().investigate(_make_package("PROCESSOR_FEE"))
        assert result["root_cause"] == "PROCESSOR_FEE"
        assert result["confidence"] >= 0.80


class TestEvidenceUsed:
    def test_evidence_used_contains_only_package_ids(self):
        ids = ["txn-A", "txn-B", "txn-C"]
        pkg = {
            "exception_id": "exc-test",
            "exception_type": "DUPLICATE",
            "primary_transactions": [{"id": "txn-A"}, {"id": "txn-B"}],
            "related_transactions": [{"id": "txn-C"}],
        }
        result = MockAIClient().investigate(pkg)
        for eid in result["evidence_used"]:
            assert eid in ids, f"Invented ID {eid} not in bundle"

    def test_evidence_used_is_a_list(self):
        result = MockAIClient().investigate(_make_package("DUPLICATE"))
        assert isinstance(result["evidence_used"], list)

    def test_no_evidence_ids_when_no_transactions(self):
        pkg = {
            "exception_id": "exc-test",
            "exception_type": "DUPLICATE",
            "primary_transactions": [],
            "related_transactions": [],
        }
        result = MockAIClient().investigate(pkg)
        assert result["evidence_used"] == []

    def test_provider_meta_is_mock(self):
        result = MockAIClient().investigate(_make_package("DUPLICATE"))
        assert result["_provider_meta"]["provider"] == "mock"
        assert result["_provider_meta"]["model_id"] == "mock"


class TestDeterminism:
    def test_same_input_gives_same_output(self):
        client = MockAIClient()
        pkg = _make_package("DUPLICATE", txn_ids=["t1", "t2"])
        result1 = client.investigate(pkg)
        result2 = client.investigate(pkg)
        assert result1["root_cause"] == result2["root_cause"]
        assert result1["confidence"] == result2["confidence"]

    def test_does_not_mutate_template(self):
        """Calling investigate() twice must not accumulate state."""
        client = MockAIClient()
        pkg = _make_package("DUPLICATE", txn_ids=["t1"])
        client.investigate(pkg)
        result2 = client.investigate(pkg)
        assert result2["evidence_used"] == ["t1"]
