"""
Abstract base class for Spot source ingesters.

Each financial data source (GL, Bank, AP, Processor) implements this
interface. The abstraction means future API-based sources can replace
CSV ingestion by implementing the same load() contract.
"""
from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd

from backend.models.enums import SourceSystem
from backend.models.transaction import Transaction


@dataclass
class IngestionResult:
    """Result returned by a source ingester after processing a file."""

    source: SourceSystem
    filename: str
    transactions: list[Transaction] = field(default_factory=list)
    rejected_rows: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_rows(self) -> int:
        return len(self.transactions) + len(self.rejected_rows)

    @property
    def valid_rows(self) -> int:
        return len(self.transactions)


class SourceIngester(ABC):
    """
    Abstract base class for financial source ingesters.

    Subclasses implement _normalize_row() to map source-specific CSV
    columns to the canonical Transaction model.
    """

    source: SourceSystem

    def load(self, filepath: str, run_id: str) -> IngestionResult:
        """
        Read a CSV file and return a normalized IngestionResult.

        Args:
            filepath: path to the source CSV file
            run_id: the active ReconciliationRun.id

        Returns:
            IngestionResult with valid Transaction objects and any rejected rows.
        """
        df = pd.read_csv(filepath, dtype=str).fillna("")
        result = IngestionResult(source=self.source, filename=filepath)

        for _, row in df.iterrows():
            row_dict = row.to_dict()
            try:
                txn = self._normalize_row(row_dict, run_id)
                result.transactions.append(txn)
            except (KeyError, ValueError, InvalidOperation) as exc:
                result.rejected_rows.append({"row": row_dict, "error": str(exc)})

        return result

    @abstractmethod
    def _normalize_row(self, row: dict[str, str], run_id: str) -> Transaction:
        """
        Map a raw CSV row dict to a canonical Transaction.
        Raise ValueError for rows that fail validation.
        """
        ...

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def make_id(source: SourceSystem, raw_key: str) -> str:
        """
        Generate a stable, deterministic transaction ID.
        sha256(source + raw_key) truncated to 16 hex chars.
        """
        payload = f"{source.value}:{raw_key}"
        return hashlib.sha256(payload.encode()).hexdigest()[:32]

    @staticmethod
    def parse_decimal(value: str) -> Decimal:
        """Parse a string to Decimal. Strips currency symbols and commas."""
        cleaned = value.strip().replace(",", "").replace("$", "").replace("(", "-").replace(")", "")
        return Decimal(cleaned)

    @staticmethod
    def require(row: dict[str, str], key: str) -> str:
        """Return row[key] stripped, raising ValueError if blank."""
        val = row.get(key, "").strip()
        if not val:
            raise ValueError(f"Required field '{key}' is missing or blank")
        return val

    @staticmethod
    def parse_date(value: str) -> date:
        """Parse an ISO date string (YYYY-MM-DD) to a Python date object."""
        return date.fromisoformat(value.strip())

    @staticmethod
    def to_json(row: dict[str, str]) -> str:
        return json.dumps(row)
