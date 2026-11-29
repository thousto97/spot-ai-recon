"""
Reconciliation service — coordinates ingestion, reconciliation engine,
and persistence for a single run.

This module contains the I/O that the reconciliation engine itself
deliberately excludes.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime

from sqlmodel import Session, select

from backend.config import settings
from backend.core.ingestion import APIngester, BankIngester, GLIngester, ProcessorIngester
from backend.core.reconciliation import reconcile
from backend.models import (
    IngestionSummary,
    Match,
    ReconciliationException,
    ReconciliationRun,
    RunStatus,
    SourceSystem,
    Transaction,
)


SOURCE_FILES = {
    SourceSystem.GL: "gl.csv",
    SourceSystem.BANK: "bank.csv",
    SourceSystem.AP: "ap.csv",
    SourceSystem.PROCESSOR: "processor.csv",
}

INGESTERS = {
    SourceSystem.GL: GLIngester(),
    SourceSystem.BANK: BankIngester(),
    SourceSystem.AP: APIngester(),
    SourceSystem.PROCESSOR: ProcessorIngester(),
}


def get_or_create_run(session: Session, period: str) -> ReconciliationRun:
    """Return the existing run for a period or create a new one."""
    existing = session.exec(
        select(ReconciliationRun).where(ReconciliationRun.period == period)
    ).first()
    if existing:
        return existing
    run = ReconciliationRun(
        id=str(uuid.uuid4()),
        period=period,
        status=RunStatus.RUNNING,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def run_full_pipeline(session: Session, period: str = "2026-11") -> ReconciliationRun:
    """
    Execute the full Phase 1 pipeline:
      1. Create / fetch reconciliation run
      2. Ingest all four source CSVs
      3. Run exact-match reconciliation
      4. Persist results
      5. Update run summary stats

    Returns the completed ReconciliationRun.
    """
    run = get_or_create_run(session, period)
    if run.status == RunStatus.COMPLETE:
        return run  # idempotent — don't re-run a completed run

    # ------------------------------------------------------------------
    # Step 1: Ingest all sources
    # ------------------------------------------------------------------
    all_transactions: list[Transaction] = []

    for source, filename in SOURCE_FILES.items():
        filepath = os.path.join(settings.data_dir, filename)
        if not os.path.exists(filepath):
            continue

        ingester = INGESTERS[source]
        result = ingester.load(filepath, run.id)

        # Persist transactions (skip duplicates by id)
        for txn in result.transactions:
            existing = session.get(Transaction, txn.id)
            if existing is None:
                session.add(txn)
        session.commit()

        all_transactions.extend(result.transactions)

        # Persist ingestion summary
        summary = IngestionSummary(
            id=str(uuid.uuid4()),
            run_id=run.id,
            source=source,
            filename=filename,
            total_rows=result.total_rows,
            valid_rows=result.valid_rows,
            rejected_rows=len(result.rejected_rows),
        )
        session.add(summary)

    session.commit()

    # ------------------------------------------------------------------
    # Step 2: Run reconciliation engine (pure, no I/O)
    # ------------------------------------------------------------------
    recon_result = reconcile(all_transactions, run.id)

    # ------------------------------------------------------------------
    # Step 3: Persist matches
    # ------------------------------------------------------------------
    for match in recon_result.matches:
        existing = session.get(Match, match.id)
        if existing is None:
            session.add(match)

    # ------------------------------------------------------------------
    # Step 4: Persist exceptions
    # ------------------------------------------------------------------
    for exc in recon_result.exceptions:
        existing = session.get(ReconciliationException, exc.id)
        if existing is None:
            session.add(exc)

    # ------------------------------------------------------------------
    # Step 5: Update run summary
    # ------------------------------------------------------------------
    run.total_transactions = len(all_transactions)
    run.matched_count = recon_result.matched_count
    run.unresolved_count = recon_result.unresolved_count
    run.status = RunStatus.COMPLETE
    run.completed_at = datetime.utcnow()
    session.add(run)
    session.commit()
    session.refresh(run)

    return run
