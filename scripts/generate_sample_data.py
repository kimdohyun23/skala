from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def generate_sample_data(days: int = 120, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2026-01-01 00:00:00")
    rows: list[dict[str, object]] = []
    lines = ["LINE-A", "LINE-B", "LINE-C"]

    for day in range(days):
        improvement = day / max(days - 1, 1)
        for hour in (0, 4, 8, 12, 16, 20):
            for line_idx, line in enumerate(lines):
                timestamp = start + pd.Timedelta(days=day, hours=hour)
                operating_minutes = int(rng.integers(205, 241))
                base_output = 410 + 35 * line_idx + 55 * improvement
                production = max(0, int(rng.normal(base_output, 25)))
                temperature = float(rng.normal(23 + line_idx * 0.6, 1.2))
                humidity = float(rng.normal(51, 5))
                defect_rate = 0.035 - 0.014 * improvement + line_idx * 0.004

                # Repeated but realistic anomalies make root-cause views meaningful.
                if line == "LINE-B" and hour == 16 and day % 9 == 0:
                    temperature += 6.5
                    defect_rate += 0.045
                if line == "LINE-C" and hour == 4 and day % 13 == 0:
                    humidity += 23
                    defect_rate += 0.035
                defects = min(production, int(rng.binomial(production, min(defect_rate, 0.3))))
                rows.append(
                    {
                        "timestamp": timestamp,
                        "line_id": line,
                        "production_qty": production,
                        "defect_qty": defects,
                        "operating_minutes": operating_minutes,
                        "temperature_c": round(temperature, 1),
                        "humidity_pct": round(humidity, 1),
                    }
                )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="제조 샘플 CSV 생성")
    parser.add_argument("--days", type=int, default=120)
    parser.add_argument("--output", type=Path, default=Path("data/sample_manufacturing.csv"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    generate_sample_data(args.days).to_csv(args.output, index=False, encoding="utf-8-sig")
    print(f"created: {args.output} ({args.days} days)")

