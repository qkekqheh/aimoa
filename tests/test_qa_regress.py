"""실제 자료 QA(2026-11-29, 53개 질문)와 별도 검토에서 찾은 문제가 다시 생기지 않게 막는다."""
import unittest
from ttaemachum import tools as t, rules

A = "2026-11-29"


class QARegress(unittest.TestCase):
    def test_briefing_warns_passed_apply_deadline(self):
        md = t.get_briefing("2026-09-25", region="하남시", as_of=A)["markdown"]
        self.assertIn("⚠️ 지금 바로", md.split("###")[0])

    def test_deadline_today_and_birth_report_late_alert(self):
        md = t.get_benefit_deadlines("2026-10-01", birth_order=3, as_of=A)["markdown"]
        top = md.split("| 항목")[0]
        self.assertIn("출생신고 기한이 지났습니다", top)
        self.assertIn("오늘까지", top)
        self.assertIn("셋째", top)

    def test_checkup_note_not_about_vaccines(self):
        self.assertIn("영유아 건강검진은", rules.CHECKUP_NOTE)
        self.assertIn("예방접종은 다릅니다", rules.CHECKUP_NOTE)

    def test_urgent_hides_clinic_table(self):
        md = t.get_night_care(region="하남시", birth_date="2026-10-29", temperature_c=38.5, as_of=A, at="23:00", detail="full")["markdown"]
        self.assertNotIn("| 기관 |", md)
        self.assertIn("응급실", md)

    def test_night_lead_not_neighborhood_clinic(self):
        md = t.get_night_care(region="세종시", as_of="2026-12-02", at="02:00", detail="full")["markdown"]
        lead = next(l for l in md.splitlines() if l.startswith("**먼저 챙길 일**"))
        self.assertNotIn("가까운 소아청소년과로 가세요", lead)

    def test_peanut_question_leads_with_choking(self):
        md = t.get_parenting_guide(topic="땅콩 먹여도 돼?", birth_date="2025-06-01", as_of=A)["markdown"]
        lead = next(l for l in md.splitlines() if l.startswith("**먼저 챙길 일**"))
        self.assertIn("땅콩", lead)

    def test_fever_lead_fits_age(self):
        md = t.get_parenting_guide(topic="열나요", birth_date="2025-06-01", as_of=A)["markdown"]
        lead = next(l for l in md.splitlines() if l.startswith("**먼저 챙길 일**"))
        self.assertNotIn("3개월 미만", lead)

    def test_illness_topics_show_119_signs(self):
        for q in ("쌕쌕거려요", "토했어요", "수족구", "접종 후 다리가 부었어요"):
            md = t.get_parenting_guide(topic=q, birth_date="2026-08-01", as_of=A)["markdown"]
            self.assertIn("바로 119 신호", md, q)

    def test_vaccine_reaction_lead_is_whole_sentence(self):
        md = t.get_parenting_guide(topic="접종 후 다리가 부었어요", birth_date="2026-05-01", as_of=A)["markdown"]
        lead = next(l for l in md.splitlines() if l.startswith("**먼저 챙길 일**"))
        self.assertFalse(lead.split(": ", 1)[1].startswith("다만"))

    def test_teeth_lead_is_action(self):
        md = t.get_parenting_guide(topic="양치", birth_date="2026-03-01", as_of=A)["markdown"]
        lead = next(l for l in md.splitlines() if l.startswith("**먼저 챙길 일**"))
        self.assertIn("첫 이가 나온 후에는", lead)

    def test_flu_second_dose_four_weeks(self):
        r = t.get_next_dose("2025-12-01", vaccine="flu", first_dose_date="2026-11-01", as_of=A)
        self.assertEqual(r["items"][0]["earliest"], "2026-11-29")

    def test_gwangju_local_items_found(self):
        c = t.get_local_benefits("2026-06-01", "광주광역시 서구", as_of=A)["counts"]
        self.assertGreater(c["sido"], 0)

    def test_older_child_no_birth_report_hint(self):
        md = t.get_local_benefits("2023-05-01", "부산 해운대구", as_of=A, detail="short")["markdown"]
        self.assertNotIn("출생신고 어떻게 해?", md)

    def test_no_dead_end_childcare_suggestion(self):
        md = t.get_how_to(task="어린이집 입소대기")["markdown"]
        self.assertNotIn("우리 동네 국공립 어린이집", md)


class QARegress2(unittest.TestCase):
    def test_upcoming_retro_not_called_passed(self):
        md = t.get_local_benefits("2026-11-10", "세종시", as_of=A)["markdown"]
        line = next(l for l in md.splitlines() if "⚠️" in l)
        self.assertIn("남음", line)
        self.assertNotIn("지났습니다", line)

    def test_age_mismatch_filtered(self):
        md = t.get_local_benefits("2019-03-01", "대구 수성구", as_of=A, detail="short")["markdown"]
        self.assertNotRegex(md, r"- [^\n]*(보육|영유아|유치원)")
        md = t.get_local_benefits("2025-10-01", "서울 중랑구", as_of=A, detail="short")["markdown"]
        self.assertNotRegex(md, r"- [^\n]*(산후조리|산모|출산축하)")

    def test_keyword_matches_service_name(self):
        r = t.get_local_benefits("2026-11-10", "세종시", as_of=A, keyword="출산")
        for line in r["markdown"].splitlines():
            if line.startswith("- **") and "—" in line and "누구나" not in line and "만원" not in line:
                self.assertIn("출산", line.split("—")[0])
        self.assertIn("누구나 받는 것", r["markdown"])

    def test_holiday_open_clinic_and_closing_soon_last(self):
        r = t.get_night_care(region="하남시", as_of="2026-12-25", at="14:00", detail="full")
        names = [x["name"] for x in r["open_now"]]
        self.assertIn("새솔어린이병원", names)

    def test_same_gu_seoul_hospital(self):
        md = t.get_night_care(region="서울 중랑구", as_of="2026-12-01", at="22:00", detail="full")["markdown"]
        self.assertIn("우리아이 안심병원 서울의료원(24시간)", md)

    def test_region_question_on_top(self):
        md = t.get_night_care(region="광주", as_of=A, at="20:00", detail="full")["markdown"]
        self.assertIn("**먼저 알려 주세요**", md.split("###")[0])

    def test_school_entry_for_six_year_old(self):
        md = t.get_due_now("2020-09-01", as_of=A)["markdown"]
        self.assertIn("2027-03-01에 초등학교에 입학", md)
        self.assertIn("2026-12-20", md)
        self.assertNotIn("로타바이러스 백신은 예외", md)

    def test_online_birth_report(self):
        md = t.get_how_to(task="출생신고", birth_date="2026-11-20", as_of=A)["markdown"]
        self.assertIn("efamily.scourt.go.kr", md)


class NearbyTiered(unittest.TestCase):
    def test_tier_order_and_location(self):
        r = t.get_night_care(region="하남시", location="감일동", as_of="2026-11-30", at="15:00", detail="full")
        tiers = [x["tier"] for x in r["open_now"]]
        self.assertEqual(tiers, sorted(tiers))
        self.assertEqual(tiers[0], 0)
        self.assertTrue(all("감" in x["address"] for x in r["open_now"] if x["tier"] < 2))
        self.assertIn("1. 소아청소년과 전문의 의원", r["markdown"])

    def test_location_alone_finds_region(self):
        r = t.get_night_care(location="하남시 감일동", as_of="2026-11-30", at="15:00", detail="full")
        self.assertTrue(r["open_now"])

    def test_coords_give_distance(self):
        from ttaemachum import nightcare
        rows = [{"name": "가소아청소년과의원", "kind": "의원", "address": "x", "week": {"1": ["0900", "1800"]}, "lat": 37.52, "lon": 127.15},
                {"name": "나소아청소년과의원", "kind": "의원", "address": "y", "week": {"1": ["0900", "1800"]}, "lat": 37.60, "lon": 127.30}]
        got, _ = nightcare.open_now(rows, 1, 600, here=(37.60, 127.30), tiered=True)
        self.assertEqual(got[0]["name"], "나소아청소년과의원")
        self.assertEqual(got[0]["km"], 0.0)

    def test_live_parse_keeps_coords(self):
        from ttaemachum import live
        xml = ("<response><header><resultCode>00</resultCode></header><body><items><item><dutyName>가의원</dutyName>"
               "<dutyAddr>경기도 하남시 대청로 1</dutyAddr><dutyDivNam>의원</dutyDivNam><wgs84Lat>37.54</wgs84Lat>"
               "<wgs84Lon>127.21</wgs84Lon></item></items></body></response>")
        self.assertEqual(live.parse_clinics(xml)[0]["lat"], 37.54)

    def test_flu_word_goes_to_fever(self):
        from ttaemachum import guide
        self.assertEqual(guide.find_topic("독감"), "fever")
        self.assertEqual(guide.find_topic("독감 주사 맞고 부었어요"), "vaccine_reaction")


class RealCoords(unittest.TestCase):
    def test_data_has_coords(self):
        from ttaemachum import nightcare
        items = nightcare.load()["items"]
        self.assertGreater(sum("lat" in r for r in items) / len(items), 0.9)

    def test_spoken_place_gives_km_and_crosses_border(self):
        r = t.get_night_care(region="하남시", location="감일동", as_of="2026-11-30", at="21:30", detail="full")
        self.assertTrue(all("km" in x for x in r["open_now"]))
        self.assertTrue(any(x["address"].startswith("서울") for x in r["open_now"]))
        self.assertIn("이웃 시·군·구", r["markdown"])

    def test_coords_nearest_first_within_tier(self):
        r = t.get_night_care(region="서울 중랑구", lat=37.606, lon=127.093, as_of="2026-11-30", at="20:00", detail="full")
        for tr in set(x["tier"] for x in r["open_now"]):
            kms = [x["km"] for x in r["open_now"] if x["tier"] == tr]
            self.assertEqual(kms, sorted(kms))


class ClinicRefresh(unittest.TestCase):
    def test_refresh_replaces_and_guards(self):
        import json, os, tempfile
        from unittest import mock
        from ttaemachum import nightcare
        d = tempfile.mkdtemp(); path = os.path.join(d, "n.json")
        old = [{"name": f"의원{i}", "address": f"주소{i}"} for i in range(10)]
        json.dump({"data_date": "x", "items": old}, open(path, "w"))
        with mock.patch.object(nightcare, "DATA_PATH", path), mock.patch.object(nightcare, "HIRA_PATH", os.path.join(d, "h.json")), \
                mock.patch("ttaemachum.live.fetch_hira_peds", return_value=[]), \
                mock.patch("ttaemachum.live.fetch_all_er", return_value=[]), mock.patch("ttaemachum.live.fetch_all_pharmacies", return_value=[]):
            new = old[1:] + [{"name": "새의원", "address": "새주소"}]        # 하나 폐업, 하나 개업
            with mock.patch("ttaemachum.live.fetch_all_clinics", return_value=new):
                self.assertTrue(nightcare.refresh_now("k", path))
            names = {r["name"] for r in nightcare.load()["items"]}
            self.assertNotIn("의원0", names); self.assertIn("새의원", names)
            with mock.patch("ttaemachum.live.fetch_all_clinics", return_value=new[:3]):   # 크게 줄면 안 바꾼다
                self.assertFalse(nightcare.refresh_now("k", path))
            self.assertEqual(len(nightcare.load()["items"]), 10)

    def test_gwangju_jeonnam_in_data(self):
        from ttaemachum import nightcare
        sidos = {r["sido"] for r in nightcare.load()["items"]}
        self.assertIn("광주광역시", sidos); self.assertIn("전라남도", sidos)


class HiraJoin(unittest.TestCase):
    def test_hira_enrichment_and_tier(self):
        from ttaemachum import nightcare
        d = nightcare.load()
        self.assertGreater(sum(r.get("hira", False) for r in d["items"]) / len(d["items"]), 0.95)
        r = t.get_night_care(region="서울 중랑구", location="신내동", as_of="2026-11-30", at="15:00", detail="full")
        top = [x for x in r["open_now"] if x["tier"] == 3]
        self.assertTrue(all("종합" in x.get("cl", "") for x in top))
        self.assertFalse(any(x.get("cl") in ("요양병원", "정신병원", "한방병원") for x in r["open_now"]))


class PedsSpecialist(unittest.TestCase):
    def test_specialist_clinic_goes_to_tier1(self):
        from ttaemachum import nightcare
        r = {"name": "튼튼내과의원", "kind": "의원", "cl": "의원", "ykiho": "y1", "psdr": 1, "week": {"1": ["0900", "1800"]}}
        self.assertEqual(nightcare.tier(r), 0)
        self.assertEqual(nightcare.tier({**r, "psdr": 0}), 1)
        self.assertEqual(nightcare.tier({"name": "가소아청소년과의원", "kind": "의원"}), 0)

    def test_fill_psdr_stops_on_quota(self):
        import os, tempfile
        from unittest import mock
        from ttaemachum import nightcare
        path = os.path.join(tempfile.mkdtemp(), "p.json")
        calls = iter([2, RuntimeError("LIMITED NUMBER OF SERVICE REQUESTS EXCEEDS ERROR.")])
        def fake(key, y, timeout=10):
            v = next(calls)
            if isinstance(v, Exception):
                raise v
            return v
        with mock.patch.object(nightcare, "PSDR_PATH", path), mock.patch("ttaemachum.live.peds_specialists", fake):
            self.assertEqual(nightcare.fill_psdr("k", 5, ["a", "b", "c"]), 1)
            self.assertEqual(nightcare.psdr_cache()["a"], 2)


class ErPharmacy(unittest.TestCase):
    def test_er_and_pharmacy_shown_nearby(self):
        r = t.get_night_care(region="서울 중랑구", location="신내동", as_of="2026-11-29", at="22:30", detail="full")
        self.assertEqual(r["er"][0]["name"], "서울특별시서울의료원")
        self.assertTrue(r["pharmacies"])
        md = r["markdown"]
        self.assertIn("가까운 응급실", md); self.assertIn("지금 문 연 약국", md)
        self.assertIn("map.kakao.com/link/to/", md)
        self.assertIn("식약처 허가 용법에서 찾아 드려요", md)

    def test_urgent_shows_er_first_no_pharmacy(self):
        r = t.get_night_care(region="하남시", location="감일동", birth_date="2026-10-29", temperature_c=38.5, as_of=A, at="23:00", detail="full")
        md = r["markdown"]
        self.assertLess(md.find("### 가까운 응급실"), md.find("### 바로 119 신호"))
        self.assertFalse(r["pharmacies"])

    def test_gwangju_pharmacies_complete(self):
        from ttaemachum import nightcare
        import collections
        c = collections.Counter(x["sido"] for x in nightcare.load_pharmacy()["items"])
        self.assertGreater(c["광주광역시"], 500); self.assertGreater(c["전라남도"], 500)


class QARound3(unittest.TestCase):
    def test_er_near_without_location(self):
        r = t.get_night_care(region="하남시", as_of="2026-11-30", at="15:00", detail="full")
        self.assertTrue(r["er"]); self.assertLess(r["er"][0]["km_ref"], 10)
        self.assertNotIn("km", r["er"][0])          # 이용자 위치를 모르면 거리는 보여 주지 않는다

    def test_24h_shown_plainly(self):
        r = t.get_night_care(region="하남시", location="미사역", birth_date="2023-05-01", as_of="2026-12-01", at="01:00", detail="full")
        self.assertNotIn("00:00 (다음 날)", r["markdown"])

    def test_table_has_blank_line_before(self):
        md = t.get_night_care(region="하남시", location="감일동", as_of=A, at="22:00", detail="full")["markdown"]
        i = md.find("| 단계 |")
        self.assertEqual(md[i - 2:i], "\n\n")

    def test_dehydration_not_under_119(self):
        md = t.get_parenting_guide(topic="토했어요", birth_date="2024-06-01", as_of=A)["markdown"]
        block = md.split("### 바로 119 신호")[1].split("**")[0]
        self.assertNotIn("기저귀가 6시간", block)

    def test_ear_words_to_otitis(self):
        from ttaemachum import guide
        self.assertEqual(guide.find_topic("귀를 자꾸 만져요"), "otitis")

    def test_old_deadline_no_top_alert(self):
        md = t.get_briefing("2025-11-15", as_of=A)["markdown"]
        self.assertNotIn("⚠️ 지금 바로", md)

    def test_weekend_deadline_note(self):
        md = t.get_benefit_deadlines("2026-10-01", birth_order=1, as_of=A)["markdown"]
        self.assertNotIn("다음 평일까지", md)   # 늘어난다는 말은 하지 않는다(놓침 계산과 어긋나지 않게)

    def test_vaccine_reaction_severe_line_and_no_flu_count(self):
        md = t.get_parenting_guide(topic="접종 후 다리가 부었어요", birth_date="2026-05-01", as_of=A)["markdown"]
        self.assertIn("숨쉬기 힘들어하면 바로 119", md)
        self.assertNotIn("접종 횟수", md)


class QARound4(unittest.TestCase):
    def test_hepa2_hidden_until_hepa1(self):
        md = t.get_due_now("2025-05-29", as_of=A)["markdown"]
        self.assertIn("A형간염 1차", md)
        self.assertNotIn("A형간염 2차", md.split("### 기간이 지난")[0].split("### 곧")[0])

    def test_calendar_flu_two_dose_note(self):
        r = t.export_calendar("2026-05-29", as_of=A)
        self.assertIn("4주 뒤 2차", r.get("ics", "") + r.get("markdown", ""))

    def test_summary_clipped_no_reference_tail(self):
        md = t.get_local_benefits("2026-11-10", "세종시", as_of=A, keyword="출산")["markdown"]
        self.assertNotIn("※ 신청 당시", md)
        self.assertEqual(sum(1 for l in md.splitlines() if "건강보험 임신" in l), 1)

    def test_seoul_block_only_own_gu(self):
        md = t.get_night_care(region="서울 중랑구", as_of="2026-11-30", at="20:00", detail="full")["markdown"]
        self.assertIn("장스소아청소년과의원", md)
        self.assertNotIn("반포키즈", md)

    def test_quoted_lines_fit_age(self):
        md = t.get_parenting_guide(topic="열나요", birth_date="2025-06-01", as_of=A)["markdown"]
        self.assertNotIn("6개월 미만 영아에게는", md)

    def test_gwangju_naming(self):
        md = t.get_local_benefits("2026-06-01", "광주광역시 서구", as_of=A)["markdown"]
        self.assertNotIn("전라남도ㆍ시군", md)
        md = t.get_night_care(region="광주광역시 서구", as_of="2026-12-25", at="13:00", detail="full")["markdown"]
        self.assertNotIn("전남광주통합특별시", md.split("### 큰 병원")[0])


class RegionPhrasing(unittest.TestCase):
    def test_city_plus_gu(self):
        for q, exp in (("광주 서구", "광주광역시 서구"), ("수원 영통", "경기도 수원시"), ("성남 분당구", "경기도 성남시"),
                       ("청주 흥덕구", "충청북도 청주시"), ("광주 오포", "경기도 광주시"), ("경기도 하남시 감일동", "하남시")):
            md = t.get_local_benefits("2026-06-01", q, as_of=A, detail="short")["markdown"]
            self.assertIn(exp, md, q)

    def test_no_separator_or_cross_scope_dup(self):
        md = t.get_local_benefits("2025-10-25", "서울 은평구", as_of=A)["markdown"]
        self.assertNotIn("||", md)
        md = t.get_local_benefits("2027-01-28", "서울 강남구", as_of=A)["markdown"]
        self.assertEqual(sum(1 for l in md.splitlines() if "산모·신생아" in l), 1)

    def test_far_er_note(self):
        md = t.get_night_care(region="인천 옹진군", as_of="2026-11-30", at="10:00", detail="full")["markdown"]
        self.assertIn("먼저 119에 연락", md)


def test_moonlight_and_intake_notice():
    from ttaemachum.render import _intake, _place_line
    assert _intake("달빛어린이병원 운영형태 - 평일8시30분~23시 - 평일 22:00 접수") == "평일 22:00"
    assert _intake("접수시간: 평일 08:00~17:00") is None
    line = _place_line({"name": "연세소아과의원", "note": "달빛어린이병원 운영형태 - 평일 22:00 접수", "tel": "032-000-0000"}, "소아과 전문의")
    assert "🌙달빛어린이병원" in line and "평일 접수 22:00까지" in line


def test_fever_guide_calm_lead_and_alternation():
    from ttaemachum.dispatch import run_text
    t = run_text("get_parenting_guide", {"birth_date": "2025-06-15", "topic": "열이 날 때", "as_of": "2026-12-01"})[0]
    assert "**먼저**: 체온 숫자보다 아이의 컨디션이 더 중요합니다." in t
    t = run_text("get_parenting_guide", {"birth_date": "2025-06-15", "topic": "해열제 번갈아 먹여도 돼?", "as_of": "2026-12-01"})[0]
    assert "**먼저**: 미온수 마사지나 두 가지 해열제를 번갈아 쓰는 교차복용은 일반적으로 권장하지 않습니다." in t
    t = run_text("get_parenting_guide", {"birth_date": "2026-10-15", "topic": "열", "as_of": "2026-12-01"})[0]
    assert "**먼저**: 생후 3개월 미만" in t                                   # 3개월 미만은 그대로 응급 안내가 먼저
    t = run_text("get_parenting_guide", {"birth_date": "2026-05-15", "topic": "이유식 얼마나 먹여?", "as_of": "2026-12-01"})[0]
    assert "**먼저**: 하루 1회, 한두 숟가락" in t


def test_text_format_has_no_markdown_symbols():
    import re
    from ttaemachum.dispatch import run_text
    cases = [("get_night_care", {"region": "성남시 분당구", "temperature_c": 39.5, "at": "23:00", "as_of": "2026-11-30", "birth_date": "2025-05-30"}),
             ("get_med_dose", {"medicine": "맥시부펜", "birth_date": "2025-06-15", "weight_kg": 11, "as_of": "2026-12-01"}),
             ("get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-01"}),
             ("get_parenting_guide", {"birth_date": "2026-05-01", "topic": "이유식 준비물", "as_of": "2026-12-01"})]
    for tool, a in cases:
        for det in (None, "full"):
            t, err = run_text(tool, {**a, "format": "text", **({"detail": det} if det else {})})
            assert not err
            assert not [l for l in t.splitlines() if re.search(r"\*\*|^#|^\||^>|\]\(", l)], (tool, det)


def test_development_shows_next_checkup():
    from ttaemachum.dispatch import run_text
    t = run_text("get_parenting_guide", {"birth_date": "2025-06-15", "topic": "발달 체크", "as_of": "2026-12-01"})[0]
    assert "📅 영유아 건강검진 4차: 2026-12-15~2027-07-14 (D-14)" in t


def test_er_line_separates_kids_beds_from_general():
    from ttaemachum.render import _place_line
    l1 = _place_line({"name": "가병원", "beds": {"kids": 3, "general": 10, "at": "08:00"}}, "응급실")
    assert "응급실 병상 10개 · 소아 병상 3개(08:00 기준)" in l1                    # 두 숫자를 같이
    assert "소아 병상 꽉 참" in _place_line({"name": "나병원", "beds": {"kids": 0, "general": 10}}, "응급실")
    l3 = _place_line({"name": "다병원", "beds": {"kids": None, "general": 15}}, "응급실")
    assert "응급실 병상 15개 · 소아 병상 정보 없음" in l3
    assert "응급실 병상 꽉 참" in _place_line({"name": "라병원", "beds": {"kids": None, "general": -22}}, "응급실")
    assert "⚠️ 병원 공지" in _place_line({"name": "마병원", "kid_notices": ["[소아청소년과] 진료불가"]}, "응급실")
