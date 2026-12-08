"""Boundary unit tests for LMDI 3-factor decomposition (`src/analysis/metrics_utils.py`)."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analysis.metrics_utils import lmdi_3factor


def test_lmdi_equal_total_with_changing_composition():
    """When V0 == V1 but underlying factors change in opposite directions,
    LMDI must use the logarithmic mean limit L(V0, V0) = V0 rather than returning (0, 0, 0)."""
    v0 = 1_000_000.0
    v1 = 1_000_000.0
    a0, a1 = 100.0, 200.0        # Active accounts doubled (+100%)
    tpa0, tpa1 = 10.0, 10.0      # Trades per account unchanged
    ats0, ats1 = 1000.0, 500.0   # Avg trade size halved (-50%)

    d_acc, d_tpa, d_ats = lmdi_3factor(v0, v1, a0, a1, tpa0, tpa1, ats0, ats1)

    expected_acc = v0 * math.log(2.0)
    assert abs(d_acc - expected_acc) < 1e-6
    assert abs(d_tpa) < 1e-9
    assert abs(d_ats + expected_acc) < 1e-6
    assert abs((d_acc + d_tpa + d_ats) - (v1 - v0)) < 1e-6


def test_lmdi_nonzero_change_exact_additivity():
    a0, tpa0, ats0 = 50.0, 20.0, 1000.0
    a1, tpa1, ats1 = 80.0, 30.0, 1200.0
    v0 = a0 * tpa0 * ats0
    v1 = a1 * tpa1 * ats1
    d_acc, d_tpa, d_ats = lmdi_3factor(v0, v1, a0, a1, tpa0, tpa1, ats0, ats1)
    assert d_acc > 0 and d_tpa > 0 and d_ats > 0
    assert abs((d_acc + d_tpa + d_ats) - (v1 - v0)) < 1e-6
