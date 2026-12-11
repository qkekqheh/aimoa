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


def test_age_unknown_gets_short_easy_answer():
    from ttaemachum.dispatch import run_text
    out, err = run_text("get_parenting_guide", {"topic": "열"})
    assert not err and len(out.splitlines()) <= 26 and "합니다" not in out
    assert "3개월 전" in out and "응급실" in out          # 나이에 따라 응급인 줄은 빠지지 않는다
    assert "몇 개월인지" in out


def test_age_unknown_choking_shows_both_ages_in_order():
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_parenting_guide", {"topic": "숨 막혔어요"})
    assert "돌 전 아기" in out and "돌 지난 아이" in out and "배를 5번" in out
    assert out.index("등을 5번 두드려요") < out.index("두 손가락으로 5번")
    assert "몇 개월인지" not in out                       # 응급 상황엔 묻지 않는다


def test_age_unknown_development_has_no_age_specific_milestone():
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_parenting_guide", {"topic": "발달"})
    assert "이 시기" not in out and "고개를 가눠" not in out


def test_benefit_late_key_line_on_top():
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_benefit_deadlines", {"birth_date": "2026-08-20", "as_of": "2026-12-08"})
    top = out[:600]
    assert "2026-12-31까지 신청하세요" in top and "110만원" in top


def test_now_119_not_doubled():
    from ttaemachum import redflags
    assert redflags.lines("아기 목에 사탕이 걸렸어요 숨을 못 쉬어요") in ([redflags.NOW_LINE], [redflags.BOX], [])


def test_age_line_not_twice():
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_parenting_guide", {"topic": "목에 사탕이 걸렸어요", "birth_date": "8개월"})
    assert "8개월 기준이에요" in out and "(8개월 아이 기준)" not in out


def test_benefit_brief_is_short_and_full_keeps_detail():
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_benefit_deadlines", {"birth_date": "2026-08-20", "as_of": "2026-12-08"})
    full, _ = run_text("get_benefit_deadlines", {"birth_date": "2026-08-20", "as_of": "2026-12-08", "detail": "full"})
    assert len(out.splitlines()) <= 30 and "자세히 보여 줘" in out and "### 💰 매달 받는 돈" in out and "매월 25일" not in out
    assert "매월 25일" in full


def test_vague_time_logs_now():
    from datetime import datetime
    from ttaemachum.tools import _log_time
    now = datetime(2026, 12, 9, 0, 5)
    assert _log_time("밤새", now) == now and _log_time("아까", now) == now


def test_month_only_birth_uses_first_day_with_note():
    from ttaemachum.dispatch import run_text
    out, err = run_text("get_due_now", {"birth_date": "2025년 6월생", "as_of": "2026-12-11"})
    assert not err and "2025년 6월 1일생**으로 계산했어요" in out and "며칠생인지 알려 주시면" in out
    out2, err2 = run_text("family_remember", {"birth_date": "2025년 6월", "consent": "예"})
    assert "1일생**으로 계산" not in out2          # 아이를 기억할 때는 정확한 날짜를 다시 묻는다


def test_local_core_is_one_line():
    from ttaemachum.render import render_local
    core = [{"id": "parent_pay_0", "kind": "period", "status": "지금", "title": "부모급여 월 100만원", "start": "2026-12-01", "end": "2027-11-30", "when": ""},
            {"id": "first_meet", "kind": "deadline", "status": "지금", "title": "첫만남이용권 200만원(첫째) 사용 기한", "end": "2028-11-30", "days": 720}]
    from datetime import date
    md = render_local(date(2026, 12, 1), date(2026, 12, 11), False, "서울특별시", "중랑구", [], None,
                      {"sgg": [], "sido": [], "national": []}, "2026-12-01", short=True, core=core)
    assert "- 부모급여 월 100만원(지금 받는 중) · 첫만남이용권 200만원(첫째, 2028-11-30까지 사용)" in md
