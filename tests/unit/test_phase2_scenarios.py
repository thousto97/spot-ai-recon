"""
Phase 2 acceptance tests — five planted scenario classification.

Each test:
  1. Regenerates the seed data into a temp directory
  2. Ingests all four sources
  3. Runs the full Phase 2 reconciliation pipeline
  4. Verifies the planted scenario was classified with the expected exception type
  5. Verifies the evidence bundle contains the expected related transaction IDs

Tests read ground_truth.json to determine expected answers.
Application logic does NOT read ground_truth.json.
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest

from backend.core.ingestion import APIngester, BankIngester, GLIngester, ProcessorIngester
from backend.core.ingestion.base import SourceIngester
from backend.core.reconciliation.engine import reconcile
from backend.models.enums import ExceptionType, SourceSystem
from backend.seed.generate_seed_data import generate

# Ground-truth source-key → SourceSystem for ID hashing
_GT_SOURCE_MAP: dict[str, SourceSystem] = {
    "gl": SourceSystem.GL,
    "bank": SourceSystem.BANK,
    "ap": SourceSystem.AP,
    "processor": SourceSystem.PROCESSOR,
}


def _hash_gt_ids(involved_ids: dict[str, list[str]]) -> set[str]:
    """Convert raw ground-truth source IDs to hashed transaction IDs."""
    hashed: set[str] = set()
    for source_key, raw_ids in involved_ids.items():
        source_system = _GT_SOURCE_MAP[source_key]
        for raw_id in raw_ids:
            hashed.add(SourceIngester.make_id(source_system, raw_id))
    return hashed


@pytest.fixture(scope="module")
def phase2_result():
    """
    Generate seed data, ingest, run full Phase 2 reconciliation.
    Returns (scenarios, result) where scenarios is the ground-truth list.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        generate(output_dir=tmpdir)

        with open(os.path.join(tmpdir, "ground_truth.json")) as f:
            gt = json.load(f)

        all_txns = []
        for ingester_cls, filename in [
            (GLIngester, "gl.csv"),
            (BankIngester, "bank.csv"),
            (APIngester, "ap.csv"),
            (ProcessorIngester, "processor.csv"),
        ]:
            ingester = ingester_cls()
            ir = ingester.load(os.path.join(tmpdir, filename), "p2-run")
            all_txns.extend(ir.transactions)

        result = reconcile(all_txns, "p2-run")
        yield gt["scenarios"], result


def _get_exception_for_scenario(result, scenario_hashed_ids):
    """Find the exception whose transaction_ids or related_transaction_ids overlap with scenario IDs."""
    import json as _json
    for exc in result.exceptions:
        primary_ids = set(_json.loads(exc.transaction_ids))
        related_ids = set(_json.loads(exc.related_transaction_ids))
        all_exc_ids = primary_ids | related_ids
        if all_exc_ids & scenario_hashed_ids:
            return exc
    return None


# ---------------------------------------------------------------------------
# Scenario 1 — Processor Fee
# ---------------------------------------------------------------------------

def test_processor_fee_scenario_classified(phase2_result) -> None:
    """Scenario 1 (PROCESSOR_FEE) — GL+Processor+Bank are matched as a processor-fee group."""
    scenarios, result = phase2_result
    s1 = next(s for s in scenarios if s["exception_type"] == "PROCESSOR_FEE")
    hashed = _hash_gt_ids(s1["involved_ids"])

    # In Phase 2 the processor-fee pass MATCHES all three records —
    # so they should not appear as an exception.
    # Verify they were matched (consumed) rather than left as an exception.
    for match in result.matches:
        ids = set(json.loads(match.transaction_ids))
        if ids & hashed:
            assert match.match_type.value == "PROCESSOR_FEE", (
                f"Expected PROCESSOR_FEE match type, got {match.match_type}"
            )
            # All three scenario IDs should be in the match
            assert ids >= hashed, f"Match missing scenario IDs. Match: {ids}, Expected: {hashed}"
            return
    pytest.fail("No PROCESSOR_FEE match found containing Scenario 1 IDs")


def test_processor_fee_match_contains_all_three_records(phase2_result) -> None:
    """Scenario 1 match must include GL, Bank, and Processor records."""
    scenarios, result = phase2_result
    s1 = next(s for s in scenarios if s["exception_type"] == "PROCESSOR_FEE")
    hashed = _hash_gt_ids(s1["involved_ids"])

    for match in result.matches:
        ids = set(json.loads(match.transaction_ids))
        if ids & hashed:
            # Verify all three hashed IDs are present
            assert ids >= hashed, f"Match {ids} does not contain all scenario IDs {hashed}"
            return
    pytest.fail("No PROCESSOR_FEE match found")


# ---------------------------------------------------------------------------
# Scenario 2 — Duplicate
# ---------------------------------------------------------------------------

def test_duplicate_scenario_classified(phase2_result) -> None:
    """Scenario 2 (DUPLICATE) — the duplicate GL entry is classified as DUPLICATE exception."""
    scenarios, result = phase2_result
    s2 = next(s for s in scenarios if s["exception_type"] == "DUPLICATE")
    hashed = _hash_gt_ids(s2["involved_ids"])

    duplicate_exceptions = [
        exc for exc in result.exceptions
        if exc.preliminary_type == ExceptionType.DUPLICATE
    ]
    assert len(duplicate_exceptions) > 0, "No DUPLICATE exceptions found"

    # Find the duplicate exception that relates to this scenario
    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None, "No exception found involving Scenario 2 IDs"
    assert exc.preliminary_type == ExceptionType.DUPLICATE, (
        f"Expected DUPLICATE, got {exc.preliminary_type}"
    )


def test_duplicate_scenario_evidence_includes_matched_peer(phase2_result) -> None:
    """Scenario 2 evidence should include the matched GL peer (the original entry)."""
    scenarios, result = phase2_result
    s2 = next(s for s in scenarios if s["exception_type"] == "DUPLICATE")
    hashed = _hash_gt_ids(s2["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None

    primary_ids = set(json.loads(exc.transaction_ids))
    related_ids = set(json.loads(exc.related_transaction_ids))
    all_ids = primary_ids | related_ids

    # The exception should reference multiple GL IDs from the scenario
    scenario_gl_ids = {
        SourceIngester.make_id(SourceSystem.GL, raw_id)
        for raw_id in s2["involved_ids"].get("gl", [])
    }
    overlap = all_ids & scenario_gl_ids
    assert len(overlap) >= 1, f"Exception evidence doesn't include scenario GL IDs. Got: {all_ids}"


# ---------------------------------------------------------------------------
# Scenario 3 — Missing GL
# ---------------------------------------------------------------------------

def test_missing_gl_scenario_classified(phase2_result) -> None:
    """Scenario 3 (MISSING_GL) — AP+Bank activity without GL is classified as MISSING_GL."""
    scenarios, result = phase2_result
    s3 = next(s for s in scenarios if s["exception_type"] == "MISSING_GL")
    hashed = _hash_gt_ids(s3["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None, "No exception found involving Scenario 3 IDs"
    assert exc.preliminary_type == ExceptionType.MISSING_GL, (
        f"Expected MISSING_GL, got {exc.preliminary_type}"
    )


def test_missing_gl_scenario_evidence_includes_bank_and_ap(phase2_result) -> None:
    """Scenario 3 exception should include both AP and Bank transaction IDs."""
    scenarios, result = phase2_result
    s3 = next(s for s in scenarios if s["exception_type"] == "MISSING_GL")

    # Get hashed IDs for bank and ap
    bank_ids = {
        SourceIngester.make_id(SourceSystem.BANK, raw_id)
        for raw_id in s3["involved_ids"].get("bank", [])
    }
    ap_ids = {
        SourceIngester.make_id(SourceSystem.AP, raw_id)
        for raw_id in s3["involved_ids"].get("ap", [])
    }
    all_expected = bank_ids | ap_ids
    hashed = _hash_gt_ids(s3["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None

    primary_ids = set(json.loads(exc.transaction_ids))
    assert primary_ids >= all_expected, (
        f"MISSING_GL exception does not contain both bank and AP IDs. "
        f"Primary: {primary_ids}, Expected: {all_expected}"
    )


# ---------------------------------------------------------------------------
# Scenario 4 — Timing Difference
# ---------------------------------------------------------------------------

def test_timing_difference_scenario_classified(phase2_result) -> None:
    """Scenario 4 (TIMING_DIFFERENCE) — GL Nov 29 / Bank Dec 1 classified as TIMING_DIFFERENCE."""
    scenarios, result = phase2_result
    s4 = next(s for s in scenarios if s["exception_type"] == "TIMING_DIFFERENCE")
    hashed = _hash_gt_ids(s4["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None, "No exception found involving Scenario 4 IDs"
    assert exc.preliminary_type == ExceptionType.TIMING_DIFFERENCE, (
        f"Expected TIMING_DIFFERENCE, got {exc.preliminary_type}"
    )


def test_timing_difference_facts_include_date_gap(phase2_result) -> None:
    """Scenario 4 deterministic_facts should include date_gap_days."""
    scenarios, result = phase2_result
    s4 = next(s for s in scenarios if s["exception_type"] == "TIMING_DIFFERENCE")
    hashed = _hash_gt_ids(s4["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None

    facts = json.loads(exc.deterministic_facts)
    assert "date_gap_days" in facts, f"date_gap_days missing from facts: {facts}"
    assert facts["date_gap_days"] == 2, (
        f"Expected 2-day gap (Nov 29 → Dec 1), got {facts['date_gap_days']}"
    )


def test_timing_difference_includes_both_sides(phase2_result) -> None:
    """Scenario 4 exception should reference both the GL and Bank IDs (primary or related)."""
    scenarios, result = phase2_result
    s4 = next(s for s in scenarios if s["exception_type"] == "TIMING_DIFFERENCE")
    gl_ids = {
        SourceIngester.make_id(SourceSystem.GL, raw_id)
        for raw_id in s4["involved_ids"].get("gl", [])
    }
    bank_ids = {
        SourceIngester.make_id(SourceSystem.BANK, raw_id)
        for raw_id in s4["involved_ids"].get("bank", [])
    }
    hashed = _hash_gt_ids(s4["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None

    # In Pattern B, the GL is already matched (in related_ids) and Bank is primary
    primary_ids = set(json.loads(exc.transaction_ids))
    related_ids = set(json.loads(exc.related_transaction_ids))
    all_exc_ids = primary_ids | related_ids

    assert bank_ids <= all_exc_ids, (
        f"Bank ID missing from TIMING_DIFFERENCE exception. Exception IDs: {all_exc_ids}"
    )
    assert gl_ids <= all_exc_ids, (
        f"GL ID missing from TIMING_DIFFERENCE exception evidence. Exception IDs: {all_exc_ids}"
    )


# ---------------------------------------------------------------------------
# Scenario 5 — Ambiguous
# ---------------------------------------------------------------------------

def test_ambiguous_scenario_classified(phase2_result) -> None:
    """Scenario 5 (AMBIGUOUS) — miscoded GL is classified as AMBIGUOUS, not falsely resolved."""
    scenarios, result = phase2_result
    s5 = next(s for s in scenarios if s["exception_type"] == "AMBIGUOUS")
    hashed = _hash_gt_ids(s5["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None, "No exception found involving Scenario 5 IDs"
    assert exc.preliminary_type == ExceptionType.AMBIGUOUS, (
        f"Expected AMBIGUOUS, got {exc.preliminary_type}. "
        "Deterministic engine should not claim certain resolution for a miscoded transaction."
    )


def test_ambiguous_scenario_is_not_processor_fee(phase2_result) -> None:
    """Scenario 5 must NOT be classified as PROCESSOR_FEE (amounts are equal, no fee relationship)."""
    scenarios, result = phase2_result
    s5 = next(s for s in scenarios if s["exception_type"] == "AMBIGUOUS")
    hashed = _hash_gt_ids(s5["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    if exc:
        assert exc.preliminary_type != ExceptionType.PROCESSOR_FEE


# ---------------------------------------------------------------------------
# False-positive safeguards
# ---------------------------------------------------------------------------

def test_no_false_duplicate_from_common_amounts() -> None:
    """
    Transactions with same amount but different references should NOT trigger duplicate.
    Duplicate detection requires matching reference.
    """
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "fp-dup-test"

    def txn(tid, source, amt, ref, d=date(2026, 11, 10)):
        return Transaction(
            id=tid, source=source, transaction_date=d, amount=amt,
            reference=ref, description="Test", raw_payload="{}", run_id=RUN,
        )

    txns = [
        txn("gl-a", SourceSystem.GL, Decimal("500.00"), "REF-A"),
        txn("bnk-a", SourceSystem.BANK, Decimal("-500.00"), "REF-A"),
        txn("gl-b", SourceSystem.GL, Decimal("500.00"), "REF-B"),  # same amount, different ref
    ]
    result = reconcile(txns, RUN)
    # gl-a and bnk-a should match; gl-b should NOT be classified as DUPLICATE
    dup_exceptions = [e for e in result.exceptions if e.preliminary_type == ExceptionType.DUPLICATE]
    assert len(dup_exceptions) == 0, (
        "Common amount with different reference should not trigger duplicate detection"
    )


def test_no_false_missing_gl_for_single_bank_record() -> None:
    """
    A single unmatched bank record (no matching AP) should NOT be classified as MISSING_GL.
    MISSING_GL requires both AP and Bank for the same reference.
    """
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "fp-missing-gl-test"
    txns = [
        Transaction(
            id="bnk-only", source=SourceSystem.BANK,
            transaction_date=date(2026, 11, 10), amount=Decimal("-500.00"),
            reference="REF-X", description="Lone bank record",
            raw_payload="{}", run_id=RUN,
        ),
    ]
    result = reconcile(txns, RUN)
    missing_gl_exceptions = [e for e in result.exceptions if e.preliminary_type == ExceptionType.MISSING_GL]
    assert len(missing_gl_exceptions) == 0, (
        "Single bank record without AP should NOT trigger MISSING_GL"
    )


def test_no_false_processor_fee_from_arbitrary_difference() -> None:
    """
    GL and Bank with different amounts but no Processor settlement record should NOT
    trigger a PROCESSOR_FEE classification.
    """
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "fp-proc-fee-test"
    txns = [
        Transaction(
            id="gl-proc", source=SourceSystem.GL,
            transaction_date=date(2026, 11, 10), amount=Decimal("1000.00"),
            reference="STL-999", description="GL revenue",
            raw_payload="{}", run_id=RUN,
        ),
        Transaction(
            id="bnk-proc", source=SourceSystem.BANK,
            transaction_date=date(2026, 11, 10), amount=Decimal("971.00"),
            reference="STL-999", description="Bank net",
            raw_payload="{}", run_id=RUN,
        ),
    ]
    result = reconcile(txns, RUN)
    proc_matches = [m for m in result.matches if m.match_type.value == "PROCESSOR_FEE"]
    assert len(proc_matches) == 0, (
        "No Processor settlement record → should NOT trigger PROCESSOR_FEE match"
    )


def test_exact_matches_do_not_become_duplicates() -> None:
    """Normal exact-matched transactions must not be flagged as duplicates."""
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "fp-exact-dup-test"
    txns = [
        Transaction(id="gl-1", source=SourceSystem.GL, transaction_date=date(2026, 11, 10),
                    amount=Decimal("800.00"), reference="INV-100", description="GL entry",
                    raw_payload="{}", run_id=RUN),
        Transaction(id="bnk-1", source=SourceSystem.BANK, transaction_date=date(2026, 11, 10),
                    amount=Decimal("-800.00"), reference="INV-100", description="Bank",
                    raw_payload="{}", run_id=RUN),
        Transaction(id="gl-2", source=SourceSystem.GL, transaction_date=date(2026, 11, 15),
                    amount=Decimal("800.00"), reference="INV-101", description="GL entry 2",
                    raw_payload="{}", run_id=RUN),
        Transaction(id="bnk-2", source=SourceSystem.BANK, transaction_date=date(2026, 11, 15),
                    amount=Decimal("-800.00"), reference="INV-101", description="Bank 2",
                    raw_payload="{}", run_id=RUN),
    ]
    result = reconcile(txns, RUN)
    assert len(result.matches) == 2
    dup_exceptions = [e for e in result.exceptions if e.preliminary_type == ExceptionType.DUPLICATE]
    assert len(dup_exceptions) == 0, "Normally matched transactions should not become duplicates"


# ---------------------------------------------------------------------------
# AMBIGUOUS vs UNCLASSIFIED semantics enforcement
# ---------------------------------------------------------------------------

def test_unmatched_ap_with_no_cross_source_peer_is_unclassified() -> None:
    """
    A routine unmatched AP record whose GL+Bank partners were matched should
    remain UNCLASSIFIED, not AMBIGUOUS.

    Background: in normal AP reconciliation, AP+GL+Bank all share a reference.
    Exact match consumes GL+Bank. If the AP itself was not consumed (e.g. it
    had a slightly different amount), it should be UNCLASSIFIED — its reference
    partners are all consumed and there are no cross-source unmatched peers.
    """
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "unclassified-ap-test"

    # GL + Bank exact-match (same ref, same amount, same date)
    # AP has same reference but slightly different amount — will not match
    txns = [
        Transaction(id="gl-x", source=SourceSystem.GL, transaction_date=date(2026, 11, 10),
                    amount=Decimal("1000.00"), reference="INV-X", description="GL expense",
                    account_code="6100", raw_payload="{}", run_id=RUN),
        Transaction(id="bnk-x", source=SourceSystem.BANK, transaction_date=date(2026, 11, 10),
                    amount=Decimal("-1000.00"), reference="INV-X", description="Bank payment",
                    raw_payload="{}", run_id=RUN),
        Transaction(id="ap-x", source=SourceSystem.AP, transaction_date=date(2026, 11, 10),
                    amount=Decimal("1000.00"), reference="INV-X", description="AP record",
                    account_code="6100", raw_payload="{}", run_id=RUN),
    ]
    result = reconcile(txns, RUN)

    # GL+Bank should match; AP (same ref, same account code) remains unmatched
    ap_exceptions = [
        e for e in result.exceptions
        if any("ap-x" in ids for ids in [
            __import__("json").loads(e.transaction_ids)
        ])
    ]

    if ap_exceptions:
        exc = ap_exceptions[0]
        assert exc.preliminary_type == ExceptionType.UNCLASSIFIED, (
            f"Unmatched AP with no cross-source peer and matching account code should be "
            f"UNCLASSIFIED, got {exc.preliminary_type}"
        )


def test_unmatched_ap_same_account_code_as_gl_is_not_ambiguous() -> None:
    """
    An unmatched AP whose reference links to a consumed GL with the SAME account code
    must be UNCLASSIFIED (not AMBIGUOUS). Account-code mismatch is what triggers
    the Case B AMBIGUOUS rule — a matching account code means no conflict.
    """
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "unclassified-matching-acct-test"

    txns = [
        Transaction(id="gl-y", source=SourceSystem.GL, transaction_date=date(2026, 11, 15),
                    amount=Decimal("500.00"), reference="INV-Y", description="GL entry",
                    account_code="6300", raw_payload="{}", run_id=RUN),
        Transaction(id="bnk-y", source=SourceSystem.BANK, transaction_date=date(2026, 11, 15),
                    amount=Decimal("-500.00"), reference="INV-Y", description="Bank",
                    raw_payload="{}", run_id=RUN),
        Transaction(id="ap-y", source=SourceSystem.AP, transaction_date=date(2026, 11, 15),
                    amount=Decimal("500.00"), reference="INV-Y", description="AP",
                    account_code="6300",  # same as GL — no conflict
                    raw_payload="{}", run_id=RUN),
    ]
    result = reconcile(txns, RUN)

    ap_excepts = [
        e for e in result.exceptions
        if "ap-y" in __import__("json").loads(e.transaction_ids)
    ]
    if ap_excepts:
        exc = ap_excepts[0]
        assert exc.preliminary_type != ExceptionType.AMBIGUOUS, (
            "AP with matching account code as consumed GL should NOT be AMBIGUOUS"
        )


def test_ambiguous_case_b_ap_account_mismatch() -> None:
    """
    An unmatched AP with a DIFFERENT account code than a consumed GL for the same
    reference is classified as AMBIGUOUS (Case B — potential miscoding).
    This is the core Scenario 5 / AMBIGUOUS mechanism.
    """
    from backend.models.enums import SourceSystem
    from backend.models.transaction import Transaction
    from decimal import Decimal
    from datetime import date

    RUN = "ambiguous-case-b-test"

    txns = [
        Transaction(id="gl-misc", source=SourceSystem.GL, transaction_date=date(2026, 11, 20),
                    amount=Decimal("750.00"), reference="INV-MISC", description="GL miscoded",
                    account_code="6200",  # wrong account
                    raw_payload="{}", run_id=RUN),
        Transaction(id="bnk-misc", source=SourceSystem.BANK, transaction_date=date(2026, 11, 20),
                    amount=Decimal("-750.00"), reference="INV-MISC", description="Bank",
                    raw_payload="{}", run_id=RUN),
        Transaction(id="ap-misc", source=SourceSystem.AP, transaction_date=date(2026, 11, 20),
                    amount=Decimal("750.00"), reference="INV-MISC", description="AP",
                    account_code="6400",  # correct account — different from GL
                    raw_payload="{}", run_id=RUN),
    ]
    result = reconcile(txns, RUN)

    # GL+Bank should match; AP remains with account code conflict
    ap_excepts = [
        e for e in result.exceptions
        if "ap-misc" in __import__("json").loads(e.transaction_ids)
    ]
    assert len(ap_excepts) == 1, "AP with account mismatch vs consumed GL should produce exactly one exception"
    assert ap_excepts[0].preliminary_type == ExceptionType.AMBIGUOUS, (
        f"AP with account code mismatch vs consumed GL should be AMBIGUOUS, "
        f"got {ap_excepts[0].preliminary_type}"
    )
    # Verify the case is recorded in deterministic_facts
    facts = __import__("json").loads(ap_excepts[0].deterministic_facts)
    assert facts.get("ambiguous_case") == "B", f"Expected ambiguous_case B, got: {facts}"
    assert facts.get("account_code_ap") == "6400"
    assert facts.get("account_code_gl") == "6200"


def test_scenario5_ambiguous_case_b_facts(phase2_result) -> None:
    """
    Scenario 5 (planted AMBIGUOUS) must be classified via Case B:
    AP account code 6400 vs GL account code 6200 — miscoded transaction.
    """
    scenarios, result = phase2_result
    s5 = next(s for s in scenarios if s["exception_type"] == "AMBIGUOUS")
    hashed = _hash_gt_ids(s5["involved_ids"])

    exc = _get_exception_for_scenario(result, hashed)
    assert exc is not None
    assert exc.preliminary_type == ExceptionType.AMBIGUOUS

    facts = json.loads(exc.deterministic_facts)
    assert facts.get("ambiguous_case") == "B", (
        f"Scenario 5 should be AMBIGUOUS Case B (account code mismatch). Facts: {facts}"
    )
    assert facts.get("account_code_ap") == "6400", f"Expected AP account 6400, got: {facts}"
    assert facts.get("account_code_gl") == "6200", f"Expected GL account 6200, got: {facts}"


def test_bulk_seed_ambiguous_count_is_small(phase2_result) -> None:
    """
    After the AMBIGUOUS/UNCLASSIFIED fix, the count of AMBIGUOUS exceptions
    in the full seed dataset must be very small (at most a few — only Scenario 5
    and any genuine cross-source or account-mismatch cases).
    It must NOT be in the hundreds; that indicated the old broken classification.
    """
    _, result = phase2_result
    ambiguous_count = sum(
        1 for e in result.exceptions
        if e.preliminary_type == ExceptionType.AMBIGUOUS
    )
    # Scenario 5 contributes 1. There should be no mass misclassification.
    # Allow a generous upper bound for any genuine background cross-source cases,
    # but certainly not the 600+ that indicated the broken rule.
    assert ambiguous_count <= 20, (
        f"AMBIGUOUS count is {ambiguous_count} — suspiciously high. "
        "AMBIGUOUS should only classify transactions with genuine conflicting evidence, "
        "not generic residual records."
    )
