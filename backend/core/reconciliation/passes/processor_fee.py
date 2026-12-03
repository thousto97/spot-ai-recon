"""
Processor-fee / net-settlement matching pass — Phase 2.

Identifies the classic gross-vs-net settlement pattern:
  - GL records gross amount (revenue)
  - Processor settlement records gross, fee, and net
  - Bank receives net (gross minus fee)

Match condition:
  gross_gl ≈ gross_processor  AND  net_processor ≈ bank_amount

Both the GL and bank transaction are consumed as MATCHED (they represent the
same economic event). The processor settlement record is included in the match.

The exception classification PROCESSOR_FEE is raised for the case where
this pattern exists but cannot be fully resolved by matching alone — however,
in the seed data scenario the GL and bank are matched together via the
processor record, and the exception arises because the GL↔Bank exact match
fails (different amounts). We therefore:
  1. Match the GL+Bank+Processor together as a PROCESSOR_FEE match
  2. No unresolved exception is created — the relationship is fully explained

The processor settlement itself is consumed but would not ordinarily form
an exception — it is supporting evidence.

Safeguard: only trigger when:
  - reference matches across GL, Processor, Bank
  - |gross_gl - gross_processor| < $0.01
  - |net_processor - bank_amount| < $0.01
  - Processor fee is non-trivial (> 0% of gross)
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.config import settings
from backend.core.reconciliation.result import ReconciliationResult, make_match_id
from backend.models.enums import MatchType, SourceSystem
from backend.models.match import Match
from backend.models.transaction import Transaction

_PRECISION = Decimal("0.01")


def run_processor_fee(
    transactions: list[Transaction],
    run_id: str,
    used: set[str],
    result: ReconciliationResult,
) -> None:
    """
    Processor-fee matching pass.

    Looks for the pattern: GL(gross) ↔ Processor(gross/fee/net) ↔ Bank(net).

    Mutates `used` and `result` in place.
    """
    gl_txns = [t for t in transactions if t.source == SourceSystem.GL and t.id not in used]
    bank_txns = [t for t in transactions if t.source == SourceSystem.BANK and t.id not in used]
    proc_txns = [t for t in transactions if t.source == SourceSystem.PROCESSOR and t.id not in used]

    # Index processor settlements by reference
    proc_by_ref: dict[str, list[Transaction]] = {}
    for t in proc_txns:
        if t.reference:
            proc_by_ref.setdefault(t.reference, []).append(t)

    # Index bank by reference
    bank_by_ref: dict[str, list[Transaction]] = {}
    for t in bank_txns:
        if t.reference:
            bank_by_ref.setdefault(t.reference, []).append(t)

    for gl in gl_txns:
        if gl.id in used or not gl.reference:
            continue
        gl_gross = abs(gl.amount)

        processors = proc_by_ref.get(gl.reference, [])
        for proc in processors:
            if proc.id in used:
                continue

            # Read gross and net from raw_payload (the original CSV row)
            try:
                import json as _json
                raw = _json.loads(proc.raw_payload)
                proc_gross = Decimal(str(raw.get("gross_amount", proc.amount))).quantize(_PRECISION)
                proc_net = Decimal(str(raw.get("net_amount", proc.amount))).quantize(_PRECISION)
                proc_fee = proc_gross - proc_net
            except Exception:
                continue

            # GL should record gross; verify
            if abs(gl_gross - proc_gross) > _PRECISION:
                continue

            # Fee must be positive and non-trivial
            if proc_fee <= Decimal("0"):
                continue

            # Find the matching bank entry that received the net
            banks = bank_by_ref.get(gl.reference, [])
            for bank in banks:
                if bank.id in used:
                    continue
                bank_net = abs(bank.amount)
                if abs(bank_net - proc_net) > _PRECISION:
                    continue

                # Match found: GL + Bank + Processor
                fee_pct = round(float(proc_fee / proc_gross) * 100, 4)
                match = Match(
                    id=make_match_id([gl.id, bank.id, proc.id]),
                    run_id=run_id,
                    match_type=MatchType.PROCESSOR_FEE,
                    confidence=0.98,
                    transaction_ids=json.dumps([gl.id, bank.id, proc.id]),
                    variance=proc_fee,  # fee = the variance between GL and bank
                )
                result.matches.append(match)
                used.update([gl.id, bank.id, proc.id])
                result.matched_ids.update([gl.id, bank.id, proc.id])
                break

            if gl.id in used:
                break
