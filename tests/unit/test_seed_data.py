"""
Tests for synthetic seed data generation.

Verifies:
- deterministic/reproducible generation (same output with same seed)
- expected files are produced
- planted ground-truth scenarios exist with correct IDs
- record counts are in expected range
"""
from __future__ import annotations

import json
import os
import tempfile

import pandas as pd
import pytest

from backend.seed.generate_seed_data import generate


@pytest.fixture(scope="module")
def seed_dir():
    """Generate seed data into a temp directory once for all tests in this module."""
    with tempfile.TemporaryDirectory() as tmpdir:
        generate(output_dir=tmpdir)
        yield tmpdir


def test_all_expected_files_created(seed_dir: str) -> None:
    for filename in ("gl.csv", "bank.csv", "ap.csv", "processor.csv", "ground_truth.json"):
        path = os.path.join(seed_dir, filename)
        assert os.path.exists(path), f"Expected file missing: {filename}"


def test_record_counts_in_range(seed_dir: str) -> None:
    gl = pd.read_csv(os.path.join(seed_dir, "gl.csv"))
    bank = pd.read_csv(os.path.join(seed_dir, "bank.csv"))
    ap = pd.read_csv(os.path.join(seed_dir, "ap.csv"))
    proc = pd.read_csv(os.path.join(seed_dir, "processor.csv"))

    total = len(gl) + len(bank) + len(ap) + len(proc)
    assert 2000 <= total <= 5000, f"Total {total} outside expected range [2000, 5000]"
    assert len(gl) > 0
    assert len(bank) > 0
    assert len(ap) > 0
    assert len(proc) > 0


def test_generation_is_deterministic(seed_dir: str) -> None:
    """Running generate() twice with the same seed produces identical output."""
    with tempfile.TemporaryDirectory() as tmpdir2:
        generate(output_dir=tmpdir2)
        for filename in ("gl.csv", "bank.csv", "ap.csv", "processor.csv"):
            df1 = pd.read_csv(os.path.join(seed_dir, filename))
            df2 = pd.read_csv(os.path.join(tmpdir2, filename))
            pd.testing.assert_frame_equal(df1, df2, check_like=False)


def test_ground_truth_has_five_scenarios(seed_dir: str) -> None:
    with open(os.path.join(seed_dir, "ground_truth.json")) as f:
        gt = json.load(f)
    assert len(gt["scenarios"]) == 5


def test_ground_truth_scenario_types(seed_dir: str) -> None:
    with open(os.path.join(seed_dir, "ground_truth.json")) as f:
        gt = json.load(f)
    types = {s["exception_type"] for s in gt["scenarios"]}
    expected = {"PROCESSOR_FEE", "DUPLICATE", "MISSING_GL", "TIMING_DIFFERENCE", "AMBIGUOUS"}
    assert types == expected


def test_ground_truth_has_warning_field(seed_dir: str) -> None:
    """Confirm the evaluation-only warning is present."""
    with open(os.path.join(seed_dir, "ground_truth.json")) as f:
        gt = json.load(f)
    assert "warning" in gt
    assert "EVALUATION USE ONLY" in gt["warning"]


def test_ground_truth_scenarios_have_involved_ids(seed_dir: str) -> None:
    with open(os.path.join(seed_dir, "ground_truth.json")) as f:
        gt = json.load(f)
    for scenario in gt["scenarios"]:
        assert "involved_ids" in scenario
        # At least one source should have records
        total_ids = sum(len(v) for v in scenario["involved_ids"].values())
        # MISSING_GL has no GL entry intentionally, so total >= 2 (bank + ap)
        assert total_ids >= 1, f"Scenario {scenario['scenario_id']} has no involved IDs"
