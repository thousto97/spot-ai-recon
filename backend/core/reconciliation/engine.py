"""
Reconciliation engine — Phase 2 entry point.

Orchestrates the full ordered reconciliation pipeline:

  Pass 1: Exact matching          (highest certainty — exact ref+amount+date)
  Pass 2: Date-tolerance matching (same ref+amount, date within ±3 days)
  Pass 3: Amount-tolerance        (same ref+date, amount within $0.01, non-fee)
  Pass 4: Processor fee           (GL gross ↔ Processor settlement ↔ Bank net)
  Pass 5: One-to-many             (sum of multiple records = one GL entry)
  Pass 6: Duplicate detection     (unmatched GL = duplicate of matched GL)
  Pass 7: Missing-GL              (AP+Bank exist, no GL found)
  Pass 8: Timing difference       (same ref+amount, date gap > tolerance)
  Pass 9: Residual                (everything else → AMBIGUOUS or UNCLASSIFIED)

Stronger/more-certain passes run before weaker ones.
A transaction consumed by a match in pass N cannot be reused in passes N+1–9.

This function is a pure orchestrator — it calls passes and returns results.
No database I/O occurs here.
"""
from __future__ import annotations

from backend.core.reconciliation.materiality import classify_materiality
from backend.core.reconciliation.passes.exact import run_exact_match
from backend.core.reconciliation.passes.date_tolerance import run_date_tolerance
from backend.core.reconciliation.passes.amount_tolerance import run_amount_tolerance
from backend.core.reconciliation.passes.processor_fee import run_processor_fee
from backend.core.reconciliation.passes.one_to_many import run_one_to_many
from backend.core.reconciliation.passes.duplicate import run_duplicate_detection
from backend.core.reconciliation.passes.missing_side import run_missing_gl
from backend.core.reconciliation.passes.timing import run_timing_difference
from backend.core.reconciliation.passes.residual import run_residual
from backend.core.reconciliation.result import ReconciliationResult
from backend.models.transaction import Transaction


def reconcile(transactions: list[Transaction], run_id: str) -> ReconciliationResult:
    """
    Run all active reconciliation passes against a list of transactions.

    Returns a ReconciliationResult with matches and classified exceptions.
    The 'used' set tracks which transaction IDs have been consumed;
    each pass both reads and mutates this set to prevent reuse.

    Args:
        transactions: all normalized Transaction objects for this run
        run_id: the active ReconciliationRun.id

    Returns:
        ReconciliationResult with matches and exceptions
    """
    # Pass 1: Exact matching — returns matches, leaves exceptions empty
    result = run_exact_match(transactions, run_id)
    used: set[str] = set(result.matched_ids)

    # Pass 2: Date-tolerance matching
    run_date_tolerance(transactions, run_id, used, result)

    # Pass 3: Amount-tolerance matching (non-fee rounding differences)
    run_amount_tolerance(transactions, run_id, used, result)

    # Pass 4: Processor-fee / net-settlement matching
    run_processor_fee(transactions, run_id, used, result)

    # Pass 5: One-to-many / many-to-one matching
    run_one_to_many(transactions, run_id, used, result)

    # Pass 6: Duplicate detection (adds exceptions, marks duplicates in used)
    run_duplicate_detection(transactions, run_id, used, result)

    # Pass 7: Missing-GL classification
    run_missing_gl(transactions, run_id, used, result)

    # Pass 8: Timing-difference classification
    run_timing_difference(transactions, run_id, used, result)

    # Pass 9: Residual — classify remaining unmatched/unclassified
    run_residual(transactions, run_id, used, result)

    # Apply materiality classification to each exception
    for exc in result.exceptions:
        exc.materiality = classify_materiality(exc.total_exposure)

    return result
