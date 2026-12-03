"""
Amount-tolerance matching pass — Phase 2.

Matches GL transactions to BANK or AP transactions that have:
  - same reference (non-empty, required)
  - same date (exact)
  - amount difference within configured tolerance (default $0.01)

This pass resolves penny-rounding differences and minor banking adjustment
entries. It deliberately requires a matching reference AND exact date to
avoid false positives.

Design safeguards:
  - Reference is REQUIRED (amount tolerance alone is dangerous)
  - Date must match exactly (date differences handled by date_tolerance pass)
  - Processor-fee differences are explicitly excluded: if the amount variance
    is consistent with a typical fee percentage (>0.5%), do NOT match here —
    those belong to the processor_fee pass.
  - Maximum tolerance: settings.amount_tolerance (default $0.01)
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.config import settings
from backend.core.reconciliation.result import ReconciliationResult, make_match_id
from backend.models.enums import MatchType, SourceSystem
from backend.models.match import Match
from backend.models.transaction import Transaction

# A variance above this fraction of the larger amount suggests a fee relationship,
# not a rounding error. We refuse to match those in this pass.
_MAX_FEE_FRACTION = Decimal("0.005")  # 0.5%


def run_amount_tolerance(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
    tolerance: Decimal | None = None,
) -> None:
    """
    Amount-tolerance matching pass.

    Mutates `used` and `result` in place.
    Only processes transactions not already consumed by a prior pass.
    """
    tol = tolerance if tolerance is not None else settings.amount_tolerance

    gl_txns = [t for t in transactions if t.source == SourceSystem.GL and t.id not in used]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK and t.id not in used]
    ap_txns = [t for t in transactions if t.source == SourceSystem.AP and t.id not in used]

    # Index by (reference, date)
    bank_index: dict[tuple, list[Transaction]] = {}
    for t in bank_txns:
        if t.reference:
            key = (t.reference, t.transaction_date)
            bank_index.setdefault(key, []).append(t)

    ap_index: dict[tuple, list[Transaction]] = {}
    for t in ap_txns:
        if t.reference:
            key = (t.reference, t.transaction_date)
            ap_index.setdefault(key, []).append(t)

    def _try_match(gl: Transaction, candidates: list[Transaction], source_name: str) -> bool:
        """Attempt to find a matching candidate; return True if matched."""
        for other in candidates:
            if other.id in used:
                continue
            variance = abs(abs(gl.amount) - abs(other.amount))
            if variance == Decimal("0"):
                continue  # exact match — handled by exact pass
            if variance > tol:
                continue
            # Refuse if variance looks like a fee relationship
            larger = max(abs(gl.amount), abs(other.amount))
            if larger > Decimal("0") and (variance / larger) > _MAX_FEE_FRACTION:
                continue
            match = Match(
                id=make_match_id([gl.id, other.id]),
                run_id=run_id,
                match_type=MatchType.AMOUNT_TOLERANCE,
                confidence=0.92,
                transaction_ids=json.dumps([gl.id, other.id]),
                variance=variance,
            )
            result.matches.append(match)
            used.add(gl.id)
            used.add(other.id)
            result.matched_ids.update([gl.id, other.id])
            return True
        return False

    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        key = (gl.reference, gl.transaction_date)
        bank_candidates = bank_index.get(key, [])
        if _try_match(gl, bank_candidates, "BANK"):
            continue
        ap_candidates = ap_index.get(key, [])
        _try_match(gl, ap_candidates, "AP")
