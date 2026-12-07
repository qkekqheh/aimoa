"""'그때 119' 신호 시험표: 부모가 새벽에 칠 법한 말로, 위험 신호는 반드시 잡고 평범한 말은 잡지 않는다."""
import re

import pytest

from ttaemachum import dispatch, redflags

NOW = ["숨을 안 쉬어요", "숨을 못 쉬어", "반응이 없어", "불러도 반응을 안 해", "의식이 없어요", "정신을 잃었어",
       "경련하고 있어", "경기 하고 있어요", "입술이 파래", "입술이 보라색이야", "목에 걸렸어", "질식할 것 같아"]
SIGN = ["눈이 풀렸어", "초점이 없어", "깨워도 잘 안 깨", "축 처졌어", "축 늘어졌어", "애가 처져 있어", "기운이 하나도 없어",
        "숨이 가빠", "숨이 차 보여", "헐떡거려", "숨쉬기 힘들어해", "갈비뼈가 쑥쑥 들어가", "끙끙거리며 숨쉬어", "쌕쌕거려",
        "얼굴이 창백해", "손톱이 파래", "입 주변이 퍼래", "눌러도 안 없어지는 발진", "보라색 반점이 생겼어",
        "열 경련", "경련 3분 했어", "아까 경기했어", "몸이 뻣뻣해져", "눈이 돌아갔어", "눈이 뒤집혔어", "팔다리를 떨어",
        "피를 토했어", "초록색 토를 해", "혈변 봤어", "목이 뻣뻣해", "머리를 세게 부딪혔어", "이물질 삼킨 것 같아"]
CALM = ["경기도 수원시 어린이집 알려줘", "경기 남부 소아과", "호흡기 질환이 뭐야", "숨바꼭질 했어", "숨 잘 쉬고 자",
        "열이 떨어져서 다행이야", "분유 120", "콧물 나요", "기침해", "38.5도", "챔프시럽 3.5 먹였어", "응가", "잠들었어",
        "이유식 먹었어", "파란 옷 입혔어"]


@pytest.mark.parametrize("said", NOW)
def test_now_signs(said):
    assert redflags.level(said) == "now"


@pytest.mark.parametrize("said", SIGN)
def test_signs(said):
    assert redflags.level(said) in ("sign", "now")


@pytest.mark.parametrize("said", CALM)
def test_calm_not_flagged(said):
    assert redflags.level(said) is None


@pytest.fixture
def code(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    from ttaemachum import family
    importlib.reload(family)
    r, _ = dispatch.run_text("family_remember", {"birth_date": "2025-09-01", "consent": "예", "health_consent": "예", "guardian": "예"})
    return re.search(r"TT-[A-Z0-9]{8}", r).group(0)


@pytest.mark.parametrize("said", NOW + SIGN)
def test_log_never_fails_on_danger_and_shows_119(code, said):
    r, err = dispatch.run_text("baby_log", {"user_key": code, "kind": said})
    assert "119" in r, r
    assert "알아듣지 못했습니다" not in r


@pytest.mark.parametrize("said", ["눈이 풀렸어", "반응이 없어", "입술이 파래"])
def test_other_tools_get_119_on_top(said):
    r, _ = dispatch.run_text("get_parenting_guide", {"birth_date": "2025-09-01", "topic": said})
    assert "119" in r.split("\n\n")[0] or "119" in r[:400]


def test_region_word_does_not_add_119():
    r, _ = dispatch.run_text("get_parenting_guide", {"birth_date": "2025-09-01", "topic": "경기도 이유식"})
    assert redflags.NOW_LINE not in r and not r.startswith("🚨")


import pytest as _pt


@_pt.mark.parametrize("said,want", [("눈이 돌아갔어요", "now"), ("깨워도 안 일어나요", "now"), ("얼굴이 하얘요", "sign"),
                                    ("대변에 피가 섞여", "sign"), ("기저귀에 피", "sign"), ("열이 떨어졌어요", None), ("피곤해 보여요", None)])
def test_round2_phrases(said, want):
    from ttaemachum import redflags
    assert redflags.level(said) == want
