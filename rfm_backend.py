"""RFM 뒷단: 고객.csv → RFM 점수·등급·반응등급 → data.json (대시보드 입력)

노트북(고객데이터_RFM_다빈.ipynb) 2장·5장과 같은 규칙으로 계산한다.
  R  = 비활동개월수 0~1→5, 2→4, 3→3, 4→2, 5+→1
  F  = 최근12개월_이용건수 인원 기준 5등분 (rank method='first')
  M  = 최근12개월_이용금액 인원 기준 5등분
  FM = round((F+M)/2)  (F·M 순위상관이 높아 하나로 합침)
  등급 = R 4점 이상(활동 중) × FM 높음(4~5)/중간(3)/낮음(1~2) → 6개
  반응등급 = 보유상품수·상담횟수 로지스틱 회귀의 이탈 위험을 유지 고객 기준 3등분
             (위험 낮음 = 반응 높음)

실행: python rfm_backend.py 고객.csv data.json
"""
import json
import sys

import numpy as np
import pandas as pd

GRADES = ["핵심", "성장 가능", "저이용", "쉬는 큰손", "관심 필요", "휴면위험"]
TYPES = ["TYPE1 (2030)", "TYPE2 (4050)", "TYPE3 (60+)"]
RESP = ["높음", "중간", "낮음"]
COLS = ["age", "inact", "m_manwon", "f", "churn", "R", "F", "M", "grade", "type", "resp"]


def q5(s):
    return pd.qcut(s.rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)


def logit_prob(X, y, iters=30):
    """statsmodels 없이 같은 최대우도 추정 (IRLS)"""
    X = np.column_stack([np.ones(len(X)), X])
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ b))
        w = p * (1 - p)
        step = np.linalg.solve(X.T @ (w[:, None] * X), X.T @ (y - p))
        b += step
        if np.abs(step).max() < 1e-10:
            break
    return 1 / (1 + np.exp(-X @ b)), b


def build(path):
    d = pd.read_csv(path)
    inact = d["최근12개월_비활동개월수"]
    out = pd.DataFrame({
        "age": d["나이"],
        "inact": inact,
        "m_manwon": (d["최근12개월_이용금액_원"] / 1e4).round().astype(int),
        "f": d["최근12개월_이용건수"],
        "churn": d["이탈여부"],
    })
    out["R"] = inact.map(lambda v: 5 if v <= 1 else 4 if v == 2 else 3 if v == 3 else 2 if v == 4 else 1)
    out["F"] = q5(d["최근12개월_이용건수"])
    out["M"] = q5(d["최근12개월_이용금액_원"])
    fm = np.floor((out.F + out.M) / 2 + 0.5).astype(int)
    active = out.R >= 4
    out["grade"] = np.select(
        [active & (fm >= 4), active & (fm == 3), active,
         ~active & (fm >= 4), ~active & (fm == 3)], [0, 1, 2, 3, 4], 5)
    out["type"] = np.select([out.age < 40, out.age < 60], [0, 1], 2)

    X = d[["보유상품수", "최근12개월_상담횟수"]].to_numpy(float)
    risk, coef = logit_prob(X, d["이탈여부"].to_numpy(float))
    cut = np.quantile(risk[d["이탈여부"] == 0], [1 / 3, 2 / 3])
    out["resp"] = np.select([risk <= cut[0], risk <= cut[1]], [0, 1], 2)

    meta = {
        "source": "고객.csv (가상 데이터) → rfm_backend.py",
        "n": int(len(out)),
        "fm_rho": round(float(out.F.corr(out.M, method="spearman")), 3),
        "fm_within1": round(float(((out.F - out.M).abs() <= 1).mean()), 3),
        "logit_coef": {"const": round(coef[0], 4), "보유상품수": round(coef[1], 4), "상담횟수": round(coef[2], 4)},
        "grades": GRADES, "types": TYPES, "resp": RESP,
    }
    return out[COLS], meta


if __name__ == "__main__":
    df, meta = build(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as fp:
        json.dump({"cols": COLS, "meta": meta, "rows": df.astype(int).values.tolist()},
                  fp, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    print(df.groupby("grade").agg(n=("churn", "size"), churn=("churn", "mean")))
