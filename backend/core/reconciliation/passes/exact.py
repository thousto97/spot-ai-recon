"""
Exact-match reconciliation pass — Phase 1.

Matches GL transactions to BANK or AP transactions where:
  - reference values are equal (non-empty)
  - absolute amounts are equal
  - dates are equal

This is a pure function. No database I/O occurs inside this module.
Data is passed in; results are returned as plain Python objects.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from backend.models.enums import ExceptionStatus, ExceptionType, MatchType, SourceSystem
from backend.models.exception import ReconciliationException
from backend.models.match import Match
from backend.models.transaction import Transaction


@dataclass
class ReconciliationResult:
    """
    Output of the reconciliation engine for one run.

    matches:    list of Match objects (reconciled pairs/groups)
    exceptions: list of ReconciliationException objects (unresolved)
    matched_ids: set of Transaction.id values consumed by a match
    """

    run_id: str
    matches: list[Match] = field(default_factory=list)
    exceptions: list[ReconciliationException] = field(default_factory=list)
    matched_ids: set[str] = field(default_factory=set)

    @property
    def matched_count(self) -> int:
        # Count distinct transactions consumed by a match
        return len(self.matched_ids)

    @property
    def unresolved_count(self) -> int:
        return len(self.exceptions)


def _make_match_id(transaction_ids: list[str]) -> str:
    key = "|".join(sorted(transaction_ids))
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def _make_exception_id(transaction_ids: list[str]) -> str:
    key = "exc|" + "|".join(sorted(transaction_ids))
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def run_exact_match(transactions: list[Transaction], run_id: str) -> ReconciliationResult:
    """
    Phase 1 exact-match reconciliation pass.

    For each unmatched GL transaction, attempt to find exactly one
    BANK or AP transaction with the same reference (non-empty),
    same absolute amount, and same date.

    A transaction may only be used in one match (greedy, first-found).
    All transactions that cannot be matched become exceptions.

    Args:
        transactions: all normalized transactions for the run
        run_id: the active ReconciliationRun.id

    Returns:
        ReconciliationResult containing matches and exceptions
    """
    result = ReconciliationResult(run_id=run_id)
    used: set[str] = set()

    # Partition by source
    gl_txns = [t for t in transactions if t.source == SourceSystem.GL]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK]
    ap_txns = [t for t in transactions if t.source == SourceSystem.AP]
    processor_txns = [t for t in transactions if t.source == SourceSystem.PROCESSOR]

    # Index BANK and AP by (reference, abs_amount, date) for O(1) lookup
    # We only index records with non-empty references.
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
            # Match found
            match = Match(
                id=_make_match_id([gl.id, bank.id]),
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
            break  # one GL → one BANK only in exact match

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
                id=_make_match_id([gl.id, ap.id]),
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

    # ----------------------------------------------------------------
    # Exceptions: all transactions not consumed by a match
    # ----------------------------------------------------------------
    unmatched = [t for t in transactions if t.id not in used]
    for t in unmatched:
        exc = ReconciliationException(
            id=_make_exception_id([t.id]),
            run_id=run_id,
            preliminary_type=ExceptionType.UNCLASSIFIED,
            transaction_ids=json.dumps([t.id]),
            total_exposure=abs(t.amount),
            status=ExceptionStatus.NEW,
            primary_transaction_id=t.id,
        )
        result.exceptions.append(exc)

    return result
