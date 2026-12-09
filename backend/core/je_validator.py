"""
Deterministic journal-entry validation — Phase 4.

Validates proposed accounting treatment (journal entry) text for:
  1. Parseable debit/credit amounts
  2. Total debits == total credits (balanced entry)
  3. All amounts are valid positive Decimals

This runs AFTER AI and AFTER any human modification.
AI is NOT authoritative for accounting arithmetic — this validator is.

Format supported:
  The validator attempts to extract debit and credit amounts from the
  proposed treatment text. It supports patterns like:

    "Dr Account 6400 $3,975.00  |  Cr Account 6200 $3,975.00"
    "Debit: 6400 $3,975  Credit: 6200 $3,975"
    "Account 6400 | Dr | 3975.00"

  If no parseable amounts are found, the entry is marked as
  'unverifiable' (not failed) with an appropriate note.

  Validation is best-effort — an unverifiable treatment is not automatically
  rejected, but it cannot be treated as 'je_validated=True'.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation


@dataclass
class JEValidationResult:
    """Result of journal-entry validation."""
    je_validated: bool
    notes: str
    total_debits: Decimal = field(default_factory=lambda: Decimal("0"))
    total_credits: Decimal = field(default_factory=lambda: Decimal("0"))


# Dollar amount pattern — requires a $ sign to avoid matching account codes
# Captures amounts like $3,975.00 or $3975 but NOT bare numbers like 6400
_DOLLAR_AMOUNT = re.compile(r'\$\s*([\d,]+(?:\.\d{1,2})?)')

# Debit markers — look for Dr/Debit keyword, then find the next dollar amount
_DEBIT_MARKER = re.compile(r'\b(?:Dr\.?|Debit:?)\b', re.IGNORECASE)
# Credit markers
_CREDIT_MARKER = re.compile(r'\b(?:Cr\.?|Credit:?)\b', re.IGNORECASE)


def _extract_amounts(text: str, marker_pattern: re.Pattern) -> list[Decimal]:
    """
    Extract dollar amounts that follow a Dr/Cr marker.

    Strategy: find each marker position, then search for the next $amount
    within a 60-char window. This avoids matching account codes (bare numbers).
    """
    amounts: list[Decimal] = []
    for m in marker_pattern.finditer(text):
        # Look for a dollar amount in the 60 chars following the marker
        window = text[m.end(): m.end() + 60]
        dollar_match = _DOLLAR_AMOUNT.search(window)
        if dollar_match:
            raw = dollar_match.group(1).replace(",", "")
            try:
                val = Decimal(raw)
                if val > 0:
                    amounts.append(val)
            except InvalidOperation:
                pass
    return amounts


def validate_journal_entry(treatment: str | None) -> JEValidationResult:
    """
    Deterministically validate a proposed accounting treatment.

    Parameters
    ----------
    treatment:
        Free-text proposed accounting treatment (may be None).

    Returns
    -------
    JEValidationResult
        je_validated=True only when debits and credits balance.
    """
    if not treatment or not treatment.strip():
        return JEValidationResult(
            je_validated=False,
            notes="No accounting treatment provided.",
        )

    text = treatment.strip()

    # Extract debits and credits
    debits = _extract_amounts(text, _DEBIT_MARKER)
    credits = _extract_amounts(text, _CREDIT_MARKER)

    if not debits or not credits:
        # Cannot parse structured debit/credit — mark unverifiable
        # Try to at least confirm dollar amounts are present
        dollar_amounts = _DOLLAR_AMOUNT.findall(text)
        if dollar_amounts:
            return JEValidationResult(
                je_validated=False,
                notes=(
                    "Treatment contains amounts but debit/credit structure could not be "
                    "parsed automatically. Manual review required to confirm balance."
                ),
            )
        return JEValidationResult(
            je_validated=False,
            notes="No parseable debit/credit amounts found in accounting treatment.",
        )

    total_dr = sum(debits)
    total_cr = sum(credits)

    # Allow for rounding to 2 decimal places
    tolerance = Decimal("0.01")
    balanced = abs(total_dr - total_cr) <= tolerance

    if balanced:
        return JEValidationResult(
            je_validated=True,
            notes=f"Proposed entry is balanced: Dr ${total_dr:,.2f} = Cr ${total_cr:,.2f}.",
            total_debits=total_dr,
            total_credits=total_cr,
        )
    else:
        return JEValidationResult(
            je_validated=False,
            notes=(
                f"Proposed entry is NOT balanced: Dr ${total_dr:,.2f} ≠ Cr ${total_cr:,.2f} "
                f"(difference: ${abs(total_dr - total_cr):,.2f}). Modification required."
            ),
            total_debits=total_dr,
            total_credits=total_cr,
        )
