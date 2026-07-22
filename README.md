# 스마트팩토리 제조 데이터 분석 대시보드

생산량, 불량 수, 설비 가동시간, 온도, 습도, 라인 정보를 분석해 **문제가 발생한 라인과 시간대**를 찾고, 일별·월별 성과 변화를 보여주는 Python/Streamlit 프로젝트입니다.

## 주요 기능

- CSV 업로드 또는 포함된 4개월 샘플 데이터 분석
- 생산량, 불량률, 시간당 생산성, 가동시간 KPI
- 날짜별 상세 분석과 당일 최고 위험 라인 표시
- 온도·습도·라인·시간대별 불량 원인 탐색
- 월별 생산 증가율 및 불량률 증감(%p) 비교
- Plotly 대화형 차트와 Matplotlib PNG 리포트
- 분석 결과 CSV 다운로드
- 한글/영문 CSV 열 이름 지원 및 데이터 유효성 검사

## 기술 스택

`Python` → `Pandas` → `Matplotlib` → `Plotly` → `Streamlit`

## 실행 방법

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/generate_sample_data.py
streamlit run app.py
```

브라우저에서 `http://localhost:8501`을 열면 됩니다.

## CSV 형식

| 열 | 의미 | 예시 |
|---|---|---|
| `timestamp` | 측정 시각 | `2026-01-01 08:00:00` |
| `line_id` | 생산 라인 | `LINE-A` |
| `production_qty` | 생산량 | `430` |
| `defect_qty` | 불량 개수 | `12` |
| `operating_minutes` | 해당 구간 가동 분 | `240` |
| `temperature_c` | 온도(℃) | `23.4` |
| `humidity_pct` | 습도(%) | `51.2` |

한글 열 이름 `시간`, `라인번호`, `생산량`, `불량개수`, `가동시간`, `온도`, `습도`도 자동 인식합니다.

## 이상 구간 판정 기준

- 불량률: 전체 데이터의 상위 10% 또는 3% 이상
- 온도: 18~27℃ 범위를 벗어난 경우
- 습도: 35~70% 범위를 벗어난 경우
- 생산성: 시간당 생산량 하위 10%
- 두 가지 이상의 조건이 동시에 발생하면 위험도를 `높음`으로 표시

현장별 허용 범위가 다르면 `manufacturing/analytics.py`의 기준값을 조정할 수 있습니다.

## 테스트

```bash
python -m unittest discover -s tests -v
```

> 샘플 데이터는 실제 공장 데이터가 아니라 포트폴리오와 기능 검증을 위해 생성한 합성 데이터입니다.
