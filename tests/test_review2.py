import importlib
import pytest
from ttaemachum import tools as T


def test_crying_low_temp_and_fever_and_age():
    m = T.get_crying_check("2026-10-20", temperature_c=35.0, as_of="2026-11-30")["markdown"]
    assert "지금 바로 연락하세요" in m and "체온이 많이 낮습니다" in m
    m = T.get_crying_check("2025-06-15", temperature_c=40.2, as_of="2026-11-30")["markdown"]
    assert "배고픔부터" not in m and "열이 아주 높습니다" in m
    m = T.get_crying_check("2026-05-10", signs="분수처럼 토하고 울어요", as_of="2026-11-30")["markdown"]
    assert "분수처럼" in m and "배고픔부터" not in m
    m = T.get_crying_check("2024-02-01", signs="떼쓰며 울어요", as_of="2026-11-30")["markdown"]
    assert "흔들" not in m.split("### 걸음마기")[1].split("###")[0]


def test_new_law_and_pay_notes():
    m = T.get_parent_pay("2027-02-15", as_of="2026-11-30")["markdown"]
    assert "60일 안에 신청하세요" not in m and "2027-01-21" in m
    m = T.get_parent_pay("2026-05-01", monthly_wage="400만원", single_parent="예", as_of="2026-11-30")["markdown"]
    assert "한부모: 1~3개월 통상임금 100%(상한 300만원)" in m
    m = T.get_parent_pay("2026-05-01", monthly_wage="200", leave_months=18, as_of="2026-11-30")["markdown"]
    assert "12개월을 넘는 육아휴직" in m


def test_briefing_and_alerts_show_far_deadline(tmp_path, monkeypatch):
    from ttaemachum import family
    monkeypatch.setattr(family, "FAMILY_DIR", str(tmp_path))
    T.family_remember("brief-user1", "2026-10-20", consent="예")
    assert "2026-12-18" in T.family_alerts("brief-user1", as_of="2026-11-30", days=30)["markdown"]
    assert "다음 할 일" in T.family_briefing("brief-user1", as_of="2026-11-30")["markdown"]


def test_logging_sanity(tmp_path, monkeypatch):
    from ttaemachum import family
    monkeypatch.setattr(family, "FAMILY_DIR", str(tmp_path))
    T.family_remember("sane-user01", "2026-10-20", consent="예")
    N = "2026-11-30T10:00"
    assert "4개월 전" in T.baby_log("sane-user01", "이유식", value="소고기", now=N)["markdown"]
    assert "한 번에 1200mL" in T.baby_log("sane-user01", "분유", amount_ml=1200, now=N)["markdown"]
    assert T.baby_log("sane-user01", "약", value="챔프 5ml", health_consent="예", now=N)["entry"]["value"] == "챔프"
    assert "지움" in T.baby_log("sane-user01", "메모", note="주민번호 261020-3123456", now=N)["entry"]["note"]
    T.baby_log("sane-user01", "잠", minutes=90, now=N)
    assert T.baby_today("sane-user01", now="2026-11-30T10:05")["summary"]["sleep_min"] == 90
    T.family_remember("sane-user02", "2027-02-15", consent="예")
    assert not T.baby_log("sane-user02", "분유", amount_ml=100, now=N)["ok"]


def test_place_only_location_and_childcare_wording():
    r = T.get_night_care(location="미사역", at="20:00", as_of="2026-11-30")
    assert "km" in r["markdown"]
    assert "어느 곳인지" in T.get_night_care(location="중앙동", at="20:00", as_of="2026-11-30")["markdown"]
    m = T.get_childcare_list("2025-06-01", "하남시", as_of="2026-11-30")["markdown"]
    assert "입소대기" in m or "입소 대기" in m


def test_local_synonyms_and_howto():
    m = T.get_local_benefits("2025-06-15", "하남시", keyword="출산지원금", as_of="2026-11-30")["markdown"]
    assert "출산장려금" in m
    assert "가정양육수당" in T.get_how_to("양육수당", birth_date="2026-05-01", as_of="2026-11-30")["markdown"]
    m = T.get_how_to("육아휴직", birth_date="2026-05-01", as_of="2026-11-30")["markdown"]
    assert "**먼저 볼 것**: 아빠 출산휴가를 쓸 수 있는 마지막 날" not in m


def test_guide_leads_and_josa():
    from ttaemachum.dispatch import run_text
    assert "화상에 대한" in T.get_parenting_guide("2025-06-01", topic="화상", as_of="2026-11-30")["markdown"].split("**먼저 챙길 일**: ")[1][:10]
    assert T.get_parenting_guide("2025-06-01", topic="수면", as_of="2026-11-30")["markdown"].startswith("## 육아대백과: 안전한 잠자리")
    assert "을(를)" not in run_text("get_growth_check", {"birth_date": "2026-01-01", "sex": "남", "weight_kg": "다섯"})[0]
