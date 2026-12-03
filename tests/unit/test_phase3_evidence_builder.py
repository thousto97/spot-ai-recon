"""
Unit tests for evidence_builder.py — Phase 3.

Verifies:
  - evidence package contains expected fields
  - ground_truth fields are never included
  - truncation at 20 transactions
  - account_code included for AP transactions
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from backend.core.ai.evidence_builder import _MAX_TRANSACTIONS, build_evidence_package


# ---------------------------------------------------------------------------
# Helpers — minimal dict-based stubs
# ---------------------------------------------------------------------------

def _make_exception(**overrides) -> dict:
    base = {
        "id": "exc-001",
        "preliminary_type": "DUPLICATE",
        "materiality": "HIGH",
        "total_exposure": Decimal("1500.00"),
        "deterministic_facts": '{"classification_method": "DUPLICATE_MATCH", "matched_peer_amount": 1500.00}',
        "transaction_ids": '["txn-001"]',
        "related_transaction_ids": '["txn-002"]',
    }
    base.update(overrides)
    return base


def _make_txn(txn_id: str, source: str = "GL", account_code: str | None = None) -> dict:
    return {
        "id": txn_id,
        "source": source,
        "transaction_date": "2026-11-15",
        "amount": Decimal("1500.00"),
        "description": f"Test transaction {txn_id}",
        "reference": f"REF-{txn_id}",
        "account_code": account_code,
        "entity_id": "ENTITY-01",
    }


def _make_run(period: str = "2026-11") -> dict:
    return {"id": "run-001", "period": period}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestEvidencePackageContents:
    def test_contains_exception_id(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert pkg["exception_id"] == "exc-001"

    def test_contains_exception_type(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert pkg["exception_type"] == "DUPLICATE"

    def test_contains_primary_transactions(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1"), _make_txn("t2")], [], _make_run())
        assert len(pkg["primary_transactions"]) == 2
        assert pkg["primary_transactions"][0]["id"] == "t1"

    def test_contains_related_transactions(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [_make_txn("t2")], _make_run())
        assert len(pkg["related_transactions"]) == 1
        assert pkg["related_transactions"][0]["id"] == "t2"

    def test_contains_materiality(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert pkg["materiality"] == "HIGH"

    def test_contains_period(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run(period="2026-11"))
        assert pkg["period"] == "2026-11"

    def test_contains_total_exposure(self):
        exc = _make_exception()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert pkg["total_exposure"] == "1500.00"

    def test_contains_source_systems(self):
        exc = _make_exception()
        pkg = build_evidence_package(
            exc, [_make_txn("t1", source="GL")], [_make_txn("t2", source="BANK")], _make_run()
        )
        assert "GL" in pkg["source_systems"]
        assert "BANK" in pkg["source_systems"]


class TestGroundTruthExclusion:
    """Evidence package must NEVER contain ground-truth fields."""

    def _make_exc_with_ground_truth(self) -> dict:
        return _make_exception(
            deterministic_facts=(
                '{"classification_method": "DUPLICATE_MATCH", '
                '"expected_root_cause": "DUPLICATE", '
                '"expected_resolution": "VOID_DUPLICATE", '
                '"scenario_id": "SCENARIO_001", '
                '"matched_peer_amount": 1500.00}'
            )
        )

    def test_expected_root_cause_excluded(self):
        exc = self._make_exc_with_ground_truth()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert "expected_root_cause" not in pkg
        assert "expected_root_cause" not in pkg.get("deterministic_facts", {})

    def test_expected_resolution_excluded(self):
        exc = self._make_exc_with_ground_truth()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert "expected_resolution" not in pkg
        assert "expected_resolution" not in pkg.get("deterministic_facts", {})

    def test_scenario_id_excluded(self):
        exc = self._make_exc_with_ground_truth()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert "scenario_id" not in pkg
        assert "scenario_id" not in pkg.get("deterministic_facts", {})

    def test_safe_facts_preserved(self):
        """Legitimate facts should still be present after ground-truth removal."""
        exc = self._make_exc_with_ground_truth()
        pkg = build_evidence_package(exc, [_make_txn("t1")], [], _make_run())
        assert "classification_method" in pkg["deterministic_facts"]
        assert pkg["arithmetic_summary"]["matched_peer_amount"] == 1500.00


class TestTruncation:
    def test_truncates_at_max_transactions(self):
        exc = _make_exception()
        # 25 primary transactions — should be capped at _MAX_TRANSACTIONS (20)
        primaries = [_make_txn(f"t{i}") for i in range(25)]
        pkg = build_evidence_package(exc, primaries, [], _make_run())
        assert len(pkg["primary_transactions"]) == _MAX_TRANSACTIONS

    def test_related_capped_when_primary_takes_space(self):
        exc = _make_exception()
        # 15 primary + 10 related = 25; should give 15 primary + 5 related = 20 total
        primaries = [_make_txn(f"p{i}") for i in range(15)]
        related = [_make_txn(f"r{i}") for i in range(10)]
        pkg = build_evidence_package(exc, primaries, related, _make_run())
        total = len(pkg["primary_transactions"]) + len(pkg["related_transactions"])
        assert total <= _MAX_TRANSACTIONS
        assert len(pkg["primary_transactions"]) == 15

    def test_primary_prioritized_before_related(self):
        exc = _make_exception()
        primaries = [_make_txn(f"p{i}") for i in range(5)]
        related = [_make_txn(f"r{i}") for i in range(20)]
        pkg = build_evidence_package(exc, primaries, related, _make_run())
        # All 5 primaries must be included
        assert len(pkg["primary_transactions"]) == 5
        # Related should be capped at 15 to stay within 20 total
        assert len(pkg["related_transactions"]) == 15


class TestAccountCodeInclusion:
    def test_account_code_included_for_ap_transactions(self):
        exc = _make_exception()
        ap_txn = _make_txn("ap-001", source="AP", account_code="2000-AP")
        pkg = build_evidence_package(exc, [ap_txn], [], _make_run())
        assert pkg["primary_transactions"][0]["account_code"] == "2000-AP"

    def test_account_code_included_for_gl_transactions(self):
        exc = _make_exception()
        gl_txn = _make_txn("gl-001", source="GL", account_code="1100-CASH")
        pkg = build_evidence_package(exc, [gl_txn], [], _make_run())
        assert pkg["primary_transactions"][0]["account_code"] == "1100-CASH"

    def test_account_code_none_allowed(self):
        exc = _make_exception()
        bank_txn = _make_txn("bank-001", source="BANK", account_code=None)
        pkg = build_evidence_package(exc, [bank_txn], [], _make_run())
        assert pkg["primary_transactions"][0]["account_code"] is None
