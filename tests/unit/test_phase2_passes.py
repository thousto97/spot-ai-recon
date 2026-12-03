"""
Phase 2 unit tests for individual reconciliation passes.

Tests each pass in isolation with minimal in-memory fixtures.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from backend.core.reconciliation.engine import reconcile
from backend.core.reconciliation.passes.amount_tolerance import run_amount_tolerance
from backend.core.reconciliation.passes.date_tolerance import run_date_tolerance
from backend.core.reconciliation.passes.duplicate import run_duplicate_detection
from backend.core.reconciliation.passes.missing_side import run_missing_gl
from backend.core.reconciliation.passes.one_to_many import run_one_to_many
from backend.core.reconciliation.passes.processor_fee import run_processor_fee
from backend.core.reconciliation.passes.timing import run_timing_difference
from backend.core.reconciliation.result import ReconciliationResult
from backend.models.enums import ExceptionType, MatchType, SourceSystem
from backend.models.transaction import Transaction

RUN_ID = "pass-unit-test"


def txn(tid, source, amount, ref=None, d=date(2026, 11, 10), desc="Test", entity=None, raw="{}"):
    return Transaction(
        id=tid,
        source=source,
        transaction_date=d,
        amount=amount,
        reference=ref,
        description=desc,
        entity_id=entity,
        raw_payload=raw,
        run_id=RUN_ID,
    )


# ---------------------------------------------------------------------------
# Date-tolerance pass
# ---------------------------------------------------------------------------

class TestDateTolerance:
    def test_matches_within_tolerance(self) -> None:
        """GL and Bank with same ref+amount but 2 days apart → DATE_TOLERANCE match."""
        gl = txn("gl1", SourceSystem.GL, Decimal("500.00"), "REF-1", date(2026, 11, 10))
        bank = txn("bnk1", SourceSystem.BANK, Decimal("-500.00"), "REF-1", date(2026, 11, 12))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_date_tolerance([gl, bank], RUN_ID, used, result, tolerance_days=3)
        assert len(result.matches) == 1
        assert result.matches[0].match_type == MatchType.DATE_TOLERANCE
        assert "gl1" in used and "bnk1" in used

    def test_no_match_beyond_tolerance(self) -> None:
        """GL and Bank with 5-day gap (tolerance=3) → no match."""
        gl = txn("gl2", SourceSystem.GL, Decimal("500.00"), "REF-2", date(2026, 11, 10))
        bank = txn("bnk2", SourceSystem.BANK, Decimal("-500.00"), "REF-2", date(2026, 11, 15))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_date_tolerance([gl, bank], RUN_ID, used, result, tolerance_days=3)
        assert len(result.matches) == 0

    def test_requires_reference(self) -> None:
        """Transactions without reference cannot be date-tolerance matched."""
        gl = txn("gl3", SourceSystem.GL, Decimal("500.00"), None, date(2026, 11, 10))
        bank = txn("bnk3", SourceSystem.BANK, Decimal("-500.00"), None, date(2026, 11, 12))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_date_tolerance([gl, bank], RUN_ID, used, result, tolerance_days=3)
        assert len(result.matches) == 0

    def test_requires_exact_amount(self) -> None:
        """Different amounts should not be date-tolerance matched."""
        gl = txn("gl4", SourceSystem.GL, Decimal("500.00"), "REF-3", date(2026, 11, 10))
        bank = txn("bnk4", SourceSystem.BANK, Decimal("-490.00"), "REF-3", date(2026, 11, 12))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_date_tolerance([gl, bank], RUN_ID, used, result, tolerance_days=3)
        assert len(result.matches) == 0

    def test_skips_already_used(self) -> None:
        """Pre-consumed transaction should not be matched again."""
        gl = txn("gl5", SourceSystem.GL, Decimal("500.00"), "REF-4", date(2026, 11, 10))
        bank = txn("bnk5", SourceSystem.BANK, Decimal("-500.00"), "REF-4", date(2026, 11, 12))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = {"gl5"}  # already consumed
        run_date_tolerance([gl, bank], RUN_ID, used, result, tolerance_days=3)
        assert len(result.matches) == 0


# ---------------------------------------------------------------------------
# Amount-tolerance pass
# ---------------------------------------------------------------------------

class TestAmountTolerance:
    def test_matches_within_cent_tolerance(self) -> None:
        """GL and Bank with same ref+date, $0.01 difference → AMOUNT_TOLERANCE match."""
        gl = txn("gl10", SourceSystem.GL, Decimal("500.00"), "REF-A")
        bank = txn("bnk10", SourceSystem.BANK, Decimal("-499.99"), "REF-A")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_amount_tolerance([gl, bank], RUN_ID, used, result, tolerance=Decimal("0.01"))
        assert len(result.matches) == 1
        assert result.matches[0].match_type == MatchType.AMOUNT_TOLERANCE

    def test_no_match_beyond_tolerance(self) -> None:
        """$0.05 difference with $0.01 tolerance → no match."""
        gl = txn("gl11", SourceSystem.GL, Decimal("500.00"), "REF-B")
        bank = txn("bnk11", SourceSystem.BANK, Decimal("-499.95"), "REF-B")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_amount_tolerance([gl, bank], RUN_ID, used, result, tolerance=Decimal("0.01"))
        assert len(result.matches) == 0

    def test_excludes_fee_like_variance(self) -> None:
        """Large variance (>0.5% of amount) is fee-like, should NOT be amount-tolerance matched."""
        gl = txn("gl12", SourceSystem.GL, Decimal("1000.00"), "REF-C")
        bank = txn("bnk12", SourceSystem.BANK, Decimal("-971.00"), "REF-C")  # 2.9% difference
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_amount_tolerance([gl, bank], RUN_ID, used, result, tolerance=Decimal("100.00"))
        # Even with large tolerance, fee-like variance should be refused
        # Note: tolerance > variance here, but fraction > 0.005
        assert len(result.matches) == 0

    def test_requires_matching_date(self) -> None:
        """Different dates → not an amount-tolerance match (handled by date_tolerance pass)."""
        gl = txn("gl13", SourceSystem.GL, Decimal("500.00"), "REF-D", date(2026, 11, 10))
        bank = txn("bnk13", SourceSystem.BANK, Decimal("-499.99"), "REF-D", date(2026, 11, 15))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_amount_tolerance([gl, bank], RUN_ID, used, result, tolerance=Decimal("0.01"))
        assert len(result.matches) == 0


# ---------------------------------------------------------------------------
# Processor-fee pass
# ---------------------------------------------------------------------------

class TestProcessorFee:
    def _make_processor_txn(self, tid, gross, fee, net, ref, d=date(2026, 11, 14)):
        """Create a processor settlement transaction with correct raw_payload."""
        import json
        raw = {
            "settlement_id": tid,
            "gross_amount": str(gross),
            "fee_amount": str(fee),
            "net_amount": str(net),
        }
        return txn(tid, SourceSystem.PROCESSOR, net, ref, d, raw=json.dumps(raw))

    def test_matches_gross_net_fee_triplet(self) -> None:
        """GL(gross) + Processor(gross/fee/net) + Bank(net) → PROCESSOR_FEE match."""
        gross = Decimal("10000.00")
        fee = Decimal("290.00")
        net = gross - fee
        ref = "STL-001"

        import json
        raw = json.dumps({"gross_amount": str(gross), "fee_amount": str(fee), "net_amount": str(net)})
        gl = txn("gl-pf1", SourceSystem.GL, gross, ref)
        bank = txn("bnk-pf1", SourceSystem.BANK, net, ref)
        proc = txn("proc-pf1", SourceSystem.PROCESSOR, net, ref, raw=raw)

        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_processor_fee([gl, bank, proc], RUN_ID, used, result)
        assert len(result.matches) == 1
        assert result.matches[0].match_type == MatchType.PROCESSOR_FEE
        assert "gl-pf1" in used and "bnk-pf1" in used and "proc-pf1" in used

    def test_no_match_without_processor_record(self) -> None:
        """GL and Bank with fee-like difference but no Processor record → no PROCESSOR_FEE match."""
        gl = txn("gl-pf2", SourceSystem.GL, Decimal("10000.00"), "STL-002")
        bank = txn("bnk-pf2", SourceSystem.BANK, Decimal("9710.00"), "STL-002")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_processor_fee([gl, bank], RUN_ID, used, result)
        assert len(result.matches) == 0

    def test_no_match_with_zero_fee(self) -> None:
        """Zero fee should not trigger processor-fee matching."""
        gross = Decimal("5000.00")
        ref = "STL-003"
        import json
        raw = json.dumps({"gross_amount": str(gross), "fee_amount": "0.00", "net_amount": str(gross)})
        gl = txn("gl-pf3", SourceSystem.GL, gross, ref)
        bank = txn("bnk-pf3", SourceSystem.BANK, gross, ref)
        proc = txn("proc-pf3", SourceSystem.PROCESSOR, gross, ref, raw=raw)
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_processor_fee([gl, bank, proc], RUN_ID, used, result)
        assert len(result.matches) == 0  # Zero fee → no processor-fee relationship


# ---------------------------------------------------------------------------
# One-to-many pass
# ---------------------------------------------------------------------------

class TestOneToMany:
    def test_one_gl_to_two_bank(self) -> None:
        """One GL entry matched by two bank entries that sum to its amount."""
        gl = txn("gl-m1", SourceSystem.GL, Decimal("300.00"), "REF-M", entity="VND-001")
        b1 = txn("bnk-m1a", SourceSystem.BANK, Decimal("-200.00"), "REF-M", entity="VND-001")
        b2 = txn("bnk-m1b", SourceSystem.BANK, Decimal("-100.00"), "REF-M", entity="VND-001")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_one_to_many([gl, b1, b2], RUN_ID, used, result)
        assert len(result.matches) == 1
        assert result.matches[0].match_type == MatchType.ONE_TO_MANY
        import json
        ids = set(json.loads(result.matches[0].transaction_ids))
        assert ids == {"gl-m1", "bnk-m1a", "bnk-m1b"}

    def test_no_match_without_common_ref_or_entity(self) -> None:
        """Candidates must share reference or entity with GL."""
        gl = txn("gl-m2", SourceSystem.GL, Decimal("300.00"), "REF-X", entity="VND-001")
        b1 = txn("bnk-m2a", SourceSystem.BANK, Decimal("-200.00"), "REF-Y", entity="VND-002")
        b2 = txn("bnk-m2b", SourceSystem.BANK, Decimal("-100.00"), "REF-Z", entity="VND-003")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_one_to_many([gl, b1, b2], RUN_ID, used, result)
        assert len(result.matches) == 0


# ---------------------------------------------------------------------------
# Duplicate detection pass
# ---------------------------------------------------------------------------

class TestDuplicateDetection:
    def test_duplicate_gl_classified(self) -> None:
        """GL1 matched to bank, GL2 same ref/amount/date → DUPLICATE exception."""
        import json
        from backend.core.reconciliation.passes.exact import run_exact_match
        from backend.core.reconciliation.result import ReconciliationResult

        gl1 = txn("gl-d1", SourceSystem.GL, Decimal("500.00"), "INV-DUP")
        gl2 = txn("gl-d2", SourceSystem.GL, Decimal("500.00"), "INV-DUP")  # duplicate
        bank = txn("bnk-d1", SourceSystem.BANK, Decimal("-500.00"), "INV-DUP")

        # Run exact match first to establish GL1+Bank match
        result = run_exact_match([gl1, gl2, bank], RUN_ID)
        used = set(result.matched_ids)

        run_duplicate_detection([gl1, gl2, bank], RUN_ID, used, result)
        dup_exceptions = [e for e in result.exceptions if e.preliminary_type == ExceptionType.DUPLICATE]
        assert len(dup_exceptions) == 1
        assert dup_exceptions[0].primary_transaction_id == "gl-d2"

    def test_no_duplicate_different_references(self) -> None:
        """GL entries with different references are NOT duplicates."""
        from backend.core.reconciliation.passes.exact import run_exact_match

        gl1 = txn("gl-d3", SourceSystem.GL, Decimal("500.00"), "INV-A")
        gl2 = txn("gl-d4", SourceSystem.GL, Decimal("500.00"), "INV-B")  # different ref
        b1 = txn("bnk-d2", SourceSystem.BANK, Decimal("-500.00"), "INV-A")
        b2 = txn("bnk-d3", SourceSystem.BANK, Decimal("-500.00"), "INV-B")

        result = run_exact_match([gl1, gl2, b1, b2], RUN_ID)
        used = set(result.matched_ids)
        run_duplicate_detection([gl1, gl2, b1, b2], RUN_ID, used, result)
        dup_exceptions = [e for e in result.exceptions if e.preliminary_type == ExceptionType.DUPLICATE]
        assert len(dup_exceptions) == 0

    def test_duplicate_evidence_includes_matched_peer(self) -> None:
        """DUPLICATE exception should have the matched GL as related evidence."""
        import json
        from backend.core.reconciliation.passes.exact import run_exact_match

        gl1 = txn("gl-e1", SourceSystem.GL, Decimal("500.00"), "INV-EVD")
        gl2 = txn("gl-e2", SourceSystem.GL, Decimal("500.00"), "INV-EVD")
        bank = txn("bnk-e1", SourceSystem.BANK, Decimal("-500.00"), "INV-EVD")

        result = run_exact_match([gl1, gl2, bank], RUN_ID)
        used = set(result.matched_ids)
        run_duplicate_detection([gl1, gl2, bank], RUN_ID, used, result)

        dup = next(e for e in result.exceptions if e.preliminary_type == ExceptionType.DUPLICATE)
        related = json.loads(dup.related_transaction_ids)
        assert "gl-e1" in related, "Related evidence should include the matched peer GL"


# ---------------------------------------------------------------------------
# Missing-GL pass
# ---------------------------------------------------------------------------

class TestMissingGL:
    def test_ap_and_bank_no_gl_classified_as_missing_gl(self) -> None:
        """AP + Bank for same reference, no GL → MISSING_GL."""
        bank = txn("bnk-mgl1", SourceSystem.BANK, Decimal("-2000.00"), "INV-MGL")
        ap = txn("ap-mgl1", SourceSystem.AP, Decimal("2000.00"), "INV-MGL")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_missing_gl([bank, ap], RUN_ID, used, result)
        missing = [e for e in result.exceptions if e.preliminary_type == ExceptionType.MISSING_GL]
        assert len(missing) == 1

    def test_single_bank_no_ap_not_missing_gl(self) -> None:
        """Single unmatched bank record without AP → NOT MISSING_GL."""
        bank = txn("bnk-mgl2", SourceSystem.BANK, Decimal("-2000.00"), "INV-LONE")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_missing_gl([bank], RUN_ID, used, result)
        missing = [e for e in result.exceptions if e.preliminary_type == ExceptionType.MISSING_GL]
        assert len(missing) == 0

    def test_ap_bank_with_gl_not_missing_gl(self) -> None:
        """AP + Bank + GL for same reference → not MISSING_GL (GL exists)."""
        bank = txn("bnk-mgl3", SourceSystem.BANK, Decimal("-2000.00"), "INV-GL-EXISTS")
        ap = txn("ap-mgl3", SourceSystem.AP, Decimal("2000.00"), "INV-GL-EXISTS")
        gl = txn("gl-mgl3", SourceSystem.GL, Decimal("2000.00"), "INV-GL-EXISTS")
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_missing_gl([bank, ap, gl], RUN_ID, used, result)
        missing = [e for e in result.exceptions if e.preliminary_type == ExceptionType.MISSING_GL]
        assert len(missing) == 0


# ---------------------------------------------------------------------------
# Timing-difference pass
# ---------------------------------------------------------------------------

class TestTimingDifference:
    def test_pattern_a_gl_bank_large_gap(self) -> None:
        """Unmatched GL + unmatched Bank with same ref+amount, date gap > tolerance → TIMING_DIFFERENCE."""
        gl = txn("gl-td1", SourceSystem.GL, Decimal("1000.00"), "REF-TD", date(2026, 11, 29))
        bank = txn("bnk-td1", SourceSystem.BANK, Decimal("-1000.00"), "REF-TD", date(2026, 12, 5))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_timing_difference([gl, bank], RUN_ID, used, result, tolerance_days=3)
        timing = [e for e in result.exceptions if e.preliminary_type == ExceptionType.TIMING_DIFFERENCE]
        assert len(timing) == 1

    def test_no_timing_within_tolerance(self) -> None:
        """Small gap within tolerance → not a timing difference (handled by date_tolerance pass)."""
        gl = txn("gl-td2", SourceSystem.GL, Decimal("1000.00"), "REF-TD2", date(2026, 11, 29))
        bank = txn("bnk-td2", SourceSystem.BANK, Decimal("-1000.00"), "REF-TD2", date(2026, 11, 30))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_timing_difference([gl, bank], RUN_ID, used, result, tolerance_days=3)
        timing = [e for e in result.exceptions if e.preliminary_type == ExceptionType.TIMING_DIFFERENCE]
        assert len(timing) == 0

    def test_requires_reference(self) -> None:
        """Transactions without reference cannot be timing-difference classified."""
        gl = txn("gl-td3", SourceSystem.GL, Decimal("1000.00"), None, date(2026, 11, 29))
        bank = txn("bnk-td3", SourceSystem.BANK, Decimal("-1000.00"), None, date(2026, 12, 10))
        result = ReconciliationResult(run_id=RUN_ID)
        used: set[str] = set()
        run_timing_difference([gl, bank], RUN_ID, used, result, tolerance_days=3)
        timing = [e for e in result.exceptions if e.preliminary_type == ExceptionType.TIMING_DIFFERENCE]
        assert len(timing) == 0


# ---------------------------------------------------------------------------
# No-reuse across passes
# ---------------------------------------------------------------------------

class TestNoTransactionReuse:
    def test_exact_match_prevents_later_reuse(self) -> None:
        """Transaction consumed by exact match cannot be used in a later pass."""
        gl = txn("gl-nr1", SourceSystem.GL, Decimal("500.00"), "REF-NR")
        bank = txn("bnk-nr1", SourceSystem.BANK, Decimal("-500.00"), "REF-NR")
        bank2 = txn("bnk-nr2", SourceSystem.BANK, Decimal("-500.00"), "REF-NR")

        result = reconcile([gl, bank, bank2], RUN_ID)
        # GL and bank should be exact-matched; bank2 should not be matched again
        consumed_in_matches = set()
        import json
        for m in result.matches:
            consumed_in_matches.update(json.loads(m.transaction_ids))
        assert "gl-nr1" in consumed_in_matches
        # gl-nr1 should appear in exactly one match
        gl_match_count = sum(1 for m in result.matches if "gl-nr1" in json.loads(m.transaction_ids))
        assert gl_match_count == 1, "gl-nr1 used in more than one match"
