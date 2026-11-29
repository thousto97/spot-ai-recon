"""
Integration tests for the Phase 1 REST API.

Uses FastAPI TestClient — no real server or network required.
"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

# Import all models to register them with SQLModel.metadata before create_all
from backend.models import (  # noqa: F401
    IngestionSummary,
    Match,
    ReconciliationException,
    ReconciliationRun,
    Transaction,
)
from backend.api.main import app
from backend.config import settings
from backend.db import get_session
from backend.seed.generate_seed_data import generate


@pytest.fixture(scope="module")
def test_client():
    """
    Set up a test client with:
    - a temp-file SQLite database (avoids in-memory multi-connection issues)
    - seed data loaded into a temp directory
    - reconciliation run triggered before tests
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        generate(output_dir=tmpdir)

        original_data_dir = settings.data_dir
        settings.data_dir = tmpdir

        # Use a temp-file SQLite so all connections see the same tables
        db_path = os.path.join(tmpdir, "test_spot.db")
        test_engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        SQLModel.metadata.create_all(test_engine)

        def override_session():
            with Session(test_engine) as session:
                yield session

        app.dependency_overrides[get_session] = override_session

        with TestClient(app, raise_server_exceptions=True) as client:
            resp = client.post("/api/v1/runs", params={"period": "2026-11"})
            assert resp.status_code == 201, f"Run creation failed: {resp.text}"
            yield client

        app.dependency_overrides.clear()
        settings.data_dir = original_data_dir
        # Dispose engine to release file lock before TemporaryDirectory cleanup
        test_engine.dispose()


def test_health_endpoint(test_client) -> None:
    r = test_client.get("/health")
    assert r.status_code == 200
    assert r.json()["product"] == "Spot"


def test_latest_run_returns_complete_status(test_client) -> None:
    r = test_client.get("/api/v1/runs/latest")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "COMPLETE"
    assert data["period"] == "2026-11"


def test_run_summary_has_correct_schema(test_client) -> None:
    r = test_client.get("/api/v1/runs/latest")
    data = r.json()
    for field in ("id", "period", "status", "total_transactions", "matched_count",
                  "unresolved_count", "reconciliation_pct", "created_at"):
        assert field in data, f"Missing field: {field}"


def test_total_transactions_in_expected_range(test_client) -> None:
    r = test_client.get("/api/v1/runs/latest")
    total = r.json()["total_transactions"]
    assert 2000 <= total <= 5000, f"Unexpected total: {total}"


def test_exceptions_endpoint_returns_list(test_client) -> None:
    r = test_client.get("/api/v1/exceptions")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    assert len(r.json()) > 0


def test_exceptions_have_expected_fields(test_client) -> None:
    r = test_client.get("/api/v1/exceptions")
    exc = r.json()[0]
    for field in ("id", "run_id", "preliminary_type", "status", "materiality",
                  "total_exposure", "created_at"):
        assert field in exc, f"Missing field: {field}"


def test_exception_detail_includes_transactions(test_client) -> None:
    r = test_client.get("/api/v1/exceptions")
    exc_id = r.json()[0]["id"]

    r2 = test_client.get(f"/api/v1/exceptions/{exc_id}")
    assert r2.status_code == 200
    detail = r2.json()
    assert "transactions" in detail
    assert len(detail["transactions"]) >= 1


def test_data_sources_endpoint_returns_four_sources(test_client) -> None:
    r = test_client.get("/api/v1/data/sources")
    assert r.status_code == 200
    sources = r.json()
    source_names = {s["source"] for s in sources}
    assert source_names == {"GL", "BANK", "AP", "PROCESSOR"}


def test_data_sources_have_nonzero_valid_rows(test_client) -> None:
    r = test_client.get("/api/v1/data/sources")
    for src in r.json():
        assert src["valid_rows"] > 0, f"Source {src['source']} has 0 valid rows"


def test_unresolved_count_matches_exceptions_list(test_client) -> None:
    run = test_client.get("/api/v1/runs/latest").json()
    exc_list = test_client.get("/api/v1/exceptions").json()
    assert run["unresolved_count"] == len(exc_list)


def test_missing_run_returns_404(test_client) -> None:
    r = test_client.get("/api/v1/runs/nonexistent-run-id")
    assert r.status_code == 404


def test_missing_exception_returns_404(test_client) -> None:
    r = test_client.get("/api/v1/exceptions/nonexistent-exc-id")
    assert r.status_code == 404
