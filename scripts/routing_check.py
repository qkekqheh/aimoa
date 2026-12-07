"""도구 선택 근사 시험: 질문과 도구 설명(제목+설명)의 글자 조각(2·3글자) TF-IDF 유사도로 순위를 매긴다.

빌더의 AI가 실제로 고르는 방식과는 다르다. 설명에 부모가 쓰는 말이 빠져 있는지 찾는 용도다.
실제 시험은 docs/routing_cases.json을 빌더에 넣어 한다.
"""
import json
import math
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ttaemachum import spec  # noqa: E402


def grams(t: str) -> Counter:
    t = re.sub(r"[^가-힣a-zA-Z0-9]", "", t.lower())
    return Counter([t[i:i + 2] for i in range(len(t) - 1)] + [t[i:i + 3] for i in range(len(t) - 2)])


def score(cases: list, top: int = 3, verbose: bool = False) -> tuple[int, int]:
    docs = {t["name"]: grams(t["title"] + " " + t["description"]) for t in spec.TOOLS}
    df = Counter(g for d in docs.values() for g in d)
    n = len(docs)
    idf = {g: math.log(n / df[g]) + 0.1 for g in df}
    def vec(c):
        return {g: (1 + math.log(v)) * idf.get(g, 0) for g, v in c.items() if g in idf}
    dv = {k: vec(v) for k, v in docs.items()}
    norm = {k: math.sqrt(sum(x * x for x in v.values())) or 1 for k, v in dv.items()}
    hit1 = hitk = 0
    for c in cases:
        q = vec(grams(c["q"]))
        qn = math.sqrt(sum(x * x for x in q.values())) or 1
        rank = sorted(dv, key=lambda k: -sum(q.get(g, 0) * w for g, w in dv[k].items()) / (norm[k] * qn))
        r1 = rank[0] in c["ok"]
        rk = any(r in c["ok"] for r in rank[:top])
        hit1 += r1
        hitk += rk
        if verbose and not rk:
            print(f"✗ {c['q']} → {rank[:top]} (기대: {c['ok']})")
        elif verbose and not r1:
            print(f"△ {c['q']} → {rank[:top]} (기대: {c['ok']})")
    return hit1, hitk


def load_cases() -> dict:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "routing_cases.json"), encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    d = load_cases()
    for key in ("cases", "holdout"):
        h1, hk = score(d[key], verbose="-v" in sys.argv)
        print(f"[{key}] 1순위 맞음 {h1}/{len(d[key])} · 3순위 안 {hk}/{len(d[key])}")
