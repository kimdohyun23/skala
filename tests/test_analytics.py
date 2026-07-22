from __future__ import annotations

from io import BytesIO
import unittest

import pandas as pd

from manufacturing.analytics import analyze_manufacturing_data, load_manufacturing_csv


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2026-01-01 08:00", "2026-01-01 12:00", "2026-02-01 08:00"]),
            "line_id": ["A", "B", "A"],
            "production_qty": [100, 200, 150],
            "defect_qty": [2, 20, 3],
            "operating_minutes": [60, 120, 60],
            "temperature_c": [23, 30, 22],
            "humidity_pct": [50, 55, 50],
        }
    )


class AnalyticsTest(unittest.TestCase):
    def test_kpis_and_monthly_changes(self) -> None:
        result = analyze_manufacturing_data(sample_frame())
        self.assertEqual(result.kpis["production_qty"], 450)
        self.assertAlmostEqual(result.kpis["defect_rate_pct"], 25 / 450 * 100)
        self.assertEqual(len(result.daily), 2)
        self.assertEqual(len(result.monthly), 2)
        self.assertAlmostEqual(result.monthly.iloc[1]["production_change_pct"], -50.0)

    def test_temperature_anomaly_is_flagged(self) -> None:
        result = analyze_manufacturing_data(sample_frame())
        self.assertIn("온도 이탈", " ".join(result.issues["issue_reason"]))
        self.assertIn("B", result.issues["line_id"].tolist())

    def test_korean_column_aliases_are_supported(self) -> None:
        csv = "시간,라인번호,생산량,불량개수,가동시간,온도,습도\n2026-01-01 08:00,A,100,2,60,23,50\n"
        loaded = load_manufacturing_csv(BytesIO(csv.encode("utf-8")))
        self.assertTrue(
            {"timestamp", "line_id", "production_qty", "defect_qty"}.issubset(loaded.columns)
        )

    def test_missing_column_raises_clear_error(self) -> None:
        csv = "timestamp,line_id,production_qty\n2026-01-01,A,100\n"
        with self.assertRaisesRegex(ValueError, "필수 열"):
            load_manufacturing_csv(BytesIO(csv.encode("utf-8")))


if __name__ == "__main__":
    unittest.main()
