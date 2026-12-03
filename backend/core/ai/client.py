"""
Abstract base class for Spot AI investigation clients.

All AI providers (watsonx, mock) implement this interface.
The reconciliation engine never imports from this module.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class AIClientError(Exception):
    """
    Raised when an AI provider call fails.

    The message MUST NOT contain credentials or raw API keys.
    Safe to surface in HTTP 502 responses.
    """


class AIInvestigationClient(ABC):
    """Base interface for AI investigation providers."""

    @abstractmethod
    def investigate(self, evidence_package: dict) -> dict:
        """
        Investigate an exception given its deterministic evidence package.

        Parameters
        ----------
        evidence_package:
            Compact JSON-serializable dict produced by evidence_builder.
            Contains transactions, facts, and context — never credentials.

        Returns
        -------
        dict
            Raw structured response before validation. Must contain at minimum:
            root_cause, confidence, summary, explanation, recommended_action,
            evidence_used, requires_human_review, insufficient_evidence.

        Raises
        ------
        AIClientError
            On any provider-side failure. Never leaks credentials.
        """
