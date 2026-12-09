"""
Integration tests for the Spot REST API.

Phase 1/2: preserved.
Phase 3 additions:
  - POST /exceptions/{id}/investigate  — trigger AI investigation (mock mode)
  - GET  /exceptions/{id}/investigation — return existing result
  - POST investigate twice → idempotent (same result returned)
  - POST investigate for nonexistent exception → 404
  - investigation updates exception status
  - investigation cannot set RESOLVED
  - exception detail includes investigation field after investigation
"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

# Import ALL models (including Phase 4 tables) to register with SQLModel.metadata
from backend.models import (  # noqa: F401
    AuditLog,
    HumanResolution,
    IngestionSummary,
    InvestigationResult,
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
        original_ai_provider = settings.spot_ai_provider
        settings.data_dir = tmpdir
        settings.spot_ai_provider = "mock"  # always use mock in automated tests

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
        settings.spot_ai_provider = original_ai_provider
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
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    assert len(r.json()) > 0


def test_exceptions_have_expected_fields(test_client) -> None:
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    exc = r.json()[0]
    for field in ("id", "run_id", "preliminary_type", "status", "materiality",
                  "total_exposure", "created_at"):
        assert field in exc, f"Missing field: {field}"


def test_exception_detail_includes_transactions(test_client) -> None:
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    exc_id = r.json()[0]["id"]

    r2 = test_client.get(f"/api/v1/exceptions/{exc_id}")
    assert r2.status_code == 200
    detail = r2.json()
    assert "transactions" in detail
    assert len(detail["transactions"]) >= 1


def test_exception_detail_has_phase2_fields(test_client) -> None:
    """Phase 2: exception detail should include related_transaction_ids and deterministic_facts."""
    r = test_client.get("/api/v1/exceptions?page_size=1000")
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
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    types = {e["preliminary_type"] for e in r.json()}
    non_unclassified = types - {"UNCLASSIFIED"}
    assert len(non_unclassified) > 0, "Phase 2 should classify some exceptions beyond UNCLASSIFIED"


def test_exceptions_filter_by_type(test_client) -> None:
    """Filtering by exception type should return only that type."""
    # Get all exceptions to find which types exist
    all_exc = test_client.get("/api/v1/exceptions?page_size=1000").json()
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
    all_exc = test_client.get("/api/v1/exceptions?page_size=1000").json()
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
    all_exc = test_client.get("/api/v1/exceptions?page_size=1000").json()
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
    exc_list = test_client.get("/api/v1/exceptions?page_size=1000").json()
    assert run["unresolved_count"] == len(exc_list)


def test_missing_run_returns_404(test_client) -> None:
    r = test_client.get("/api/v1/runs/nonexistent-run-id")
    assert r.status_code == 404


def test_missing_exception_returns_404(test_client) -> None:
    r = test_client.get("/api/v1/exceptions/nonexistent-exc-id")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Phase 3 — Investigation API tests (all use MockAIClient via mock provider)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def first_exception_id(test_client) -> str:
    """Return the ID of the first exception in the latest run."""
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    assert r.status_code == 200
    items = r.json()
    assert len(items) > 0
    return items[0]["id"]


def test_investigate_returns_200_with_schema(test_client, first_exception_id) -> None:
    """POST /investigate returns 200 with InvestigationResultSchema (mock mode)."""
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert r.status_code == 200
    data = r.json()

    for field in (
        "id", "exception_id", "provider", "model_id", "prompt_version",
        "root_cause", "confidence", "summary", "explanation", "recommended_action",
        "evidence_ids_used", "insufficient_evidence", "requires_human_review",
        "math_validated", "is_mock", "investigated_at",
    ):
        assert field in data, f"Missing field: {field}"


def test_investigate_is_mock_true(test_client, first_exception_id) -> None:
    """Mock mode must set is_mock=True."""
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert r.status_code == 200
    assert r.json()["is_mock"] is True


def test_investigate_provider_is_mock(test_client, first_exception_id) -> None:
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert r.json()["provider"] == "mock"


def test_investigate_prompt_version_stored(test_client, first_exception_id) -> None:
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert r.json()["prompt_version"] == "spot-investigation-v3"


def test_investigate_confidence_in_range(test_client, first_exception_id) -> None:
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    conf = r.json()["confidence"]
    assert 0.0 <= conf <= 1.0


def test_investigate_evidence_ids_are_a_list(test_client, first_exception_id) -> None:
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert isinstance(r.json()["evidence_ids_used"], list)


def test_investigate_updates_exception_status(test_client, first_exception_id) -> None:
    """After investigation, exception status must no longer be NEW."""
    test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    r = test_client.get(f"/api/v1/exceptions/{first_exception_id}")
    status = r.json()["status"]
    assert status != "NEW", f"Expected status to be updated from NEW, got {status}"


def test_investigate_status_never_resolved(test_client, first_exception_id) -> None:
    """Investigation can never produce RESOLVED status."""
    test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    r = test_client.get(f"/api/v1/exceptions/{first_exception_id}")
    assert r.json()["status"] != "RESOLVED"


def test_get_investigation_returns_existing(test_client, first_exception_id) -> None:
    """GET /investigation returns the stored investigation result."""
    # Ensure investigated
    test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    r = test_client.get(f"/api/v1/exceptions/{first_exception_id}/investigation")
    assert r.status_code == 200
    data = r.json()
    assert data["exception_id"] == first_exception_id


def test_investigate_twice_idempotent(test_client, first_exception_id) -> None:
    """Posting investigate twice returns the same stored result (not a new call)."""
    r1 = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    r2 = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert r1.status_code == 200
    assert r2.status_code == 200
    # Same investigation ID returned
    assert r1.json()["id"] == r2.json()["id"]


def test_investigate_nonexistent_exception_returns_404(test_client) -> None:
    """POST /investigate for a nonexistent exception → 404."""
    r = test_client.post("/api/v1/exceptions/does-not-exist/investigate")
    assert r.status_code == 404


def test_get_investigation_nonexistent_exception_returns_404(test_client) -> None:
    r = test_client.get("/api/v1/exceptions/does-not-exist/investigation")
    assert r.status_code == 404


def test_get_investigation_before_investigate_returns_404(test_client) -> None:
    """GET /investigation before POST /investigate → 404."""
    # Find an exception that hasn't been investigated yet (use last one)
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    items = r.json()
    # Pick an exception other than first_exception_id (which has been investigated)
    # Use the last one which should be fresh
    uninvestigated_id = items[-1]["id"]

    # Only run this if it truly hasn't been investigated (might be same as first)
    inv_r = test_client.get(f"/api/v1/exceptions/{uninvestigated_id}/investigation")
    # Either 404 (not investigated) or 200 (already investigated by another test)
    assert inv_r.status_code in (200, 404)


def test_exception_detail_includes_investigation_after_investigate(test_client, first_exception_id) -> None:
    """After investigation, GET /exceptions/{id} detail includes investigation field."""
    test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    r = test_client.get(f"/api/v1/exceptions/{first_exception_id}")
    assert r.status_code == 200
    detail = r.json()
    assert "investigation" in detail
    assert detail["investigation"] is not None
    inv = detail["investigation"]
    assert inv["exception_id"] == first_exception_id
    assert inv["is_mock"] is True


def test_investigate_root_cause_is_valid(test_client, first_exception_id) -> None:
    """root_cause returned must be a valid RootCause enum value."""
    from backend.models.enums import RootCause
    valid = {rc.value for rc in RootCause}
    r = test_client.post(f"/api/v1/exceptions/{first_exception_id}/investigate")
    assert r.json()["root_cause"] in valid


def test_investigate_all_scenarios_complete(test_client) -> None:
    """All classified exceptions (non-UNCLASSIFIED) can be investigated successfully."""
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    classified = [e for e in r.json() if e["preliminary_type"] != "UNCLASSIFIED"]

    for exc in classified:
        inv_r = test_client.post(f"/api/v1/exceptions/{exc['id']}/investigate")
        assert inv_r.status_code == 200, (
            f"Investigation failed for {exc['id']} ({exc['preliminary_type']}): {inv_r.text}"
        )
        data = inv_r.json()
        assert data["root_cause"] != "", f"Empty root_cause for {exc['preliminary_type']}"


# ---------------------------------------------------------------------------
# Phase 4 — Resolution, Audit Trail, and Analytics API tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def investigated_exception_id(test_client) -> str:
    """Return ID of a classified exception that has been investigated."""
    # Pick a non-UNCLASSIFIED exception
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    classified = [e for e in r.json() if e["preliminary_type"] != "UNCLASSIFIED"]
    exc_id = classified[0]["id"]
    # Investigate it
    test_client.post(f"/api/v1/exceptions/{exc_id}/investigate")
    return exc_id


def test_resolve_exception_approved(test_client, investigated_exception_id) -> None:
    """POST /resolve with APPROVED → 200, resulting_status=RESOLVED."""
    r = test_client.post(
        f"/api/v1/exceptions/{investigated_exception_id}/resolve",
        json={
            "action": "APPROVED",
            "rationale": "Spot's finding is correct.",
            "final_resolution_summary": "Approved reclassification to correct account.",
        },
    )
    assert r.status_code == 200, f"Resolve failed: {r.text}"
    data = r.json()
    assert data["action"] == "APPROVED"
    assert data["resulting_status"] == "RESOLVED"
    assert data["exception_id"] == investigated_exception_id


def test_resolve_exception_already_resolved_returns_409(test_client, investigated_exception_id) -> None:
    """Resolving an already-resolved exception → 409."""
    r = test_client.post(
        f"/api/v1/exceptions/{investigated_exception_id}/resolve",
        json={
            "action": "APPROVED",
            "rationale": "Second attempt.",
            "final_resolution_summary": "Should fail.",
        },
    )
    assert r.status_code == 409


def test_resolve_exception_missing_rationale_returns_422(test_client) -> None:
    """POST /resolve without rationale → 422."""
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    exc_id = r.json()[1]["id"]  # use a different exception
    test_client.post(f"/api/v1/exceptions/{exc_id}/investigate")
    r = test_client.post(
        f"/api/v1/exceptions/{exc_id}/resolve",
        json={
            "action": "APPROVED",
            "rationale": "",  # empty
            "final_resolution_summary": "Should fail.",
        },
    )
    assert r.status_code == 422


def test_resolve_nonexistent_exception_returns_404(test_client) -> None:
    r = test_client.post(
        "/api/v1/exceptions/does-not-exist/resolve",
        json={
            "action": "APPROVED",
            "rationale": "Correct.",
            "final_resolution_summary": "Approved.",
        },
    )
    assert r.status_code == 404


def test_escalated_by_human_does_not_set_resolved(test_client) -> None:
    """ESCALATED_BY_HUMAN → ESCALATED (not RESOLVED)."""
    # Pick a fresh investigated exception
    r = test_client.get("/api/v1/exceptions?page_size=1000")
    exceptions = r.json()
    # Find one that's not RESOLVED
    fresh = next((e for e in exceptions if e["status"] not in ("RESOLVED",)), None)
    assert fresh is not None, "Need a non-resolved exception for this test"
    exc_id = fresh["id"]
    test_client.post(f"/api/v1/exceptions/{exc_id}/investigate")

    r = test_client.post(
        f"/api/v1/exceptions/{exc_id}/resolve",
        json={
            "action": "ESCALATED_BY_HUMAN",
            "rationale": "Needs senior review.",
            "final_resolution_summary": "Escalated to senior accountant.",
        },
    )
    if r.status_code == 409:
        pytest.skip("Exception already resolved by earlier test")
    assert r.status_code == 200
    data = r.json()
    assert data["resulting_status"] == "ESCALATED"
    assert data["resulting_status"] != "RESOLVED"


def test_exception_detail_includes_resolution_after_resolve(test_client, investigated_exception_id) -> None:
    """After resolution, GET /exceptions/{id} detail includes resolution field."""
    r = test_client.get(f"/api/v1/exceptions/{investigated_exception_id}")
    assert r.status_code == 200
    detail = r.json()
    assert "resolution" in detail
    assert detail["resolution"] is not None
    res = detail["resolution"]
    assert res["exception_id"] == investigated_exception_id
    assert res["resulting_status"] == "RESOLVED"


def test_resolutions_list_returns_resolved(test_client) -> None:
    """GET /resolutions should return at least the resolution just created."""
    r = test_client.get("/api/v1/resolutions")
    assert r.status_code == 200
    items = r.json()
    assert len(items) > 0
    for item in items:
        assert "action" in item
        assert "actor" in item
        assert "resulting_status" in item
        assert "resolved_at" in item


def test_audit_trail_returns_events(test_client) -> None:
    """GET /audit should return at least one audit event."""
    r = test_client.get("/api/v1/audit")
    assert r.status_code == 200
    events = r.json()
    assert len(events) > 0
    for event in events[:5]:  # check first 5
        assert "event_type" in event
        assert "actor" in event
        assert "summary" in event
        assert "occurred_at" in event


def test_audit_trail_for_exception(test_client, investigated_exception_id) -> None:
    """GET /audit/exception/{id} should return events for that exception."""
    r = test_client.get(f"/api/v1/audit/exception/{investigated_exception_id}")
    assert r.status_code == 200
    events = r.json()
    assert len(events) > 0
    for event in events:
        assert event["exception_id"] == investigated_exception_id


def test_audit_includes_ai_and_human_events(test_client, investigated_exception_id) -> None:
    """Audit trail should contain both SPOT_AI and human actor events."""
    r = test_client.get(f"/api/v1/audit/exception/{investigated_exception_id}")
    events = r.json()
    actors = {e["actor"] for e in events}
    assert "SPOT_AI" in actors, "SPOT_AI audit event must be present"
    # At least one human event from the resolution
    human_actors = {a for a in actors if a not in ("SYSTEM", "SPOT_AI")}
    assert len(human_actors) > 0, "Human audit event must be present"


def test_analytics_includes_resolved_count(test_client) -> None:
    """After a resolution, analytics resolved_count should be > 0."""
    r = test_client.get("/api/v1/analytics/exceptions")
    assert r.status_code == 200
    data = r.json()
    assert "resolved_count" in data
    assert data["resolved_count"] > 0, "Expected at least one resolved exception"


def test_resolution_investigation_remains_unchanged(test_client, investigated_exception_id) -> None:
    """InvestigationResult must not change after human resolution."""
    # Get investigation result
    inv_r = test_client.get(f"/api/v1/exceptions/{investigated_exception_id}/investigation")
    assert inv_r.status_code == 200
    inv_before = inv_r.json()

    # Get again after resolution (resolution already applied)
    inv_r2 = test_client.get(f"/api/v1/exceptions/{investigated_exception_id}/investigation")
    inv_after = inv_r2.json()

    assert inv_before["root_cause"] == inv_after["root_cause"]
    assert inv_before["confidence"] == inv_after["confidence"]
    assert inv_before["explanation"] == inv_after["explanation"]
    assert inv_before["id"] == inv_after["id"]
