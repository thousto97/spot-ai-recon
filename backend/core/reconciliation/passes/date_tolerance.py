"""
Date-tolerance matching pass — Phase 2.

Matches GL transactions to BANK or AP transactions that have:
  - same reference (non-empty, required)
  - same absolute amount (exact — no amount tolerance in this pass)
  - date within ±N days (configurable, default 3)

This pass runs after exact matching. It resolves legitimate transactions
that cross reporting dates (e.g. ACH payments recorded in GL on day N
but cleared in the bank on day N+1 or N+2).

Design safeguards:
  - Reference is REQUIRED — date tolerance alone is not sufficient evidence
  - Amount must match exactly — amount differences belong to different passes
  - Processor-fee relationships must NOT be resolved here (amount must match)
"""
from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

from backend.config import settings
from backend.core.reconciliation.result import ReconciliationResult, make_match_id
from backend.models.enums import MatchType, SourceSystem
from backend.models.match import Match
from backend.models.transaction import Transaction


def run_date_tolerance(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
    tolerance_days: int | None = None,
) -> None:
    """
    Date-tolerance matching pass.

    Mutates `used` and `result` in place.
    Only processes transactions not already consumed by a prior pass.

    Args:
        transactions: all transactions for the run
        run_id: active ReconciliationRun.id
        used: set of already-consumed transaction IDs (mutated)
        result: ReconciliationResult to append matches to (mutated)
        tolerance_days: override for date tolerance; defaults to settings.date_tolerance_days
    """
    tol = tolerance_days if tolerance_days is not None else settings.date_tolerance_days

    gl_txns = [t for t in transactions if t.source == SourceSystem.GL and t.id not in used]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK and t.id not in used]
    ap_txns = [t for t in transactions if t.source == SourceSystem.AP and t.id not in used]

    # Build BANK index: (reference, abs_amount) → list[Transaction]
    # Date will be checked in a window rather than exact key lookup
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

    # GL vs BANK date-tolerance
    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        key = (gl.reference, abs(gl.amount))
        for bank in bank_by_ref_amt.get(key, []):
            if bank.id in used:
                continue
            gap = abs((gl.transaction_date - bank.transaction_date).days)
            if gap == 0:
                continue  # exact match — should have been caught by exact pass
            if gap <= tol:
                match = Match(
                    id=make_match_id([gl.id, bank.id]),
                    run_id=run_id,
                    match_type=MatchType.DATE_TOLERANCE,
                    confidence=0.95,
                    transaction_ids=json.dumps([gl.id, bank.id]),
                    variance=Decimal("0.00"),
                )
                result.matches.append(match)
                used.add(gl.id)
                used.add(bank.id)
                result.matched_ids.update([gl.id, bank.id])
                break

    # GL vs AP date-tolerance
    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        key = (gl.reference, abs(gl.amount))
        for ap in ap_by_ref_amt.get(key, []):
            if ap.id in used:
                continue
            gap = abs((gl.transaction_date - ap.transaction_date).days)
            if gap == 0:
                continue
            if gap <= tol:
                match = Match(
                    id=make_match_id([gl.id, ap.id]),
                    run_id=run_id,
                    match_type=MatchType.DATE_TOLERANCE,
                    confidence=0.95,
                    transaction_ids=json.dumps([gl.id, ap.id]),
                    variance=Decimal("0.00"),
                )
                result.matches.append(match)
                used.add(gl.id)
                used.add(ap.id)
                result.matched_ids.update([gl.id, ap.id])
                break
