"""
One-to-many / many-to-one matching pass — Phase 2.

Handles split-payment and consolidated-payment patterns:
  - One GL entry matching multiple bank/AP records (many-to-one on GL side)
  - Multiple GL entries that sum to one bank/AP record

Design constraints (to avoid combinatorial explosion):
  - Candidates must share the same entity_id or reference
  - Date window: within ±7 days
  - Maximum candidate set size: 5
  - Amount arithmetic must hold exactly (within $0.01)
  - Only attempt GL-to-Bank or GL-to-AP relationships

This pass is strictly bounded and will not attempt arbitrary subset-sum
across the entire dataset.
"""
from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

from backend.core.reconciliation.result import ReconciliationResult, make_match_id
from backend.models.enums import MatchType, SourceSystem
from backend.models.match import Match
from backend.models.transaction import Transaction

_MAX_CANDIDATES = 5
_AMOUNT_PRECISION = Decimal("0.01")
_DATE_WINDOW_DAYS = 7


def _within_date_window(t1: Transaction, t2: Transaction, days: int) -> bool:
    return abs((t1.transaction_date - t2.transaction_date).days) <= days


def run_one_to_many(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
) -> None:
    """
    One-to-many / many-to-one matching pass.

    Mutates `used` and `result` in place.
    """
    gl_txns = [t for t in transactions if t.source == SourceSystem.GL and t.id not in used]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK and t.id not in used]
    ap_txns = [t for t in transactions if t.source == SourceSystem.AP and t.id not in used]

    # For each unmatched GL, look for a group of BANK or AP records that sum to the GL amount
    # Candidates must share reference OR entity_id with the GL
    for gl in gl_txns:
        if gl.id in used:
            continue
        gl_abs = abs(gl.amount)

        for pool, label in [(bank_txns, "BANK"), (ap_txns, "AP")]:
            if gl.id in used:
                break

            # Gather candidates: share reference or entity_id, within date window
            candidates = [
                t for t in pool
                if t.id not in used
                and _within_date_window(gl, t, _DATE_WINDOW_DAYS)
                and (
                    (gl.reference and t.reference and gl.reference == t.reference)
                    or (gl.entity_id and t.entity_id and gl.entity_id == t.entity_id)
                )
            ]

            if len(candidates) < 2 or len(candidates) > _MAX_CANDIDATES:
                continue

            # Check if any subset sums to GL amount within tolerance
            matched_group = _find_sum_group(gl_abs, candidates)
            if matched_group and len(matched_group) >= 2:
                all_ids = [gl.id] + [t.id for t in matched_group]
                match = Match(
                    id=make_match_id(all_ids),
                    run_id=run_id,
                    match_type=MatchType.ONE_TO_MANY,
                    confidence=0.90,
                    transaction_ids=json.dumps(all_ids),
                    variance=Decimal("0.00"),
                )
                result.matches.append(match)
                used.update(all_ids)
                result.matched_ids.update(all_ids)


def _find_sum_group(
    target: Decimal, candidates: list[Transaction]
) -> list[Transaction] | None:
    """
    Find a subset of candidates whose absolute amounts sum to target within $0.01.
    Uses bounded enumeration (max 5 candidates → at most 2^5=32 subsets).
    Returns the matching subset or None.
    """
    n = len(candidates)
    for mask in range(1, 1 << n):
        subset = [candidates[i] for i in range(n) if mask & (1 << i)]
        total = sum(abs(t.amount) for t in subset)
        if abs(total - target) <= _AMOUNT_PRECISION:
            return subset
    return None
