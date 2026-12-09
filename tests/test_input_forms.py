"""부모가 실제로 쓰는 모양의 날짜·몸무게·체온·양을 표로 고정한다."""
import pytest

from ttaemachum.dates import parse_date, age_only
from ttaemachum.dispatch import run_text

AS_OF = "2026-12-07"

DATES_OK = ["2025-06-15", "2025.6.15", "2025.06.15.", "20250615", "2025년 6월 15일", "2025년6월15일생", "2025/6/15",
            "25.6.15", "25년 6월 15일", "2025-06-15T00:00:00", "2025-06-15 (일)", "2025.6.15.(일)", "2025 6 15",
            "2025.6.15에 태어났어요", "2025년 6월 15일 출생", " 2025-06-15 "]


@pytest.mark.parametrize("text", DATES_OK)
def test_dates_read(text):
    assert parse_date(text).isoformat() == "2025-06-15"


@pytest.mark.parametrize("text,word", [("2025년 6월", "며칠"), ("6월 15일", "연도"), ("2025-02-30", "없는 날짜"),
                                       ("15개월", "생년월일"), ("작년 여름", "읽을 수 없")])
def test_dates_ask_back_clearly(text, word):
    with pytest.raises(ValueError) as e:
        parse_date(text, "생년월일")
    assert word in str(e.value)


@pytest.mark.parametrize("text,want", [("15개월", (15, "개월")), ("생후 15개월", (15, "개월")), ("생후 3주", (3, "주")),
                                       ("생후 20일", (20, "일")), ("두 달", None), ("2025-06-15", None), ("6달", (6, "개월"))])
def test_age_only(text, want):
    assert age_only(text) == want


@pytest.mark.parametrize("tool,args", [
    ("get_parenting_guide", {"topic": "이유식"}), ("get_feeding_guide", {}), ("get_crying_check", {}),
    ("get_growth_check", {"sex": "남", "height_cm": 79, "weight_kg": 10.5})])
def test_month_age_tools_work_with_age_only(tool, args):
    out, err = run_text(tool, {"birth_date": "15개월", "as_of": AS_OF, **args})
    assert not err and "(생후 15개월 기준이에요.)" in out and "15개월 14일" not in out


@pytest.mark.parametrize("tool", ["get_due_now", "get_benefit_deadlines", "get_child_schedule"])
def test_deadline_tools_ask_for_birth_date(tool):
    out, err = run_text(tool, {"birth_date": "15개월", "as_of": AS_OF})
    assert err and "생년월일을 알려 주세요" in out


@pytest.mark.parametrize("w", ["11", "11kg", "11 kg", "11키로", "11킬로그램", "11.5kg", "11,5", "약 11kg", "11kg정도", "11000g", 11])
def test_weight_forms_give_same_dose(w):
    out, err = run_text("get_med_dose", {"medicine": "챔프시럽", "weight_kg": w, "birth_date": "15개월", "as_of": AS_OF})
    assert not err and "3.5mL" in out


def test_weight_range_asks_one_number():
    out, err = run_text("get_med_dose", {"medicine": "챔프시럽", "weight_kg": "11~12kg", "birth_date": "15개월", "as_of": AS_OF})
    assert err and "범위" in out and "mL" not in out


@pytest.mark.parametrize("t,want", [("38.5", "38.5℃"), ("38.5도", "38.5℃"), ("38도5부", "38.5℃"), ("38,5", "38.5℃"),
                                    ("101.3F", "38.5℃"), ("약 38.5도", "38.5℃"), ("38.5℃", "38.5℃")])
def test_temperature_forms(t, want):
    out, err = run_text("get_crying_check", {"birth_date": "2026-10-01", "temperature_c": t, "as_of": AS_OF})
    assert not err and f"체온: {want}" in out


def test_feeding_record_without_weight_is_still_compared():
    out, _ = run_text("get_feeding_guide", {"birth_date": "2026-10-01", "ml_today": "720미리", "feeds_today": "6번", "as_of": AS_OF})
    assert "한 번에 평균 약 120mL" in out and "알려 주시면 기준과 견주어 드립니다" not in out


def test_temperature_range_takes_higher_in_sick_tools():
    out, err = run_text("get_night_care", {"region": "수원시", "temperature_c": "37.5~38.6", "as_of": AS_OF, "at": "21:00"})
    assert not err and "38.6" in out


def test_inputs_are_sanitized_before_echo():
    out, _ = run_text("get_due_now", {"birth_date": "<script>alert(1)</script>2025-06-15‮", "as_of": AS_OF})
    assert "<script>" not in out and "‮" not in out


def test_unknown_detail_does_not_block():
    out, err = run_text("get_night_care", {"region": "수원시", "detail": "아주아주 자세히", "as_of": AS_OF, "at": "21:00"})
    assert not err
