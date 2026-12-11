"""아플 때 갈 곳: 진료시간 해석, 지역 말 변형, 화면 문구를 표로 고정한다."""
import pytest

from ttaemachum import local, nightcare
from ttaemachum.dispatch import run_text
from ttaemachum.render import _place_line

A, AT = "2026-12-07", "21:00"


@pytest.mark.parametrize("week,day,minute,want", [
    ({"1": ["1830", "1830"]}, 1, 21 * 60, None),            # 여는 시각=닫는 시각: 입력 오류 → 모름(열었다고 하지 않음)
    ({"1": ["0930", "0930"]}, 1, 3 * 60, None),
    ({"1": ["0900", "1830"]}, 1, 21 * 60, (False, "")),
    ({"1": ["0900", "2300"]}, 1, 21 * 60, (True, "23:00")),
    ({"1": ["1900", "0800"]}, 1, 23 * 60, (True, "08:00 (다음 날)")),
    ({"7": ["1900", "0300"]}, 1, 1 * 60, (True, "03:00")),  # 일요일 밤에 연 곳이 월요일 새벽 3시까지
    ({"1": ["0000", "2400"]}, 1, 12 * 60, (True, "24시간")),
])
def test_open_status(week, day, minute, want):
    assert nightcare.open_status(week, day, minute) == want


@pytest.mark.parametrize("closes,label", [("23:00", "23:00까지"), ("03:00 (다음 날)", "새벽 03:00까지"),
                                          ("08:00 (다음 날)", "다음 날 08:00까지"), ("00:00 (다음 날)", "밤 12시까지"), ("24시간", "24시간")])
def test_close_label(closes, label):
    assert label in _place_line({"name": "가", "closes": closes})


TABLE = nightcare.table(nightcare.load())


@pytest.mark.parametrize("text,want", [
    ("수원", ("경기도", "수원시")), ("경기도 수원시 영통구", ("경기도", "수원시")), ("영통구", ("경기도", "수원시")),
    ("서울 마포구", ("서울특별시", "마포구")), ("서울시 마포구 합정동", ("서울특별시", "마포구")),
    ("강남역", ("서울특별시", "강남구")), ("잠실역 근처", ("서울특별시", "송파구")), ("서울역", ("서울특별시", "용산구")),
    ("부산역", ("부산광역시", "동구")), ("홍대입구역", ("서울특별시", "마포구")), ("세곡동", ("서울특별시", "강남구")),
    ("분당", ("경기도", "성남시")), ("세종", ("세종특별자치시", None)),
])
def test_region_forms(text, want):
    got = local.resolve_region(text, {}, TABLE)
    assert got[0] == want[0] and (want[1] is None or got[1].startswith(want[1]))


@pytest.mark.parametrize("text,word", [("합정동", "평택시"), ("중앙동", "여러 곳"), ("XX시", "찾지 못했습니다"), ("광주", "광주광역시")])
def test_region_asks_back(text, word):
    with pytest.raises(local.RegionError) as e:
        local.resolve_region(text, {}, TABLE)
    assert word in f"{e.value} {e.value.hint}"


def test_brief_puts_open_places_first_without_repeating():
    out, err = run_text("get_night_care", {"region": "수원시", "as_of": A, "at": AT})
    assert not err
    assert "그때 119" not in out                 # 아무 신호도 말하지 않으면 119 상자는 자세히 보기에만(놀라지 않게)
    assert "아래에 있어요" not in out
    hot, _ = run_text("get_night_care", {"region": "수원시", "as_of": A, "at": AT, "temperature_c": 39.5})
    assert hot.index("**지금 문 연 곳**") < hot.index("그때 119")
    full, _ = run_text("get_night_care", {"region": "수원시", "as_of": A, "at": AT, "detail": "full"})
    assert "그때 119" in full


def test_no_distance_without_user_location():
    out, _ = run_text("get_night_care", {"region": "수원시", "as_of": A, "at": AT})
    first = out.split("### 이어서")[0]
    assert "km ·" not in first and "km)" not in first


def test_distance_shown_with_location():
    r = __import__("ttaemachum.tools", fromlist=["x"]).get_night_care(region="수원시", location="영통동", as_of=A, at=AT, detail="full")
    assert any("km" in e for e in r["er"]) or any("km" in x for x in r["open_now"])


def test_ambiguous_dong_shows_options():
    out, _ = run_text("get_night_care", {"region": "합정동", "as_of": A, "at": AT})
    assert "평택시" in out and "마포구" in out


def test_negative_beds_read_as_full():
    from ttaemachum.render import _er_lines
    out = "\n".join(_er_lines([{"name": "가병원", "level": "지역응급의료센터", "beds": {"general": -4, "kids": 0, "at": "10:20"}}]))
    assert "-4" not in out and "일반 꽉 참" in out and "소아 꽉 참" in out
    line = _place_line({"name": "가병원", "beds": {"general": -4, "kids": None, "at": "10:20"}})
    assert "-4" not in line and "꽉 참" in line


def test_split_incheon_gu_shows_places_instead_of_blocking():
    out, err = run_text("get_night_care", {"region": "인천 서구", "as_of": A, "at": AT})
    assert not err and "서해구 기준으로 찾았어요" in out and "**참고**" in out and "**지금 문 연 곳**" in out


def test_dawn_with_no_open_clinic_still_shows_er():
    # 새벽 3시: 문 연 의원이 없어도 갈 수 있는 응급실을 꼭 보여 준다(아이모아의 핵심 장면)
    out, err = run_text("get_night_care", {"region": "수원시", "temperature_c": 39.5, "at": "03:10", "as_of": A})
    assert not err and "**지금 갈 수 있는 곳: 응급실**" in out and "### 🚑 응급실" in out
    assert out.index("지금 갈 수 있는 곳") < out.index("그때 119")
    assert "자료에 없어요. 응급의료포털" not in out


def test_no_region_asks_where_first():
    out, _ = run_text("get_night_care", {"at": "03:10", "temperature_c": 39, "as_of": A})
    assert out.split("\n")[2].startswith("**어느 동네인지 알려 주세요**")
