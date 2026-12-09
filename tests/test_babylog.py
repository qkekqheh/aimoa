import importlib
import pytest


@pytest.fixture
def T(tmp_path, monkeypatch):
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    from ttaemachum import family, tools
    importlib.reload(family)
    monkeypatch.setattr(family, "FAMILY_DIR", str(tmp_path))
    tools.family_remember("user-0001", birth_date="2026-09-01", consent="예")
    return tools


NOW = "2026-11-30T15:00"


def test_feed_sleep_diaper_today(T):
    assert T.baby_log("user-0001", "분유", at="06:00", amount_ml=120, now=NOW)["ok"]
    T.baby_log("user-0001", "모유", at="09:30", minutes=15, side="왼쪽", now=NOW)
    T.baby_log("user-0001", "분유", at="오후 1시", amount_ml="140mL", now=NOW)
    T.baby_log("user-0001", "잠", at="10:00", now=NOW)
    T.baby_log("user-0001", "깸", at="11:30", now=NOW)
    T.baby_log("user-0001", "쉬", at="12:00", now=NOW)
    T.baby_log("user-0001", "응가", at="12:10", now=NOW)
    r = T.baby_today("user-0001", now=NOW)
    s = r["summary"]
    assert s["feeds"] == 3 and s["ml"] == 260 and s["breast_min"] == 15
    assert s["sleep_min"] == 90 and s["wet"] == 1 and s["dirty"] == 1
    assert "2시간 0분 전" in r["markdown"]


def test_sleeping_now_and_overnight(T):
    T.baby_log("user-0001", "잠", at="2026-11-29 21:00", now=NOW)
    T.baby_log("user-0001", "깸", at="2026-11-30 05:00", now=NOW)
    T.baby_log("user-0001", "낮잠", at="14:00", now=NOW)
    r = T.baby_today("user-0001", now=NOW)
    assert r["summary"]["sleep_min"] == 5 * 60 + 60 and "지금 자는 중" in r["markdown"]


def test_future_time_means_yesterday(T):
    e = T.baby_log("user-0001", "분유", at="23:00", amount_ml=100, now=NOW)["entry"]
    assert e["t"].startswith("2026-11-29T23:00")


def test_health_needs_consent(T):
    r = T.baby_log("user-0001", "체온", value="38.5", now=NOW)
    assert not r["ok"]
    r = T.baby_log("user-0001", "체온", value="38.5", health_consent="예", now=NOW)
    assert r["ok"] and "응급실" in r["markdown"]   # 3개월 미만
    m = T.baby_log("user-0001", "약", value="해열제", now=NOW)
    assert m["ok"] and "식약처 허가 용법에서 찾아 드려요" in m["markdown"]
    assert "38.5℃" in T.baby_today("user-0001", now=NOW)["markdown"]


def test_bad_inputs(T):
    assert not T.baby_log("user-0001", "춤", now=NOW)["ok"]
    assert not T.baby_log("user-0001", "분유", amount_ml="많이", now=NOW)["ok"]
    assert not T.baby_log("user-0001", "분유", at="25:00", now=NOW)["ok"]
    assert not T.baby_log("user-0002", "분유", now=NOW)["ok"]


def test_undo_and_stats(T):
    T.baby_log("user-0001", "분유", at="2026-11-28 08:00", amount_ml=100, now=NOW)
    T.baby_log("user-0001", "분유", at="08:00", amount_ml=100, now=NOW)
    T.baby_log("user-0001", "분유", at="09:00", amount_ml=999, now=NOW)
    assert T.baby_undo("user-0001")["removed"]["ml"] == 999
    st = T.baby_stats("user-0001", days=7, now=NOW)
    assert len(st["days"]) == 7 and st["days"][-1]["ml"] == 100 and st["days"][-3]["ml"] == 100


def test_share_and_join(T):
    code = T.family_share("user-0001")["code"]
    assert T.family_join("user-dad1", code)["ok"]
    T.baby_log("user-dad1", "분유", at="10:00", amount_ml=90, now=NOW)
    assert T.baby_today("user-0001", now=NOW)["summary"]["ml"] == 90
    assert not T.family_join("user-gma1", code)["ok"]          # 한 번만
    T.family_forget("user-dad1")
    assert T.baby_today("user-0001", now=NOW)["summary"]["ml"] == 90   # 가족 기록은 남음
    assert not T.baby_today("user-dad1", now=NOW)["ok"]


def test_withdraw_health_consent_deletes(T):
    from ttaemachum import family
    T.baby_log("user-0001", "체온", value="37.0", health_consent="예", now=NOW)
    family.set_health_consent("user-0001", False)
    assert "체온" not in T.baby_today("user-0001", now=NOW)["markdown"]


def test_watch_low_feed_and_no_stool(T):
    N = "2026-11-30T20:00"
    T.baby_log("user-0001", "성장", value="5kg", health_consent="예", now=N)
    for h in ("07:00", "11:00", "15:00"):
        T.baby_log("user-0001", "분유", at=h, amount_ml=80, now=N)
    T.baby_log("user-0001", "쉬", at="17:00", now=N)
    r = T.baby_today("user-0001", now=N)
    kinds = {a["kind"] for a in r["alerts"]}
    assert {"stool", "feed_gap"} <= kinds and "먼저 알려" in r["markdown"]
    assert r["intake"]["status"] == "low"


def test_watch_quiet_when_ok(T):
    N = "2026-11-30T20:00"
    T.baby_log("user-0001", "성장", value="5kg", health_consent="예", now=N)
    for h in range(1, 20, 3):
        T.baby_log("user-0001", "분유", at=f"{h:02d}:00", amount_ml=150, now=N)
    T.baby_log("user-0001", "쉬응가", at="18:00", now=N)
    assert T.baby_today("user-0001", now=N)["alerts"] == []


def test_watch_yesterday_in_morning(T):
    T.baby_log("user-0001", "몸무게", value="5kg", health_consent="예", at="2026-11-28 09:00", now="2026-11-30T08:00")
    for h in range(0, 24, 3):
        T.baby_log("user-0001", "분유", at=f"2026-11-29 {h:02d}:00", amount_ml=30, now="2026-11-30T08:00")
    a = T.baby_today("user-0001", now="2026-11-30T08:00")["alerts"]
    assert any(x["kind"] == "feed" and "어제" in x["title"] for x in a)


def test_time_phrases():
    from datetime import datetime
    from ttaemachum.tools import _log_time as f
    nw = datetime(2026, 11, 30, 15, 0)
    for s, want in {"밤 12시": "11-30 00:00", "1시 반": "11-30 13:30", "1시간 30분 전": "11-30 13:30", "어제 밤 10시": "11-29 22:00",
                    "07:00": "11-30 07:00", "4시": "11-30 04:00", "저녁 6시": "11-29 18:00", "낮 12시": "11-30 12:00"}.items():
        assert f(s, nw).strftime("%m-%d %H:%M") == want, s


def test_kind_words():
    from ttaemachum.tools import _log_kind as k
    for s, want in {"해열제": "med", "콧물": "symptom", "병원 예약": "hospital", "물놀이": "play", "젖은 기저귀": "diaper_wet",
                    "유축한 모유 젖병": "pump", "38.2도": "temp", "토마토 이유식": "solid", "성장": "growth"}.items():
        assert k(s) == want, s


def test_concurrent_family_writes(T):
    import threading
    code = T.family_share("user-0001")["code"]
    T.family_join("user-dad1", code)
    def w(u):
        for _ in range(50):
            T.baby_log(u, "쉬", at="10:00", now=NOW)
    ts = [threading.Thread(target=w, args=(u,)) for u in ("user-0001", "user-dad1", "user-0001")]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert T.baby_today("user-0001", now=NOW)["summary"]["wet"] == 150


def test_undo_only_own_and_dangling_link(T):
    T.family_join("user-dad1", T.family_share("user-0001")["code"])
    T.baby_log("user-0001", "분유", amount_ml=100, now=NOW)
    T.baby_log("user-dad1", "분유", amount_ml=50, now=NOW)
    assert T.baby_undo("user-0001")["removed"]["ml"] == 100
    T.family_forget("user-0001", confirm="예")
    assert not T.baby_today("user-dad1", now=NOW)["ok"]       # 오류 대신 안내


def test_sleep_overlap_counted_once(T):
    T.baby_log("user-0001", "잠", at="10:00", minutes=60, now=NOW)
    T.baby_log("user-0001", "잠", at="10:30", now=NOW)
    T.baby_log("user-0001", "깸", at="11:30", now=NOW)
    assert T.baby_today("user-0001", now=NOW)["summary"]["sleep_min"] == 90


def _feed_day(T, now, ml, every=3):
    from datetime import datetime, timedelta
    t, nw = datetime(2026, 11, 30, 0, 0), datetime.fromisoformat(now)
    while t < nw:
        T.baby_log("user-0001", "분유", at=t.strftime("%Y-%m-%d %H:%M"), amount_ml=ml, now=now)
        t += timedelta(hours=every)


def test_intake_verdict_with_weight(T):
    N = "2026-11-30T21:00"
    T.baby_log("user-0001", "성장", value="5.8kg 60cm 남아", health_consent="예", at="2026-11-29 09:00", now=N)
    _feed_day(T, N, 120)                     # 8번 × 120 = 960 / 기준 870~1040
    iv = T.baby_today("user-0001", now=N)["intake"]
    assert iv["status"] in ("ok", "near_low", "near_high") and "5.8kg" in iv["basis"]
    md = T.baby_today("user-0001", now=N)["markdown"]
    assert "기준과 견주어" in md and "백분위" not in md or "100명 중" in md


def test_intake_low_and_no_duplicate(T):
    N = "2026-11-30T21:00"
    T.baby_log("user-0001", "몸무게", value="5.8kg", health_consent="예", at="2026-11-29 09:00", now=N)
    _feed_day(T, N, 50)
    r = T.baby_today("user-0001", now=N)
    assert r["intake"]["status"] == "low"
    assert r["markdown"].count("적어요") == 1


def test_intake_wide_without_weight(T):
    N = "2026-11-30T21:00"
    _feed_day(T, N, 100)
    assert T.baby_today("user-0001", now=N)["intake"]["status"] in ("need_weight", "wide_ok", "near_low", "low", "near_high")


def test_growth_position_needs_sex(T):
    r = T.baby_log("user-0001", "성장", value="5.8kg", health_consent="예", now=NOW)
    assert "남아·여아를 알려" in r["markdown"]
    r = T.baby_log("user-0001", "성장", value="6kg 61cm 여아", now=NOW)
    assert "100명 중" in r["markdown"]


def test_foods_split():
    from ttaemachum.tools import _foods
    assert _foods("사과랑 배") == ["사과", "배"] and _foods("당근과 양파") == ["당근", "양파"]
    assert _foods("포도") == ["포도"] and _foods("고구마 30g") == ["고구마"] and _foods("오이와 감자") == ["오이", "감자"]


def test_new_food_watch(T):
    T.family_remember("user-0001", birth_date="2026-05-01", consent="예")
    T.baby_log("user-0001", "이유식", value="쌀미음", at="2026-11-25 10:00", now=NOW)
    r = T.baby_log("user-0001", "이유식", value="쌀미음+당근", at="10:00", now=NOW)
    assert "처음 먹은 재료: **당근**" in r["markdown"] and "겹친" not in r["markdown"]
    r = T.baby_log("user-0001", "이유식", value="감자", at="11:00", now=NOW)
    assert "겹친" in r["markdown"]
    assert "처음 먹은" not in T.baby_log("user-0001", "이유식", value="당근", at="12:00", now=NOW)["markdown"]
    md = T.baby_today("user-0001", now=NOW)["markdown"]
    assert "관찰 중인 새 재료" in md and "당근: 1일째" in md


def test_solid_making_topic_verbatim():
    import re, os
    from ttaemachum.guide import TOPICS
    from ttaemachum import tools as T
    t = TOPICS["solid_making"]
    r = T.get_parenting_guide("2026-05-01", topic="이유식 준비물", as_of="2026-11-30")["markdown"]
    assert "준비물 체크리스트" in r and "search.shopping.naver.com" in r and "브랜드를 추천하지 않으며" in r
    assert "이유식" in T.get_parenting_guide("2026-05-01", topic="이유식", as_of="2026-11-30")["markdown"].splitlines()[0]
    if os.path.exists("/tmp/kdca/5470.txt"):
        both = "".join(re.sub(r"\s+", "", open(f"/tmp/kdca/{k}.txt").read()) for k in ("5470", "5212"))
        for x in t["always"] + [p for s in t["sections"] for p in s["points"]]:
            assert re.sub(r"\s+", "", x) in both, x


def test_review_regressions(T):
    from datetime import datetime
    from ttaemachum import family, guide
    from ttaemachum.tools import _log_time, _foods, _log_kind
    nw = datetime(2026, 11, 30, 14, 0)
    assert _log_time("밤 1시", nw).strftime("%m-%d %H:%M") == "11-30 01:00"
    assert _log_time("어제 밤 12시", nw).strftime("%m-%d %H:%M") == "11-30 00:00"
    assert _foods("오이랑 당근") == ["오이", "당근"] and _foods("소고기 30g 먹었어") == ["소고기"] and _foods("소고기죽") == ["소고기"]
    assert _log_kind("토요일 메모") == "memo"
    assert guide.find_topic("큐브 장난감 삼켰어요") == "swallow" and guide.find_topic("준비물") is None
    # 링크 부활 막기
    T.family_join("user-dad1", T.family_share("user-0001")["code"])
    T.family_forget("user-0001", confirm="예")
    T.family_remember("user-0001", birth_date="2026-10-01", consent="예")
    assert family.load_family("user-dad1")[1].get("children", []) == []
    # 동의 없이 메모에 건강 정보 X, 동의 철회
    assert not T.baby_log("user-0001", "분유", amount_ml=100, note="열 38.9도", now=NOW)["ok"]
    T.baby_log("user-0001", "체온", value="37", health_consent="예", now=NOW)
    T.baby_log("user-0001", "체온", value="37", health_consent="아니오", now=NOW)
    assert not any(l["kind"] == "temp" for l in family.load_family("user-0001")[1]["children"][0].get("logs", []))


def test_no_dehydration_alarm_while_sleeping(T):
    for h in ("2026-11-29 15:00", "2026-11-29 19:00", "2026-11-29 21:00"):
        T.baby_log("user-0001", "쉬", at=h, now="2026-11-30T04:00")
    T.baby_log("user-0001", "잠", at="2026-11-29 21:30", now="2026-11-30T04:00")
    assert not any(a["kind"] == "wet" for a in T.baby_today("user-0001", now="2026-11-30T04:00")["alerts"])


def test_sparse_day_not_judged(T):
    T.baby_log("user-0001", "분유", at="2026-11-29 10:00", amount_ml=180, now="2026-11-30T09:00")
    r = T.baby_today("user-0001", now="2026-11-30T09:00")
    assert not any(a["kind"] in ("feed", "feed_gap") for a in r["alerts"])


def test_baby_edit(T):
    T.baby_log("user-0001", "분유", at="15:00", amount_ml=120, now="2026-11-30T18:00")
    T.baby_log("user-0001", "분유", at="12:00", amount_ml=120, now="2026-11-30T18:00")
    r = T.baby_edit("user-0001", at="오후 3시", kind="분유", new_amount_ml=100, now="2026-11-30T18:00")
    assert r["ok"] and r["before"]["ml"] == 120 and r["after"]["ml"] == 100 and r["after"]["t"].endswith("15:00")
    assert T.baby_today("user-0001", now="2026-11-30T18:00")["summary"]["ml"] == 220
    r = T.baby_edit("user-0001", kind="분유", new_at="11:30", now="2026-11-30T18:00")   # 가장 최근 분유(15:00)
    assert r["after"]["t"].endswith("11:30")
    assert not T.baby_edit("user-0001", at="03:00", kind="분유", new_amount_ml=90, now="2026-11-30T18:00")["ok"]
    assert not T.baby_edit("user-0001", at="12:00", new_kind="체온", new_value="38", now="2026-11-30T18:00")["ok"]   # 동의 없음
    assert not T.baby_edit("user-0001", at="12:00", now="2026-11-30T18:00")["ok"]


def test_memory_code_fallback(T):
    import re
    r = T.family_remember(None, birth_date="2026-09-01", consent="예")
    code = r["user_key"]
    assert re.fullmatch(r"TT-[A-Z2-9]{8}", code) and code in r["markdown"]
    assert T.baby_log(code, "분유", amount_ml=100, now=NOW)["ok"]
    assert T.baby_today(code, now=NOW)["summary"]["ml"] == 100
    assert not T.family_remember(None, consent="예")["ok"]


def test_antipyretic_interval_and_alternation(T):
    N = "2026-11-30T23:30"
    m = T.baby_log("user-0001", "약", value="챔프시럽 5ml", at="20:00", health_consent="예", now=N)["markdown"]
    assert "다음에 또 먹인다면 00:00 이후" in m
    m = T.baby_log("user-0001", "약", value="타이레놀", at="22:30", now=N)["markdown"]
    assert "정해진 간격보다 자주 먹이면 약물 과량 위험" in m and "02:30 이후" in m
    m = T.baby_log("user-0001", "약", value="맥시부펜", at="23:00", now=N)["markdown"]
    assert "교차복용은 일반적으로 권장하지 않습니다" in m
    assert "ml" not in str([l.get("value") for l in __import__("ttaemachum.family", fromlist=["x"]).load_family("user-0001")[1]["children"][0]["logs"]])


def test_plain_fever_leads_with_home_care():
    from ttaemachum import tools
    m = tools.get_night_care(region="성남시 분당구", temperature_c=39.5, at="23:00", as_of="2026-11-30", birth_date="2025-05-30")["markdown"]
    assert "집에서 돌봐도 괜찮아요" in m and "체중에 맞춰" in m and "1회 양을 찾아 드려요" in m
    m = tools.get_night_care(region="성남시 분당구", temperature_c=38.5, at="23:00", as_of="2026-11-30", birth_date="2026-10-30")["markdown"]
    assert "집에서 돌봐도" not in m                       # 3개월 미만은 응급실이 먼저
    m = tools.get_crying_check("2025-05-30", temperature_c=38.6, as_of="2026-11-30")["markdown"]
    assert "집에서 돌봐도 괜찮아요" in m


def test_119_not_scary_when_no_danger():
    from ttaemachum import tools
    m = tools.get_night_care(region="성남시 분당구", temperature_c=39.5, at="23:00", as_of="2026-11-30", birth_date="2025-05-30")["markdown"]
    assert "바로 119" not in m and "그때 119" in m
    assert m.index("지금 문 연 곳") < m.index("그때 119") < m.index("집에서 이렇게")   # 답(문 연 곳) → 조건부 119 상자 → 집에서 돌보기
    c = tools.get_crying_check("2026-07-25", as_of="2026-11-30")["markdown"]
    assert "바로 연락할 신호" not in c and c.index("차례로 확인할 것") < c.index("그때 119")
    u = tools.get_crying_check("2026-10-30", temperature_c=38.3, as_of="2026-11-30")["markdown"]
    assert "바로" in u                                            # 3개월 미만 열은 그대로 바로 안내


def test_quick_phrases_parse_amounts(T):
    assert T.baby_log("user-0001", "분유 120", now="2026-12-01T08:00")["entry"]["ml"] == 120
    e = T.baby_log("user-0001", "수유120", now="2026-12-01T08:10")["entry"]
    assert e["kind"] == "formula" and e["ml"] == 120
    e = T.baby_log("user-0001", "모유 왼쪽 10분", now="2026-12-01T08:20")["entry"]
    assert e["kind"] == "breast" and e["min"] == 10 and e["side"] == "왼쪽" and "ml" not in e
    assert T.baby_log("user-0001", "분유", amount_ml=90, now="2026-12-01T08:30")["entry"]["ml"] == 90   # 따로 준 값이 우선


def test_place_report_moves_closed_to_back(T):
    r = T.place_report("서현365의원 문 닫았어")
    assert r["ok"] and r["status"] == "closed" and r["place"] == "서현365의원"
    m = T.get_night_care(region="성남시 분당구", temperature_c=39.5, at="23:00", as_of="2026-11-30", birth_date="2025-05-30")["markdown"]
    assert "부모 제보 1건: 문 닫음(확인 전" in m
    from ttaemachum import family
    assert family.report_for("서현365의원")["s"] == "closed_one"
    T.place_report("서현365의원 문 닫았어")
    assert family.report_for("서현365의원")["s"] == "closed"
    T.place_report("서현365의원", status="진료 받았어")
    assert family.report_for("서현365의원")["s"] == "open"
    assert T.place_report("산타마리24의원", status="진료 받았어")["status"] == "open"
    assert not T.place_report("뭐", status="그냥")["ok"]


def test_share_gives_forward_text(T):
    r = T.family_share("user-0001")
    assert r["code"] in r["forward_text"] and "복사" in r["markdown"]


def test_breast_timer_start_switch_stop(T):
    assert T.baby_log("user-0001", "수유 시작 왼쪽", now="2026-12-01T03:10")["timer"] == "breast_started"
    r = T.baby_log("user-0001", "반대쪽으로 바꿨어", now="2026-12-01T03:20")
    assert "10분 먹었어요" in r["markdown"] and "오른쪽 시작" in r["markdown"]
    r = T.baby_log("user-0001", "수유 끝", now="2026-12-01T03:28")
    assert r["entry"]["min"] == 8 and r["entry"]["side"] == "오른쪽" and "18분 먹었어요 (왼쪽 10분 + 오른쪽 8분)" in r["markdown"]
    s = T.baby_today("user-0001", now="2026-12-01T04:00")["summary"]
    assert s["feeds"] == 1 and s["breast_min"] == 18                 # 양쪽 이어 먹은 건 한 번
    assert not T.baby_log("user-0001", "다 먹었어", now="2026-12-01T03:40")["ok"]   # 시작 없이 끝
    assert "수유량" not in r["markdown"]                                 # 직수는 양 판단 줄을 붙이지 않는다


def test_stats_bar_graph_and_brief(T):
    from ttaemachum.dispatch import run_text
    for d in range(3):
        for h in (3, 9, 15, 21):
            T.baby_log("user-0001", "분유", amount_ml=100 + 10 * d, at=f"2026-11-2{7 + d}T{h:02d}:00", now="2026-12-01T09:00")
    t = run_text("baby_stats", {"user_key": "user-0001", "now": "2026-12-01T09:00"})[0]
    assert "### 하루 분유·유축량" in t and "▇▇▇▇▇▇▇▇▇▇ 480mL" in t and "| 날짜 |" not in t and "하루 평균" in t
    full = run_text("baby_stats", {"user_key": "user-0001", "detail": "full", "now": "2026-12-01T09:00"})[0]
    assert "| 날짜 |" in full


def _seed_week(T):
    for t in ("2026-11-29T09:00", "2026-11-29T12:10", "2026-11-29T15:05", "2026-11-29T18:00", "2026-11-30T09:00", "2026-11-30T12:00"):
        T.baby_log("user-0001", "분유", amount_ml=150, at=t, now="2026-11-30T15:20")
    T.baby_log("user-0001", "체온", value="38.6", at="2026-11-30T02:00", health_consent="예", now="2026-11-30T15:20")
    T.baby_log("user-0001", "약", value="챔프시럽", at="2026-11-30T02:10", now="2026-11-30T15:20")
    T.baby_log("user-0001", "체온", value="39.1", at="2026-11-30T07:00", now="2026-11-30T15:20")
    T.baby_log("user-0001", "증상", value="콧물, 기침", at="2026-11-30T08:00", now="2026-11-30T15:20")


def test_next_feed_prediction(T):
    _seed_week(T)
    r = T.baby_log("user-0001", "분유 120", now="2026-11-30T15:00")
    assert "다음 수유 예상: **18:00쯤**" in r["markdown"]
    assert "### 다음은 언제쯤" in T.baby_today("user-0001", now="2026-11-30T15:30")["markdown"]


def test_visit_summary(T):
    _seed_week(T)
    m = T.baby_visit_summary("user-0001", now="2026-11-30T15:30")["markdown"]
    assert "38℃ 이상 처음 기록: 오늘 02:00 (38.6℃)" in m and "가장 높았던 때: 오늘 07:00 (39.1℃)" in m
    assert "오늘 02:10 챔프시럽" in m and "콧물, 기침" in m and "진단이나 판정이 아니라" in m


def test_growth_trend(T):
    T.baby_log("user-0001", "성장", value="5.0kg 58cm", note="남자", at="2026-11-01T10:00", health_consent="예", now="2026-11-30T15:20")
    T.baby_log("user-0001", "성장", value="5.2kg 59cm", at="2026-11-29T10:00", now="2026-11-30T15:20")
    m = T.baby_growth("user-0001", now="2026-11-30T15:30")["markdown"]
    assert "### 몸무게 — 100명 중 몇 번째" in m and "▇" in m and "5.2kg" in m


def test_repeat_last_feed(T):
    r = T.baby_log("user-0001", "아까처럼", now=NOW)
    assert not r["ok"] and "지난 수유" in r["error"]
    T.baby_log("user-0001", "분유 140", at="12:00", now=NOW)
    T.baby_log("user-0001", "모유 왼쪽 12분", at="13:00", now=NOW)
    e = T.baby_log("user-0001", "분유 아까처럼", now=NOW)["entry"]
    assert e["kind"] == "formula" and e["ml"] == 140
    e = T.baby_log("user-0001", "분유", note="같은 양", now="2026-11-30T17:00")["entry"]
    assert e["ml"] == 140 and "note" not in e
    e = T.baby_log("user-0001", "똑같이", now="2026-11-30T19:00")["entry"]
    assert e["kind"] == "formula" and e["ml"] == 140


def test_memory_code_is_forgiving(T):
    from ttaemachum import family
    r = T.family_remember(None, birth_date="2026-09-01", consent="예")
    code = r["user_key"]
    raw = code[3:]
    assert "나와의 채팅" in r["markdown"]
    for k in (code.lower(), "TT" + raw, f"tt {raw[:4]} {raw[4:]}", f"내 코드 {code}", "TT_" + raw.lower()):
        assert family.norm_key(k) == code
        assert T.baby_log(k, "분유 100", now=NOW)["ok"], k
    assert family.norm_key("user-0001") == "user-0001"


def test_calendar_says_phone_reminds():
    from ttaemachum import tools
    md = tools.export_calendar("2026-09-01", as_of="2026-12-01")["markdown"]
    assert "전날 아침에 휴대폰이 먼저 알려" in md


def test_toddler_words_and_rows(T):
    T.family_remember("user-0002", birth_date="2025-03-10", consent="예")
    k = lambda w: T.baby_log("user-0002", w, now=NOW)["entry"]
    assert k("우유 200")["kind"] == "milk" and k("우유 200")["ml"] == 200
    assert k("유아식 반 그릇")["kind"] == "solid"
    e = k("변기에 쉬했어")
    assert e["kind"] == "diaper_wet" and e["note"] == "변기"
    r = T.baby_today("user-0002", now=NOW)
    md = r["markdown"]
    assert "| 우유 | 2번 · 400mL" in md and "밥(유아식)" in md and "| 수유 |" not in md
    assert "우유 200" in r["quick_replies"]
    assert T.baby_log("user-0002", "우유 아까처럼", now=NOW)["entry"]["ml"] == 200


def test_health_consent_asked_with_memory(T):
    r = T.family_remember(None, birth_date="2025-03-10", consent="예", health_consent="예")
    assert "건강 기록(체온·먹인 약" in r["markdown"]
    assert "우유 200" in r["markdown"] and "12개월까지 다 맞았어" in r["markdown"]
    assert T.baby_log(r["user_key"], "열 38.5", now=NOW)["entry"]["kind"] == "temp"


def test_vaccine_done_casual_phrases(T):
    T.family_remember("user-0003", birth_date="2025-03-10", consent="예")
    r = T.family_record("user-0003", "다 맞았어")
    assert r["status"] == "not_understood" and "저장하지 않았어요" in r["markdown"]
    assert not T.family_show("user-0003")["markdown"].count("다 맞았어")
    for phrase in ("12개월까지 다 맞았어", "돌까지 다 맞혔어", "6개월 접종 다 맞았어", "지금까지 다 맞았어"):
        r = T.family_record("user-0003", phrase)
        assert "알아듣지 못한" not in r["markdown"], phrase


def test_med_name_only_phrases(T):
    T.family_remember("user-0004", birth_date="2025-03-10", consent="예", health_consent="예")
    for said, name in (("맥시부펜 먹였어", "맥시부펜"), ("타이레놀 5ml 먹였어", "타이레놀"), ("챔프 줬어", "챔프")):
        e = T.baby_log("user-0004", said, now=NOW)["entry"]
        assert e["kind"] == "med" and e["value"] == name, said
        assert e.get("ml") == (5.0 if "5ml" in said else None), said


def test_code_guessing_is_throttled(T, monkeypatch):
    from ttaemachum import family
    monkeypatch.setattr(family, "CODE_FAIL_MAX", 3)
    r = T.family_remember(None, birth_date="2025-03-10", consent="예")
    good = r["user_key"]
    for i in range(3):
        assert not T.baby_today(f"TT-ZZZZZZ{i}{i}", now=NOW)["ok"]
    assert T.baby_today(good, now=NOW)["ok"]                     # 맞는 코드를 가진 가족은 막지 않는다
    out = T.baby_today("TT-ZZZZZZ99", now=NOW)                     # 틀린 코드만 잠시 멈춘다
    assert not out["ok"] and "10분" in (out.get("how_to_fix", "") + out.get("error", ""))


def test_med_amount_and_daily_max(T):
    T.family_remember("user-0005", birth_date="2025-03-10", consent="예", health_consent="예")
    T.baby_log("user-0005", "몸무게 11kg", at="2026-11-30 00:00", now=NOW)
    for at in ("00:30", "06:40", "12:50"):
        r = T.baby_log("user-0005", "맥시부펜 7ml 먹였어", at=at, now="2026-11-30T23:00")
    assert r["entry"]["ml"] == 7.0 and r["entry"]["value"] == "맥시부펜"
    assert "범위(16~28 mL) 안에 들어섰어요" in r["markdown"]
    r = T.baby_log("user-0005", "맥시부펜 7.5ml 먹였어", at="19:00", now="2026-11-30T23:00")
    assert "하루 최대(16~28 mL)를 넘었어요" in r["markdown"]
    r = T.baby_log("user-0005", "맥시부펜 먹였어", at="22:50", now="2026-11-30T23:00")
    assert "1일 최대 4회인데 넘었어요" in r["markdown"]
    assert "7mL" in T.baby_visit_summary("user-0005", now="2026-11-30T23:30")["markdown"]


def test_med_name_from_sentence(T):
    T.family_remember("user-0006", birth_date="2025-03-10", consent="예", health_consent="예")
    e = T.baby_log("user-0006", "열이 안 떨어져서 타이레놀 5ml 또 먹였어", now=NOW)["entry"]
    assert e["value"] == "타이레놀" and e["ml"] == 5.0
    e = T.baby_log("user-0006", "약", value="열 나서 맥시부펜 6ml", now=NOW)["entry"]
    assert e["value"] == "맥시부펜" and e["ml"] == 6.0


def test_symptom_text_kept_and_red_flag_warns(tmp_path, monkeypatch):
    import re
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    import importlib
    from ttaemachum import family, dispatch
    importlib.reload(family)
    r, _ = dispatch.run_text("family_remember", {"birth_date": "2025-09-01", "consent": "예", "health_consent": "예", "guardian": "예"})
    code = re.search(r"TT-[A-Z0-9]{8}", r).group(0)
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "기침해"})
    assert "증상 기침" in r
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "처져 있어"})
    assert "처져 있음" in r and "그때 119" in r
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "챔프시럽 3.5 먹였어"})
    assert "3.5mL" in r
    r, _ = dispatch.run_text("baby_visit_summary", {"user_key": code})
    assert "기침" in r and "처져 있음" in r and "챔프시럽 3.5mL" in r


def test_feed_with_refusal_words_stays_feed_and_breath_is_not_pee(tmp_path, monkeypatch):
    import re, importlib
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    from ttaemachum import family, dispatch
    importlib.reload(family)
    r, _ = dispatch.run_text("family_remember", {"birth_date": "2025-09-01", "consent": "예", "health_consent": "예", "guardian": "예"})
    code = re.search(r"TT-[A-Z0-9]{8}", r).group(0)
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "분유 60밖에 안 먹었어"})
    assert "분유 60mL" in r
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "숨 잘 쉬고 자"})
    assert "기록했어요" not in r


def test_unitless_med_amount_asks_to_confirm_and_spoon_kept(tmp_path, monkeypatch):
    import re, importlib
    monkeypatch.setenv("FAMILY_DIR", str(tmp_path))
    from ttaemachum import family, dispatch
    importlib.reload(family)
    r, _ = dispatch.run_text("family_remember", {"birth_date": "2025-09-01", "consent": "예", "health_consent": "예", "guardian": "예"})
    code = re.search(r"TT-[A-Z0-9]{8}", r).group(0)
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "챔프 2 먹였어"})
    assert "단위 없이" in r and "2mL" in r
    r, _ = dispatch.run_text("baby_log", {"user_key": code, "kind": "챔프 2스푼 먹였어"})
    assert "2스푼" in r and "단위 없이" not in r


def test_unknown_phrase_suggests_closest_kind():
    import pytest
    from ttaemachum import tools as T
    with pytest.raises(Exception) as e:
        T._log_kind("숨 잘 쉬고 자")
    assert "잠" in str(getattr(e.value, "hint", "") or getattr(e.value, "fix", "") or e.value.args)


def test_second_child_order_and_region_from_sibling(T):
    T.family_remember("user-0002", birth_date="2025-06-15", child="첫째", consent="예", region="하남시")
    r = T.family_remember("user-0002", birth_date="2026-09-01", child="둘째", consent="예")
    assert "둘째 · 경기도 하남시" in r["markdown"]


def test_med_name_only_in_note(T):
    T.family_remember("user-0001", birth_date="2026-09-01", consent="예", health_consent="예")
    r = T.baby_log("user-0001", "해열제", at="10:00", note="챔프시럽 3mL", now=NOW)
    assert "14:00 이후" in r["markdown"] and "어떤 약이었는지" not in r["markdown"]


def test_over_dose_warning(T):
    T.family_remember("user-0003", birth_date="2025-09-01", consent="예", health_consent="예")
    T.baby_log("user-0003", "성장", value="11kg", at="09:00", now=NOW)
    r = T.baby_log("user-0003", "해열제", at="10:00", note="챔프시럽 5mL", now=NOW)
    assert "많아요" in r["markdown"] and "3.5mL" in r["markdown"]
    r2 = T.baby_log("user-0003", "해열제", at="15:00", note="챔프시럽 3.5mL", now=NOW)
    assert "많아요" not in r2["markdown"]


def test_default_child_is_last_logged(T):
    T.family_remember("user-0004", birth_date="2025-06-15", child="첫째", consent="예")
    T.family_remember("user-0004", birth_date="2026-09-01", child="둘째", consent="예")
    T.baby_log("user-0004", "분유", amount_ml=120, child="둘째", at="13:00", now=NOW)
    r = T.baby_log("user-0004", "응가", at="14:00", now=NOW)
    assert r["ok"] and "둘째로 적었어요" in r["markdown"]
    r2 = T.baby_log("user-0005", "응가", at="14:00", now=NOW)


def test_vague_time_no_next_dose_and_empty_rows(T):
    T.family_remember("user-0001", birth_date="2026-09-01", consent="예", health_consent="예")
    r = T.baby_log("user-0001", "약", at="밤새", amount_ml=5, value="챔프시럽", now=NOW)
    md = r["markdown"]
    assert "'밤새'라고 하셔서" in md and "다음에 또 먹인다면" not in md and "먹인 시각을 알아야" in md
    md = T.baby_today("user-0001", now=NOW)["markdown"]
    assert "기록 없음" in md and "| 0번" not in md and "소변 0 · 대변 0" not in md


def test_undo_hint_only_on_first_log(T):
    T.family_remember("user-0001", birth_date="2026-09-01", consent="예")
    first = T.baby_log("user-0001", "분유", amount_ml=120, at="07:00", now=NOW)["markdown"]
    second = T.baby_log("user-0001", "분유", amount_ml=100, at="09:00", now=NOW)["markdown"]
    assert "방금 거 지워 줘" in first and "방금 거 지워 줘" not in second
