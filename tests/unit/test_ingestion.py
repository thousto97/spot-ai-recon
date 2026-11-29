"""
Tests for the four CSV ingestion adapters.

Verifies:
- valid rows parse correctly into canonical Transaction model
- required fields are validated
- dates are parsed to date objects
- amounts preserve Decimal precision
- malformed rows are rejected cleanly
- stable IDs are generated
"""
from __future__ import annotations

import tempfile
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from backend.core.ingestion.ap import APIngester
from backend.core.ingestion.bank import BankIngester
from backend.core.ingestion.gl import GLIngester
from backend.core.ingestion.processor import ProcessorIngester

RUN_ID = "test-run-001"


# ---- GL ----

def _write_csv(tmpdir: str, filename: str, rows: list[dict]) -> str:
    path = f"{tmpdir}/{filename}"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_gl_ingests_valid_debit_row(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "gl.csv", [{
        "gl_id": "GL-001",
        "date": "2026-11-15",
        "account_code": "6100",
        "description": "F&B Expense",
        "debit": "1500.00",
        "credit": "",
        "reference": "INV-001",
        "entity_id": "VND-001",
    }])
    result = GLIngester().load(path, RUN_ID)
    assert len(result.transactions) == 1
    txn = result.transactions[0]
    assert txn.source.value == "GL"
    assert txn.amount == Decimal("1500.00")
    assert txn.transaction_date == date(2026, 11, 15)
    assert txn.reference == "INV-001"
    assert txn.account_code == "6100"
    assert len(result.rejected_rows) == 0


def test_gl_ingests_valid_credit_row(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "gl.csv", [{
        "gl_id": "GL-002",
        "date": "2026-11-15",
        "account_code": "4100",
        "description": "Revenue",
        "debit": "",
        "credit": "5000.00",
        "reference": "STL-001",
        "entity_id": "",
    }])
    result = GLIngester().load(path, RUN_ID)
    assert result.transactions[0].amount == Decimal("-5000.00")


def test_gl_rejects_missing_description(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "gl.csv", [{
        "gl_id": "GL-003",
        "date": "2026-11-15",
        "account_code": "6100",
        "description": "",
        "debit": "100.00",
        "credit": "",
        "reference": "",
        "entity_id": "",
    }])
    result = GLIngester().load(path, RUN_ID)
    assert len(result.transactions) == 0
    assert len(result.rejected_rows) == 1


def test_gl_rejects_no_amount(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "gl.csv", [{
        "gl_id": "GL-004",
        "date": "2026-11-15",
        "account_code": "6100",
        "description": "No amount",
        "debit": "",
        "credit": "",
        "reference": "",
        "entity_id": "",
    }])
    result = GLIngester().load(path, RUN_ID)
    assert len(result.rejected_rows) == 1


# ---- Bank ----

def test_bank_ingests_valid_row(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "bank.csv", [{
        "bank_txn_id": "BNK-001",
        "date": "2026-11-10",
        "description": "ACH PAYMENT VENDOR",
        "amount": "-2500.00",
        "reference": "INV-001",
        "entity_id": "VND-001",
    }])
    result = BankIngester().load(path, RUN_ID)
    assert len(result.transactions) == 1
    txn = result.transactions[0]
    assert txn.amount == Decimal("-2500.00")
    assert txn.transaction_date == date(2026, 11, 10)


def test_bank_rejects_missing_amount(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "bank.csv", [{
        "bank_txn_id": "BNK-002",
        "date": "2026-11-10",
        "description": "Some txn",
        "amount": "",
        "reference": "",
        "entity_id": "",
    }])
    result = BankIngester().load(path, RUN_ID)
    assert len(result.rejected_rows) == 1


# ---- AP ----

def test_ap_ingests_valid_row(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "ap.csv", [{
        "ap_id": "AP-001",
        "date": "2026-11-05",
        "vendor_id": "VND-001",
        "description": "Vendor payment",
        "amount": "3000.00",
        "reference": "INV-002",
        "invoice_number": "INV-002",
        "account_code": "6200",
    }])
    result = APIngester().load(path, RUN_ID)
    assert len(result.transactions) == 1
    txn = result.transactions[0]
    assert txn.amount == Decimal("3000.00")
    assert txn.entity_id == "VND-001"


# ---- Processor ----

def test_processor_uses_net_amount(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "processor.csv", [{
        "settlement_id": "STL-001",
        "date": "2026-11-20",
        "merchant_id": "MCH-001",
        "description": "Card Settlement",
        "gross_amount": "10000.00",
        "fee_amount": "290.00",
        "net_amount": "9710.00",
        "reference": "STL-REF-001",
    }])
    result = ProcessorIngester().load(path, RUN_ID)
    txn = result.transactions[0]
    assert txn.amount == Decimal("9710.00")  # net, not gross


def test_processor_falls_back_to_gross_when_no_net(tmp_path) -> None:
    path = _write_csv(str(tmp_path), "processor.csv", [{
        "settlement_id": "STL-002",
        "date": "2026-11-20",
        "merchant_id": "MCH-001",
        "description": "Settlement",
        "gross_amount": "5000.00",
        "fee_amount": "",
        "net_amount": "",
        "reference": "",
    }])
    result = ProcessorIngester().load(path, RUN_ID)
    assert result.transactions[0].amount == Decimal("5000.00")


# ---- ID stability ----

def test_transaction_ids_are_stable_across_loads(tmp_path) -> None:
    row = {
        "bank_txn_id": "BNK-999",
        "date": "2026-11-15",
        "description": "Stable ID test",
        "amount": "100.00",
        "reference": "REF-999",
        "entity_id": "",
    }
    path = _write_csv(str(tmp_path), "bank.csv", [row])
    r1 = BankIngester().load(path, "run-1")
    r2 = BankIngester().load(path, "run-2")
    assert r1.transactions[0].id == r2.transactions[0].id
