"""2026-12-07 추가 기능: 접종 날 확인, 아플 때 기록 연결, 지원금 이번 달 안내."""
import importlib

import pytest

from ttaemachum import guide
from ttaemachum.dispatch import run_text


@pytest.mark.parametrize("q", ["콧물 나는데 접종 맞아도 돼요?", "오늘 접종날인데 뭐 챙겨요", "감기인데 접종 연기해야 해요?"])
def test_vaccine_day_routes(q):
    assert guide.find_topic(q) == "vaccine_day"


def test_vaccine_reaction_still_routes():
    assert guide.find_topic("접종 후 열나요") == "vaccine_reaction"


def test_vaccine_day_says_doctor_decides():
    out, err = run_text("get_parenting_guide", {"topic": "감기인데 접종 맞아도 돼요?", "as_of": "2026-12-07"})
    assert not err and "예진 의사가 정해요" in out and "경미한 급성 질환" in out


def test_benefit_late_says_this_month():
    out, _ = run_text("get_benefit_deadlines", {"birth_date": "2026-08-20", "as_of": "2026-12-07"})
    assert "이번 달 말일(2026-12-31) 전에 신청" in out and "110만원이 더 빠집니다" in out


def test_night_care_uses_records(tmp_path, monkeypatch):
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    from ttaemachum import family, tools
    importlib.reload(family)
    monkeypatch.setattr(family, "FAMILY_DIR", str(tmp_path))
    tools.family_remember("user-0001", birth_date="2025-06-15", region="수원시 영통구", consent="예", health_consent="예")
    for ev, at in [("38.7도", "01:10"), ("챔프 시럽 5ml 먹였어", "01:20"), ("39.2도", "02:50")]:
        tools.baby_log("user-0001", ev, at=at, now="2026-12-07T03:00")
    out, _ = run_text("get_night_care", {"user_key": "user-0001", "at": "03:10", "as_of": "2026-12-07"})
    assert "02:50 39.2℃" in out and "05:20 이후" in out and "진료 요약 보여 줘" in out
    assert "걱정되면 가까운 소아청소년과로 가세요" not in out
