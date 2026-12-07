"""자정·시간대 경계: 서버가 UTC여도 한국 날짜로, 지난날 요약은 그날 기준으로."""
import importlib


def _fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    from ttaemachum import family
    importlib.reload(family)
    from ttaemachum import tools
    return tools


def test_midnight_split_and_past_day_last(monkeypatch, tmp_path):
    T = _fresh(monkeypatch, tmp_path)
    uk = "midnight-user"
    assert T.family_remember(uk, birth_date="2026-10-01", consent="예", health_consent="예")["ok"]
    T.baby_log(uk, "분유 100", now="2026-12-07T23:50")
    T.baby_log(uk, "분유 120", now="2026-12-08T00:10")
    r = T.baby_log(uk, "분유 90", at="23:55", now="2026-12-08T00:20")       # 자정 넘어 '23:55'라고 말하면 어제로
    assert "어제 23:55" in r["markdown"]
    today = T.baby_today(uk, now="2026-12-08T00:30")["markdown"]
    assert "| 수유 | 1번 · 분유·유축 120mL | 00:10 (20분 전) |" in today
    past = T.baby_today(uk, day="어제", now="2026-12-08T00:30")["markdown"]
    assert "| 수유 | 2번 · 분유·유축 190mL | 23:55 |" in past


def test_kst_string_ignores_server_timezone(monkeypatch):
    import time
    from ttaemachum.dates import kst_str
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    # 2026-12-07 15:30 UTC = 2026-12-08 00:30 KST
    ts = 1796657400.0
    assert kst_str("%Y-%m-%d %H:%M", ts) == "2026-12-08 00:30"


def test_holidays_cover_next_year():
    from ttaemachum import nightcare
    h = nightcare.holidays()
    assert "2027-02-08" in h and "2027-09-15" in h and "2027-12-25" in h


def test_code_with_spaces_anywhere_and_member_count(monkeypatch, tmp_path):
    import re
    T = _fresh(monkeypatch, tmp_path)
    from ttaemachum.dispatch import run_text
    o, _ = run_text("family_remember", {"birth_date": "2025-09-01", "consent": "예", "health_consent": "예"})
    code = re.search(r"TT-[A-Z0-9]{8}", o).group(0)
    for typed in (code[:6] + " " + code[6:], code.lower(), "내 코드 " + code.replace("-", " ")):
        _, err = run_text("family_show", {"user_key": typed})
        assert not err, typed
    o, _ = run_text("family_share", {"user_key": code})
    fc = re.search(r"가족 코드 ([A-Z0-9]{6})", o).group(1)
    o, _ = run_text("family_join", {"code": fc})
    spouse = re.search(r"TT-[A-Z0-9]{8}", o).group(0)
    run_text("family_forget", {"user_key": spouse})                   # 배우자가 연결을 끊으면
    o, _ = run_text("family_forget", {"user_key": code})              # 대표 가족은 '함께 쓰는 중' 확인 없이 바로 지운다
    assert "모든 기록을 지웠습니다" in o
