"""
Shared reconciliation result container and ID-generation helpers.

All reconciliation passes import ReconciliationResult from here.
The exact-match pass defines it in its own module for backward compatibility,
but re-exports from this central location for Phase 2+ passes.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal

from backend.models.enums import ExceptionStatus, ExceptionType, Materiality
from backend.models.exception import ReconciliationException
from backend.models.match import Match


@dataclass
class ReconciliationResult:
    """
    Output of the reconciliation engine for one run.

    matches:     list of Match objects (reconciled pairs/groups)
    exceptions:  list of ReconciliationException objects (unresolved)
    matched_ids: set of Transaction.id values consumed by a match
    """

    run_id: str
    matches: list[Match] = field(default_factory=list)
    exceptions: list[ReconciliationException] = field(default_factory=list)
    matched_ids: set[str] = field(default_factory=set)

    @property
    def matched_count(self) -> int:
        return len(self.matched_ids)

    @property
    def unresolved_count(self) -> int:
        return len(self.exceptions)


def make_match_id(transaction_ids: list[str]) -> str:
    key = "|".join(sorted(transaction_ids))
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def make_exception_id(transaction_ids: list[str], prefix: str = "exc") -> str:
    key = f"{prefix}|" + "|".join(sorted(transaction_ids))
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def make_exception(
    *,
    run_id: str,
    exc_type: ExceptionType,
    primary_ids: list[str],
    related_ids: list[str] | None = None,
    primary_transaction_id: str | None = None,
    exposure: Decimal,
    facts: dict | None = None,
) -> ReconciliationException:
    """
    Convenience constructor for a ReconciliationException with Phase 2 fields.
    """
    return ReconciliationException(
        id=make_exception_id(primary_ids),
        run_id=run_id,
        preliminary_type=exc_type,
        transaction_ids=json.dumps(primary_ids),
        related_transaction_ids=json.dumps(related_ids or []),
        deterministic_facts=json.dumps(facts or {}),
        total_exposure=exposure,
        status=ExceptionStatus.NEW,
        primary_transaction_id=primary_transaction_id or (primary_ids[0] if primary_ids else None),
    )
