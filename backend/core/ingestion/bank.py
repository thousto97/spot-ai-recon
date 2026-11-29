"""
Bank Transactions ingestion adapter.

Expected CSV columns:
    bank_txn_id, date, description, amount, reference, entity_id
"""
from __future__ import annotations

from backend.core.ingestion.base import SourceIngester
from backend.models.enums import SourceSystem
from backend.models.transaction import Transaction


class BankIngester(SourceIngester):
    source = SourceSystem.BANK

    def _normalize_row(self, row: dict[str, str], run_id: str) -> Transaction:
        txn_id = self.require(row, "bank_txn_id")
        date_str = self.require(row, "date")
        description = self.require(row, "description")
        amount_str = self.require(row, "amount")

        return Transaction(
            id=self.make_id(SourceSystem.BANK, txn_id),
            source=SourceSystem.BANK,
            transaction_date=self.parse_date(date_str),
            amount=self.parse_decimal(amount_str),
            reference=row.get("reference", "").strip() or None,
            description=description,
            account_code=None,
            entity_id=row.get("entity_id", "").strip() or None,
            raw_payload=self.to_json(row),
            run_id=run_id,
        )
