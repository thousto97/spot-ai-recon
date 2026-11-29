"""
AP / Payment Register ingestion adapter.

Expected CSV columns:
    ap_id, date, vendor_id, description, amount, reference, invoice_number
"""
from __future__ import annotations

from backend.core.ingestion.base import SourceIngester
from backend.models.enums import SourceSystem
from backend.models.transaction import Transaction


class APIngester(SourceIngester):
    source = SourceSystem.AP

    def _normalize_row(self, row: dict[str, str], run_id: str) -> Transaction:
        ap_id = self.require(row, "ap_id")
        date_str = self.require(row, "date")
        description = self.require(row, "description")
        amount_str = self.require(row, "amount")

        # Use invoice_number as reference if reference column absent
        reference = (
            row.get("reference", "").strip()
            or row.get("invoice_number", "").strip()
            or None
        )

        return Transaction(
            id=self.make_id(SourceSystem.AP, ap_id),
            source=SourceSystem.AP,
            transaction_date=self.parse_date(date_str),
            amount=self.parse_decimal(amount_str),
            reference=reference,
            description=description,
            account_code=row.get("account_code", "").strip() or None,
            entity_id=row.get("vendor_id", "").strip() or None,
            raw_payload=self.to_json(row),
            run_id=run_id,
        )
