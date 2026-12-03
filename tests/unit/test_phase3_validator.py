"""
Unit tests for validator.py — Phase 3.

Verifies:
  - valid response passes
  - invalid JSON structure rejected
  - missing required field rejected
  - confidence out of bounds rejected
  - invented evidence ID rejected (not in bundle)
  - valid evidence IDs accepted
"""
from __future__ import annotations

import pytest

from backend.core.ai.validator import validate_response


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_evidence_package(txn_ids: list[str] | None = None) -> dict:
    ids = txn_ids or ["txn-001", "txn-002"]
    return {
        "exception_id": "exc-001",
        "exception_type": "DUPLICATE",
        "materiality": "LOW",
        "total_exposure": "1500.00",
        "primary_transactions": [
            {"id": ids[0], "source": "GL", "amount": "1500.00", "description": "Entry A"}
        ] if ids else [],
        "related_transactions": [
            {"id": ids[1], "source": "GL", "amount": "1500.00", "description": "Entry B"}
        ] if len(ids) > 1 else [],
        "deterministic_facts": {"matched_peer_amount": 1500.00},
        "arithmetic_summary": {"matched_peer_amount": 1500.00},
    }


def _make_valid_response(evidence_ids: list[str] | None = None) -> dict:
    return {
        "root_cause": "DUPLICATE",
        "confidence": 0.92,
        "summary": "Transaction is a duplicate.",
        "explanation": "Both entries match in amount and reference.",
        "evidence_used": evidence_ids if evidence_ids is not None else ["txn-001", "txn-002"],
        "recommended_action": "Void the duplicate.",
        "requires_human_review": False,
        "insufficient_evidence": False,
        "proposed_accounting_treatment": None,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestValidResponse:
    def test_valid_response_passes(self):
        pkg = _make_evidence_package()
        raw = _make_valid_response()
        result = validate_response(raw, pkg)
        assert result.is_valid is True
        assert result.errors == []

    def test_valid_response_sets_math_validated(self):
        pkg = _make_evidence_package()
        raw = _make_valid_response()
        result = validate_response(raw, pkg)
        # DUPLICATE with matching peer amount → math_validated should be True
        assert result.math_validated is True


class TestStructureValidation:
    def test_non_dict_rejected(self):
        result = validate_response("not a dict", {})  # type: ignore[arg-type]
        assert result.is_valid is False
        assert any("not a JSON object" in e for e in result.errors)

    def test_non_dict_list_rejected(self):
        result = validate_response([], {})  # type: ignore[arg-type]
        assert result.is_valid is False


class TestRequiredFields:
    def test_missing_root_cause_rejected(self):
        raw = _make_valid_response()
        del raw["root_cause"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False
        assert any("root_cause" in e for e in result.errors)

    def test_missing_confidence_rejected(self):
        raw = _make_valid_response()
        del raw["confidence"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False
        assert any("confidence" in e for e in result.errors)

    def test_missing_summary_rejected(self):
        raw = _make_valid_response()
        del raw["summary"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False
        assert any("summary" in e for e in result.errors)

    def test_missing_explanation_rejected(self):
        raw = _make_valid_response()
        del raw["explanation"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False

    def test_missing_evidence_used_rejected(self):
        raw = _make_valid_response()
        del raw["evidence_used"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False

    def test_missing_recommended_action_rejected(self):
        raw = _make_valid_response()
        del raw["recommended_action"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False

    def test_missing_requires_human_review_rejected(self):
        raw = _make_valid_response()
        del raw["requires_human_review"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False

    def test_missing_insufficient_evidence_rejected(self):
        raw = _make_valid_response()
        del raw["insufficient_evidence"]
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False


class TestConfidenceBounds:
    def test_confidence_zero_accepted(self):
        raw = _make_valid_response()
        raw["confidence"] = 0.0
        raw["root_cause"] = "INSUFFICIENT_EVIDENCE"
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is True

    def test_confidence_one_accepted(self):
        raw = _make_valid_response()
        raw["confidence"] = 1.0
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is True

    def test_confidence_above_one_rejected(self):
        raw = _make_valid_response()
        raw["confidence"] = 1.1
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False
        assert any("confidence" in e for e in result.errors)

    def test_confidence_negative_rejected(self):
        raw = _make_valid_response()
        raw["confidence"] = -0.1
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False

    def test_confidence_non_numeric_rejected(self):
        raw = _make_valid_response()
        raw["confidence"] = "high"
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False


class TestEvidenceIDValidation:
    def test_invented_evidence_id_rejected(self):
        pkg = _make_evidence_package(txn_ids=["txn-001", "txn-002"])
        raw = _make_valid_response(evidence_ids=["txn-001", "INVENTED-999"])
        result = validate_response(raw, pkg)
        assert result.is_valid is False
        assert any("INVENTED-999" in e for e in result.errors)

    def test_valid_evidence_ids_accepted(self):
        pkg = _make_evidence_package(txn_ids=["txn-001", "txn-002"])
        raw = _make_valid_response(evidence_ids=["txn-001", "txn-002"])
        result = validate_response(raw, pkg)
        assert result.is_valid is True

    def test_subset_of_evidence_ids_accepted(self):
        pkg = _make_evidence_package(txn_ids=["txn-001", "txn-002"])
        raw = _make_valid_response(evidence_ids=["txn-001"])  # only cite one
        result = validate_response(raw, pkg)
        assert result.is_valid is True

    def test_empty_evidence_used_accepted(self):
        pkg = _make_evidence_package()
        raw = _make_valid_response(evidence_ids=[])
        result = validate_response(raw, pkg)
        assert result.is_valid is True

    def test_non_list_evidence_used_rejected(self):
        pkg = _make_evidence_package()
        raw = _make_valid_response()
        raw["evidence_used"] = "txn-001"  # string instead of list
        result = validate_response(raw, pkg)
        assert result.is_valid is False


class TestRootCauseValidation:
    def test_invalid_root_cause_rejected(self):
        raw = _make_valid_response()
        raw["root_cause"] = "MADE_UP_CAUSE"
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is False
        assert any("root_cause" in e for e in result.errors)

    def test_all_valid_root_causes_accepted(self):
        valid_causes = [
            "DUPLICATE", "MISSING_GL", "TIMING_DIFFERENCE",
            "PROCESSOR_FEE", "ACCOUNT_MISCODING", "OTHER", "INSUFFICIENT_EVIDENCE",
        ]
        for cause in valid_causes:
            raw = _make_valid_response()
            raw["root_cause"] = cause
            if cause == "INSUFFICIENT_EVIDENCE":
                raw["insufficient_evidence"] = True
                raw["confidence"] = 0.3
            result = validate_response(raw, _make_evidence_package())
            assert result.is_valid is True, f"Expected {cause} to be valid, got errors: {result.errors}"


class TestProposedAccountingTreatment:
    def test_null_pat_accepted(self):
        raw = _make_valid_response()
        raw["proposed_accounting_treatment"] = None
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is True

    def test_valid_string_pat_accepted(self):
        raw = _make_valid_response()
        raw["proposed_accounting_treatment"] = "Dr Cash / Cr AR $1500"
        result = validate_response(raw, _make_evidence_package())
        assert result.is_valid is True

    def test_empty_string_pat_normalized_to_none(self):
        """
        Empty string PAT should be normalized to None (not rejected).
        Granite sometimes returns "" instead of null — this is acceptable.
        """
        raw = _make_valid_response()
        raw["proposed_accounting_treatment"] = ""
        result = validate_response(raw, _make_evidence_package())
        # Empty string is normalized to None — validation should still pass
        assert result.is_valid is True
        # The raw dict should have been mutated to None
        assert raw["proposed_accounting_treatment"] is None
