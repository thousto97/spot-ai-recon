"""
Mock AI investigation client for Spot.

Returns deterministic responses based on exception_type.
Used in tests and when spot_ai_provider="mock" in config.

Responses always set is_mock=True so the UI can clearly identify
them as non-live AI output — never presented as Granite output.
"""
from __future__ import annotations

from backend.core.ai.client import AIInvestigationClient

# Deterministic mock responses keyed by exception_type value
_MOCK_RESPONSES: dict[str, dict] = {
    "DUPLICATE": {
        "root_cause": "DUPLICATE",
        "confidence": 0.92,
        "summary": "Transaction appears to be a duplicate of an existing GL entry.",
        "explanation": (
            "The primary transaction matches an already-reconciled GL entry in amount "
            "and reference. Both entries share the same reference number and posting date, "
            "which is the characteristic signature of a duplicate posting."
        ),
        "evidence_used": [],  # filled in dynamically from evidence_package IDs
        "recommended_action": "Void or reverse the duplicate GL posting and re-reconcile.",
        "requires_human_review": False,
        "insufficient_evidence": False,
        "proposed_accounting_treatment": None,
        "is_mock": True,
    },
    "MISSING_GL": {
        "root_cause": "MISSING_GL",
        "confidence": 0.90,
        "summary": "Bank/processor transaction has no corresponding GL entry.",
        "explanation": (
            "A transaction exists in the bank statement but cannot be matched to any GL entry. "
            "This suggests the journal entry was either not posted or was posted to a different "
            "account. The amount and date are within the expected close period."
        ),
        "evidence_used": [],
        "recommended_action": "Create a GL journal entry to record the missing transaction.",
        "requires_human_review": True,
        "insufficient_evidence": False,
        "proposed_accounting_treatment": "Dr Cash / Cr Accounts Receivable (amount per evidence)",
        "is_mock": True,
    },
    "TIMING_DIFFERENCE": {
        "root_cause": "TIMING_DIFFERENCE",
        "confidence": 0.75,
        "summary": "Transaction exists in both systems but on different dates.",
        "explanation": (
            "The GL entry and bank entry reference the same transaction but differ in posting date. "
            "This is consistent with a cut-off timing difference at period-end. "
            "The amounts match within tolerance."
        ),
        "evidence_used": [],
        "recommended_action": "Confirm timing difference is period-end cut-off and no action is needed.",
        "requires_human_review": True,
        "insufficient_evidence": False,
        "proposed_accounting_treatment": None,
        "is_mock": True,
    },
    "PROCESSOR_FEE": {
        "root_cause": "PROCESSOR_FEE",
        "confidence": 0.88,
        "summary": "Discrepancy explained by payment processor fee.",
        "explanation": (
            "The bank settlement amount is less than the GL transaction amount by an amount "
            "consistent with a processor fee. The net-of-fee amount reconciles to the bank entry. "
            "This is a standard revenue recognition adjustment."
        ),
        "evidence_used": [],
        "recommended_action": "Record processor fee expense entry and close the exception.",
        "requires_human_review": False,
        "insufficient_evidence": False,
        "proposed_accounting_treatment": "Dr Processor Fee Expense / Cr Cash (fee amount)",
        "is_mock": True,
    },
    "AMBIGUOUS": {
        "root_cause": "ACCOUNT_MISCODING",
        "confidence": 0.65,
        "summary": "Transaction may have been posted to an incorrect account code.",
        "explanation": (
            "The exception cannot be explained by timing, duplication, or fees alone. "
            "The account code associated with this transaction does not match the expected "
            "account for this entity and transaction type, suggesting a possible miscoding."
        ),
        "evidence_used": [],
        "recommended_action": "Review account code assignment and recode if incorrect.",
        "requires_human_review": True,
        "insufficient_evidence": False,
        "proposed_accounting_treatment": None,
        "is_mock": True,
    },
    "UNCLASSIFIED": {
        "root_cause": "INSUFFICIENT_EVIDENCE",
        "confidence": 0.30,
        "summary": "Insufficient evidence to classify this exception.",
        "explanation": (
            "The available evidence does not provide enough information to determine "
            "the root cause with confidence. Additional context from the source systems "
            "or manual review is required."
        ),
        "evidence_used": [],
        "recommended_action": "Escalate for manual review with additional source documentation.",
        "requires_human_review": True,
        "insufficient_evidence": True,
        "proposed_accounting_treatment": None,
        "is_mock": True,
    },
}

# Default fallback for unknown types
_DEFAULT_MOCK: dict = {
    "root_cause": "INSUFFICIENT_EVIDENCE",
    "confidence": 0.30,
    "summary": "Exception type not recognized — insufficient evidence.",
    "explanation": "The exception type supplied to the mock client was not recognized.",
    "evidence_used": [],
    "recommended_action": "Escalate for manual review.",
    "requires_human_review": True,
    "insufficient_evidence": True,
    "proposed_accounting_treatment": None,
    "is_mock": True,
}


class MockAIClient(AIInvestigationClient):
    """
    Deterministic mock AI investigation client.

    Produces stable, predictable responses based on exception_type.
    Safe for all tests — never makes network calls.
    Always sets is_mock=True.
    """

    def investigate(self, evidence_package: dict) -> dict:
        """
        Return a deterministic mock investigation result.

        Uses the first few transaction IDs from the evidence package
        as evidence_used so validation can confirm they are real IDs.
        """
        exception_type: str = evidence_package.get("exception_type", "UNCLASSIFIED")
        template = _MOCK_RESPONSES.get(exception_type, _DEFAULT_MOCK)

        # Collect available transaction IDs from the evidence bundle
        all_ids: list[str] = []
        for txn in evidence_package.get("primary_transactions", []):
            if txn.get("id"):
                all_ids.append(txn["id"])
        for txn in evidence_package.get("related_transactions", []):
            if txn.get("id"):
                all_ids.append(txn["id"])

        # Return a fresh copy so callers cannot mutate the template
        response = dict(template)
        response["evidence_used"] = all_ids[:4]  # cite up to 4 real IDs
        response["_provider_meta"] = {
            "provider": "mock",
            "model_id": "mock",
            "usage": {},
        }
        return response
