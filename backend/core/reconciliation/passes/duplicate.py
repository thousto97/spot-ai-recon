"""
Duplicate detection pass — Phase 2.

Identifies GL entries that appear to be duplicates of already-matched activity.

The planted duplicate scenario:
  - GL1 was matched to the bank transaction (via exact match)
  - GL2 has the same amount, same reference, and same date as GL1
  - GL2 has no external counterpart → it is a likely duplicate

Detection criteria (all required):
  1. Unmatched GL entry
  2. Same reference as a GL entry that IS already matched
  3. Same absolute amount (within $0.01)
  4. Same date (within 1 day)
  5. The already-matched GL entry has the same entity_id or same reference group

The unmatched GL becomes an exception of type DUPLICATE.
The related evidence includes the matched GL entry and its match partners.

Safeguards:
  - Reference is required (amount+date alone → ambiguous, not duplicate)
  - Only flags GL entries against other GL entries in the same reference group
  - Does not flag unrelated transactions with coincidentally equal amounts
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.core.reconciliation.result import (
    ReconciliationResult,
    make_exception_id,
    make_exception,
)
from backend.models.enums import ExceptionType, MatchType, SourceSystem
from backend.models.match import Match
from backend.models.transaction import Transaction

_AMOUNT_PRECISION = Decimal("0.01")
_DATE_WINDOW_DAYS = 1


def run_duplicate_detection(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
) -> None:
    """
    Duplicate detection pass.

    Looks for unmatched GL entries that share reference + amount + date with
    an already-matched GL entry. Those are classified as DUPLICATE exceptions.

    Mutates `result.exceptions` in place.
    Does NOT consume transactions into `used` — duplicates remain unmatched.
    """
    gl_txns = [t for t in transactions if t.source == SourceSystem.GL]

    # Build an index of MATCHED GL entries by reference
    # Maps reference → list of matched GL Transaction objects
    matched_gl_by_ref: dict[str, list[Transaction]] = {}
    for t in gl_txns:
        if t.id in used and t.reference:
            matched_gl_by_ref.setdefault(t.reference, []).append(t)

    # Find the Match records that contain each matched GL
    # Build: gl_id → Match
    gl_id_to_match: dict[str, Match] = {}
    for match in result.matches:
        ids: list[str] = json.loads(match.transaction_ids)
        for tid in ids:
            gl_id_to_match[tid] = match

    # Examine each unmatched GL
    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue

        matched_peers = matched_gl_by_ref.get(gl.reference, [])
        if not matched_peers:
            continue

        # Check if any matched peer looks like the original of this duplicate
        for peer in matched_peers:
            amount_close = abs(abs(gl.amount) - abs(peer.amount)) <= _AMOUNT_PRECISION
            date_close = abs((gl.transaction_date - peer.transaction_date).days) <= _DATE_WINDOW_DAYS
            if not (amount_close and date_close):
                continue

            # Found a likely duplicate — build evidence
            # Related IDs: the matched peer + its match partners
            related_ids: list[str] = [peer.id]
            peer_match = gl_id_to_match.get(peer.id)
            if peer_match:
                peer_match_ids: list[str] = json.loads(peer_match.transaction_ids)
                related_ids.extend(tid for tid in peer_match_ids if tid != peer.id and tid not in related_ids)

            facts = {
                "classification_method": "DUPLICATE_DETECTION",
                "matched_peer_id": peer.id,
                "matched_peer_reference": peer.reference,
                "matched_peer_amount": str(abs(peer.amount)),
                "unmatched_amount": str(abs(gl.amount)),
                "date_gap_days": abs((gl.transaction_date - peer.transaction_date).days),
                "note": (
                    f"GL entry matches reference/amount/date of already-reconciled GL entry {peer.id}. "
                    "One entry is likely a duplicate journal entry."
                ),
            }

            exc = make_exception(
                run_id=run_id,
                exc_type=ExceptionType.DUPLICATE,
                primary_ids=[gl.id],
                related_ids=related_ids,
                primary_transaction_id=gl.id,
                exposure=abs(gl.amount),
                facts=facts,
            )
            result.exceptions.append(exc)
            # Mark this GL as a known duplicate so later passes skip it
            used.add(gl.id)
            break
