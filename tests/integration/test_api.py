"""
Integration tests for the Phase 2 REST API.

Uses FastAPI TestClient — no real server or network required.
Covers Phase 1 endpoints (preserved) and new Phase 2 endpoints:
  - GET /exceptions with filtering/sorting
  - GET /exceptions/{id}/evidence
  - GET /analytics/exceptions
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


def test_exception_detail_has_phase2_fields(test_client) -> None:
    """Phase 2: exception detail should include related_transaction_ids and deterministic_facts."""
    r = test_client.get("/api/v1/exceptions")
    exc_id = r.json()[0]["id"]
    r2 = test_client.get(f"/api/v1/exceptions/{exc_id}")
    detail = r2.json()
    assert "related_transaction_ids" in detail
    assert "deterministic_facts" in detail
    assert "related_transactions" in detail
    assert isinstance(detail["related_transaction_ids"], list)
    assert isinstance(detail["deterministic_facts"], dict)


def test_exception_detail_preliminary_type_is_not_unclassified_for_all(test_client) -> None:
    """Phase 2: at least some exceptions should have non-UNCLASSIFIED types."""
    r = test_client.get("/api/v1/exceptions")
    types = {e["preliminary_type"] for e in r.json()}
    non_unclassified = types - {"UNCLASSIFIED"}
    assert len(non_unclassified) > 0, "Phase 2 should classify some exceptions beyond UNCLASSIFIED"


def test_exceptions_filter_by_type(test_client) -> None:
    """Filtering by exception type should return only that type."""
    # Get all exceptions to find which types exist
    all_exc = test_client.get("/api/v1/exceptions").json()
    types_present = {e["preliminary_type"] for e in all_exc} - {"UNCLASSIFIED"}
    if not types_present:
        return  # Skip if no classified types

    test_type = next(iter(types_present))
    r = test_client.get(f"/api/v1/exceptions?type={test_type}")
    assert r.status_code == 200
    for exc in r.json():
        assert exc["preliminary_type"] == test_type


def test_exceptions_filter_by_materiality(test_client) -> None:
    """Filtering by materiality should return only that materiality."""
    r = test_client.get("/api/v1/exceptions?materiality=HIGH")
    assert r.status_code == 200
    for exc in r.json():
        assert exc["materiality"] == "HIGH"


def test_exceptions_sort_exposure_desc(test_client) -> None:
    """sort=exposure_desc should return exceptions ordered high→low by exposure."""
    r = test_client.get("/api/v1/exceptions?sort=exposure_desc")
    assert r.status_code == 200
    items = r.json()
    if len(items) >= 2:
        for i in range(len(items) - 1):
            assert float(items[i]["total_exposure"]) >= float(items[i + 1]["total_exposure"]), (
                "Items not sorted exposure_desc"
            )


def test_exceptions_filter_by_min_exposure(test_client) -> None:
    """min_exposure filter should exclude low-value exceptions."""
    r = test_client.get("/api/v1/exceptions?min_exposure=10000")
    assert r.status_code == 200
    for exc in r.json():
        assert float(exc["total_exposure"]) >= 10000.0


def test_evidence_endpoint_returns_bundle(test_client) -> None:
    """GET /exceptions/{id}/evidence should return a structured evidence bundle."""
    all_exc = test_client.get("/api/v1/exceptions").json()
    exc_id = all_exc[0]["id"]

    r = test_client.get(f"/api/v1/exceptions/{exc_id}/evidence")
    assert r.status_code == 200
    bundle = r.json()

    for field in ("exception_id", "exception_type", "materiality", "total_exposure",
                  "primary_transactions", "related_transactions", "source_systems",
                  "references", "classification_method", "deterministic_facts",
                  "arithmetic_facts"):
        assert field in bundle, f"Missing field in evidence bundle: {field}"


def test_evidence_endpoint_missing_exception_returns_404(test_client) -> None:
    r = test_client.get("/api/v1/exceptions/nonexistent/evidence")
    assert r.status_code == 404


def test_analytics_endpoint_returns_summary(test_client) -> None:
    """GET /analytics/exceptions should return breakdown by type and materiality."""
    r = test_client.get("/api/v1/analytics/exceptions")
    assert r.status_code == 200
    data = r.json()
    for field in ("run_id", "period", "total_exceptions", "total_exposure",
                  "high_materiality_count", "by_type", "by_materiality"):
        assert field in data, f"Missing field in analytics: {field}"
    assert isinstance(data["by_type"], list)
    assert isinstance(data["by_materiality"], dict)
    assert data["total_exceptions"] > 0


def test_analytics_by_type_covers_classified_scenarios(test_client) -> None:
    """Phase 2 analytics should include classified exception types."""
    r = test_client.get("/api/v1/analytics/exceptions")
    type_names = {item["exception_type"] for item in r.json()["by_type"]}
    # At least some classified types should appear
    classified_types = {"PROCESSOR_FEE", "DUPLICATE", "MISSING_GL", "TIMING_DIFFERENCE", "AMBIGUOUS"}
    assert len(type_names & classified_types) > 0, (
        f"No classified exception types in analytics. Got: {type_names}"
    )


def test_analytics_total_matches_exception_list(test_client) -> None:
    """analytics total_exceptions should match the exception list length."""
    analytics = test_client.get("/api/v1/analytics/exceptions").json()
    all_exc = test_client.get("/api/v1/exceptions").json()
    assert analytics["total_exceptions"] == len(all_exc)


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
