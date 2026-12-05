"""롯데카드 이탈 방어 전략 시뮬레이터 (분석 노트 첨부 코드)

대시보드(index.html)와 같은 계산식을 Python으로 구현한 것이다.
입력: 고객.csv(가상 데이터 10,127명) → rfm_backend.build()로 RFM 점수·등급·반응등급을 붙인 뒤 계산
출력: RFM 진단, 1안(2030 재활성화)·2안(4050 구간형 혜택)의 기대 효과

실행: python simulator.py 고객.csv
"""
import sys
import numpy as np
import pandas as pd

from rfm_backend import GRADES, build

# ---- 공통 가정 (출처) ----------------------------------------------------
MEMBERS = 9_648_000          # 롯데카드 전체 회원 수 2026.7 (여신금융협회, 팀 리포트 3절) ← 유지 고객 표본을 이 수로 환산
REV_PER_MEMBER = 315_000     # 회원 1인당 연 영업수익 = 3조348억 / 전체 회원 964.8만 ≈ 31.5만
RATE_TOTAL = 0.0308          # 영업수익 3조348억 / 2024 결제금액 98.6조 (여신금융협회 appendix)
RATE_FEE = 0.0054            # 7사 가맹점수수료 2.61조 / 2025H1 결제금액 486조 (IB토마토, appendix)
MULT = np.array([1.5, 1.0, 0.5])  # 반응등급 높음·중간·낮음 배수 (노트북 15%·10%·5%와 같은 비율)


def load(path):
    d, _ = build(path)
    return d.assign(m=d.m_manwon * 1e4)   # 대시보드와 같이 만원 단위로 반올림한 값을 쓴다


def population(d, pop="ret"):
    return d[d.churn == 0] if pop == "ret" else d


def diagnose(d, pop="ret", members=MEMBERS):
    """RFM 진단: 등급별 환산 인원·이용금액 비중·표본 이탈률"""
    p = population(d, pop)
    scale = members / len(p)
    t = pd.DataFrame({
        "환산 인원": p.groupby("grade").size() * scale,
        "인원 비중": p.groupby("grade").size() / len(p),
        "금액 비중": p.groupby("grade").m.sum() / p.m.sum(),
        "표본 이탈률": d.groupby("grade").churn.mean(),
    })
    t.index = [GRADES[i] for i in t.index]
    return t


def plan1(d, age=(20, 39), min_inact=3, grades=None, refund=30_000, resp=0.15, resp_mode="flat",
          keep=0.5, benefit=60_000, budget=3e9, value_mode="avg", rate=RATE_TOTAL, pop="ret"):
    """1안: 2030 미이용 회원 고정비 자동결제 연결 → 재활성화
    grades: 대상 RFM 등급 이름 리스트 (None = 전체), resp_mode: flat | tier(관계 점수별 차등)"""
    p = population(d, pop)
    scale = MEMBERS / len(p)
    t = p[p.age.between(*age) & (p.inact >= min_inact)].copy()
    if grades is not None:
        t = t[t.grade.isin([GRADES.index(g) for g in grades])]
    if value_mode == "avg":
        t["v"] = REV_PER_MEMBER
    else:  # 개인별: 활동한 달의 평균 이용액으로 12개월을 썼다면 × 수익률
        t["v"] = t.m / (12 - t.inact) * 12 * rate
    t["ri"] = resp * (MULT[t.resp] if resp_mode == "tier" else 1.0)
    t["c"] = t.ri * refund + t.ri * keep * benefit          # 안내 1명당 기대 비용
    t["val"] = t.v * t.ri * keep
    t = t.assign(net=t.val - t.c).sort_values("net", ascending=False, kind="stable")
    n = int(((t.c.cumsum() * scale) <= budget).cummin().sum())   # 예산 안에서 앞에서부터
    s = t.head(n)
    sr, srv = s.ri.sum(), (s.ri * s.v).sum()
    cost, value = s.c.sum() * scale, s.val.sum() * scale
    return {
        "대상(환산)": len(t) * scale, "안내": n * scale, "반응": sr * scale,
        "재활성화": sr * keep * scale, "비용": cost, "회복가치": value, "순효과": value - cost,
        "손익분기 유지율": refund * sr / (srv - benefit * sr) if srv > benefit * sr else np.nan,
        "대상 표본 이탈률": t.churn.mean(),
    }


def plan2(d, age=(40, 59), seg="fhigh_mlow", grades=None, tiers=(500_000, 700_000, 1_000_000),
          bonus=(1_000, 3_000, 6_000), window=0.2, p=0.3, resp_mode="flat", rate=RATE_TOTAL,
          replace=0.5, pop="ret"):
    """2안: 4050 실적 구간형 혜택 → 다음 구간 직전 고객의 이용액 상향
    replace: 이미 구간에 있는 고객의 혜택 중 기존 혜택을 대체(재원 재배분)하는 비율"""
    pp = population(d, pop)
    scale = MEMBERS / len(pp)
    t = pp[pp.age.between(*age)].copy()
    if seg == "fhigh_mlow":   # 중앙값은 연령 범위 전체에서 구한다
        t = t[(t.f >= t.f.median()) & (t.m < t.m.median())]
    if grades is not None:
        t = t[t.grade.isin([GRADES.index(g) for g in grades])]
    mo = t.m.values / 12
    T = np.array(tiers); B = np.array(bonus)
    cur = np.array([B[T <= x].max() if (T <= x).any() else 0 for x in mo])
    nxt_i = np.array([np.argmax(T > x) if (T > x).any() else -1 for x in mo])
    elig = np.array([(k >= 0) and (x >= T[k] * (1 - window)) for k, x in zip(nxt_i, mo)])
    m = MULT[t.resp.values] if resp_mode == "tier" else np.ones(len(t))
    pi = np.where(elig, p * m, 0)
    gap = np.where(elig, T[nxt_i] - mo, 0)
    bnext = np.where(elig, B[nxt_i], cur)
    inc = (pi * gap * 12).sum()
    C0 = (cur * 12).sum()                          # 이미 구간에 있는 고객 혜택(무임승차분)
    cost = (1 - replace) * C0 + (pi * (bnext - cur) * 12).sum()
    rev = inc * rate
    a = (gap * 12 * rate) - (bnext - cur) * 12
    A = (m * a)[elig].sum()
    return {
        "대상(환산)": len(t) * scale, "상향 후보": elig.sum() * scale,
        "상향 인원": pi.sum() * scale, "증분 이용액": inc * scale,
        "증분 수익": rev * scale, "혜택 비용": cost * scale, "순효과": (rev - cost) * scale,
        "1인당 월 이용액(전→후)": (mo.mean(), mo.mean() + (pi * gap).mean()),
        "손익분기 상향 확률": (1 - replace) * C0 / A if A > 0 else np.nan,
    }


if __name__ == "__main__":
    d = load(sys.argv[1])
    print(diagnose(d).round(3))
    for k, v in plan1(d).items():
        print("1안", k, v)
    for k, v in plan2(d).items():
        print("2안", k, v)
    print("--- 노트북 기준 대상 + 관계 점수별 차등 반응 ---")
    for k, v in plan1(d, min_inact=1, grades=["저이용", "관심 필요", "휴면위험"], resp_mode="tier").items():
        print("1안", k, v)
    for k, v in plan2(d, seg="all", grades=["성장 가능", "저이용"], resp_mode="tier").items():
        print("2안", k, v)
