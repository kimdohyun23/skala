from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import BinaryIO, TextIO

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = {
    "timestamp",
    "line_id",
    "production_qty",
    "defect_qty",
    "operating_minutes",
    "temperature_c",
    "humidity_pct",
}

ALIASES = {
    "시간": "timestamp",
    "일시": "timestamp",
    "라인": "line_id",
    "라인번호": "line_id",
    "생산량": "production_qty",
    "불량수": "defect_qty",
    "불량개수": "defect_qty",
    "가동시간": "operating_minutes",
    "가동시간분": "operating_minutes",
    "온도": "temperature_c",
    "습도": "humidity_pct",
}


@dataclass(frozen=True)
class AnalysisResult:
    data: pd.DataFrame
    daily: pd.DataFrame
    monthly: pd.DataFrame
    line_summary: pd.DataFrame
    issues: pd.DataFrame
    kpis: dict[str, float]


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    normalized = {
        column: ALIASES.get(str(column).strip(), str(column).strip().lower())
        for column in df.columns
    }
    return df.rename(columns=normalized)


def load_manufacturing_csv(source: str | BinaryIO | TextIO | BytesIO) -> pd.DataFrame:
    """Load UTF-8/CP949 CSV and validate the manufacturing schema."""
    try:
        df = pd.read_csv(source, encoding="utf-8-sig")
    except UnicodeDecodeError:
        if hasattr(source, "seek"):
            source.seek(0)
        df = pd.read_csv(source, encoding="cp949")

    df = _normalize_columns(df)
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError("필수 열이 없습니다: " + ", ".join(sorted(missing)))
    if df.empty:
        raise ValueError("CSV에 분석할 데이터가 없습니다.")

    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    numeric_columns = list(REQUIRED_COLUMNS - {"timestamp", "line_id"})
    for column in numeric_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    invalid = df[["timestamp", *numeric_columns]].isna().any(axis=1)
    if invalid.any():
        bad_rows = (np.flatnonzero(invalid.to_numpy()) + 2).tolist()[:10]
        raise ValueError(f"날짜 또는 숫자 형식이 잘못된 행: {bad_rows}")
    if (df[numeric_columns] < 0).any().any():
        raise ValueError("생산/불량/환경 값에는 음수를 사용할 수 없습니다.")
    if (df["defect_qty"] > df["production_qty"]).any():
        raise ValueError("불량 개수는 생산량보다 클 수 없습니다.")

    df["line_id"] = df["line_id"].astype(str).str.strip()
    return df.sort_values("timestamp").reset_index(drop=True)


def _aggregate(df: pd.DataFrame, period: pd.Series) -> pd.DataFrame:
    grouped = (
        df.assign(period=period)
        .groupby("period", as_index=False)
        .agg(
            production_qty=("production_qty", "sum"),
            defect_qty=("defect_qty", "sum"),
            operating_minutes=("operating_minutes", "sum"),
            avg_temperature_c=("temperature_c", "mean"),
            avg_humidity_pct=("humidity_pct", "mean"),
        )
    )
    grouped["defect_rate_pct"] = np.where(
        grouped["production_qty"] > 0,
        grouped["defect_qty"] / grouped["production_qty"] * 100,
        0.0,
    )
    grouped["productivity_per_hour"] = np.where(
        grouped["operating_minutes"] > 0,
        grouped["production_qty"] / grouped["operating_minutes"] * 60,
        0.0,
    )
    return grouped


def analyze_manufacturing_data(df: pd.DataFrame) -> AnalysisResult:
    """Calculate daily/monthly KPIs and flag statistically or operationally risky rows."""
    data = _normalize_columns(df).copy()
    missing = REQUIRED_COLUMNS - set(data.columns)
    if missing:
        raise ValueError("필수 열이 없습니다: " + ", ".join(sorted(missing)))

    data["date"] = data["timestamp"].dt.date
    data["month"] = data["timestamp"].dt.to_period("M").astype(str)
    data["hour"] = data["timestamp"].dt.hour
    data["defect_rate_pct"] = np.where(
        data["production_qty"] > 0,
        data["defect_qty"] / data["production_qty"] * 100,
        0.0,
    )
    data["productivity_per_hour"] = np.where(
        data["operating_minutes"] > 0,
        data["production_qty"] / data["operating_minutes"] * 60,
        0.0,
    )

    daily = _aggregate(data, data["timestamp"].dt.floor("D")).rename(columns={"period": "date"})
    monthly = _aggregate(data, data["timestamp"].dt.to_period("M").astype(str)).rename(
        columns={"period": "month"}
    )
    monthly["production_change_pct"] = monthly["production_qty"].pct_change() * 100
    monthly["defect_rate_change_pp"] = monthly["defect_rate_pct"].diff()

    line_summary = (
        data.groupby("line_id", as_index=False)
        .agg(
            production_qty=("production_qty", "sum"),
            defect_qty=("defect_qty", "sum"),
            operating_minutes=("operating_minutes", "sum"),
            avg_temperature_c=("temperature_c", "mean"),
            avg_humidity_pct=("humidity_pct", "mean"),
        )
    )
    line_summary["defect_rate_pct"] = (
        line_summary["defect_qty"] / line_summary["production_qty"].replace(0, np.nan) * 100
    ).fillna(0)
    line_summary["productivity_per_hour"] = (
        line_summary["production_qty"]
        / line_summary["operating_minutes"].replace(0, np.nan)
        * 60
    ).fillna(0)
    line_summary = line_summary.sort_values("defect_rate_pct", ascending=False)

    defect_threshold = max(3.0, float(data["defect_rate_pct"].quantile(0.90)))
    temp_low, temp_high = 18.0, 27.0
    humidity_low, humidity_high = 35.0, 70.0
    low_productivity_threshold = float(data["productivity_per_hour"].quantile(0.10))

    reasons = []
    severities = []
    for row in data.itertuples(index=False):
        row_reasons: list[str] = []
        if row.defect_rate_pct >= defect_threshold:
            row_reasons.append(f"불량률 높음({row.defect_rate_pct:.2f}%)")
        if not temp_low <= row.temperature_c <= temp_high:
            row_reasons.append(f"온도 이탈({row.temperature_c:.1f}℃)")
        if not humidity_low <= row.humidity_pct <= humidity_high:
            row_reasons.append(f"습도 이탈({row.humidity_pct:.1f}%)")
        if row.productivity_per_hour <= low_productivity_threshold:
            row_reasons.append("생산성 하위 10%")
        reasons.append(", ".join(row_reasons))
        severities.append("높음" if len(row_reasons) >= 2 else ("주의" if row_reasons else "정상"))

    data["issue_reason"] = reasons
    data["severity"] = severities
    issues = data[data["severity"] != "정상"].copy().sort_values(
        ["severity", "defect_rate_pct"], ascending=[True, False]
    )

    total_production = float(data["production_qty"].sum())
    total_defects = float(data["defect_qty"].sum())
    total_minutes = float(data["operating_minutes"].sum())
    kpis = {
        "production_qty": total_production,
        "defect_qty": total_defects,
        "defect_rate_pct": total_defects / total_production * 100 if total_production else 0.0,
        "operating_hours": total_minutes / 60,
        "productivity_per_hour": total_production / total_minutes * 60 if total_minutes else 0.0,
        "issue_count": float(len(issues)),
    }
    return AnalysisResult(data, daily, monthly, line_summary, issues, kpis)

