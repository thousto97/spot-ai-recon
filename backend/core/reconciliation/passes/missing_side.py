"""
Missing-GL classification pass — Phase 2.

Identifies BANK or AP records that appear to have no corresponding GL activity.

The planted missing-GL scenario:
  - AP record exists (payment was approved and processed)
  - Bank record exists (payment cleared the bank)
  - No GL entry was posted

Detection criteria:
  1. Unmatched BANK or AP record
  2. Has a reference (unreferenced records may be routine)
  3. Another unmatched record from a *different* source has the same reference
     (confirms multi-source existence — this is not just a routine unmatched item)
  4. No unmatched GL exists for the same reference within a reasonable date window

This is directional: we do NOT fabricate a missing GL entry. We classify
the exception as MISSING_GL and preserve the evidence showing what exists.

Safeguards:
  - Reference is required
  - Both AP and Bank must be unmatched (or only bank) with same reference
  - There must be NO GL entry with that reference (matched or unmatched)
  - Single-source unmatched records alone are not classified as MISSING_GL;
    they go to TIMING_DIFFERENCE or AMBIGUOUS in later passes
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.core.reconciliation.result import ReconciliationResult, make_exception
from backend.models.enums import ExceptionType, SourceSystem
from backend.models.transaction import Transaction


def run_missing_gl(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
) -> None:
    """
    Missing-GL classification pass.

    Classifies unmatched non-GL records as MISSING_GL when both AP and Bank
    exist for the same reference but no GL entry exists.

    Mutates `result.exceptions` and `used` in place.
    """
    # Build indexes for all transactions (matched and unmatched) by reference
    all_by_ref: dict[str, list[Transaction]] = {}
    for t in transactions:
        if t.reference:
            all_by_ref.setdefault(t.reference, []).append(t)

    # Find references where AP/Bank exists but GL does not (at all, in any state)
    # Group unmatched non-GL records by reference
    unmatched_non_gl_by_ref: dict[str, list[Transaction]] = {}
    for t in transactions:
        if t.source != SourceSystem.GL and t.id not in used and t.reference:
            unmatched_non_gl_by_ref.setdefault(t.reference, []).append(t)

    # Track already-classified (avoid double-classifying)
    classified_in_this_pass: set[str] = set()

    for ref, non_gl_group in unmatched_non_gl_by_ref.items():
        if any(t.id in classified_in_this_pass for t in non_gl_group):
            continue

        # Check whether any GL entry (matched OR unmatched) exists for this reference
        all_for_ref = all_by_ref.get(ref, [])
        gl_exists = any(t.source == SourceSystem.GL for t in all_for_ref)
        if gl_exists:
            # GL exists — this may be a TIMING_DIFFERENCE; handled later
            continue

        # Require at least 2 non-GL sources OR at least AP + Bank presence
        sources_present = {t.source for t in non_gl_group}
        has_bank = SourceSystem.BANK in sources_present
        has_ap = SourceSystem.AP in sources_present
        if not (has_bank or has_ap):
            continue
        # For single-source records without GL: only classify MISSING_GL if
        # both Bank AND AP are present, confirming payment was processed and cleared
        if not (has_bank and has_ap):
            continue

        # Build the exception
        primary_ids = [t.id for t in non_gl_group]
        # Compute exposure as the bank amount (the actual cash movement)
        bank_items = [t for t in non_gl_group if t.source == SourceSystem.BANK]
        exposure = sum(abs(t.amount) for t in bank_items) or sum(abs(t.amount) for t in non_gl_group)

        # Pick references and amounts for facts
        bank_amounts = [str(abs(t.amount)) for t in bank_items]
        ap_items = [t for t in non_gl_group if t.source == SourceSystem.AP]
        ap_amounts = [str(abs(t.amount)) for t in ap_items]

        facts = {
            "classification_method": "MISSING_GL_DETECTION",
            "reference": ref,
            "sources_present": sorted(s.value for s in sources_present),
            "gl_exists": False,
            "bank_amounts": bank_amounts,
            "ap_amounts": ap_amounts,
            "note": (
                f"AP and bank activity exist for reference {ref} but no GL entry was found. "
                "The GL posting may have been omitted."
            ),
        }

        exc = make_exception(
            run_id=run_id,
            exc_type=ExceptionType.MISSING_GL,
            primary_ids=primary_ids,
            related_ids=[],
            primary_transaction_id=primary_ids[0],
            exposure=exposure,
            facts=facts,
        )
        result.exceptions.append(exc)
        used.update(primary_ids)
        classified_in_this_pass.update(t.id for t in non_gl_group)
