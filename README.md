# 롯데카드 이탈 방어 시뮬레이터 (RFM 연동)

제공 데이터(고객 10,127명, 가상 데이터)로 RFM 등급을 계산하고, 그 등급으로 1안·2안의 대상 고객을 골라 기대 효과를 계산하는 대시보드입니다.

## 실행 방법

`index.html`을 더블클릭하면 데이터가 불러와지지 않습니다. 반드시 로컬 서버로 여세요.

```
cd tami
python -m http.server
```

브라우저에서 http://localhost:8000 을 엽니다. 탭으로 바로 이동하려면 주소 뒤에 `#rfm`, `#plan1`, `#plan2`, `#method`를 붙이세요.

## 파일

| 파일 | 역할 |
|---|---|
| `index.html` | 대시보드 (RFM 진단 · 1안 · 2안 · 계산 방법) |
| `data.json` | 고객별 RFM 점수·등급·반응등급 (`rfm_backend.py`가 생성) |
| `rfm_backend.py` | 고객.csv → data.json. 노트북 2장·5장과 같은 규칙으로 RFM을 계산 |
| `simulator.py` | 대시보드와 같은 계산식의 Python 버전 (리포트 부록용) |
| `logo.png` | 헤더 로고 |

## 데이터 흐름

```
고객.csv → rfm_backend.py → data.json → index.html
```

데이터가 바뀌면 다음 명령으로 data.json을 다시 만듭니다.

```
python rfm_backend.py 고객.csv data.json
python simulator.py 고객.csv      # 같은 결과를 콘솔로 확인
```

필요한 패키지는 pandas, numpy입니다.

## 기준값

- 환산 기준: 유지 고객(표본 8,500명)을 전체 회원 964.8만 명(2026.7)으로 환산
- 회원 1인당 연 영업수익: 31.5만 원 (영업수익 3조348억 원 ÷ 964.8만 명)
- 반응률·유지율·상향 확률·대체율은 가정값이며 화면의 슬라이더로 바꿀 수 있습니다.
