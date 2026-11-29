"""
Spot synthetic seed data generator.

Generates reproducible financial data for the fictional company
Meridian Hospitality Group — a mid-size hotel/restaurant operator.
Period: November 2026 close.

Design:
  - Fixed random seed (42) — always produces identical output.
  - ~2,000–3,000 total source records across four systems.
  - Five deliberately planted exception scenarios with separate ground-truth file.
  - Ground truth is written to data/demo/ground_truth.json and must NEVER be
    read by application reconciliation logic.

Usage:
    uv run python backend/seed/generate_seed_data.py

Output files (data/demo/):
    gl.csv
    bank.csv
    ap.csv
    processor.csv
    ground_truth.json  ← evaluation only, NOT an operational input
"""
from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
RANDOM_SEED = 42
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "demo")
PERIOD_START = date(2026, 11, 1)
PERIOD_END = date(2026, 11, 30)

# Totals (normal background activity — not planted scenarios)
NUM_NORMAL_VENDORS = 40
NUM_NORMAL_AP_PAYMENTS = 600  # most will reconcile exactly
NUM_NORMAL_PROCESSOR_SETTLEMENTS = 180  # daily card settlements
NUM_BACKGROUND_GL_ENTRIES = 400  # GL entries not in AP/processor flow


# ---------------------------------------------------------------------------
# Fictional company fixtures
# ---------------------------------------------------------------------------
COMPANY_NAME = "Meridian Hospitality Group"
PERIOD_LABEL = "2026-11"

DEPARTMENTS = [
    ("6100", "Food & Beverage"),
    ("6200", "Rooms"),
    ("6300", "Spa & Wellness"),
    ("6400", "Events & Catering"),
    ("6500", "Corporate"),
]

VENDORS = [
    ("VND-001", "Pacific Linen Supply"),
    ("VND-002", "Summit Food Distributors"),
    ("VND-003", "Apex Cleaning Solutions"),
    ("VND-004", "BlueStar Utilities"),
    ("VND-005", "Harbor Maintenance Co."),
    ("VND-006", "Crestview Marketing"),
    ("VND-007", "Ridgeline Security"),
    ("VND-008", "Peninsula Staffing"),
    ("VND-009", "Cascade Software"),
    ("VND-010", "Vantage Insurance"),
    ("VND-011", "Metropolitan Audio Visual"),
    ("VND-012", "Orion Pest Control"),
    ("VND-013", "Brightline Printing"),
    ("VND-014", "Alpine Floral Design"),
    ("VND-015", "Coastal Waste Solutions"),
    ("VND-016", "Meridian IT Services"),
    ("VND-017", "Redwood Consulting"),
    ("VND-018", "Stonegate Repairs"),
    ("VND-019", "Parkview Parking Mgmt"),
    ("VND-020", "Clearwater Beverages"),
    ("VND-021", "Irongate Electrical"),
    ("VND-022", "Tidewater HVAC"),
    ("VND-023", "Foxcroft Office Supply"),
    ("VND-024", "Bayshore Landscaping"),
    ("VND-025", "Northfield Accounting"),
    ("VND-026", "Willow Event Rentals"),
    ("VND-027", "Sunrise Laundry"),
    ("VND-028", "Golden Ratio Design"),
    ("VND-029", "Stonebridge Legal"),
    ("VND-030", "Eastport Travel Mgmt"),
]

MERCHANTS = [
    ("MCH-001", "POS Terminal - Restaurant"),
    ("MCH-002", "POS Terminal - Bar"),
    ("MCH-003", "Online Booking Portal"),
    ("MCH-004", "Spa Booking System"),
    ("MCH-005", "Events Deposit Portal"),
]

PROCESSOR_FEE_RATE = Decimal("0.029")  # 2.9% — the standard processor fee for scenario 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def rand_date(rng: random.Random, start: date, end: date) -> date:
    delta = (end - start).days
    return start + timedelta(days=rng.randint(0, delta))


def rand_amount(rng: random.Random, low: float, high: float) -> Decimal:
    return Decimal(str(round(rng.uniform(low, high), 2)))


def make_ref(prefix: str, n: int) -> str:
    return f"{prefix}-{n:05d}"


# ---------------------------------------------------------------------------
# Row builders
# ---------------------------------------------------------------------------
@dataclass
class GLRow:
    gl_id: str
    date: str
    account_code: str
    description: str
    debit: str
    credit: str
    reference: str
    entity_id: str


@dataclass
class BankRow:
    bank_txn_id: str
    date: str
    description: str
    amount: str
    reference: str
    entity_id: str


@dataclass
class APRow:
    ap_id: str
    date: str
    vendor_id: str
    description: str
    amount: str
    reference: str
    invoice_number: str
    account_code: str


@dataclass
class ProcessorRow:
    settlement_id: str
    date: str
    merchant_id: str
    description: str
    gross_amount: str
    fee_amount: str
    net_amount: str
    reference: str


# ---------------------------------------------------------------------------
# Ground-truth record
# ---------------------------------------------------------------------------
@dataclass
class GroundTruthScenario:
    scenario_id: str
    exception_type: str
    description: str
    involved_ids: dict[str, list[str]] = field(default_factory=dict)
    expected_root_cause: str = ""
    expected_resolution: str = ""
    notes: str = ""


# ---------------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------------
def generate(output_dir: str = OUTPUT_DIR) -> None:
    os.makedirs(output_dir, exist_ok=True)
    rng = random.Random(RANDOM_SEED)

    gl_rows: list[GLRow] = []
    bank_rows: list[BankRow] = []
    ap_rows: list[APRow] = []
    processor_rows: list[ProcessorRow] = []
    ground_truth: list[dict] = []

    gl_counter = 1
    bank_counter = 1
    ap_counter = 1
    proc_counter = 1

    # ----------------------------------------------------------------
    # NORMAL BACKGROUND — AP payments that will exactly reconcile
    # Each AP payment → matching GL expense entry + matching bank debit
    # ----------------------------------------------------------------
    for i in range(NUM_NORMAL_AP_PAYMENTS):
        vendor_id, vendor_name = rng.choice(VENDORS)
        account_code, dept_name = rng.choice(DEPARTMENTS)
        payment_date = rand_date(rng, PERIOD_START, PERIOD_END - timedelta(days=5))
        amount = rand_amount(rng, 150, 8500)
        ref = make_ref("INV", ap_counter)

        # AP record
        ap_rows.append(APRow(
            ap_id=f"AP-{ap_counter:05d}",
            date=str(payment_date),
            vendor_id=vendor_id,
            description=f"Payment to {vendor_name}",
            amount=str(amount),
            reference=ref,
            invoice_number=ref,
            account_code=account_code,
        ))

        # Matching GL entry (expense debit)
        gl_rows.append(GLRow(
            gl_id=f"GL-{gl_counter:05d}",
            date=str(payment_date),
            account_code=account_code,
            description=f"{dept_name} - {vendor_name}",
            debit=str(amount),
            credit="",
            reference=ref,
            entity_id=vendor_id,
        ))
        gl_counter += 1

        # Matching bank debit
        bank_rows.append(BankRow(
            bank_txn_id=f"BNK-{bank_counter:05d}",
            date=str(payment_date),
            description=f"ACH PAYMENT {vendor_name}",
            amount=str(-amount),
            reference=ref,
            entity_id=vendor_id,
        ))
        bank_counter += 1
        ap_counter += 1

    # ----------------------------------------------------------------
    # NORMAL BACKGROUND — Processor settlements (card revenue)
    # Each settlement → matching GL revenue credit + matching bank credit
    # ----------------------------------------------------------------
    for i in range(NUM_NORMAL_PROCESSOR_SETTLEMENTS):
        merchant_id, merchant_name = rng.choice(MERCHANTS)
        settle_date = rand_date(rng, PERIOD_START, PERIOD_END - timedelta(days=3))
        gross = rand_amount(rng, 800, 15000)
        fee = (gross * PROCESSOR_FEE_RATE).quantize(Decimal("0.01"))
        net = gross - fee
        ref = make_ref("STL", proc_counter)
        account_code = "4100"  # Revenue account

        processor_rows.append(ProcessorRow(
            settlement_id=f"STL-{proc_counter:05d}",
            date=str(settle_date),
            merchant_id=merchant_id,
            description=f"Card Settlement - {merchant_name}",
            gross_amount=str(gross),
            fee_amount=str(fee),
            net_amount=str(net),
            reference=ref,
        ))

        # GL records gross revenue, bank receives net
        gl_rows.append(GLRow(
            gl_id=f"GL-{gl_counter:05d}",
            date=str(settle_date),
            account_code=account_code,
            description=f"Card Revenue - {merchant_name}",
            debit="",
            credit=str(gross),
            reference=ref,
            entity_id=merchant_id,
        ))
        gl_counter += 1

        bank_rows.append(BankRow(
            bank_txn_id=f"BNK-{bank_counter:05d}",
            date=str(settle_date),
            description=f"SETTLEMENT {merchant_name}",
            amount=str(net),  # net — this creates the processor fee exception scenario
            reference=ref,
            entity_id=merchant_id,
        ))
        bank_counter += 1
        proc_counter += 1

    # ----------------------------------------------------------------
    # BACKGROUND GL-ONLY entries (depreciation, accruals, allocations)
    # These do not have AP/bank counterparts — they are routine.
    # ----------------------------------------------------------------
    for i in range(NUM_BACKGROUND_GL_ENTRIES):
        account_code, dept_name = rng.choice(DEPARTMENTS)
        entry_date = rand_date(rng, PERIOD_START, PERIOD_END)
        amount = rand_amount(rng, 50, 2000)
        entry_type = rng.choice(["Depreciation", "Accrual", "Allocation", "Reclassification"])
        ref = make_ref("JE", i + 1)

        gl_rows.append(GLRow(
            gl_id=f"GL-{gl_counter:05d}",
            date=str(entry_date),
            account_code=account_code,
            description=f"{dept_name} - {entry_type}",
            debit=str(amount) if rng.random() > 0.5 else "",
            credit="" if rng.random() > 0.5 else str(amount),
            reference=ref,
            entity_id="",
        ))
        gl_counter += 1

    # ================================================================
    # PLANTED EXCEPTION SCENARIOS
    # These are deliberately crafted to demonstrate the five Spot cases.
    # Ground truth for each is recorded below.
    # NOTE: Application logic must never read ground_truth.json to
    # influence exception classification, AI findings, or resolutions.
    # ================================================================

    # ----------------------------------------------------------------
    # SCENARIO 1 — Processor Fee
    # A gross GL entry is recorded while the bank receives net.
    # The processor settlement exists but the GL↔Bank exact match
    # will fail because GL has gross and bank has net.
    # This is structurally the same as normal settlements above, but
    # we isolate one clear example with a prominent amount.
    # ----------------------------------------------------------------
    scenario1_ref = "STL-S1001"
    s1_gross = Decimal("24850.00")
    s1_fee = (s1_gross * PROCESSOR_FEE_RATE).quantize(Decimal("0.01"))
    s1_net = s1_gross - s1_fee
    s1_date = date(2026, 11, 14)
    s1_merchant = "MCH-001"

    s1_proc_id = f"STL-{proc_counter:05d}"
    processor_rows.append(ProcessorRow(
        settlement_id=s1_proc_id,
        date=str(s1_date),
        merchant_id=s1_merchant,
        description="Card Settlement - Restaurant (Scenario 1)",
        gross_amount=str(s1_gross),
        fee_amount=str(s1_fee),
        net_amount=str(s1_net),
        reference=scenario1_ref,
    ))
    proc_counter += 1

    s1_gl_id = f"GL-{gl_counter:05d}"
    gl_rows.append(GLRow(
        gl_id=s1_gl_id,
        date=str(s1_date),
        account_code="4100",
        description="Card Revenue - Restaurant Nov 14",
        debit="",
        credit=str(s1_gross),  # GL records gross
        reference=scenario1_ref,
        entity_id=s1_merchant,
    ))
    gl_counter += 1

    s1_bank_id = f"BNK-{bank_counter:05d}"
    bank_rows.append(BankRow(
        bank_txn_id=s1_bank_id,
        date=str(s1_date),
        description="SETTLEMENT RESTAURANT NOV14",
        amount=str(s1_net),  # Bank receives net
        reference=scenario1_ref,
        entity_id=s1_merchant,
    ))
    bank_counter += 1

    ground_truth.append(GroundTruthScenario(
        scenario_id="S1-PROCESSOR-FEE",
        exception_type="PROCESSOR_FEE",
        description="GL records gross settlement ($24,850.00); bank receives net after 2.9% processor fee ($720.65 fee, $24,129.35 net). Exact match will fail due to amount difference.",
        involved_ids={
            "gl": [s1_gl_id],
            "bank": [s1_bank_id],
            "processor": [s1_proc_id],
        },
        expected_root_cause="Processor deducted a 2.9% fee ($720.65) before remitting to bank. GL recorded gross; bank received net.",
        expected_resolution="No GL correction needed. Record processor fee as an expense entry (Dr: Processing Fees Expense / Cr: Accounts Payable or Cash).",
        notes=f"GL amount: {s1_gross} | Bank amount: {s1_net} | Fee: {s1_fee} | Reference: {scenario1_ref}",
    ).__dict__)

    # ----------------------------------------------------------------
    # SCENARIO 2 — Duplicate Transaction
    # Two GL entries appear for the same bank payment.
    # Exact match will not catch this — GL1 matches the single bank
    # transaction; GL2 has no counterpart and remains unresolved.
    # There is no AP record for this scenario — it was entered directly
    # into the GL without going through AP (e.g. a manual journal entry
    # duplicated by the preparer).
    # ----------------------------------------------------------------
    scenario2_ref = "INV-S2001"
    s2_vendor = "VND-005"
    s2_amount = Decimal("4725.00")
    s2_date = date(2026, 11, 7)

    s2_bank_id = f"BNK-{bank_counter:05d}"
    bank_rows.append(BankRow(
        bank_txn_id=s2_bank_id,
        date=str(s2_date),
        description="ACH PAYMENT HARBOR MAINT",
        amount=str(-s2_amount),
        reference=scenario2_ref,
        entity_id=s2_vendor,
    ))
    bank_counter += 1

    # First GL entry — legitimate; will match the bank transaction
    s2_gl_id_1 = f"GL-{gl_counter:05d}"
    gl_rows.append(GLRow(
        gl_id=s2_gl_id_1,
        date=str(s2_date),
        account_code="6100",
        description="F&B - Harbor Maintenance Co. Monthly Contract",
        debit=str(s2_amount),
        credit="",
        reference=scenario2_ref,
        entity_id=s2_vendor,
    ))
    gl_counter += 1

    # Second GL entry — duplicate (posted same day, same amount, slightly different description)
    # This entry has no bank or AP counterpart → will remain unresolved
    s2_gl_id_2 = f"GL-{gl_counter:05d}"
    gl_rows.append(GLRow(
        gl_id=s2_gl_id_2,
        date=str(s2_date),
        account_code="6100",
        description="Harbor Maintenance Contract Nov",  # slightly different
        debit=str(s2_amount),
        credit="",
        reference=scenario2_ref,
        entity_id=s2_vendor,
    ))
    gl_counter += 1

    ground_truth.append(GroundTruthScenario(
        scenario_id="S2-DUPLICATE",
        exception_type="DUPLICATE",
        description=f"Two GL entries ({s2_gl_id_1}, {s2_gl_id_2}) appear to correspond to a single bank transaction ({s2_bank_id}). One GL entry is likely a duplicate manual journal. Financial exposure: ${s2_amount}.",
        involved_ids={
            "gl": [s2_gl_id_1, s2_gl_id_2],
            "bank": [s2_bank_id],
        },
        expected_root_cause=f"GL entry {s2_gl_id_2} is a duplicate of {s2_gl_id_1}. Both entries posted on the same date for the same amount and reference. No AP record exists — this was a manual GL entry duplicated by the preparer.",
        expected_resolution=f"Void/reverse duplicate GL entry {s2_gl_id_2}. No bank adjustment required.",
        notes=f"Amount: {s2_amount} | Reference: {scenario2_ref} | Vendor: {s2_vendor}",
    ).__dict__)

    # ----------------------------------------------------------------
    # SCENARIO 3 — Missing GL Transaction
    # Bank activity and AP evidence exist, but NO corresponding GL entry.
    # ----------------------------------------------------------------
    scenario3_ref = "INV-S3001"
    s3_vendor = "VND-009"  # Cascade Software
    s3_amount = Decimal("2850.00")
    s3_date = date(2026, 11, 19)

    s3_ap_id = f"AP-{ap_counter:05d}"
    ap_rows.append(APRow(
        ap_id=s3_ap_id,
        date=str(s3_date),
        vendor_id=s3_vendor,
        description="Cascade Software - License Renewal Q4",
        amount=str(s3_amount),
        reference=scenario3_ref,
        invoice_number=scenario3_ref,
        account_code="6500",
    ))
    ap_counter += 1

    s3_bank_id = f"BNK-{bank_counter:05d}"
    bank_rows.append(BankRow(
        bank_txn_id=s3_bank_id,
        date=str(s3_date),
        description="ACH PAYMENT CASCADE SOFTWARE",
        amount=str(-s3_amount),
        reference=scenario3_ref,
        entity_id=s3_vendor,
    ))
    bank_counter += 1
    # NOTE: No GL entry created for this scenario — that is the exception.

    ground_truth.append(GroundTruthScenario(
        scenario_id="S3-MISSING-GL",
        exception_type="MISSING_GL",
        description=f"Bank ({s3_bank_id}) and AP ({s3_ap_id}) records exist for a ${s3_amount} payment to Cascade Software, but no corresponding GL entry was posted.",
        involved_ids={
            "bank": [s3_bank_id],
            "ap": [s3_ap_id],
            "gl": [],  # intentionally absent
        },
        expected_root_cause="GL entry was never posted for this payment. The AP payment was processed and cleared the bank but was not recorded in the general ledger.",
        expected_resolution="Post GL entry: Dr Software Expense (6500) / Cr Cash $2,850.00. Reference INV-S3001.",
        notes=f"Amount: {s3_amount} | Reference: {scenario3_ref} | Vendor: {s3_vendor} | GL intentionally absent",
    ).__dict__)

    # ----------------------------------------------------------------
    # SCENARIO 4 — Timing Difference
    # A legitimate GL entry posts on Nov 29; the matching bank
    # transaction clears on Dec 1 (outside the November period).
    # At Phase 1, both sides appear in the same run but the bank
    # record uses a December date — exact match will fail on date.
    # ----------------------------------------------------------------
    scenario4_ref = "INV-S4001"
    s4_vendor = "VND-002"  # Summit Food Distributors
    s4_amount = Decimal("6400.00")
    s4_gl_date = date(2026, 11, 29)   # GL posted in November
    s4_bank_date = date(2026, 12, 1)  # Bank cleared in December (after period-end)

    s4_ap_id = f"AP-{ap_counter:05d}"
    ap_rows.append(APRow(
        ap_id=s4_ap_id,
        date=str(s4_gl_date),
        vendor_id=s4_vendor,
        description="Summit Food Distributors - Nov Final Order",
        amount=str(s4_amount),
        reference=scenario4_ref,
        invoice_number=scenario4_ref,
        account_code="6100",
    ))
    ap_counter += 1

    s4_gl_id = f"GL-{gl_counter:05d}"
    gl_rows.append(GLRow(
        gl_id=s4_gl_id,
        date=str(s4_gl_date),
        account_code="6100",
        description="F&B - Summit Food Distributors Nov Final",
        debit=str(s4_amount),
        credit="",
        reference=scenario4_ref,
        entity_id=s4_vendor,
    ))
    gl_counter += 1

    s4_bank_id = f"BNK-{bank_counter:05d}"
    bank_rows.append(BankRow(
        bank_txn_id=s4_bank_id,
        date=str(s4_bank_date),  # December date — will not exact-match on date
        description="ACH PAYMENT SUMMIT FOOD DIST",
        amount=str(-s4_amount),
        reference=scenario4_ref,
        entity_id=s4_vendor,
    ))
    bank_counter += 1

    ground_truth.append(GroundTruthScenario(
        scenario_id="S4-TIMING-DIFFERENCE",
        exception_type="TIMING_DIFFERENCE",
        description=f"GL entry ({s4_gl_id}) and AP ({s4_ap_id}) posted Nov 29; bank transaction ({s4_bank_id}) cleared Dec 1. Same amount and reference — this is a legitimate period-end timing difference, not an error.",
        involved_ids={
            "gl": [s4_gl_id],
            "bank": [s4_bank_id],
            "ap": [s4_ap_id],
        },
        expected_root_cause="Legitimate timing difference. GL accrued the expense in November; ACH payment cleared the bank on December 1.",
        expected_resolution="No corrective entry required. Document as a timing item in the November close memo. Confirm clearance in December bank rec.",
        notes=f"Amount: {s4_amount} | Reference: {scenario4_ref} | GL date: {s4_gl_date} | Bank date: {s4_bank_date}",
    ).__dict__)

    # ----------------------------------------------------------------
    # SCENARIO 5 — Ambiguous / Miscoded Transaction
    # A GL entry uses an incorrect account code (posted to 6200 Rooms
    # instead of 6400 Events). The bank record exists but description
    # is ambiguous. Evidence is present but conflicting.
    # ----------------------------------------------------------------
    scenario5_ref = "INV-S5001"
    s5_vendor = "VND-026"  # Willow Event Rentals
    s5_amount = Decimal("3975.00")
    s5_date = date(2026, 11, 11)
    s5_correct_account = "6400"    # Events & Catering (correct)
    s5_actual_account = "6200"     # Rooms (miscoded)

    s5_ap_id = f"AP-{ap_counter:05d}"
    ap_rows.append(APRow(
        ap_id=s5_ap_id,
        date=str(s5_date),
        vendor_id=s5_vendor,
        description="Willow Event Rentals - Nov Corporate Event",
        amount=str(s5_amount),
        reference=scenario5_ref,
        invoice_number=scenario5_ref,
        account_code=s5_correct_account,  # AP correctly coded to Events
    ))
    ap_counter += 1

    s5_bank_id = f"BNK-{bank_counter:05d}"
    bank_rows.append(BankRow(
        bank_txn_id=s5_bank_id,
        date=str(s5_date),
        description="ACH PMT WILLOW EVENTS",  # slightly different from GL description
        amount=str(-s5_amount),
        reference=scenario5_ref,
        entity_id=s5_vendor,
    ))
    bank_counter += 1

    # GL entry has incorrect account code — this is the ambiguity
    s5_gl_id = f"GL-{gl_counter:05d}"
    gl_rows.append(GLRow(
        gl_id=s5_gl_id,
        date=str(s5_date),
        account_code=s5_actual_account,  # Miscoded to Rooms
        description="Rooms Dept - Misc Vendor Nov",   # vague description
        debit=str(s5_amount),
        credit="",
        reference=scenario5_ref,
        entity_id=s5_vendor,
    ))
    gl_counter += 1

    ground_truth.append(GroundTruthScenario(
        scenario_id="S5-AMBIGUOUS-MISCODED",
        exception_type="AMBIGUOUS",
        description=f"GL entry ({s5_gl_id}) coded to account {s5_actual_account} (Rooms) with a vague description. AP record ({s5_ap_id}) and bank ({s5_bank_id}) reference the same vendor and amount. AP is correctly coded to {s5_correct_account} (Events). Evidence suggests GL was miscoded.",
        involved_ids={
            "gl": [s5_gl_id],
            "bank": [s5_bank_id],
            "ap": [s5_ap_id],
        },
        expected_root_cause=f"GL entry miscoded to account {s5_actual_account} (Rooms) instead of {s5_correct_account} (Events & Catering). Vendor is an event rental company and AP is correctly coded.",
        expected_resolution=f"Reclassify GL entry {s5_gl_id}: Dr Events & Catering (6400) / Cr Rooms (6200) ${s5_amount}.",
        notes=f"Amount: {s5_amount} | Reference: {scenario5_ref} | Correct account: {s5_correct_account} | Actual account: {s5_actual_account}",
    ).__dict__)

    # ================================================================
    # Write CSV files
    # ================================================================
    pd.DataFrame([r.__dict__ for r in gl_rows]).to_csv(
        os.path.join(output_dir, "gl.csv"), index=False
    )
    pd.DataFrame([r.__dict__ for r in bank_rows]).to_csv(
        os.path.join(output_dir, "bank.csv"), index=False
    )
    pd.DataFrame([r.__dict__ for r in ap_rows]).to_csv(
        os.path.join(output_dir, "ap.csv"), index=False
    )
    pd.DataFrame([r.__dict__ for r in processor_rows]).to_csv(
        os.path.join(output_dir, "processor.csv"), index=False
    )

    # ================================================================
    # Write ground truth
    # IMPORTANT: This file must never be read by application logic.
    # It exists solely for testing and future evaluation.
    # ================================================================
    ground_truth_path = os.path.join(output_dir, "ground_truth.json")
    with open(ground_truth_path, "w") as f:
        json.dump(
            {
                "company": COMPANY_NAME,
                "period": PERIOD_LABEL,
                "generated_with_seed": RANDOM_SEED,
                "warning": (
                    "EVALUATION USE ONLY. "
                    "Application reconciliation and AI logic must never read this file "
                    "to determine exception classification, findings, confidence, or resolutions."
                ),
                "scenarios": ground_truth,
            },
            f,
            indent=2,
        )

    # ================================================================
    # Summary
    # ================================================================
    total = len(gl_rows) + len(bank_rows) + len(ap_rows) + len(processor_rows)
    print(f"Spot seed data generated for {COMPANY_NAME} — {PERIOD_LABEL}")
    print(f"  GL entries:          {len(gl_rows)}")
    print(f"  Bank transactions:   {len(bank_rows)}")
    print(f"  AP payments:         {len(ap_rows)}")
    print(f"  Processor settlements:{len(processor_rows)}")
    print(f"  Total source records:{total}")
    print(f"  Planted scenarios:   5")
    print(f"  Output dir:          {os.path.abspath(output_dir)}")
    print(f"  Ground truth:        {os.path.abspath(ground_truth_path)} (evaluation only)")


if __name__ == "__main__":
    generate()
