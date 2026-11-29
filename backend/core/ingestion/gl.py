"""
General Ledger ingestion adapter.

Expected CSV columns:
    gl_id, date, account_code, description, debit, credit, reference, entity_id
"""
from __future__ import annotations

from decimal import Decimal

from backend.core.ingestion.base import SourceIngester
from backend.models.enums import SourceSystem
from backend.models.transaction import Transaction


class GLIngester(SourceIngester):
    source = SourceSystem.GL

    def _normalize_row(self, row: dict[str, str], run_id: str) -> Transaction:
        gl_id = self.require(row, "gl_id")
        date_str = self.require(row, "date")
        account_code = self.require(row, "account_code")
        description = self.require(row, "description")

        # GL uses debit/credit columns; derive signed amount
        debit_str = row.get("debit", "").strip()
        credit_str = row.get("credit", "").strip()

        if debit_str and debit_str not in ("", "0", "0.00"):
            amount = self.parse_decimal(debit_str)
        elif credit_str and credit_str not in ("", "0", "0.00"):
            amount = -self.parse_decimal(credit_str)
        else:
            raise ValueError("GL row has no debit or credit amount")

        return Transaction(
            id=self.make_id(SourceSystem.GL, gl_id),
            source=SourceSystem.GL,
            transaction_date=self.parse_date(date_str),
            amount=amount,
            reference=row.get("reference", "").strip() or None,
            description=description,
            account_code=account_code,
            entity_id=row.get("entity_id", "").strip() or None,
            raw_payload=self.to_json(row),
            run_id=run_id,
        )
