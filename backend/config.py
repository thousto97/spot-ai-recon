"""
Application configuration loaded from environment variables / .env file.
"""
from __future__ import annotations

from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    database_url: str = "sqlite:///./spot.db"

    # API
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Reconciliation tolerances (Phase 2 — present for config completeness)
    amount_tolerance: Decimal = Decimal("0.01")
    date_tolerance_days: int = 3

    # Materiality thresholds
    materiality_high: Decimal = Decimal("10000.00")
    materiality_medium: Decimal = Decimal("1000.00")

    # AI escalation threshold (Phase 3)
    ai_escalation_confidence_threshold: float = 0.5

    # Data paths
    data_dir: str = "data/demo"
    ground_truth_path: str = "data/demo/ground_truth.json"


settings = Settings()
