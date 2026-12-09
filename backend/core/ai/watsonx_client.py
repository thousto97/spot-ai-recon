"""
IBM watsonx.ai Granite client for Spot AI investigation.

Uses direct HTTP via httpx — no ibm-watsonx-ai SDK dependency.
IAM tokens are cached and refreshed ~5 minutes before expiry.

Security:
  - Credentials are read from config only; never logged or included in errors.
  - AIClientError messages are safe to surface in HTTP responses.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Optional

import httpx

from backend.core.ai.client import AIClientError, AIInvestigationClient
from backend.core.ai.prompts import ACTIVE_INVESTIGATION_PROMPT

logger = logging.getLogger(__name__)

# Refresh IAM token this many seconds before it expires
_TOKEN_REFRESH_BUFFER_SECONDS = 300


class WatsonxGraniteClient(AIInvestigationClient):
    """
    AI investigation client targeting ibm/granite-4-h-small via watsonx.ai.

    Parameters
    ----------
    api_key: IBM Cloud API key (from config — never logged)
    project_id: watsonx.ai project ID
    url: watsonx.ai service URL base
    model_id: Granite model ID
    iam_url: IBM Cloud IAM token endpoint
    max_tokens: maximum tokens in AI response
    """

    def __init__(
        self,
        api_key: str,
        project_id: str,
        url: str,
        model_id: str,
        iam_url: str,
        max_tokens: int = 800,
    ) -> None:
        self._api_key = api_key
        self._project_id = project_id
        self._url = url.rstrip("/")
        self._model_id = model_id
        self._iam_url = iam_url
        self._max_tokens = max_tokens

        # Token cache
        self._cached_token: Optional[str] = None
        self._token_expires_at: float = 0.0

    # ------------------------------------------------------------------
    # IAM token management
    # ------------------------------------------------------------------

    def _get_token(self) -> str:
        """Return a valid IAM bearer token, refreshing if necessary."""
        now = time.monotonic()
        if self._cached_token and now < self._token_expires_at:
            return self._cached_token

        logger.debug("Refreshing IAM token (credential values not logged)")
        try:
            resp = httpx.post(
                self._iam_url,
                data={
                    "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                    "apikey": self._api_key,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AIClientError(
                f"IAM authentication failed: HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise AIClientError(
                f"IAM authentication request error: {type(exc).__name__}"
            ) from exc

        data = resp.json()
        self._cached_token = data["access_token"]
        # expires_in is in seconds; buffer before treating as expired
        expires_in: int = data.get("expires_in", 3600)
        self._token_expires_at = now + expires_in - _TOKEN_REFRESH_BUFFER_SECONDS
        return self._cached_token

    # ------------------------------------------------------------------
    # Investigation
    # ------------------------------------------------------------------

    def investigate(self, evidence_package: dict) -> dict:
        """
        Call ibm/granite-4-h-small to investigate a reconciliation exception.

        Parameters
        ----------
        evidence_package:
            Compact evidence dict from evidence_builder (no credentials).

        Returns
        -------
        dict
            Parsed JSON response from the model.

        Raises
        ------
        AIClientError
            On HTTP errors, parse errors, or unexpected response structure.
            Never contains credentials.
        """
        token = self._get_token()
        endpoint = f"{self._url}/ml/v1/text/chat?version=2024-05-31"

        user_content = (
            "Investigate the following reconciliation exception and return ONLY valid JSON "
            "matching the schema in your instructions.\n\n"
            f"Evidence package:\n{json.dumps(evidence_package, default=str)}"
        )

        payload = {
            "model_id": self._model_id,
            "project_id": self._project_id,
            "messages": [
                {"role": "system", "content": ACTIVE_INVESTIGATION_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "parameters": {
                "max_new_tokens": self._max_tokens,
                "temperature": 0,
            },
        }

        try:
            resp = httpx.post(
                endpoint,
                json=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                timeout=120,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AIClientError(
                f"watsonx.ai request failed: HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise AIClientError(
                f"watsonx.ai request error: {type(exc).__name__}"
            ) from exc

        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise AIClientError("watsonx.ai returned no choices in response")

        content = choices[0].get("message", {}).get("content", "").strip()
        if not content:
            raise AIClientError("watsonx.ai returned empty content")

        # Strip markdown code fences if the model wrapped JSON
        if content.startswith("```"):
            lines = content.splitlines()
            # Remove opening fence line and closing fence
            inner_lines = [
                line for line in lines
                if not line.startswith("```")
            ]
            content = "\n".join(inner_lines).strip()

        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise AIClientError(
                f"watsonx.ai response was not valid JSON: {exc.msg}"
            ) from exc

        if not isinstance(result, dict):
            raise AIClientError("watsonx.ai response JSON was not an object")

        # Attach safe provider metadata (no credentials, no prompt)
        result["_provider_meta"] = {
            "provider": "watsonx",
            "model_id": data.get("model_id", self._model_id),
            "usage": data.get("usage", {}),
        }

        return result
