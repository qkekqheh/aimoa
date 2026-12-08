"""마음·학대·삼킴 안전망과, 생년월일 없이 바로 답하는 육아대백과."""
import pytest

from ttaemachum.dispatch import run_text

A = "2026-12-07"


@pytest.mark.parametrize("tool,args,must", [
    ("get_parenting_guide", {"topic": "너무 힘들어서 죽고 싶어요"}, "109"),
    ("get_crying_check", {"birth_date": "3개월", "signs": "계속 울어서 애를 때릴 것 같아요"}, "112"),
    ("baby_log", {"user_key": "net1", "event": "산후우울증 같아요"}, "1577-0199"),
    ("get_parenting_guide", {"topic": "동전을 삼켰어요"}, "억지로 토하게"),
    ("get_parenting_guide", {"topic": "세제 먹었어요"}, "119**에 전화"),
])
def test_net_shows_help_first(tool, args, must):
    out, _ = run_text(tool, {**args, "as_of": A})
    assert must in out.split("\n\n")[0] or must in "\n".join(out.split("\n")[:6])


@pytest.mark.parametrize("q", ["재우기 너무 힘들어요", "흔들어 재워요", "약 먹었어요", "고구마 먹었어요", "이유식 거부해요 지쳐요"])
def test_net_quiet_on_everyday_words(q):
    out, _ = run_text("get_parenting_guide", {"topic": q, "birth_date": "8개월", "as_of": A})
    assert "💛" not in out and "억지로 토하게" not in out


def test_guide_without_birth_date_answers_now():
    out, err = run_text("get_parenting_guide", {"topic": "뜨거운 물에 데었어요", "as_of": A})
    assert not err and "흐르는 찬물" in out and "생년월일이 필요" not in out
    out, err = run_text("get_parenting_guide", {"topic": "열성경련", "as_of": A})
    assert not err and "옆으로 눕히" in out


def test_hospital_phone_3119_is_not_a_119_notice():
    # 병원 번호 끝자리 '3119' 때문에 119 안내가 빠지면 안 된다(대량 무작위 점검에서 찾음)
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_night_care", {"region": "성남시 분당구", "birth_date": "2027-02-01", "signs": "숨을 헐떡여요",
                                         "as_of": "2026-05-05", "at": "오후 2시반"})
    assert "그때 119" in out[:300] or "바로 119" in out[:300]


def test_blank_words_are_not_printed():
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_med_dose", {"medicine": "undefined", "birth_date": "null", "weight_kg": "NaN"})
    assert "undefined" not in out and "null" not in out
    out, _ = run_text("baby_log", {"user_key": "TT-XXXXXXXX", "kind": "38.5도", "value": "1e309"})
    assert "inf" not in out


def test_mild_questions_do_not_lead_with_119():
    # 콧물·이유식·우는 아기처럼 가벼운 질문에는 119가 보이지 않는다(사용자 의견 2026-12-07)
    import re
    from ttaemachum.dispatch import run_text
    for tool, args in [("get_parenting_guide", {"topic": "콧물이 나요", "birth_date": "2025-09-01"}),
                       ("get_parenting_guide", {"topic": "이유식 언제 시작해요", "birth_date": "2026-06-01"}),
                       ("get_parenting_guide", {"topic": "기저귀 발진", "birth_date": "2026-06-01"}),
                       ("get_crying_check", {"birth_date": "2026-06-01"}),
                       ("get_feeding_guide", {"birth_date": "2026-06-01", "weight_kg": 8})]:
        out, _ = run_text(tool, args)
        assert not re.search(r"(?<![\d-])119(?!\d)", out), (tool, args)
        assert "공식" not in out and "원문" not in out, (tool, args)


def test_real_danger_still_leads_with_119():
    from ttaemachum.dispatch import run_text
    for tool, args in [("get_parenting_guide", {"topic": "콧물이 나는데 입술이 파래요", "birth_date": "2025-09-01"}),
                       ("get_parenting_guide", {"topic": "목에 사탕이 걸렸어요"}),
                       ("get_crying_check", {"birth_date": "2026-11-01", "temperature_c": 38.2, "as_of": "2026-12-04"}),
                       ("get_night_care", {"region": "수원시", "signs": "숨이 가빠요", "at": "03:00", "as_of": "2026-12-04"})]:
        out, _ = run_text(tool, args)
        assert "119" in out[:900], (tool, args)
