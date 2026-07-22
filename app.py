from __future__ import annotations

from io import BytesIO
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from manufacturing.analytics import analyze_manufacturing_data, load_manufacturing_csv


st.set_page_config(page_title="스마트팩토리 제조 데이터 분석", page_icon="🏭", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.6rem; padding-bottom: 3rem;}
    div[data-testid="stMetric"] {background:#f7f9fc; border:1px solid #e5eaf1; padding:16px; border-radius:12px;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def read_csv(file_bytes: bytes | None, sample_path: str) -> pd.DataFrame:
    return load_manufacturing_csv(BytesIO(file_bytes) if file_bytes else sample_path)


def matplotlib_report(daily: pd.DataFrame) -> bytes:
    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    axes[0].plot(daily["date"], daily["production_qty"], color="#2563eb", linewidth=2)
    axes[0].set_ylabel("Production")
    axes[0].grid(alpha=0.2)
    axes[1].plot(daily["date"], daily["defect_rate_pct"], color="#dc2626", linewidth=2)
    axes[1].set_ylabel("Defect rate (%)")
    axes[1].grid(alpha=0.2)
    fig.suptitle("Daily Manufacturing Performance")
    fig.tight_layout()
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    return buffer.getvalue()


st.title("🏭 스마트팩토리 제조 데이터 분석")
st.caption("생산성·불량률·설비 환경을 한 화면에서 진단하고 문제 라인과 시간대를 찾습니다.")

sample_path = Path("data/sample_manufacturing.csv")
with st.sidebar:
    st.header("데이터 설정")
    uploaded = st.file_uploader("제조 CSV 업로드", type=["csv"])
    st.caption("업로드하지 않으면 프로젝트의 샘플 데이터를 사용합니다.")
    st.markdown("필수 열: `timestamp`, `line_id`, `production_qty`, `defect_qty`, `operating_minutes`, `temperature_c`, `humidity_pct`")

try:
    raw = read_csv(uploaded.getvalue() if uploaded else None, str(sample_path))
except (ValueError, FileNotFoundError) as exc:
    st.error(f"데이터를 불러올 수 없습니다: {exc}")
    st.stop()

min_date, max_date = raw["timestamp"].dt.date.min(), raw["timestamp"].dt.date.max()
with st.sidebar:
    date_range = st.date_input("분석 기간", value=(min_date, max_date), min_value=min_date, max_value=max_date)
    available_lines = sorted(raw["line_id"].unique())
    selected_lines = st.multiselect("라인", available_lines, default=available_lines)

if len(date_range) != 2 or not selected_lines:
    st.info("분석 시작일/종료일과 하나 이상의 라인을 선택하세요.")
    st.stop()

start_date, end_date = date_range
filtered = raw[
    raw["timestamp"].dt.date.between(start_date, end_date) & raw["line_id"].isin(selected_lines)
].copy()
if filtered.empty:
    st.warning("선택 조건에 해당하는 데이터가 없습니다.")
    st.stop()

result = analyze_manufacturing_data(filtered)
kpi = result.kpis

cols = st.columns(5)
cols[0].metric("총 생산량", f"{kpi['production_qty']:,.0f}개")
cols[1].metric("불량률", f"{kpi['defect_rate_pct']:.2f}%")
cols[2].metric("시간당 생산성", f"{kpi['productivity_per_hour']:,.1f}개/시간")
cols[3].metric("가동시간", f"{kpi['operating_hours']:,.1f}시간")
cols[4].metric("이상 구간", f"{kpi['issue_count']:,.0f}건")

overview_tab, daily_tab, cause_tab, monthly_tab, data_tab = st.tabs(
    ["요약", "일별 분석", "문제 원인", "월간 추세", "데이터"]
)

with overview_tab:
    left, right = st.columns(2)
    with left:
        fig = px.line(
            result.daily,
            x="date",
            y="production_qty",
            markers=True,
            title="일별 생산량",
            labels={"date": "날짜", "production_qty": "생산량"},
        )
        st.plotly_chart(fig, use_container_width=True)
    with right:
        fig = px.line(
            result.daily,
            x="date",
            y="defect_rate_pct",
            markers=True,
            title="일별 불량률",
            labels={"date": "날짜", "defect_rate_pct": "불량률(%)"},
        )
        fig.update_traces(line_color="#dc2626")
        st.plotly_chart(fig, use_container_width=True)
    st.subheader("라인 성과 비교")
    st.dataframe(
        result.line_summary.style.format(
            {
                "production_qty": "{:,.0f}",
                "defect_qty": "{:,.0f}",
                "defect_rate_pct": "{:.2f}%",
                "productivity_per_hour": "{:,.1f}",
                "avg_temperature_c": "{:.1f}",
                "avg_humidity_pct": "{:.1f}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

with daily_tab:
    selected_day = st.selectbox("상세 분석 날짜", options=sorted(result.data["date"].unique(), reverse=True))
    day_data = result.data[result.data["date"] == selected_day]
    day_result = analyze_manufacturing_data(day_data)
    dcols = st.columns(4)
    dcols[0].metric("당일 생산량", f"{day_result.kpis['production_qty']:,.0f}개")
    dcols[1].metric("당일 불량률", f"{day_result.kpis['defect_rate_pct']:.2f}%")
    dcols[2].metric("당일 생산성", f"{day_result.kpis['productivity_per_hour']:,.1f}개/시간")
    worst = day_result.line_summary.iloc[0]
    dcols[3].metric("최고 위험 라인", str(worst["line_id"]), f"불량률 {worst['defect_rate_pct']:.2f}%", delta_color="inverse")
    fig = px.bar(
        day_result.data,
        x="timestamp",
        y="defect_rate_pct",
        color="line_id",
        barmode="group",
        hover_data=["temperature_c", "humidity_pct", "production_qty"],
        title="시간대·라인별 불량률",
    )
    st.plotly_chart(fig, use_container_width=True)
    if day_result.issues.empty:
        st.success("선택한 날짜에 감지된 이상 구간이 없습니다.")
    else:
        st.warning(f"선택한 날짜에서 {len(day_result.issues)}개 이상 구간을 감지했습니다.")
        st.dataframe(
            day_result.issues[["timestamp", "line_id", "defect_rate_pct", "temperature_c", "humidity_pct", "issue_reason", "severity"]],
            use_container_width=True,
            hide_index=True,
        )

with cause_tab:
    left, right = st.columns(2)
    with left:
        fig = px.scatter(
            result.data,
            x="temperature_c",
            y="defect_rate_pct",
            color="line_id",
            size="production_qty",
            hover_data=["timestamp", "humidity_pct", "issue_reason"],
            title="온도와 불량률 관계",
        )
        st.plotly_chart(fig, use_container_width=True)
    with right:
        fig = px.scatter(
            result.data,
            x="humidity_pct",
            y="defect_rate_pct",
            color="line_id",
            size="production_qty",
            hover_data=["timestamp", "temperature_c", "issue_reason"],
            title="습도와 불량률 관계",
        )
        st.plotly_chart(fig, use_container_width=True)
    heat = result.data.pivot_table(index="line_id", columns="hour", values="defect_rate_pct", aggfunc="mean")
    fig = px.imshow(heat, aspect="auto", color_continuous_scale="Reds", title="라인·시간대별 평균 불량률 히트맵", labels={"color": "불량률(%)"})
    st.plotly_chart(fig, use_container_width=True)
    st.subheader("감지된 이상 구간")
    st.dataframe(
        result.issues[["timestamp", "line_id", "production_qty", "defect_rate_pct", "temperature_c", "humidity_pct", "issue_reason", "severity"]],
        use_container_width=True,
        hide_index=True,
    )

with monthly_tab:
    if len(result.monthly) < 2:
        st.info("월간 증감 비교에는 2개월 이상의 데이터가 필요합니다.")
    latest = result.monthly.iloc[-1]
    mcols = st.columns(4)
    mcols[0].metric("최근 월 생산량", f"{latest['production_qty']:,.0f}개", None if pd.isna(latest["production_change_pct"]) else f"{latest['production_change_pct']:+.1f}%")
    mcols[1].metric("최근 월 불량률", f"{latest['defect_rate_pct']:.2f}%", None if pd.isna(latest["defect_rate_change_pp"]) else f"{latest['defect_rate_change_pp']:+.2f}%p", delta_color="inverse")
    mcols[2].metric("최근 월 생산성", f"{latest['productivity_per_hour']:,.1f}개/시간")
    mcols[3].metric("최근 월 가동시간", f"{latest['operating_minutes']/60:,.1f}시간")
    fig = go.Figure()
    fig.add_bar(x=result.monthly["month"], y=result.monthly["production_qty"], name="생산량", yaxis="y")
    fig.add_scatter(x=result.monthly["month"], y=result.monthly["defect_rate_pct"], name="불량률(%)", yaxis="y2", mode="lines+markers")
    fig.update_layout(title="월별 생산량과 불량률", yaxis=dict(title="생산량"), yaxis2=dict(title="불량률(%)", overlaying="y", side="right"), legend=dict(orientation="h"))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(result.monthly, use_container_width=True, hide_index=True)

with data_tab:
    st.dataframe(result.data, use_container_width=True, hide_index=True)
    csv_bytes = result.data.to_csv(index=False).encode("utf-8-sig")
    st.download_button("분석 결과 CSV 다운로드", csv_bytes, "manufacturing_analysis.csv", "text/csv")
    st.download_button("Matplotlib 일별 리포트 PNG 다운로드", matplotlib_report(result.daily), "daily_report.png", "image/png")

