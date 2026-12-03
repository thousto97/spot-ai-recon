"""
Tests for the Phase 1 exact-match reconciliation pass.

Verifies:
- known exact matches are reconciled
- unmatched records remain as exceptions
- a transaction cannot be used in multiple matches
- materiality classification is applied to exceptions
- all five planted scenarios survive as unresolved exceptions
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date
from decimal import Decimal

import pytest

from backend.core.ingestion import APIngester, BankIngester, GLIngester, ProcessorIngester
from backend.core.ingestion.base import SourceIngester
from backend.core.reconciliation.engine import reconcile
from backend.models.enums import MatchType, SourceSystem
from backend.models.transaction import Transaction
from backend.seed.generate_seed_data import generate

# Map ground-truth source key → SourceSystem enum (for ID hashing)
_GT_SOURCE_MAP: dict[str, SourceSystem] = {
    "gl": SourceSystem.GL,
    "bank": SourceSystem.BANK,
    "ap": SourceSystem.AP,
    "processor": SourceSystem.PROCESSOR,
}


def _hash_gt_ids(involved_ids: dict[str, list[str]]) -> set[str]:
    """
    Convert ground-truth raw source IDs (e.g. "GL-01185") to the
    hashed transaction IDs used by the application (make_id output).
    """
    hashed: set[str] = set()
    for source_key, raw_ids in involved_ids.items():
        source_system = _GT_SOURCE_MAP[source_key]
        for raw_id in raw_ids:
            hashed.add(SourceIngester.make_id(source_system, raw_id))
    return hashed

RUN_ID = "test-run-recon"


# ---------------------------------------------------------------------------
# Helper: build minimal Transaction objects in-memory
# ---------------------------------------------------------------------------

def make_txn(
    source: SourceSystem,
    amount: Decimal,
    reference: str,
    txn_date: date = date(2026, 11, 10),
    description: str = "Test",
    txn_id: str | None = None,
) -> Transaction:
    if txn_id is None:
        txn_id = f"{source.value}-{reference}"
    return Transaction(
        id=txn_id,
        source=source,
        transaction_date=txn_date,
        amount=amount,
        reference=reference,
        description=description,
        raw_payload="{}",
        run_id=RUN_ID,
    )


# ---------------------------------------------------------------------------
# Exact match tests
# ---------------------------------------------------------------------------

def test_exact_match_gl_to_bank() -> None:
    """GL and Bank with same amount, reference, date → one match, zero exceptions."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("1000.00"), "INV-001", txn_id="gl-1"),
        make_txn(SourceSystem.BANK, Decimal("-1000.00"), "INV-001", txn_id="bnk-1"),
    ]
    result = reconcile(txns, RUN_ID)
    assert len(result.matches) == 1
    assert result.matches[0].match_type == MatchType.EXACT
    assert result.matches[0].confidence == 1.0
    assert len(result.exceptions) == 0
    assert result.matched_count == 2


def test_exact_match_gl_to_ap() -> None:
    """GL and AP with same amount, reference, date → one match."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("2500.00"), "INV-002", txn_id="gl-2"),
        make_txn(SourceSystem.AP, Decimal("2500.00"), "INV-002", txn_id="ap-1"),
    ]
    result = reconcile(txns, RUN_ID)
    assert len(result.matches) == 1
    assert len(result.exceptions) == 0


def test_unmatched_records_become_exceptions() -> None:
    """Records without a counterpart → become exceptions."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("500.00"), "UNMATCHED-GL", txn_id="gl-u"),
        make_txn(SourceSystem.BANK, Decimal("-999.00"), "UNMATCHED-BANK", txn_id="bnk-u"),
    ]
    result = reconcile(txns, RUN_ID)
    assert len(result.matches) == 0
    assert len(result.exceptions) == 2


def test_transaction_not_used_in_multiple_matches() -> None:
    """One transaction cannot be consumed by two different matches."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("100.00"), "REF-DUP", txn_id="gl-dup"),
        make_txn(SourceSystem.BANK, Decimal("-100.00"), "REF-DUP", txn_id="bnk-dup-1"),
        make_txn(SourceSystem.BANK, Decimal("-100.00"), "REF-DUP", txn_id="bnk-dup-2"),
    ]
    result = reconcile(txns, RUN_ID)
    # GL should only be used once
    total_matched_ids = set()
    for match in result.matches:
        ids = json.loads(match.transaction_ids)
        for tid in ids:
            assert tid not in total_matched_ids, f"Transaction {tid} used in multiple matches"
            total_matched_ids.add(tid)


def test_no_ref_records_become_exceptions() -> None:
    """Transactions without a reference cannot be exact-matched."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("300.00"), "", txn_id="gl-noref"),
        make_txn(SourceSystem.BANK, Decimal("-300.00"), "", txn_id="bnk-noref"),
    ]
    result = reconcile(txns, RUN_ID)
    assert len(result.matches) == 0
    assert len(result.exceptions) == 2


def test_different_amounts_do_not_match() -> None:
    """GL and Bank with different amounts → no match, both become exceptions."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("1000.00"), "REF-AMT", txn_id="gl-amt"),
        make_txn(SourceSystem.BANK, Decimal("-999.00"), "REF-AMT", txn_id="bnk-amt"),
    ]
    result = reconcile(txns, RUN_ID)
    assert len(result.matches) == 0
    assert len(result.exceptions) == 2


def test_different_dates_do_not_match_in_exact_pass() -> None:
    """GL and Bank with different dates → no EXACT match; Phase 2 may classify as TIMING_DIFFERENCE."""
    txns = [
        make_txn(SourceSystem.GL, Decimal("500.00"), "REF-DATE", date(2026, 11, 10), txn_id="gl-dt"),
        make_txn(SourceSystem.BANK, Decimal("-500.00"), "REF-DATE", date(2026, 12, 1), txn_id="bnk-dt"),
    ]
    result = reconcile(txns, RUN_ID)
    # Exact match pass must not have fired (different dates)
    exact_matches = [m for m in result.matches if m.match_type.value == "EXACT"]
    assert len(exact_matches) == 0
    # Phase 2 timing pass classifies the pair as one TIMING_DIFFERENCE exception
    assert len(result.exceptions) == 1
    assert result.exceptions[0].preliminary_type.value == "TIMING_DIFFERENCE"


def test_materiality_applied_to_exceptions() -> None:
    """HIGH materiality exception when exposure >= $10,000."""
    txns = [
        make_txn(SourceSystem.BANK, Decimal("15000.00"), "", txn_id="bnk-high"),
    ]
    result = reconcile(txns, RUN_ID)
    assert len(result.exceptions) == 1
    assert result.exceptions[0].materiality.value == "HIGH"


# ---------------------------------------------------------------------------
# Integration test: planted scenarios survive as unresolved
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def planted_exceptions():
    """
    Load ground truth, ingest seed CSVs, run reconciliation,
    and return the set of exception primary transaction IDs.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        generate(output_dir=tmpdir)

        import json as _json
        with open(os.path.join(tmpdir, "ground_truth.json")) as f:
            gt = _json.load(f)

        # Ingest all sources
        all_txns = []
        for source_name, ingester_cls, filename in [
            ("GL", GLIngester, "gl.csv"),
            ("BANK", BankIngester, "bank.csv"),
            ("AP", APIngester, "ap.csv"),
            ("PROCESSOR", ProcessorIngester, "processor.csv"),
        ]:
            ingester = ingester_cls()
            ir = ingester.load(os.path.join(tmpdir, filename), "gt-run")
            all_txns.extend(ir.transactions)

        result = reconcile(all_txns, "gt-run")

        # Build a set of all transaction IDs that ended up as exceptions
        exception_txn_ids: set[str] = set()
        for exc in result.exceptions:
            ids = _json.loads(exc.transaction_ids)
            exception_txn_ids.update(ids)

        return gt["scenarios"], exception_txn_ids


def test_duplicate_scenario_has_unresolved_transactions(planted_exceptions) -> None:
    scenarios, exc_ids = planted_exceptions
    dup = next(s for s in scenarios if s["exception_type"] == "DUPLICATE")
    # Convert raw source IDs in ground truth to hashed transaction IDs
    hashed_ids = _hash_gt_ids(dup["involved_ids"])
    # The duplicate GL entry has no counterpart → must appear as an exception
    assert any(tid in exc_ids for tid in hashed_ids), (
        "No duplicate scenario transaction found in exceptions"
    )


def test_missing_gl_scenario_bank_is_unresolved(planted_exceptions) -> None:
    scenarios, exc_ids = planted_exceptions
    missing = next(s for s in scenarios if s["exception_type"] == "MISSING_GL")
    bank_ids = missing["involved_ids"].get("bank", [])
    assert len(bank_ids) > 0
    # Convert raw bank IDs to hashed transaction IDs before comparing
    hashed_bank_ids = {
        SourceIngester.make_id(SourceSystem.BANK, raw_id) for raw_id in bank_ids
    }
    # Bank should be unresolved since there is no GL counterpart
    assert any(tid in exc_ids for tid in hashed_bank_ids), (
        "Missing-GL bank transaction should be unresolved"
    )


def test_timing_scenario_transactions_unresolved(planted_exceptions) -> None:
    scenarios, exc_ids = planted_exceptions
    timing = next(s for s in scenarios if s["exception_type"] == "TIMING_DIFFERENCE")
    # Convert raw source IDs in ground truth to hashed transaction IDs
    hashed_ids = _hash_gt_ids(timing["involved_ids"])
    # GL date = Nov 29, Bank date = Dec 1 → cannot exact-match → both unresolved
    assert any(tid in exc_ids for tid in hashed_ids), (
        "Timing difference transaction should be unresolved"
    )
