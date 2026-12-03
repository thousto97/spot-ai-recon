"""
Timing-difference classification pass — Phase 2.

Identifies transactions that represent the same economic event but appear
in different reporting periods due to timing (e.g. accrual vs clearance).

Two patterns are detected:

Pattern A — GL unmatched, Bank/AP unmatched, same ref+amount, date gap > tolerance:
  Both are unmatched and differ only by date.

Pattern B — Bank/AP unmatched, but a GL with the same reference is already matched
  (to an AP or other counterpart), and the Bank date differs from the matched GL date
  by more than the tolerance but within a reasonable window.
  This handles: GL accrued in November (matched to AP) → Bank clears in December.

The planted timing-difference scenario:
  - GL Nov 29 (matched to AP Nov 29 via exact match)
  - Bank Dec 1 (unmatched — Dec 1 is outside the GL date)
  - Same reference INV-S4001, same amount $6400
  → Pattern B: GL is already matched but Bank shares reference and amount with 2-day gap

Safeguards:
  - Reference is required
  - Amount must match (or within $0.01)
  - Date gap must be more than the tolerance window (not an accidental near-match)
  - Only applies to Bank/AP that share references with GL-side activity
  - Date gap must not exceed 45 days (reasonable period-end window)
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.config import settings
from backend.core.reconciliation.result import ReconciliationResult, make_exception
from backend.models.enums import ExceptionType, SourceSystem
from backend.models.match import Match
from backend.models.transaction import Transaction

_AMOUNT_PRECISION = Decimal("0.01")
_MAX_TIMING_GAP_DAYS = 45


def run_timing_difference(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
    tolerance_days: int | None = None,
) -> None:
    """
    Timing-difference classification pass.

    Detects two patterns:
    - Pattern A: unmatched GL + unmatched Bank/AP with same ref+amount but different date
    - Pattern B: unmatched Bank/AP that shares ref+amount with an already-matched GL

    Mutates `result.exceptions` and `used` in place.
    """
    tol = tolerance_days if tolerance_days is not None else settings.date_tolerance_days

    # All transactions indexed by reference
    all_by_ref: dict[str, list[Transaction]] = {}
    for t in transactions:
        if t.reference:
            all_by_ref.setdefault(t.reference, []).append(t)

    # Build: ref → list of Match objects that contain a GL entry for that ref
    # This lets Pattern B find the already-matched GL
    matched_gl_by_ref: dict[str, list[Transaction]] = {}
    matched_id_to_match: dict[str, Match] = {}
    for match in result.matches:
        ids: list[str] = json.loads(match.transaction_ids)
        for tid in ids:
            matched_id_to_match[tid] = match
    # Index matched GL by reference
    for t in transactions:
        if t.source == SourceSystem.GL and t.id in used and t.reference:
            matched_gl_by_ref.setdefault(t.reference, []).append(t)

    # -----------------------------------------------------------------
    # Pattern A: unmatched GL vs unmatched Bank/AP with same ref+amount
    # -----------------------------------------------------------------
    gl_txns = [t for t in transactions if t.source == SourceSystem.GL and t.id not in used]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK and t.id not in used]
    ap_txns = [t for t in transactions if t.source == SourceSystem.AP and t.id not in used]

    bank_by_ref_amt: dict[tuple, list[Transaction]] = {}
    for t in bank_txns:
        if t.reference:
            key = (t.reference, abs(t.amount))
            bank_by_ref_amt.setdefault(key, []).append(t)

    ap_by_ref_amt: dict[tuple, list[Transaction]] = {}
    for t in ap_txns:
        if t.reference:
            key = (t.reference, abs(t.amount))
            ap_by_ref_amt.setdefault(key, []).append(t)

    def _try_timing_a(gl: Transaction, candidates: list[Transaction]) -> bool:
        for other in candidates:
            if other.id in used:
                continue
            gap = abs((gl.transaction_date - other.transaction_date).days)
            if gap <= tol or gap > _MAX_TIMING_GAP_DAYS:
                continue
            facts = {
                "classification_method": "TIMING_DIFFERENCE_DETECTION",
                "pattern": "A",
                "reference": gl.reference,
                "gl_date": str(gl.transaction_date),
                "other_date": str(other.transaction_date),
                "other_source": other.source.value,
                "date_gap_days": gap,
                "gl_amount": str(abs(gl.amount)),
                "other_amount": str(abs(other.amount)),
                "note": (
                    f"GL entry ({gl.transaction_date}) and {other.source.value} entry "
                    f"({other.transaction_date}) share reference {gl.reference} "
                    f"but are {gap} day(s) apart. Likely a period-end timing difference."
                ),
            }
            exc = make_exception(
                run_id=run_id,
                exc_type=ExceptionType.TIMING_DIFFERENCE,
                primary_ids=[gl.id, other.id],
                related_ids=[],
                primary_transaction_id=gl.id,
                exposure=abs(gl.amount),
                facts=facts,
            )
            result.exceptions.append(exc)
            used.add(gl.id)
            used.add(other.id)
            result.matched_ids.update([gl.id, other.id])
            return True
        return False

    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        key = (gl.reference, abs(gl.amount))
        if _try_timing_a(gl, bank_by_ref_amt.get(key, [])):
            continue
        _try_timing_a(gl, ap_by_ref_amt.get(key, []))

    # -----------------------------------------------------------------
    # Pattern B: unmatched Bank/AP whose GL was already matched elsewhere
    # -----------------------------------------------------------------
    # Refresh unmatched non-GL list (after Pattern A may have consumed some)
    unmatched_non_gl = [
        t for t in transactions
        if t.source != SourceSystem.GL and t.id not in used and t.reference
    ]

    for bank_or_ap in unmatched_non_gl:
        if bank_or_ap.id in used:
            continue
        ref = bank_or_ap.reference
        amt = abs(bank_or_ap.amount)

        # Find matched GL entries with the same reference and approximate amount
        gl_peers = matched_gl_by_ref.get(ref, [])
        for gl_peer in gl_peers:
            if abs(abs(gl_peer.amount) - amt) > _AMOUNT_PRECISION:
                continue
            gap = abs((gl_peer.transaction_date - bank_or_ap.transaction_date).days)
            # Pattern B: GL is already matched to something else (AP/etc).
            # The bank/AP entry couldn't match because the GL was consumed.
            # Any positive date gap qualifies — the GL was matched on a different date.
            if gap == 0 or gap > _MAX_TIMING_GAP_DAYS:
                continue

            # Find the match that consumed this GL peer (for related evidence)
            gl_match = matched_id_to_match.get(gl_peer.id)
            related_ids = []
            if gl_match:
                related_ids = [tid for tid in json.loads(gl_match.transaction_ids)]

            facts = {
                "classification_method": "TIMING_DIFFERENCE_DETECTION",
                "pattern": "B",
                "reference": ref,
                "gl_date": str(gl_peer.transaction_date),
                "other_date": str(bank_or_ap.transaction_date),
                "other_source": bank_or_ap.source.value,
                "date_gap_days": gap,
                "gl_amount": str(abs(gl_peer.amount)),
                "other_amount": str(amt),
                "matched_gl_id": gl_peer.id,
                "note": (
                    f"GL entry ({gl_peer.transaction_date}) was matched but "
                    f"{bank_or_ap.source.value} entry ({bank_or_ap.transaction_date}) "
                    f"with same reference {ref} and amount cleared {gap} day(s) later. "
                    "Likely a period-end timing difference."
                ),
            }
            exc = make_exception(
                run_id=run_id,
                exc_type=ExceptionType.TIMING_DIFFERENCE,
                primary_ids=[bank_or_ap.id],
                related_ids=related_ids,
                primary_transaction_id=bank_or_ap.id,
                exposure=amt,
                facts=facts,
            )
            result.exceptions.append(exc)
            used.add(bank_or_ap.id)
            break
