"""
Tests for materiality classification.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from backend.core.reconciliation.materiality import classify_materiality
from backend.models.enums import Materiality


# Thresholds: HIGH >= $5,000 (updated Phase 4), MEDIUM >= $1,000
@pytest.mark.parametrize("amount,expected", [
    (Decimal("0.00"), Materiality.LOW),
    (Decimal("999.99"), Materiality.LOW),
    (Decimal("1000.00"), Materiality.MEDIUM),
    (Decimal("1000.01"), Materiality.MEDIUM),
    (Decimal("4999.99"), Materiality.MEDIUM),
    (Decimal("5000.00"), Materiality.HIGH),
    (Decimal("5000.01"), Materiality.HIGH),
    (Decimal("1000000.00"), Materiality.HIGH),
    # Negative amounts should use absolute value
    (Decimal("-5000.00"), Materiality.HIGH),
    (Decimal("-15000.00"), Materiality.HIGH),
])
def test_materiality_thresholds(amount: Decimal, expected: Materiality) -> None:
    assert classify_materiality(amount) == expected
