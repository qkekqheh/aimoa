"""부모가 흔히 쓰는 말투: '5살'·'돌', '작년 6월 15일', 화씨 체온, 여러 표현의 육아대백과 주제."""
import pytest

from ttaemachum import dates, guide, tools


def test_years_and_dol_ages():
    assert dates.age_only("5살") == (66, "개월")
    assert dates.age_only("만 3세") == (42, "개월")
    assert dates.age_only("돌") == (12, "개월")
    assert dates.age_only("두 돌") == (24, "개월")
    assert dates.age_only("2025-06-15") is None


def test_relative_year():
    y = dates.today_kst().year
    assert dates.parse_date("작년 6월 15일") == dates.date(y - 1, 6, 15)
    assert dates.parse_date("올해 3월 2일") == dates.date(y, 3, 2)


def test_fahrenheit_temperature():
    r = tools.get_crying_check("2026-11-20", temperature_c="100.4", as_of="2026-12-08")
    assert r["ok"] and "38" in r["markdown"]
    r = tools.get_crying_check("2026-11-20", temperature_c="200", as_of="2026-12-08")
    assert not r["ok"]


@pytest.mark.parametrize("q,key", [
    ("물집이 생겼어요 데어서", "burn"), ("사타구니가 빨개요", "diaper_rash"), ("젖 몇 번 먹여요", "breastfeed"),
    ("유축 보관", "breastfeed"), ("같이 자도 돼요", "sleep_safety"), ("돌 전에 우유", "solid_food"),
    ("기어다니기", "development"), ("38도예요", "fever"), ("기저귀 언제 떼요", "toilet"),
    ("토하고 설사해요", "norovirus"), ("약을 먹어버렸어요", "poison"), ("벌레 물렸어요", "bite"),
])
def test_more_phrases(q, key):
    assert guide.find_topic(q) == key
