"""
Exact-match reconciliation pass — Phase 1 (preserved, unmodified logic).

Matches GL transactions to BANK or AP transactions where:
  - reference values are equal (non-empty)
  - absolute amounts are equal
  - dates are equal

This is a pure function. No database I/O occurs inside this module.
Data is passed in; results are returned as plain Python objects.

ReconciliationResult is re-exported here for backward compatibility with
existing tests that import it from this module.
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.core.reconciliation.result import (
    ReconciliationResult,  # re-export for backward compat
    make_match_id,
    make_exception_id,
)
from backend.models.enums import ExceptionStatus, ExceptionType, MatchType, SourceSystem
from backend.models.exception import ReconciliationException
from backend.models.match import Match
from backend.models.transaction import Transaction

# Re-export so existing imports still work
__all__ = ["ReconciliationResult", "run_exact_match"]


def run_exact_match(transactions: list[Transaction], run_id: str) -> ReconciliationResult:
    """
    Phase 1 exact-match reconciliation pass.

    For each unmatched GL transaction, attempt to find exactly one
    BANK or AP transaction with the same reference (non-empty),
    same absolute amount, and same date.

    A transaction may only be used in one match (greedy, first-found).
    All transactions that cannot be matched become unresolved (exceptions
    will be classified by later Phase 2 passes).

    Args:
        transactions: all normalized transactions for the run
        run_id: the active ReconciliationRun.id

    Returns:
        ReconciliationResult with matches; exceptions list is left empty
        (the engine will add exceptions after all passes complete).
    """
    result = ReconciliationResult(run_id=run_id)
    used: set[str] = set()

    # Partition by source
    gl_txns = [t for t in transactions if t.source == SourceSystem.GL]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK]
    ap_txns = [t for t in transactions if t.source == SourceSystem.AP]

    # Index BANK and AP by (reference, abs_amount, date) for O(1) lookup
    bank_index: dict[tuple, list[Transaction]] = {}
    for t in bank_txns:
        if t.reference:
            key = (t.reference, abs(t.amount), t.transaction_date)
            bank_index.setdefault(key, []).append(t)

    ap_index: dict[tuple, list[Transaction]] = {}
    for t in ap_txns:
        if t.reference:
            key = (t.reference, abs(t.amount), t.transaction_date)
            ap_index.setdefault(key, []).append(t)

    # ----------------------------------------------------------------
    # Pass: GL vs BANK exact match
    # ----------------------------------------------------------------
    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        key = (gl.reference, abs(gl.amount), gl.transaction_date)
        candidates = bank_index.get(key, [])
        for bank in candidates:
            if bank.id in used:
                continue
            match = Match(
                id=make_match_id([gl.id, bank.id]),
                run_id=run_id,
                match_type=MatchType.EXACT,
                confidence=1.0,
                transaction_ids=json.dumps([gl.id, bank.id]),
                variance=Decimal("0.00"),
            )
            result.matches.append(match)
            used.add(gl.id)
            used.add(bank.id)
            result.matched_ids.update([gl.id, bank.id])
            break

    # ----------------------------------------------------------------
    # Pass: GL vs AP exact match (for unmatched GL entries)
    # ----------------------------------------------------------------
    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        key = (gl.reference, abs(gl.amount), gl.transaction_date)
        candidates = ap_index.get(key, [])
        for ap in candidates:
            if ap.id in used:
                continue
            match = Match(
                id=make_match_id([gl.id, ap.id]),
                run_id=run_id,
                match_type=MatchType.EXACT,
                confidence=1.0,
                transaction_ids=json.dumps([gl.id, ap.id]),
                variance=Decimal("0.00"),
            )
            result.matches.append(match)
            used.add(gl.id)
            used.add(ap.id)
            result.matched_ids.update([gl.id, ap.id])
            break

    # Pass through the used set to the result so the engine can track consumed IDs
    result.matched_ids = used
    return result
