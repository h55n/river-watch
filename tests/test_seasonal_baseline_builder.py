"""
test_seasonal_baseline_builder.py — unit tests for the pure-Python parts of
the seasonal baseline builder (percentile math, save/load round-trip, and
is_within_seasonal_range's None-handling). No Earth Engine calls.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.seasonal_baseline_builder import (
    MonthlyBaseline,
    SegmentBaseline,
    _percentile,
    is_within_seasonal_range,
    load_baseline,
    save_baseline,
)


class TestPercentile:
    def test_median_of_sorted_list(self):
        assert _percentile([1, 2, 3, 4, 5], 50) == 3

    def test_p10_and_p90_bounds(self):
        vals = list(range(1, 11))  # 1..10
        assert _percentile(vals, 0) == 1
        assert _percentile(vals, 100) == 10

    def test_empty_list_returns_zero(self):
        assert _percentile([], 50) == 0.0


class TestSegmentBaselineRoundTrip:
    def test_save_and_load(self, tmp_path, monkeypatch):
        import pipeline.seasonal_baseline_builder as sbb

        monkeypatch.setattr(sbb, "BASELINE_DIR", str(tmp_path))

        baseline = SegmentBaseline(
            segment_id="roundtrip_test",
            built_at="2026-01-01T00:00:00Z",
            history_years=5,
            monthly=[
                MonthlyBaseline(month=1, n_samples=12, p10_sq_m=1000, median_sq_m=2000, p90_sq_m=3000),
                MonthlyBaseline(month=7, n_samples=8, p10_sq_m=500, median_sq_m=900, p90_sq_m=1500),
            ],
        )
        path = save_baseline(baseline)
        assert os.path.exists(path)

        loaded = load_baseline("roundtrip_test")
        assert loaded is not None
        assert loaded.segment_id == "roundtrip_test"
        assert loaded.get_month(1).median_sq_m == 2000
        assert loaded.get_month(7).p90_sq_m == 1500
        assert loaded.get_month(12) is None  # not present, must return None not raise

    def test_load_missing_segment_returns_none(self, tmp_path, monkeypatch):
        import pipeline.seasonal_baseline_builder as sbb

        monkeypatch.setattr(sbb, "BASELINE_DIR", str(tmp_path))
        assert load_baseline("does_not_exist") is None


class TestIsWithinSeasonalRange:
    def setup_method(self):
        self.baseline = SegmentBaseline(
            segment_id="x",
            built_at="2026-01-01T00:00:00Z",
            history_years=5,
            monthly=[MonthlyBaseline(month=6, n_samples=10, p10_sq_m=1000, median_sq_m=2000, p90_sq_m=3000)],
        )

    def test_within_range(self):
        assert is_within_seasonal_range(self.baseline, 6, 2500) is True

    def test_outside_range_above(self):
        assert is_within_seasonal_range(self.baseline, 6, 5000) is False

    def test_outside_range_below(self):
        assert is_within_seasonal_range(self.baseline, 6, 100) is False

    def test_missing_month_returns_none_not_false(self):
        # Critical: a month with no baseline data must return None (cannot
        # assess), never False (which would silently read as "in range").
        result = is_within_seasonal_range(self.baseline, 11, 9999)
        assert result is None


class TestBuildKeepsPassesWithNoExposedSandbar:
    """A pass that shows no exposed sandbar is a measurement, not a missing sample."""

    def _build(self, monkeypatch, areas, dates=None):
        import pipeline.seasonal_baseline_builder as sbb

        dates = dates or ["2025-07-05", "2025-07-20", "2025-08-05", "2025-08-20"]
        results = iter(areas)

        def fake_area(aoi, ndwi_image):
            value = next(results)
            if isinstance(value, Exception):
                raise value
            return value

        monkeypatch.setattr(sbb, "init_ee", lambda: None)
        monkeypatch.setattr(sbb, "_sample_dates", lambda years_back, samples_per_month=2: dates)
        monkeypatch.setattr(sbb, "get_ndwi_image", lambda aoi, start, end: object())
        monkeypatch.setattr(sbb, "get_sandbar_area_sq_m", fake_area)
        return sbb.build_segment_baseline("seg", aoi=None, years_back=1, save=False)

    def test_a_zero_area_pass_is_kept_as_a_sample(self, monkeypatch):
        dates = [f"2025-07-{day:02d}" for day in range(1, 11)]
        # A monsoon month: three passes find the bar under water, the rest do not.
        areas = [0.0, 0.0, 0.0, 500.0, 600.0, 700.0, 800.0, 900.0, 1000.0, 1100.0]
        baseline = self._build(monkeypatch, areas, dates=dates)

        july = baseline.get_month(7)
        assert july is not None
        assert july.n_samples == 10, "a pass with no exposed sandbar is still a sample"
        assert july.p10_sq_m == 0.0
        # The consequence that matters: a normal high-water pass is in range, where
        # dropping the zeros put it below p10 and raised a morphology anomaly.
        assert is_within_seasonal_range(baseline, 7, 0.0) is True

    def test_a_failed_pass_is_skipped_and_is_not_a_zero(self, monkeypatch):
        baseline = self._build(monkeypatch, [Exception("cloud"), 1000.0, 2000.0, 3000.0])

        august = baseline.get_month(8)
        assert august is not None
        assert august.n_samples == 2, "a failed fetch is skipped, not recorded as a zero"
        assert august.p10_sq_m == 2100.0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
