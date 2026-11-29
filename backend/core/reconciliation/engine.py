"""
Reconciliation engine — Phase 1 entry point.

Orchestrates the reconciliation passes for a run.
This function is a pure orchestrator — it calls passes and returns results.
No database I/O occurs here.
"""
from __future__ import annotations

from backend.core.reconciliation.materiality import classify_materiality
from backend.core.reconciliation.passes.exact import ReconciliationResult, run_exact_match
from backend.models.transaction import Transaction


def reconcile(transactions: list[Transaction], run_id: str) -> ReconciliationResult:
    """
    Run all active reconciliation passes against a list of transactions.

    Phase 1: exact-match only.
    Phase 2 will add: tolerance, one-to-many, duplicate, missing-side, timing, residual.

    Args:
        transactions: all normalized Transaction objects for this run
        run_id: the active ReconciliationRun.id

    Returns:
        ReconciliationResult with matches and exceptions
    """
    result = run_exact_match(transactions, run_id)

    # Apply materiality classification to each exception
    for exc in result.exceptions:
        exc.materiality = classify_materiality(exc.total_exposure)

    return result
