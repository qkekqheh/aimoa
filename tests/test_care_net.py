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
    assert not err and "옆으로 눕혀" in out
