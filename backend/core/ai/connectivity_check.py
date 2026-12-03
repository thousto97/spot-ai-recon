"""
Minimal watsonx.ai connectivity checkpoint.

Verifies:
  1. Required env vars are present (without printing values)
  2. IAM authentication produces a bearer token
  3. ibm/granite-4-h-small responds to a minimal chat request
  4. Response structure is well-formed

Usage:
    py -m uv run python backend/core/ai/connectivity_check.py

This script is intentionally separate from the main application.
It makes ONE live API call and exits. It is NOT imported by application code.
"""
from __future__ import annotations

import os
import sys

import httpx


def check_env() -> dict[str, str]:
    """Verify required env vars are present. Returns them without printing values."""
    required = ["WATSONX_API_KEY", "WATSONX_PROJECT_ID", "WATSONX_URL"]
    missing = []
    values: dict[str, str] = {}

    # Load .env manually so we don't need dotenv as a dep
    env_file = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env")
    if os.path.exists(env_file):
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    os.environ.setdefault(k.strip(), v.strip())

    for var in required:
        val = os.environ.get(var, "")
        if not val:
            missing.append(var)
        else:
            values[var] = val

    if missing:
        print(f"[FAIL] Missing environment variables: {', '.join(missing)}")
        sys.exit(1)

    print("[OK] Required environment variables: all present")
    return values


def get_iam_token(api_key: str) -> str:
    """Exchange IBM Cloud API key for a bearer token."""
    resp = httpx.post(
        "https://iam.cloud.ibm.com/identity/token",
        data={
            "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
            "apikey": api_key,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    resp.raise_for_status()
    token = resp.json()["access_token"]
    print("✅ IAM token obtained")
    return token


def test_granite(token: str, url: str, project_id: str) -> None:
    """Send a minimal chat request to ibm/granite-4-h-small."""
    endpoint = f"{url.rstrip('/')}/ml/v1/text/chat?version=2024-05-31"

    payload = {
        "model_id": "ibm/granite-4-h-small",
        "project_id": project_id,
        "messages": [
            {
                "role": "user",
                "content": "Reply with exactly the word: CONNECTED",
            }
        ],
        "parameters": {
            "max_new_tokens": 10,
            "temperature": 0,
        },
    }

    resp = httpx.post(
        endpoint,
        json=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()

    # Extract response content
    choices = data.get("choices", [])
    if not choices:
        print(f"❌ Unexpected response structure: {data}")
        sys.exit(1)

    content = choices[0].get("message", {}).get("content", "").strip()
    model = data.get("model_id", "unknown")

    print(f"✅ Granite responded: '{content}'")
    print(f"   Model: {model}")
    print(f"   Usage: {data.get('usage', {})}")


def main() -> None:
    print("\n=== Spot — watsonx.ai Connectivity Check ===\n")

    env = check_env()

    print("\n[1] Authenticating with IBM Cloud IAM...")
    token = get_iam_token(env["WATSONX_API_KEY"])

    print("\n[2] Sending minimal request to ibm/granite-4-h-small...")
    test_granite(token, env["WATSONX_URL"], env["WATSONX_PROJECT_ID"])

    print("\n✅ Connectivity check PASSED — Spot → watsonx.ai → Granite is operational.\n")


if __name__ == "__main__":
    main()
