from ttaemachum import tools, howto, official


def test_find_task():
    assert howto.find_task("출생신고 어떻게 해?") == "birth_report"
    assert howto.find_task("부모급여 신청 어디서") == "birth_report"
    assert howto.find_task("검진 예약") == "checkup"
    assert howto.find_task("예방접종 어디서 맞아") == "vaccine"
    assert howto.find_task("첫만남이용권 쓰는 법") == "first_meet"
    assert howto.find_task("이사") is None


def test_all_sources_official():
    for t in howto.TASKS.values():
        assert t["sources"] and all(official.is_official(s) for s in t["sources"])
        assert t["bring"] and t["steps"] and t["links"]


def test_deadline_shown():
    r = tools.get_how_to("출생신고", "2026-11-20", as_of="2026-12-15")
    assert r["ok"] and r["task"] == "birth_report"
    assert "2026-12-19까지(4일 남음)" in r["markdown"]
    assert "### 준비물" in r["markdown"] and "**근거**" in r["markdown"]


def test_unknown_and_no_birth():
    r = tools.get_how_to("이사")
    assert r["ok"] and r["task"] is None and "고를 수 있는 일" in r["markdown"]
    r = tools.get_how_to("검진")
    assert r["task"] == "checkup" and "본인 부담" in r["markdown"]


def test_no_dosing():
    for k in howto.TASKS:
        md = tools.get_how_to(k)["markdown"]
        assert "mg" not in md and "용량" not in md


def test_leave_deadline():
    assert howto.find_task("아빠 출산휴가 언제까지") == "leave"
    assert howto.find_task("육아휴직 신청 어떻게") == "leave"
    r = tools.get_how_to("배우자 출산휴가", "2026-11-20", as_of="2026-12-15")
    assert "아빠 출산휴가를 쓸 수 있는 마지막 날 2027-03-19까지(94일 남음)" in r["markdown"]
    assert "30일 전까지" in r["markdown"] and "12개월" in r["markdown"]


def test_maternity_and_daycare():
    assert howto.find_task("엄마 출산휴가 급여 신청") == "maternity"
    assert howto.find_task("어린이집 입소대기 어떻게") == "daycare"
    md = tools.get_how_to("엄마 출산휴가")["markdown"]
    assert "90일" in md and "45일" in md and "12개월" in md
    md = tools.get_how_to("입소대기")["markdown"]
    assert "아이사랑" in md and "추천하거나 순위를 매기지는" in md


def test_2027_law_changes_birth_report():
    old = tools.get_how_to("출생신고", "2026-11-20", as_of="2026-12-15")["markdown"]
    new = tools.get_how_to("출생신고", "2027-02-01", as_of="2027-02-10")["markdown"]
    assert "60일까지 신청해야" in old and "신청 조항이 없어집니다" not in old
    assert "신청 조항이 없어집니다" in new and "60일까지 신청해야" not in new


def test_seoul_night_info():
    md = tools.get_night_care("서울 중랑구", detail="full")["markdown"]
    assert "우리아이 안심의원" in md and "news.seoul.go.kr" in md
    assert "우리아이 안심의원" not in tools.get_night_care("하남시", detail="full")["markdown"]
