"""
Evidence package builder for Spot AI investigation.

Converts the deterministic data from Phase 2 into a compact,
JSON-serializable dict suitable for passing to an AI model.

NEVER includes:
  - ground_truth fields (expected_root_cause, expected_resolution, scenario_id)
  - API credentials or secrets
  - Internal notes that contain planted scenario hints

Truncates to 20 total transactions if needed (primary first, then related).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

# Maximum transactions to include in a single evidence package
_MAX_TRANSACTIONS = 20

# Ground-truth fields that must never appear in the evidence package
_BLOCKED_FIELDS = frozenset({
    "expected_root_cause",
    "expected_resolution",
    "scenario_id",
    "ground_truth",
    "planted_note",
    "test_scenario",
})


def _serialize_amount(amount: Any) -> str:
    """Convert Decimal or numeric amount to a formatted string for the AI."""
    if isinstance(amount, Decimal):
        return f"{amount:.2f}"
    if isinstance(amount, (int, float)):
        return f"{float(amount):.2f}"
    return str(amount)


def _clean_facts(facts: dict) -> dict:
    """
    Remove ground-truth keys from facts dict.

    Returns a new dict with no blocked fields — does not mutate input.
    """
    return {k: v for k, v in facts.items() if k not in _BLOCKED_FIELDS}


def _transaction_to_dict(txn: Any) -> dict:
    """
    Convert a Transaction ORM object or dict to a compact evidence dict.

    Handles both SQLModel objects and plain dicts (for test flexibility).
    Always includes account_code (required for AP evidence).
    """
    if isinstance(txn, dict):
        return {
            "id": txn.get("id", ""),
            "source": str(txn.get("source", "")),
            "date": str(txn.get("transaction_date", "")),
            "amount": _serialize_amount(txn.get("amount", 0)),
            "description": txn.get("description", ""),
            "reference": txn.get("reference"),
            "account_code": txn.get("account_code"),
            "entity_id": txn.get("entity_id"),
        }
    return {
        "id": getattr(txn, "id", ""),
        "source": str(getattr(txn, "source", "")),
        "date": str(getattr(txn, "transaction_date", "")),
        "amount": _serialize_amount(getattr(txn, "amount", 0)),
        "description": getattr(txn, "description", ""),
        "reference": getattr(txn, "reference", None),
        "account_code": getattr(txn, "account_code", None),
        "entity_id": getattr(txn, "entity_id", None),
    }


def build_evidence_package(
    exception: Any,
    primary_txns: list,
    related_txns: list,
    run: Any,
    facts_dict: Optional[dict] = None,
) -> dict:
    """
    Build a compact, AI-ready evidence package for a reconciliation exception.

    Parameters
    ----------
    exception:
        ReconciliationException ORM object (or dict for tests).
    primary_txns:
        List of primary cluster Transaction objects or dicts.
    related_txns:
        List of supporting evidence Transaction objects or dicts.
    run:
        ReconciliationRun ORM object (or dict) for period context.
    facts_dict:
        Pre-parsed deterministic_facts dict. If None, extracted from exception.

    Returns
    -------
    dict
        JSON-serializable evidence package. No ground-truth fields, no credentials.
        Total transactions capped at _MAX_TRANSACTIONS (primary first).
    """
    import json  # local import to avoid circular issues

    # --- Extract fields from ORM or dict ---
    def _get(obj: Any, attr: str, default: Any = None) -> Any:
        if isinstance(obj, dict):
            return obj.get(attr, default)
        return getattr(obj, attr, default)

    exception_id = _get(exception, "id", "")
    exception_type = str(_get(exception, "preliminary_type", "UNCLASSIFIED"))
    # Strip enum wrapper if present (e.g. "ExceptionType.DUPLICATE" → "DUPLICATE")
    if "." in exception_type:
        exception_type = exception_type.split(".")[-1]

    materiality = str(_get(exception, "materiality", "LOW"))
    if "." in materiality:
        materiality = materiality.split(".")[-1]

    total_exposure = _serialize_amount(_get(exception, "total_exposure", 0))

    # Period from run
    period: Optional[str] = None
    if run is not None:
        period = _get(run, "period", None)

    # Facts — clean out ground-truth fields
    if facts_dict is None:
        raw_facts = _get(exception, "deterministic_facts", "{}")
        if isinstance(raw_facts, str):
            try:
                facts_dict = json.loads(raw_facts)
            except (json.JSONDecodeError, TypeError):
                facts_dict = {}
        elif isinstance(raw_facts, dict):
            facts_dict = raw_facts
        else:
            facts_dict = {}

    clean_facts = _clean_facts(facts_dict)

    # --- Truncate transactions ---
    max_primary = _MAX_TRANSACTIONS
    max_related = 0

    if len(primary_txns) >= _MAX_TRANSACTIONS:
        primary_truncated = primary_txns[:_MAX_TRANSACTIONS]
        related_truncated: list = []
    else:
        primary_truncated = primary_txns
        max_related = _MAX_TRANSACTIONS - len(primary_txns)
        related_truncated = related_txns[:max_related]

    # --- Source systems ---
    all_txns = list(primary_txns) + list(related_txns)
    source_systems = list({
        str(_get(t, "source", "")).split(".")[-1]
        for t in all_txns
    })

    # --- Arithmetic summary (key facts only, no ground truth) ---
    arithmetic_summary: dict = {}
    if "fee_amount" in clean_facts:
        arithmetic_summary["fee_amount"] = clean_facts["fee_amount"]
    if "fee_pct" in clean_facts:
        arithmetic_summary["fee_pct"] = clean_facts["fee_pct"]
    if "date_gap_days" in clean_facts:
        arithmetic_summary["date_gap_days"] = clean_facts["date_gap_days"]
    if "variance" in clean_facts:
        arithmetic_summary["variance"] = clean_facts["variance"]
    if "matched_peer_amount" in clean_facts:
        arithmetic_summary["matched_peer_amount"] = clean_facts["matched_peer_amount"]

    return {
        "exception_id": exception_id,
        "exception_type": exception_type,
        "materiality": materiality,
        "total_exposure": total_exposure,
        "period": period,
        "source_systems": source_systems,
        "primary_transactions": [_transaction_to_dict(t) for t in primary_truncated],
        "related_transactions": [_transaction_to_dict(t) for t in related_truncated],
        "deterministic_facts": clean_facts,
        "arithmetic_summary": arithmetic_summary,
    }
