"""
Materiality classification utility.

Assigns a Materiality level to a financial amount based on
configurable thresholds from settings.
"""
from __future__ import annotations

from decimal import Decimal

from backend.config import settings
from backend.models.enums import Materiality


def classify_materiality(amount: Decimal) -> Materiality:
    """
    Classify an absolute amount into LOW / MEDIUM / HIGH materiality.

    Thresholds are defined in Settings and configurable via environment variables.
    """
    abs_amount = abs(amount)
    if abs_amount >= settings.materiality_high:
        return Materiality.HIGH
    if abs_amount >= settings.materiality_medium:
        return Materiality.MEDIUM
    return Materiality.LOW
