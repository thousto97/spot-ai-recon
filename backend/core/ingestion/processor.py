"""
Payment Processor Settlements ingestion adapter.

Expected CSV columns:
    settlement_id, date, merchant_id, description, gross_amount, fee_amount,
    net_amount, reference
"""
from __future__ import annotations

from backend.core.ingestion.base import SourceIngester
from backend.models.enums import SourceSystem
from backend.models.transaction import Transaction


class ProcessorIngester(SourceIngester):
    source = SourceSystem.PROCESSOR

    def _normalize_row(self, row: dict[str, str], run_id: str) -> Transaction:
        settlement_id = self.require(row, "settlement_id")
        date_str = self.require(row, "date")
        description = self.require(row, "description")

        # Use net_amount as the canonical amount; store gross in raw_payload
        net_str = row.get("net_amount", "").strip()
        gross_str = row.get("gross_amount", "").strip()
        amount_str = net_str if net_str else gross_str
        if not amount_str:
            raise ValueError("Processor row has no net_amount or gross_amount")

        return Transaction(
            id=self.make_id(SourceSystem.PROCESSOR, settlement_id),
            source=SourceSystem.PROCESSOR,
            transaction_date=self.parse_date(date_str),
            amount=self.parse_decimal(amount_str),
            reference=row.get("reference", "").strip() or None,
            description=description,
            account_code=None,
            entity_id=row.get("merchant_id", "").strip() or None,
            raw_payload=self.to_json(row),
            run_id=run_id,
        )
