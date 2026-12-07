"""유치원: 언제 어디서 신청하는지(태어난 해로 정해지는 반·학년도)와 우리 동네 유치원 목록.

입학 시기 규칙(교육부·시도교육청 유아모집 계획): 반은 태어난 해로 나눈다.
  학년도 Y의 만 3세반 = Y-4년생, 만 4세반 = Y-5년생, 만 5세반 = Y-6년생.
  예) 2027학년도: 3세반 2023년생, 4세반 2022년생, 5세반 2021년생.
신청: 학년도가 시작되기 전해 11월 무렵 유보통합포털(유치원입학, enter.childinfo.go.kr)에서 우선모집·일반모집.
  정확한 날짜는 해마다 교육부·교육청이 정하므로 날짜를 지어내지 않고 '전해 11월 무렵'으로만 말한다.

목록 자료: data/kindergarten.json (scripts/fetch_kindergarten.py가 유치원알리미 일반현황 CSV로 만든다).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import local

DATA_PATH = Path(os.environ.get("KINDERGARTEN_DATA") or Path(__file__).parent / "data" / "kindergarten.json")
LIST_LIMIT = 20
APPLY_SITE = "유보통합포털(유치원입학, enter.childinfo.go.kr)"
TYPE_ORDER = ("공립(병설)", "공립(단설)", "공립", "국립", "사립(법인)", "사립(사인)", "사립")

_cache: dict[str, dict] = {}


def classes(birth_year: int) -> list[tuple[str, int]]:
    """[(반 이름, 학년도)]. 학년도는 그해 3월에 시작한다."""
    return [("만 3세반", birth_year + 4), ("만 4세반", birth_year + 5), ("만 5세반", birth_year + 6)]


def load(path: Path | None = None) -> dict | None:
    p = Path(path or DATA_PATH)
    key = str(p)
    if key not in _cache:
        if not p.exists():
            return None
        _cache[key] = json.loads(p.read_text(encoding="utf-8"))
    return _cache[key]


def table(data: dict) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {s: set() for s in local.SIDO}
    for k in data.get("kindergartens", []):
        if k.get("ctpv"):
            out.setdefault(k["ctpv"], set())
            if k.get("sgg"):
                out[k["ctpv"]].add(k["sgg"])
    return out


def _rank(kind: str) -> int:
    for i, t in enumerate(TYPE_ORDER):
        if (kind or "").startswith(t):
            return i
    return len(TYPE_ORDER)


def find(data: dict, sido: str, sgg: str | None, keyword: str | None, kind: str | None) -> list[dict]:
    rows = [k for k in data.get("kindergartens", []) if k.get("ctpv") == sido and (not sgg or k.get("sgg") == sgg)]
    if keyword:
        words = [local._norm(w) for w in re.split(r"[\s,]+", keyword) if w]
        rows = [k for k in rows if all(w in local._norm(k.get("name", "") + k.get("address", "")) for w in words)]
    if kind:
        rows = [k for k in rows if local._norm(kind) in local._norm(k.get("kind", ""))]
    return sorted(rows, key=lambda k: (_rank(k.get("kind", "")), k.get("name", ""), k.get("address", "")))
