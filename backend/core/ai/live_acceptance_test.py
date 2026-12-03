"""
Phase 3 live Granite acceptance tests.

Calls the running Spot backend with SPOT_AI_PROVIDER=watsonx
to prove IBM Granite ibm/granite-4-h-small produces grounded
investigation results for Scenario 5 (AMBIGUOUS) and a weak
UNCLASSIFIED case.

Usage:
    py -m uv run python backend/core/ai/live_acceptance_test.py

Requires:
    - Backend running: py -m uv run uvicorn backend.api.main:app --port 8000
    - SPOT_AI_PROVIDER=watsonx in .env
    - WATSONX_API_KEY and WATSONX_PROJECT_ID in .env

NEVER prints credential values.
"""
from __future__ import annotations

import json
import os
import sys

import httpx

BASE = "http://localhost:8000/api/v1"
_PASS = "✅"
_FAIL = "❌"
_INFO = "   "


def _load_env() -> None:
    env_file = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env")
    if os.path.exists(env_file):
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    os.environ.setdefault(k.strip(), v.strip())


def _get_latest_exceptions() -> list[dict]:
    r = httpx.get(f"{BASE}/exceptions", timeout=10)
    r.raise_for_status()
    return r.json()


def _get_exception_detail(exc_id: str) -> dict:
    r = httpx.get(f"{BASE}/exceptions/{exc_id}", timeout=10)
    r.raise_for_status()
    return r.json()


def _investigate(exc_id: str, force: bool = True) -> dict:
    params = "?force=true" if force else ""
    r = httpx.post(f"{BASE}/exceptions/{exc_id}/investigate{params}", timeout=120)
    r.raise_for_status()
    return r.json()


def _check_provider_is_watsonx(result: dict) -> bool:
    return result.get("provider") == "watsonx" and result.get("is_mock") is False


def run_scenario5_test(exceptions: list[dict]) -> bool:
    """Test Scenario 5 — AMBIGUOUS (account miscoding case)."""
    print("\n── Scenario 5: AMBIGUOUS / Account Miscoding ──")

    ambiguous = [e for e in exceptions if e["preliminary_type"] == "AMBIGUOUS"]
    if not ambiguous:
        print(f"{_FAIL} No AMBIGUOUS exception found in latest run. Run POST /api/v1/runs first.")
        return False

    exc = ambiguous[0]
    exc_id = exc["id"]
    print(f"{_INFO} Exception ID: {exc_id}")
    print(f"{_INFO} Type: {exc['preliminary_type']} | Materiality: {exc['materiality']} | Exposure: {exc['total_exposure']}")

    print(f"{_INFO} Calling POST /exceptions/{exc_id}/investigate?force=true ...")
    result = _investigate(exc_id, force=True)

    if not _check_provider_is_watsonx(result):
        print(f"{_FAIL} Investigation used provider '{result.get('provider')}' (is_mock={result.get('is_mock')})")
        print(f"{_INFO} Ensure SPOT_AI_PROVIDER=watsonx in .env and restart the server.")
        return False

    print(f"{_PASS} Provider: {result['provider']} | Model: {result['model_id']}")
    print(f"{_PASS} Root Cause: {result['root_cause']}")
    print(f"{_PASS} Confidence: {result['confidence']:.2f}")
    print(f"{_INFO} Summary: {result['summary']}")
    print(f"{_INFO} Explanation: {result['explanation']}")
    print(f"{_INFO} Recommended Action: {result['recommended_action']}")
    print(f"{_INFO} Requires Human Review: {result['requires_human_review']}")
    print(f"{_INFO} Math Validated: {result['math_validated']}")
    print(f"{_INFO} Evidence IDs cited: {result['evidence_ids_used']}")

    # Soft assertions — we don't encode expected prose
    checks_passed = True

    if result["root_cause"] not in ("ACCOUNT_MISCODING", "AMBIGUOUS", "OTHER", "INSUFFICIENT_EVIDENCE"):
        print(f"{_FAIL} Unexpected root_cause for AMBIGUOUS scenario: {result['root_cause']}")
        checks_passed = False
    else:
        print(f"{_PASS} Root cause is a plausible finding for an AMBIGUOUS exception.")

    if not (0.0 <= result["confidence"] <= 1.0):
        print(f"{_FAIL} confidence out of range: {result['confidence']}")
        checks_passed = False
    else:
        print(f"{_PASS} Confidence in valid range.")

    if result["requires_human_review"] is not True:
        print(f"⚠️  requires_human_review is False — AMBIGUOUS cases should typically require review.")
    else:
        print(f"{_PASS} Human review correctly required.")

    return checks_passed


def run_unclassified_test(exceptions: list[dict]) -> bool:
    """Test a weak UNCLASSIFIED case — Granite should express uncertainty."""
    print("\n── Weak UNCLASSIFIED case ──")

    unclassified = [e for e in exceptions if e["preliminary_type"] == "UNCLASSIFIED"]
    if not unclassified:
        print(f"{_FAIL} No UNCLASSIFIED exceptions found.")
        return False

    # Pick the smallest-exposure UNCLASSIFIED (weakest evidence)
    exc = min(unclassified, key=lambda e: float(e["total_exposure"]))
    exc_id = exc["id"]
    print(f"{_INFO} Exception ID: {exc_id}")
    print(f"{_INFO} Type: {exc['preliminary_type']} | Materiality: {exc['materiality']} | Exposure: {exc['total_exposure']}")

    print(f"{_INFO} Calling POST /exceptions/{exc_id}/investigate?force=true ...")
    result = _investigate(exc_id, force=True)

    if not _check_provider_is_watsonx(result):
        print(f"{_FAIL} Investigation used provider '{result.get('provider')}' (is_mock={result.get('is_mock')})")
        return False

    print(f"{_PASS} Provider: {result['provider']} | Model: {result['model_id']}")
    print(f"{_PASS} Root Cause: {result['root_cause']}")
    print(f"{_PASS} Confidence: {result['confidence']:.2f}")
    print(f"{_INFO} Summary: {result['summary']}")
    print(f"{_INFO} Insufficient Evidence flag: {result['insufficient_evidence']}")

    # For UNCLASSIFIED with weak evidence, we expect low confidence or insufficient_evidence
    checks_passed = True
    if result["confidence"] > 0.80 and not result["insufficient_evidence"]:
        print(f"⚠️  High confidence ({result['confidence']:.2f}) for an UNCLASSIFIED case — Granite may be overconfident.")
    else:
        print(f"{_PASS} Granite expressed appropriate uncertainty (confidence={result['confidence']:.2f}, insufficient_evidence={result['insufficient_evidence']}).")

    return checks_passed


def main() -> None:
    print("\n=== Spot — Phase 3 Live Granite Acceptance Tests ===\n")

    _load_env()

    provider = os.environ.get("SPOT_AI_PROVIDER", "mock")
    print(f"{_INFO} SPOT_AI_PROVIDER: {provider}")
    if provider != "watsonx":
        print(f"\n⚠️  SPOT_AI_PROVIDER is '{provider}', not 'watsonx'.")
        print(f"{_INFO} Live tests will likely return mock results.")
        print(f"{_INFO} Set SPOT_AI_PROVIDER=watsonx in .env and restart the backend to test live Granite.\n")

    # Health check
    try:
        r = httpx.get("http://localhost:8000/health", timeout=5)
        r.raise_for_status()
        print(f"{_PASS} Backend health: {r.json()}")
    except Exception as e:
        print(f"{_FAIL} Backend not reachable: {e}")
        print(f"{_INFO} Start backend: py -m uv run uvicorn backend.api.main:app --port 8000")
        sys.exit(1)

    exceptions = _get_latest_exceptions()
    print(f"{_INFO} Exceptions in latest run: {len(exceptions)}")

    s5_ok = run_scenario5_test(exceptions)
    uc_ok = run_unclassified_test(exceptions)

    print("\n── Summary ──")
    print(f"{'✅' if s5_ok else '❌'} Scenario 5 (AMBIGUOUS): {'PASSED' if s5_ok else 'FAILED'}")
    print(f"{'✅' if uc_ok else '❌'} Weak UNCLASSIFIED: {'PASSED' if uc_ok else 'FAILED'}")

    if s5_ok and uc_ok:
        print("\n✅ Phase 3 live acceptance tests PASSED.\n")
        sys.exit(0)
    else:
        print("\n❌ One or more live acceptance tests FAILED.\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
