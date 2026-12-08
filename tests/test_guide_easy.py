"""쉽게 보기 줄은 원문에 있는 사실만: 근거 조각이 원문에 있고, 줄의 숫자가 근거에 모두 있어야 한다."""
import re

import pytest

from ttaemachum import guide, guide_easy


def _source_text(key):
    t = guide.TOPICS[key]
    parts = list(t["always"]) + [p for s in t["sections"] for p in s["points"]] + [t.get("note") or ""]
    return " ".join(parts)


ROWS = [(k, r) for k, rows in guide_easy.EASY.items() for r in rows]


def test_every_ready_topic_has_easy_lines():
    assert set(guide.ready_topics()) <= set(guide_easy.EASY)


@pytest.mark.parametrize("key,row", ROWS, ids=[f"{k}:{r[2][:12]}" for k, r in ROWS])
def test_basis_in_source_and_numbers_backed(key, row):
    src = _source_text(key)
    basis = row[3]
    assert basis, "근거 없는 줄은 쓰지 않는다"
    for b in basis:
        assert b in src, f"원문에 없는 근거: {b}"
    joined = " ".join(basis)
    for n in re.findall(r"\d+(?:\.\d+)?", row[2]):
        assert n in joined, f"근거에 없는 숫자 {n}: {row[2]}"
