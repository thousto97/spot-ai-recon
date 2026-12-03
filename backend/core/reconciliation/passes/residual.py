"""
Residual / ambiguous classification pass — Phase 2.

This is the final pass. All transactions that survived every prior pass
without being matched or classified are examined here.

AMBIGUOUS vs UNCLASSIFIED semantics:
----------------------------------------------------------------------
UNCLASSIFIED
  Use when Spot cannot deterministically establish a meaningful relationship
  or explanation for an unresolved transaction.

  A standalone unmatched transaction without meaningful conflicting/related
  evidence should remain UNCLASSIFIED. This includes:
    - Transactions whose reference appears only within the same source system
    - Transactions whose reference partners are all already consumed/matched
    - Transactions with no reference at all

AMBIGUOUS
  Use ONLY when Spot has identified meaningful related/conflicting evidence
  but deterministic rules cannot safely establish the correct accounting
  explanation.

  A transaction is classified AMBIGUOUS under exactly these conditions:

  Case A — Unmatched cross-source peer:
    The unmatched transaction shares a reference with at least one OTHER
    currently unmatched transaction from a DIFFERENT source system. Multiple
    unreconciled records pointing at each other without a clear resolution.

  Case B — Account code conflict with consumed GL (miscoded transaction):
    An unmatched AP record shares a reference with an already-matched GL
    record, but the account codes differ. This signals potential miscoding:
    the GL was matched (amount/date/ref agree) but the AP codes it to a
    different account — the transaction may have been posted to the wrong
    ledger account.

  Canonical Case B example: Scenario 5 — AP (account 6400 Events) and GL
  (account 6200 Rooms, miscoded) share the same reference. The GL matched
  the Bank in the exact pass, leaving the AP unmatched. The AP's differing
  account code is evidence of potential miscoding but deterministic rules
  should not guess the correct classification.
"""
from __future__ import annotations

import json

from backend.core.reconciliation.result import ReconciliationResult, make_exception
from backend.models.enums import ExceptionType, SourceSystem
from backend.models.transaction import Transaction


def run_residual(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
) -> None:
    """
    Residual classification pass.

    Classifies all remaining unmatched/unclassified transactions.
    Mutates `result.exceptions` and `used` in place.
    """
    # Build set of IDs already in exceptions (to avoid double-counting)
    already_in_exceptions: set[str] = set()
    for exc in result.exceptions:
        ids: list[str] = json.loads(exc.transaction_ids)
        already_in_exceptions.update(ids)

    # Partition: unmatched vs consumed
    unmatched_ids: set[str] = {
        t.id for t in transactions
        if t.id not in used and t.id not in already_in_exceptions
    }
    unmatched_txns = [t for t in transactions if t.id in unmatched_ids]

    # Index unmatched records by reference (cross-source AMBIGUOUS — Case A)
    unmatched_by_ref: dict[str, list[Transaction]] = {}
    for t in unmatched_txns:
        if t.reference:
            unmatched_by_ref.setdefault(t.reference, []).append(t)

    # Index ALL GL transactions by reference for Case B (account code mismatch)
    # We use all GL records regardless of match state so we can compare account codes.
    gl_by_ref: dict[str, list[Transaction]] = {}
    for t in transactions:
        if t.source == SourceSystem.GL and t.reference:
            gl_by_ref.setdefault(t.reference, []).append(t)

    for t in unmatched_txns:
        # ── Case A: unmatched cross-source peer ──────────────────────────
        cross_source_peers: list[Transaction] = []
        if t.reference:
            peers = unmatched_by_ref.get(t.reference, [])
            cross_source_peers = [
                p for p in peers
                if p.id != t.id and p.source != t.source
            ]

        # ── Case B: AP with account-code mismatch vs consumed GL ─────────
        account_mismatch_gls: list[Transaction] = []
        if (
            t.source == SourceSystem.AP
            and t.reference
            and t.account_code
            and not cross_source_peers   # Case A already covers it
        ):
            for gl in gl_by_ref.get(t.reference, []):
                if (
                    gl.account_code
                    and gl.account_code != t.account_code
                    and gl.id in used   # GL was consumed/matched — not an unmatched cross-source peer
                ):
                    account_mismatch_gls.append(gl)

        exc_type = (
            ExceptionType.AMBIGUOUS
            if cross_source_peers or account_mismatch_gls
            else ExceptionType.UNCLASSIFIED
        )

        related_ids = [p.id for p in cross_source_peers] + [g.id for g in account_mismatch_gls]

        facts: dict = {
            "classification_method": "RESIDUAL_CLASSIFICATION",
        }

        if exc_type == ExceptionType.AMBIGUOUS:
            if cross_source_peers:
                facts["exception_type_reason"] = (
                    "Unmatched transaction shares reference with unmatched records from "
                    "another source system. Evidence is present but insufficient for "
                    "deterministic classification."
                )
                facts["ambiguous_case"] = "A"
                facts["cross_source_peers"] = [
                    {"id": p.id, "source": p.source.value, "amount": str(abs(p.amount))}
                    for p in cross_source_peers[:5]
                ]
            else:
                facts["exception_type_reason"] = (
                    "AP record shares reference with a matched GL record but account codes differ. "
                    "GL may have been posted to the wrong account."
                )
                facts["ambiguous_case"] = "B"
                facts["account_code_ap"] = t.account_code
                facts["account_code_gl"] = account_mismatch_gls[0].account_code
                facts["gl_matched_id"] = account_mismatch_gls[0].id
        else:
            facts["exception_type_reason"] = (
                "No matching records found for this transaction. "
                "Standalone unresolved transaction with no cross-source evidence."
            )

        exc = make_exception(
            run_id=run_id,
            exc_type=exc_type,
            primary_ids=[t.id],
            related_ids=related_ids,
            primary_transaction_id=t.id,
            exposure=abs(t.amount),
            facts=facts,
        )
        result.exceptions.append(exc)
        used.add(t.id)
