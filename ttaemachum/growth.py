"""성장 백분위: 키·몸무게가 같은 성별·월령 아이 100명 중 몇 번째쯤인지.

기준
- 질병관리청 「2017 소아청소년 성장도표」는 3세 미만(0~35개월)에 WHO 아동 성장 표준(WHO Growth Standards)을 도입했다.
  그래서 0~35개월은 WHO 표준 LMS 값(data/growth_who.json, scripts/build_growth.py로 WHO 원표에서 변환)으로 계산한다.
- 3세 이상은 한국 자료(1997·2005 신체발육 측정조사) 표가 필요한데 아직 넣지 않았다 → 계산하지 않고 질병관리청 계산기로 안내.
- 월령은 만 개월(소수점 버림)로 센다.
- 판정하지 않는다. 백분위만 알려 주고, 질병관리청이 정의한 저신장(키 3백분위수 미만)과 성장장애(키 백분위 곡선을
  두 개 이상 가로질러 내려감)를 함께 안내해 건강검진·소아청소년과 상담으로 잇는다.
z = ((x/M)^L - 1) / (L·S)   (L=0이면 ln(x/M)/S), 백분위 = Φ(z)
"""
from __future__ import annotations

import json
import math
import os
from datetime import date

from .care import months_old

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "growth_who.json")
CALC_URL = "https://knhanes.kdca.go.kr/knhanes/grtcht/clclt/measClclt.do"
SOURCE_IDS = ["kdca_growth_chart", "who_growth", "kdca_growth_disorder"]
_DATA: dict | None = None


def _data() -> dict:
    global _DATA
    if _DATA is None:
        with open(DATA_PATH, encoding="utf-8") as f:
            _DATA = json.load(f)
    return _DATA


def z_score(x: float, lms: list[float]) -> float:
    L, M, S = lms
    return math.log(x / M) / S if L == 0 else ((x / M) ** L - 1) / (L * S)


def percentile(z: float) -> float:
    return 50 * (1 + math.erf(z / math.sqrt(2)))


def value_at(p: float, lms: list[float]) -> float:
    """백분위 p(0~100)에 해당하는 값(참고표용)."""
    lo, hi = -6.0, 6.0
    for _ in range(80):                      # Φ의 역함수를 이분법으로(외부 라이브러리 없이, 결정적)
        mid = (lo + hi) / 2
        if percentile(mid) < p:
            lo = mid
        else:
            hi = mid
    z = (lo + hi) / 2
    L, M, S = lms
    return M * math.exp(S * z) if L == 0 else M * (1 + L * S * z) ** (1 / L)


def check(birth: date, ref: date, sex: str, height_cm: float | None, weight_kg: float | None) -> dict:
    m = months_old(birth, ref)
    out = {"months": m, "in_range": m <= 35, "height": None, "weight": None}
    if m > 35:
        return out
    d = _data()
    for kind, val in (("height", height_cm), ("weight", weight_kg)):
        if val is None:
            continue
        lms = d[f"{kind}_{sex}"][m]
        z = z_score(val, lms)
        p = percentile(z)
        out[kind] = {"value": val, "z": round(z, 2), "percentile": round(p, 1),
                     "p3": round(value_at(3, lms), 1), "p50": round(lms[1], 1), "p97": round(value_at(97, lms), 1)}
    return out


def plain(p: float, key: str) -> str:
    """백분위를 부모가 읽기 쉬운 말로. 3~97 사이면 그 범위에 든다는 사실(100명 중 94명)을 먼저 말한다."""
    n = max(1, min(99, round(p)))
    where = f"작은 쪽에서 {n}번째쯤" if n <= 50 else f"큰 쪽에서 {100 - n}번째쯤"
    if p < 3:
        return (f"{where} — 질병관리청이 저신장으로 보는 3백분위수보다 작아요. 한 번 잰 값은 오차가 있을 수 있으니 영유아 건강검진이나 소아청소년과에서 다시 재고 상담하세요" if key == "height"
                else f"{where} — 3백분위수보다 작아요. 영유아 건강검진이나 소아청소년과에서 한 번 확인해 보세요")
    if p > 97:
        return f"{where} — 97백분위수보다 커요. 다음 영유아 건강검진 때 확인해 보세요"
    return f"{where} — 또래 100명 중 94명이 있는 범위(3~97백분위) 안이에요"
