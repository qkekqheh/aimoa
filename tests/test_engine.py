"""계산 엔진 검증. 실행: python -m unittest discover -s tests -v"""
import hashlib
import unittest
from datetime import date

from ttaemachum import rules, tools
from ttaemachum.dates import add_months, add_years, parse_date
from ttaemachum.engine import all_items, benefit_items, checkup_items, vaccine_items


def by_id(items):
    return {i.id: i for i in items}


class OfficialExamples(unittest.TestCase):
    """질병관리청 「2026년 국가예방접종 지침」 '접종 시기 기준'의 계산 예시를 그대로 재현한다."""

    birth = date(2026, 4, 25)

    def setUp(self):
        self.v = by_id(vaccine_items(self.birth))

    def test_bcg_within_4_weeks(self):
        # 2026-04-25 출생아의 결핵 접종(생후 4주 이내)은 출생일 포함 28일째인 2026-05-22까지
        self.assertEqual(self.v["bcg"].start, date(2026, 4, 25))
        self.assertEqual(self.v["bcg"].end, date(2026, 5, 22))

    def test_hepb3_at_6_months(self):
        # B형간염 3차(6개월)는 2026-10-25부터 2026-11-24까지
        self.assertEqual(self.v["hepb3"].start, date(2026, 10, 25))
        self.assertEqual(self.v["hepb3"].end, date(2026, 11, 24))

    def test_mmr2_at_4_to_6_years(self):
        # 홍역 2차(4~6세)는 2030-04-25부터 2032-04-24까지
        self.assertEqual(self.v["mmr2"].start, date(2030, 4, 25))
        self.assertEqual(self.v["mmr2"].end, date(2032, 4, 24))
        self.assertTrue(self.v["mmr2"].show_end)


class VaccineSchedule(unittest.TestCase):
    birth = date(2025, 6, 15)

    def setUp(self):
        self.v = by_id(vaccine_items(self.birth, scope="all"))

    def test_two_four_six_months(self):
        for vid in ("dtap1", "ipv1", "hib1", "pcv1", "rv1"):
            self.assertEqual((self.v[vid].start, self.v[vid].end), (date(2025, 8, 15), date(2025, 9, 14)))
        for vid in ("dtap2", "ipv2", "hib2", "pcv2", "rv2"):
            self.assertEqual((self.v[vid].start, self.v[vid].end), (date(2025, 10, 15), date(2025, 11, 14)))
        for vid in ("dtap3", "hib3", "pcv3", "hepb3"):
            self.assertEqual((self.v[vid].start, self.v[vid].end), (date(2025, 12, 15), date(2026, 1, 14)))

    def test_ranges(self):
        self.assertEqual((self.v["ipv3"].start, self.v["ipv3"].end), (date(2025, 12, 15), date(2027, 1, 14)))
        self.assertEqual((self.v["mmr1"].start, self.v["mmr1"].end), (date(2026, 6, 15), date(2026, 10, 14)))
        self.assertEqual((self.v["hepa1"].start, self.v["hepa1"].end), (date(2026, 6, 15), date(2027, 6, 14)))
        self.assertEqual((self.v["dtap4"].start, self.v["dtap4"].end), (date(2026, 9, 15), date(2027, 1, 14)))
        self.assertEqual((self.v["ijev3"].start, self.v["ijev3"].end), (date(2027, 6, 15), date(2028, 6, 14)))
        self.assertEqual((self.v["dtap5"].start, self.v["dtap5"].end), (date(2029, 6, 15), date(2031, 6, 14)))
        self.assertEqual(self.v["ijev4"].start, date(2031, 6, 15))
        self.assertFalse(self.v["ijev4"].show_end)              # 한 해만 적힌 항목은 시작일만 말한다
        self.assertEqual((self.v["tdap6"].start, self.v["tdap6"].end), (date(2036, 6, 15), date(2037, 6, 14)))
        self.assertEqual(self.v["hpv"].start, date(2037, 1, 1))    # 만 12세가 되는 해(출생연도 기준)
        self.assertIsNone(self.v["hpv"].end)

    def test_rota_limits(self):
        limit = self.v["rv_start_limit"]
        self.assertEqual(limit.end, date(2025, 9, 27))            # 생후 14주 6일 = 출생 + 104일
        self.assertIn("2025-07-27", limit.notes[0])               # 생후 6주
        self.assertIn("2026-02-15", limit.notes[0])               # 생후 8개월 0일

    def test_vaccine_choices(self):
        live = by_id(vaccine_items(self.birth, je_vaccine="live"))
        self.assertIn("ljev1", live)
        self.assertNotIn("ijev1", live)
        self.assertNotIn("rv3", by_id(vaccine_items(self.birth, rota_doses=2)))
        self.assertIn("rv3", by_id(vaccine_items(self.birth, rota_doses=3)))
        self.assertNotIn("tdap6", by_id(vaccine_items(self.birth, scope="preschool")))


class Checkups(unittest.TestCase):
    def test_windows(self):
        c = by_id(checkup_items(date(2025, 6, 15)))
        self.assertEqual((c["chk1"].start, c["chk1"].end), (date(2025, 6, 29), date(2025, 7, 20)))
        self.assertEqual((c["chk2"].start, c["chk2"].end), (date(2025, 10, 15), date(2026, 1, 14)))
        self.assertEqual((c["chk4"].start, c["chk4"].end), (date(2026, 12, 15), date(2027, 7, 14)))
        self.assertEqual((c["chk8"].start, c["chk8"].end), (date(2030, 12, 15), date(2031, 6, 14)))
        self.assertEqual((c["oral1"].start, c["oral1"].end), (date(2026, 12, 15), date(2027, 12, 14)))
        self.assertEqual((c["oral4"].start, c["oral4"].end), (date(2029, 12, 15), date(2030, 12, 14)))
        self.assertEqual(len(c), 12)


class Benefits(unittest.TestCase):
    def test_deadlines(self):
        b = by_id(benefit_items(date(2026, 11, 20), birth_order=1))
        self.assertEqual(b["retro_apply"].end, date(2027, 1, 18))     # 출생일 포함 60일째
        self.assertEqual(b["birth_report"].end, date(2026, 12, 19))
        self.assertEqual(b["first_meet"].end, date(2028, 11, 19))
        self.assertIn("200만원", b["first_meet"].title)
        self.assertIn("300만원", by_id(benefit_items(date(2026, 11, 20), 2))["first_meet"].title)

    def test_periods(self):
        b = by_id(benefit_items(date(2025, 6, 15)))
        self.assertEqual((b["parent_pay_0"].start, b["parent_pay_0"].end), (date(2025, 6, 15), date(2026, 5, 31)))
        self.assertEqual((b["parent_pay_1"].start, b["parent_pay_1"].end), (date(2026, 6, 1), date(2027, 5, 31)))
        self.assertEqual(b["child_allowance"].end, date(2038, 5, 31))  # 13세 생일(2038-06)의 전달

    def test_child_allowance_cohort(self):
        self.assertEqual(by_id(benefit_items(date(2017, 1, 1)))["child_allowance"].end, date(2029, 12, 31))
        self.assertNotIn("child_allowance", by_id(benefit_items(date(2016, 12, 31))))

    def test_only_current_rules_are_shown(self):
        # 부모급여·첫만남이용권·출생 기한은 현행 금액으로 말할 수 있는 2024년 이후 출생아만
        old = by_id(benefit_items(date(2023, 12, 31)))
        self.assertEqual(sorted(old), ["child_allowance"])
        new = by_id(benefit_items(date(2024, 1, 1)))
        self.assertIn("parent_pay_0", new)
        self.assertIn("first_meet", new)

    def test_old_deadlines_are_dropped(self):
        b = by_id(benefit_items(date(2025, 6, 15), as_of=date(2026, 12, 15)))
        self.assertNotIn("birth_report", b)       # 1년 넘게 지난 기한은 빼고
        self.assertIn("first_meet", b)            # 아직 남은 기한은 둔다

    def test_new_law_from_2027_01_21(self):
        before = by_id(benefit_items(date(2027, 1, 20)))
        after = by_id(benefit_items(date(2027, 1, 21)))
        self.assertIn("retro_apply", before)
        self.assertNotIn("retro_apply", after)    # 60일 신청 기한이 없어진다
        self.assertTrue(any("2027-01-21" in n for n in after["parent_pay_0"].notes))

    def test_month_end_and_leap_births(self):
        b = by_id(benefit_items(date(2025, 8, 31)))
        self.assertEqual(b["birth_report"].end, date(2025, 9, 30))
        self.assertEqual((b["parent_pay_1"].start, b["parent_pay_1"].end), (date(2026, 8, 1), date(2027, 7, 31)))
        leap = by_id(benefit_items(date(2024, 2, 29)))
        self.assertEqual(leap["child_allowance"].end, date(2037, 1, 31))   # 13세 생일 달(2월)의 전달
        self.assertEqual(leap["birth_report"].end, date(2024, 3, 28))


class DateEdges(unittest.TestCase):
    def test_month_end_births(self):
        # 없는 날짜는 다음 달 1일로 넘긴다(시작일을 하루라도 이르게 잡지 않는다)
        self.assertEqual(add_months(date(2025, 8, 31), 6), date(2026, 3, 1))
        self.assertEqual(add_months(date(2025, 1, 31), 1), date(2025, 3, 1))
        self.assertEqual(add_months(date(2025, 12, 31), 2), date(2026, 3, 1))
        self.assertEqual(add_months(date(2025, 10, 31), 1), date(2025, 12, 1))
        self.assertEqual(add_years(date(2024, 2, 29), 1), date(2025, 3, 1))
        self.assertEqual(add_years(date(2024, 2, 29), 4), date(2028, 2, 29))

    def test_first_birthday_vaccines_never_start_early(self):
        v = by_id(vaccine_items(date(2024, 2, 29)))
        self.assertEqual(v["mmr1"].start, date(2025, 3, 1))

    def test_parse_formats(self):
        for text in ("2025-06-15", "2025.6.15", "20250615", "2025년 6월 15일", "2025/06/15"):
            self.assertEqual(parse_date(text), date(2025, 6, 15))

    def test_windows_never_inverted(self):
        for birth in (date(2024, 2, 29), date(2025, 8, 31), date(2025, 12, 31), date(2026, 1, 30)):
            for it in all_items(birth, scope="all"):
                if it.end is not None:
                    self.assertLessEqual(it.start, it.end, (birth, it.id))


class ToolBehaviour(unittest.TestCase):
    def test_bad_inputs_return_friendly_errors(self):
        for bad in ("어제", "2025-13-40", "", "2001-01-01", "2030-01-01"):
            r = tools.get_child_schedule(bad, as_of="2026-12-15")
            self.assertFalse(r["ok"], bad)
            self.assertTrue(r["error"] and r["how_to_fix"])
        self.assertTrue(tools.get_due_now("2025-06-15", as_of="2026-12-15", je_vaccine="x")["ok"])   # 모르는 값은 기본값
        self.assertTrue(tools.get_child_schedule("2025-06-15", as_of="2026-12-15", rota_doses=5)["ok"])   # 0·2·3 밖이면 모름(0)으로

    def test_same_input_same_output(self):
        calls = [
            lambda: tools.get_child_schedule("2025-06-15", as_of="2026-12-15"),
            lambda: tools.get_due_now("2026-11-20", as_of="2026-12-15"),
            lambda: tools.get_benefit_deadlines("2026-11-20", as_of="2026-12-15", birth_order=2),
            lambda: tools.export_calendar("2026-11-20", as_of="2026-12-15", months_ahead=12),
        ]
        for call in calls:
            digests = {hashlib.sha256(repr(sorted(call().items())).encode()).hexdigest() for _ in range(5)}
            self.assertEqual(len(digests), 1)

    def test_expected_date(self):
        r = tools.get_due_now("2027-03-02", as_of="2026-12-15")
        self.assertTrue(r["ok"] and r["is_expected_date"])
        self.assertIn("출산 예정일", r["markdown"])

    def test_flu_season_only_for_eligible_births(self):
        covered = tools.get_due_now("2025-06-15", as_of="2026-12-15")["markdown"]
        self.assertIn("2026-2027절기", covered)
        too_young = tools.get_due_now("2026-11-20", as_of="2026-12-15")["markdown"]
        self.assertNotIn("2026-2027절기", too_young)
        after_season = tools.get_due_now("2025-06-15", as_of="2027-06-01")["markdown"]
        self.assertNotIn("2026-2027절기", after_season)


class DueView(unittest.TestCase):
    def test_rotavirus_not_offered_after_8_months(self):
        late = tools.get_due_now("2026-04-25", as_of="2027-01-15")["markdown"]
        past = late.split("### 기간이 지난 일")[1].split("###")[0]
        self.assertNotIn("로타바이러스 1차", past)
        early = tools.get_due_now("2026-04-25", as_of="2026-10-01")["markdown"]
        self.assertIn("2026-12-25(생후 8개월 0일)", early)

    def test_latest_lapsed_group_is_named(self):
        text = tools.get_due_now("2020-03-10", as_of="2026-11-28")["markdown"]
        self.assertIn("DTaP 5차(추가) · 폴리오 4차(추가) · MMR 2차 — 2026-03-09에 기간이 끝났어요", text)

    def test_no_hidden_end_dates_leak(self):
        # 종료일을 근거 있게 말할 수 없는 항목은 남은 날·지난 날을 세지 않는다
        r = tools.get_child_schedule("2019-11-01", as_of="2026-12-15", scope="all")
        for item in r["items"]:
            if item["end"] is None and item["status"] != "예정":
                self.assertIsNone(item["days"], item["id"])

    def test_hpv_uses_birth_year(self):
        text = tools.get_due_now("2014-11-20", as_of="2026-06-01")["markdown"]
        self.assertIn("HPV 1·2차", text.split("### 지금 권장 기간인")[1].split("###")[0])


class NextDose(unittest.TestCase):
    """1차 접종일로 다음 접종일 계산. 근거: 「예방접종의 실시기준 및 방법」 별표1, 지침의 백신별 다음 접종 간격."""

    def rows(self, vaccine, first, birth="2025-06-15"):
        r = tools.get_next_dose(birth, vaccine, first, as_of="2026-12-15")
        self.assertTrue(r["ok"], r)
        return {i["title"]: i for i in r["items"]}, r["markdown"]

    def test_hepatitis_a_second_dose(self):
        rows, text = self.rows("hepa", "2026-08-03")
        self.assertEqual(rows["A형간염 2차"]["earliest"], "2027-02-03")      # 1차 뒤 6개월(같은 날짜)
        self.assertIn("2027-02-03 ~ 2027-08-03", text)                        # 6~12개월
        self.assertIn("2028-02-03", text)                                     # 6~18개월(박타)
        self.assertEqual(rows["A형간염 2차"]["days"], 50)

    def test_japanese_encephalitis(self):
        rows, _ = self.rows("일본뇌염 불활성화", "2026-07-01")
        self.assertEqual(rows["일본뇌염(불활성화) 2차"]["earliest"], "2026-08-01")       # 1차 뒤 1개월
        self.assertEqual(rows["일본뇌염(불활성화) 3차(추가)"]["earliest"], "2027-07-01")  # 1차 뒤 1년
        rows, _ = self.rows("je_live", "2026-07-01")
        self.assertEqual(rows["일본뇌염(생백신) 2차"]["earliest"], "2027-07-01")          # 1차 뒤 12개월

    def test_influenza_second_dose(self):
        rows, _ = self.rows("독감", "2026-10-05")
        self.assertEqual(rows["인플루엔자 2차"]["earliest"], "2026-11-02")   # 1차 뒤 4주
        self.assertEqual(rows["인플루엔자 2차"]["status"], "지금")

    def test_missing_day_rolls_forward(self):
        rows, _ = self.rows("hepa", "2026-08-31")
        self.assertEqual(rows["A형간염 2차"]["earliest"], "2027-03-01")      # 2월 31일은 없으므로 3월 1일

    def test_refuses_what_it_cannot_ground(self):
        early = tools.get_next_dose("2025-06-15", "hepa", "2026-05-03", as_of="2026-12-15")
        self.assertFalse(early["ok"])                       # 1차가 최소 접종 연령(12개월)보다 이름
        self.assertIn("2026-06-15", early["error"])
        late = tools.get_next_dose("2023-01-10", "je_inactivated", "2025-06-01", as_of="2026-12-15")
        self.assertFalse(late["ok"])                        # 표준 시기보다 늦게 시작: 횟수가 달라질 수 있음
        other = tools.get_next_dose("2025-06-15", "DTaP", "2026-07-01", as_of="2026-12-15")
        self.assertFalse(other["ok"])
        self.assertIn("의료기관", other["error"])
        self.assertFalse(tools.get_next_dose("2025-06-15", "hepa", "2025-01-01", as_of="2026-12-15")["ok"])
        self.assertFalse(tools.get_next_dose("2027-03-02", "hepa", "2028-04-01", as_of="2026-12-15")["ok"])


class Filters(unittest.TestCase):
    def test_category_filter(self):
        r = tools.get_due_now("2025-06-15", as_of="2026-12-15", category="접종")
        self.assertEqual({i["category"] for i in r["items"]}, {"접종"})
        r = tools.get_child_schedule("2025-06-15", as_of="2026-12-15", category="checkup")
        self.assertEqual({i["category"] for i in r["items"]}, {"검진"})
        self.assertNotIn("### 출생신고와 지원금", r["markdown"])
        self.assertTrue(tools.get_due_now("2025-06-15", as_of="2026-12-15", category="x")["ok"])   # 모르는 분야면 전체

    def test_expected_date_speaks_from_birth(self):
        text = tools.get_due_now("2027-03-02", as_of="2026-12-15")["markdown"]
        self.assertIn("기준일 2026-12-15에서 77일 뒤", text)
        self.assertIn("출생 30일 뒤까지", text)
        self.assertNotIn("일 남음", text)

    def test_out_of_range_message(self):
        r = tools.get_due_now("2013-12-15", as_of="2026-12-15")
        self.assertFalse(r["ok"])                           # 만 13세 생일부터는 범위 밖
        self.assertTrue(tools.get_due_now("2013-12-16", as_of="2026-12-15")["ok"])
        self.assertNotIn("as_of", r["error"] + r["how_to_fix"])


class CalendarFile(unittest.TestCase):
    def setUp(self):
        self.r = tools.export_calendar("2026-11-20", as_of="2026-12-15", months_ahead=12)

    def test_structure(self):
        ics = self.r["ics"]
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"))
        self.assertTrue(ics.endswith("END:VCALENDAR\r\n"))
        self.assertEqual(ics.count("BEGIN:VEVENT"), self.r["event_count"])
        self.assertEqual(ics.count("BEGIN:VEVENT"), ics.count("END:VEVENT"))
        self.assertGreater(self.r["event_count"], 5)

    def test_lines_fit_75_octets_and_uids_unique(self):
        lines = self.r["ics"].split("\r\n")
        self.assertTrue(all(len(l.encode("utf-8")) <= 75 for l in lines))
        uids = [l for l in lines if l.startswith("UID:")]
        self.assertEqual(len(uids), len(set(uids)))

    def test_folded_lines_never_end_with_space(self):
        # 줄 끝 공백은 복사할 때 사라지기 쉽다. 접힌 줄이 공백으로 끝나지 않아야 한다.
        lines = self.r["ics"].split("\r\n")
        self.assertTrue(any(l.startswith(" ") for l in lines))      # 접힌 줄이 실제로 있다
        self.assertFalse([l for l in lines if l.endswith((" ", "\t"))])

    def test_fold_keeps_content(self):
        from ttaemachum.ics import _fold
        samples = ["DESCRIPTION:" + "가나다 라마 " * 20, "X:" + "a " * 80, "X:" + "가" * 30 + " " * 40 + "나" * 10,
                   "X:" + " " * 100, "SUMMARY:짧은 줄"]
        for s in samples:
            folded = _fold(s)
            self.assertEqual(folded.replace("\r\n ", ""), s)          # 펼치면 원래 줄
            parts = folded.split("\r\n")
            self.assertTrue(all(len(p.encode("utf-8")) <= 75 for p in parts))
            if s.endswith(" " * 100):
                continue                                              # 공백뿐인 줄은 옮길 데가 없다
            self.assertFalse([p for p in parts[:-1] if p.endswith(" ")], s)

    def test_open_windows_get_a_last_day_event(self):
        titles = [e["title"] for e in self.r["events"]]
        self.assertIn("[접종 권장 기간 끝] BCG(결핵) 1회", titles)
        self.assertIn("[접종 권장 기간 끝] B형간염 1차", titles)
        self.assertEqual(self.r["event_count"], 16)

    def test_events_within_window(self):
        for e in self.r["events"]:
            self.assertGreaterEqual(e["date"], "2026-12-15")
            self.assertLessEqual(e["date"], "2027-12-15")


class InputGuards(unittest.TestCase):
    """이상한 입력에도 멈추지 않고 안내 문장을 돌려주는지."""

    def test_two_digit_year_is_read_as_2000s_not_year_25(self):
        r = tools.get_due_now("25-06-15", "2026-12-15")
        self.assertTrue(r["ok"])
        self.assertEqual(r["birth_date"], "2025-06-15")
        r = tools.get_due_now("125-06-15", "2026-12-15")
        self.assertFalse(r["ok"])

    def test_year_out_of_range(self):
        for birth, as_of in (("9999-01-01", "2026-12-15"), ("1899-12-31", "1900-06-01"),
                             ("2025-06-15", "9999-12-15"), ("99999999999-01-01", "2026-12-15")):
            r = tools.get_child_schedule(birth, as_of)
            self.assertFalse(r["ok"], (birth, as_of))
        self.assertIn("1900~2200년", tools.get_due_now("2025-06-15", "2201-01-01")["error"])

    def test_far_future_first_dose_does_not_crash(self):
        r = tools.get_next_dose("2025-06-15", "hepa", "9999-08-01", "2026-12-15")
        self.assertFalse(r["ok"])

    def test_zero_means_not_given(self):
        base = tools.get_due_now("2026-11-20", "2026-12-15")
        for zero in (0, "0"):
            self.assertEqual(tools.get_due_now("2026-11-20", "2026-12-15", days_ahead=zero)["days_ahead"], 90)
            self.assertEqual(tools.export_calendar("2026-11-20", "2026-12-15", months_ahead=zero)["months_ahead"], 12)
            self.assertEqual(tools.get_due_now("2026-11-20", "2026-12-15", birth_order=zero)["markdown"],
                             base["markdown"])
        self.assertEqual(tools.get_due_now("2026-11-20", "2026-12-15", birth_order=-1)["markdown"], base["markdown"])   # 엉뚱한 값은 기본값

    def test_next_dose_for_unborn_child_says_why(self):
        r = tools.get_next_dose("2027-03-02", "hepa", "2028-04-01", "2026-12-15")
        self.assertFalse(r["ok"])
        self.assertIn("기준일 2026-12-15보다 뒤", r["error"])

    def test_next_dose_with_planned_first_dose_is_marked(self):
        r = tools.get_next_dose("2025-06-15", "hepa", "2026-12-22", "2026-12-15")
        self.assertTrue(r["ok"])
        self.assertTrue(r["first_dose_planned"])
        self.assertIn("맞을 예정인 날로 보고 계산했습니다", r["markdown"])
        self.assertEqual(r["items"][0]["earliest"], "2027-06-22")
        done = tools.get_next_dose("2025-06-15", "hepa", "2026-08-03", "2026-12-15")
        self.assertFalse(done["first_dose_planned"])
        self.assertNotIn("맞을 예정인 날", done["markdown"])

    def test_calendar_for_due_date_counts_from_due_date(self):
        r = tools.export_calendar("2027-03-02", "2026-12-15", months_ahead=6)
        self.assertIn("출산 예정일: 2027-03-02", r["markdown"])
        self.assertIn("예정일부터 6개월", r["markdown"])
        dates = [e["date"] for e in r["events"]]
        self.assertEqual(min(dates), "2027-03-02")
        self.assertLessEqual(max(dates), "2027-09-02")
        self.assertEqual(r["event_count"], 12)

    def test_schedule_without_sources_has_no_empty_heading(self):
        r = tools.get_child_schedule("2015-03-01", "2026-12-15", category="benefit")
        self.assertTrue(r["ok"])
        self.assertNotIn("**근거**", r["markdown"])
        self.assertFalse(r["markdown"].endswith("\n"))

    def test_unexpected_error_becomes_guidance(self):
        from ttaemachum import dispatch

        def boom(birth_date, as_of=None):
            raise OverflowError("boom")

        original = dispatch.TOOL_FUNCS["get_due_now"]
        dispatch.TOOL_FUNCS["get_due_now"] = boom
        try:
            text, failed = dispatch.run_text("get_due_now", {"birth_date": "2025-06-15"})
        finally:
            dispatch.TOOL_FUNCS["get_due_now"] = original
        self.assertTrue(failed)
        self.assertTrue(text.startswith("처리하지 못했습니다"))


class AnswerGuides(unittest.TestCase):
    """모델이 요약·제안을 따로 지어내지 않아도 되게, 도구가 붙이는 줄들."""

    def test_first_line_orders_by_end_date(self):
        md = tools.get_due_now("2026-11-20", "2026-12-15")["markdown"]
        line = [l for l in md.splitlines() if l.startswith("**먼저 챙길 일**")][0]
        self.assertEqual(line, "**먼저 챙길 일**: BCG(결핵) 1회 — 2026-12-17까지(2일 남음), "
                               "그다음 출생신고 · B형간염 1차 — 2026-12-19까지(4일 남음). 접종은 이미 맞혔다면 넘어가세요.")
        self.assertLess(md.index("**먼저 챙길 일**"), md.index("### 기한이 가까운 일"))

    def test_first_line_for_due_date(self):
        md = tools.get_due_now("2027-03-02", "2026-12-15")["markdown"]
        self.assertIn("**태어나면 먼저 챙길 일**: BCG(결핵) 1회 — 2027-03-29까지(출생 27일 뒤까지)", md)
        self.assertNotIn("이미 맞혔다면", md.split("\n\n")[2])

    def test_first_line_falls_back_to_next_start(self):
        md = tools.get_due_now("2026-09-01", "2026-12-15", days_ahead=30)["markdown"]
        self.assertIn("**다음에 챙길 일**: 영유아 건강검진 2차 — 2027-01-01부터(D-17).", md)
        # 기간 안에 끝나는 일이 없으면 지금 할 수 있는 일 가운데 가장 먼저 끝나는 것을 보여 준다
        open_now = tools.get_due_now("2026-05-12", "2026-12-15", days_ahead=30)["markdown"]
        self.assertIn("**먼저 챙길 일**: 폴리오 3차 — 2027-12-11까지(361일 남음).", open_now)
        quiet = tools.get_due_now("2026-09-11", "2026-12-15", days_ahead=7)["markdown"]
        self.assertNotIn("챙길 일**:", quiet)

    def test_older_child_is_not_asked_about_infant_checkups(self):
        md = tools.get_due_now("2015-03-01", "2026-12-15")["markdown"]
        self.assertNotIn("영유아 건강검진 8차 —", md)
        self.assertNotIn(rules.CHECKUP_NOTE, md)
        self.assertNotIn("어디서(검진)", md)
        self.assertIn("만 11세, 생후 141개월", md)

    def test_missed_boosters_still_shown_to_older_child(self):
        md = tools.get_due_now("2018-03-01", "2026-12-15")["markdown"]
        self.assertIn("DTaP 5차(추가) · 폴리오 4차(추가) · MMR 2차 —", md)

    def test_fallback_headline_considers_benefit_deadline(self):
        md = tools.get_due_now("2026-11-05", "2026-12-15", days_ahead=7)["markdown"]
        self.assertIn("**먼저 챙길 일**: 아동수당·부모급여 신청(태어난 달부터 받는 기한) — 2027-01-03까지(19일 남음).", md)

    def test_2017_child_allowance_note_matches_table(self):
        md = tools.get_benefit_deadlines("2017-01-01", "2026-12-15")["markdown"]
        self.assertIn("2029-12분까지", md)
        self.assertIn("2017년에 태어난 아이는 특례로 2026년부터 2029년까지 나이와 관계없이 매달 받습니다", md)
        self.assertNotIn("특례", tools.get_benefit_deadlines("2018-01-01", "2026-12-15")["markdown"])

    def test_flu_out_of_season_in_schedule(self):
        md = tools.get_child_schedule("2025-06-15", "2027-06-20")["markdown"]
        self.assertIn("| 인플루엔자 매년 | 매년 가을 절기 |", md)
        md = tools.get_child_schedule("2025-06-15", "2026-12-15")["markdown"]
        self.assertIn("| 인플루엔자 매년 | 지금 가능 |", md)

    def test_follow_ups(self):
        def asks(md):
            lines = md.splitlines()
            i = lines.index("### 이어서 물어볼 수 있어요")
            out = []
            for l in lines[i + 1:]:
                if not l.startswith("- "):
                    break
                out.append(l[2:].split(" — ")[0])
            return out
        self.assertEqual(asks(tools.get_due_now("2025-06-15", "2026-12-15")["markdown"]),
                         ['"A형간염 1차를 ○월 ○일에 맞았어요"', '"○개월 접종까지 다 맞았어요"', '"캘린더에 넣어 줘"'])
        self.assertEqual(asks(tools.get_due_now("2026-11-20", "2026-12-15")["markdown"]),
                         ['"캘린더에 넣어 줘"', '"전체 일정표 보여 줘"'])
        self.assertEqual(asks(tools.get_child_schedule("2025-06-15", "2026-12-15", detail="full")["markdown"]),
                         ['"A형간염 1차를 ○월 ○일에 맞았어요"', '"○개월 접종까지 다 맞았어요"', '"지금 챙길 일 알려 줘"'])
        # 기록을 알려 주면 '맞았어요'를 다시 권하지 않는다
        self.assertEqual(asks(tools.get_due_now("2025-06-15", "2026-12-15", done="생후 12개월까지")["markdown"]),
                         ['"A형간염 1차를 ○월 ○일에 맞았어요"', '"캘린더에 넣어 줘"', '"전체 일정표 보여 줘"'])
        self.assertEqual(asks(tools.get_due_now("2025-06-15", "2026-12-15", detail="short")["markdown"]),
                         ['"자세히 보여 줘"', '"캘린더에 넣어 줘"', '"전체 일정표 보여 줘"'])
        self.assertEqual(asks(tools.get_child_schedule("2025-06-15", "2026-12-15", category="checkup")["markdown"]),
                         ['"자세히 보여 줘"', '"지금 챙길 일 알려 줘"', '"캘린더에 넣어 줘"'])
        self.assertEqual(asks(tools.get_benefit_deadlines("2026-11-20", "2026-12-15")["markdown"]),
                         ['"출생신고 어떻게 해?"', '"○○시에 살아요"', '"캘린더에 넣어 줘"'])
        self.assertEqual(asks(tools.get_next_dose("2025-06-15", "hepa", "2026-08-03", "2026-12-15")["markdown"]),
                         ['"지금 챙길 일 알려 줘"', '"전체 일정표 보여 줘"'])
        self.assertNotIn("이어서 물어볼", tools.export_calendar("2026-11-20", "2026-12-15")["markdown"])

    def test_money_lost_after_60_days(self):
        def note(birth):
            items = {i.id: i for i in benefit_items(date.fromisoformat(birth), 1)}
            return " ".join(items["retro_apply"].notes) if "retro_apply" in items else None
        self.assertIn("기한 다음 날(2027-01-19) 신청하면 2026-11·2026-12분 부모급여 200만원과 아동수당 20만원, "
                      "모두 220만원을 받지 못합니다", note("2026-11-20"))
        self.assertIn("2026-01·2026-02·2026-03분 부모급여 300만원과 아동수당 30만원, 모두 330만원", note("2026-01-31"))
        self.assertIn("2027-01·2027-02분", note("2027-01-20"))   # 개정법 시행 전 출생아는 종전 규정(부칙 제3조)
        self.assertIsNone(note("2027-01-21"))
        self.assertIn("220만원", tools.get_benefit_deadlines("2026-11-20", "2026-12-15", 2)["markdown"])
        late = tools.get_benefit_deadlines("2026-07-10", "2026-12-15")["markdown"]   # 기한이 이미 지난 경우
        self.assertIn("기한이 지났으니 아직 신청하지 않았다면 이번 달 말일(", late)
        self.assertNotIn("기한 다음 날", late)

    def test_law_change_note_filter_is_not_fooled_by_dates(self):
        # 2026-11-22 출생아의 기한 다음 날은 2027-01-21이지만, 법 개정 안내로 잘못 끌려 나오면 안 된다
        md = tools.get_due_now("2026-11-22", "2026-11-28", days_ahead=30)["markdown"]
        self.assertNotIn("아동수당·부모급여는 표의 날짜까지", md)
        md6 = tools.get_due_now("2027-03-02", "2026-12-15")["markdown"]
        self.assertIn("개정 아동수당법", md6)
        self.assertIn("지급 절차가 바뀌며", md6)

    def test_passed_benefit_deadlines_are_listed_and_ordered(self):
        md = tools.get_due_now("2026-03-01", "2026-12-15", category="benefit")["markdown"]
        self.assertIn("- 출생신고 — 2026-03-31에 기간이 끝났어요", md)
        self.assertNotIn("예방접종도우미", md.split("### 기간이 지난 일")[1].split("###")[0])
        self.assertIn("아동수당·부모급여를 아직 신청하지 않았다면 바로 신청하세요", md)
        md = tools.get_due_now("2026-07-10", "2026-12-15")["markdown"]
        past = md.split("### 기간이 지난 일 (했는지 확인하세요)")[1].split("\n\n")[0]
        ends = [l.split(" — ")[1][:10] for l in past.splitlines() if "에 기간이 끝났어요" in l]
        self.assertEqual(ends, sorted(ends))

    def test_no_trailing_newline_without_sources(self):
        md = tools.get_benefit_deadlines("2015-03-01", "2026-12-15")["markdown"]
        self.assertFalse(md.endswith("\n"))


class Records(unittest.TestCase):
    """이용자가 말한 '이미 맞은 접종·받은 검진'."""

    birth, as_of = date(2025, 6, 15), date(2026, 12, 15)

    def ids(self, done):
        from ttaemachum.records import read_done
        items = all_items(self.birth, as_of=self.as_of, scope="all")
        return read_done(done, items, self.birth, self.as_of)

    def test_phrases(self):
        r = self.ids("B형간염, BCG")
        self.assertEqual(sorted(r.ids), ["bcg", "hepb1", "hepb2", "hepb3"])
        self.assertEqual(r.applied, ["B형간염(지금까지 시작된 차수 모두)", "BCG(지금까지 시작된 차수 모두)"])
        self.assertEqual(sorted(self.ids("DTaP 3차").ids), ["dtap1", "dtap2", "dtap3"])
        self.assertEqual(sorted(self.ids("건강검진 2차").ids), ["chk1", "chk2"])
        self.assertEqual(self.ids("5가 2차").applied, ["DTaP·폴리오·Hib 2차까지"])
        self.assertEqual(sorted(self.ids("일본뇌염 2차").ids), ["ijev1", "ijev2"])
        self.assertEqual(sorted(self.ids("B형간염 다 맞았어요").ids), ["hepb1", "hepb2", "hepb3"])
        self.assertEqual(self.ids(["독감"]).ids, {"flu"})
        self.assertEqual(self.ids(["독감"]).applied, ["인플루엔자(이번 절기)"])
        self.assertEqual(sorted(self.ids("DPT 3차").ids), ["dtap1", "dtap2", "dtap3"])
        self.assertEqual(sorted(self.ids("프리베나 3차").ids), ["pcv1", "pcv2", "pcv3"])
        self.assertEqual(sorted(self.ids("Hepatitis B 3차").ids), ["hepb1", "hepb2", "hepb3"])

    def test_months_leave_long_windows(self):
        six = self.ids("6개월 접종까지 다 맞았어요")
        self.assertEqual(six.applied, ["생후 6개월까지의 접종"])
        self.assertIn("hepb3", six.ids)
        self.assertNotIn("ipv3", six.ids)        # 6~18개월이라 맞았는지 알 수 없다
        twelve = self.ids("12개월까지")
        self.assertTrue({"mmr1", "var1", "hib4", "pcv4"} <= twelve.ids)    # 생후 12~15개월 접종
        self.assertNotIn("hepa1", twelve.ids)    # 12~23개월
        self.assertNotIn("ijev1", twelve.ids)
        self.assertNotIn("ipv3", twelve.ids)     # 6~18개월
        eighteen = self.ids("18개월까지")
        self.assertTrue({"mmr1", "var1", "dtap4", "ipv3"} <= eighteen.ids)
        self.assertNotIn("hepa1", eighteen.ids)

    def test_rota_start_limit_goes_with_first_dose(self):
        self.assertIn("rv_start_limit", self.ids("로타 1차").ids)
        md = tools.get_due_now("2026-09-20", "2026-12-15", done="로타 1차")["markdown"]
        self.assertNotIn("로타바이러스 1차를 시작할 수 있는 마지막 날", md)
        self.assertIn("→ 1건을 이미 마친 것으로 보고 뺐습니다.", md)     # 숨은 '마지막 날' 항목은 세지 않는다

    def test_unknown_words_are_kept_and_reported(self):
        r = self.ids("콧물약, 1차")
        self.assertEqual(r.ids, set())
        self.assertEqual(r.unknown, ["콧물약", "1차"])
        md = tools.get_due_now("2025-06-15", "2026-12-15", done="콧물약")["markdown"]
        self.assertIn("- 알아듣지 못한 기록: 콧물약 (그대로 두었습니다)", md)

    def test_due_removes_done_items(self):
        md = tools.get_due_now("2025-06-15", "2026-12-15", done="생후 12개월까지, 영유아 건강검진 3차")["markdown"]
        self.assertIn("- 알려 주신 기록: 생후 12개월까지의 접종, 영유아 건강검진 3차까지 → ", md)
        self.assertIn("건을 이미 마친 것으로 보고 뺐습니다.", md)
        self.assertIn("- 권장 기간이 길어 맞았는지 알 수 없는 접종은 남겨 두었습니다: 폴리오 3차, A형간염 1차", md)
        self.assertNotIn("DTaP 3차", md)
        self.assertNotIn("영유아 건강검진 3차 —", md)
        self.assertNotIn("MMR 1차", md)          # 12~15개월 접종도 '12개월까지'에 든다
        self.assertIn("A형간염 1차", md)         # 12~23개월 접종은 남는다

    def test_schedule_marks_done(self):
        md = tools.get_child_schedule("2025-06-15", "2026-12-15", done="B형간염, DTaP 1차", detail="full")["markdown"]
        self.assertIn("| 출생 직후 | 2025-06-15 ~ 2025-07-14 | B형간염 1차 | 맞음 |", md)
        self.assertIn("DTaP 1차(맞음) · 폴리오 1차", md)
        self.assertIn("표에 '맞음'으로 표시했습니다", md)
        md = tools.get_child_schedule("2025-06-15", "2026-12-15", done="건강검진 1차", detail="full")["markdown"]
        self.assertIn("표에 '받음'으로 표시했습니다", md)
        md = tools.get_child_schedule("2019-06-15", "2026-12-15", done="DTaP 5차", detail="full")["markdown"]
        self.assertIn("DTaP 5차(추가·맞음)", md)
        md = tools.get_child_schedule("2025-06-15", "2026-12-15", done="독감", detail="full")["markdown"]
        self.assertIn("| 인플루엔자 매년 | 이번 절기 맞음 |", md)
        self.assertIn(rules.NO_RECORD_PARTIAL_NOTE, md)

    def test_calendar_skips_done_and_keeps_record_in_link(self):
        base = tools.export_calendar("2026-11-20", "2026-12-15")
        r = tools.export_calendar("2026-11-20", "2026-12-15", done="B형간염 2차", base_url="https://x.example")
        titles = [e["title"] for e in r["events"]]
        self.assertNotIn("[접종 권장 기간 끝] B형간염 1차", titles)
        self.assertIn("[접종 시작] B형간염 2차", titles)        # 아직 시작하지 않은 차수는 마쳤다고 보지 않는다
        self.assertEqual(r["event_count"], base["event_count"] - 1)
        self.assertIn("done=B%ED%98%95%EA%B0%84%EC%97%BC+2%EC%B0%A8", r["download_url"])

    def test_due_date_ignores_started_only_records(self):
        md = tools.get_due_now("2027-03-02", "2026-12-15", done="B형간염")["markdown"]
        self.assertIn("이 답에 해당하는 항목이 없어 그대로 두었습니다.", md)
        self.assertIn("B형간염 1차", md)


class RecordsSafety(unittest.TestCase):
    """확실하지 않으면 빼지 않는다."""

    def rec(self, done, birth="2025-06-15", as_of="2026-12-15"):
        from ttaemachum.records import read_done
        b, a = date.fromisoformat(birth), date.fromisoformat(as_of)
        return read_done(done, all_items(b, as_of=a, scope="all"), b, a)

    def test_negations_are_not_read(self):
        for phrase in ("수두 빼고 다 맞았어요", "MMR 안 맞았어요", "독감은 아직", "일본뇌염 미접종",
                       "DTaP 4차는 못 맞았어요", "6개월까지 다 맞았는데 로타는 안 맞았어요"):
            r = self.rec(phrase)
            self.assertEqual(r.ids, set(), phrase)
            self.assertEqual(r.unknown, [phrase])

    def test_dose_lists(self):
        self.assertEqual(sorted(self.rec("B형간염 1,2차 맞았어요", "2026-05-15").ids), ["hepb1", "hepb2"])
        self.assertEqual(sorted(self.rec("B형간염 1차, 2차", "2026-05-15").ids), ["hepb1", "hepb2"])
        self.assertEqual(sorted(self.rec("B형간염 1~2차", "2026-05-15").ids), ["hepb1", "hepb2"])

    def test_words_inside_other_words_are_not_matched(self):
        for phrase in ("15가 2차", "2개월에 5가지 다 맞았어요", "치과 검진", "시력 검진", "신생아 청각 검진",
                       "A형 독감", "B형 독감", "혈액형 B형", "불소도포(fluoride)", "6가 3차", "헥사심 3차"):
            r = self.rec(phrase)
            self.assertEqual(r.ids, set(), phrase)

    def test_future_windows_are_never_done(self):
        six = self.rec("36개월", "2026-06-15")
        self.assertTrue(all(i in six.ids for i in ("dtap3", "hepb3")))
        self.assertNotIn("mmr1", six.ids)
        dtap = self.rec("DTaP 5차", "2026-06-15")
        self.assertEqual(sorted(dtap.ids), ["dtap1", "dtap2", "dtap3"])
        unborn = tools.get_due_now("2027-03-02", "2026-12-15", done="B형간염 1차")["markdown"]
        self.assertIn("이 답에 해당하는 항목이 없어 그대로 두었습니다.", unborn)

    def test_combination_vaccines_beyond_third_dose(self):
        self.assertEqual(self.rec("테트락심 4차", "2021-06-15").ids, set())
        self.assertEqual(sorted(self.rec("펜탁심 3차").ids),
                         ["dtap1", "dtap2", "dtap3", "hib1", "hib2", "hib3", "ipv1", "ipv2", "ipv3"])

    def test_birthday_phrases(self):
        before = self.rec("돌 전 접종은 다 맞았어요")
        self.assertEqual(before.applied, ["돌 전 접종"])
        self.assertIn("hepb3", before.ids)
        self.assertNotIn("mmr1", before.ids)
        self.assertIn("mmr1", self.rec("돌 접종까지 다 맞았어요").ids)

    def test_odd_numbers_are_unknown_not_errors(self):
        for phrase in ("120000개월", "DTaP 99999차", "B형간염 0차"):
            r = tools.get_due_now("2025-06-15", "2026-12-15", done=phrase)
            self.assertTrue(r["ok"], phrase)
            self.assertIn(f"알아듣지 못한 기록: {phrase}", r["markdown"])

    def test_unknown_only_keeps_normal_notes(self):
        md = tools.get_due_now("2025-06-15", "2026-12-15", done="콧물약")["markdown"]
        self.assertIn('"○개월 접종까지 다 맞았어요"', md)
        md = tools.get_child_schedule("2025-06-15", "2026-12-15", done="콧물약")["markdown"]
        self.assertIn(rules.NO_RECORD_NOTE, md)

    def test_flu_outside_season_is_not_done(self):
        self.assertEqual(self.rec("독감", as_of="2027-07-01").ids, set())
        md = tools.get_child_schedule("2025-06-15", "2027-07-01", done="독감")["markdown"]
        self.assertIn("| 인플루엔자 매년 | 매년 가을 절기 |", md)
        self.assertEqual(self.rec("독감").ids, {"flu"})          # 2026-12-15는 절기 중

    def test_je_type_must_match_schedule(self):
        self.assertEqual(self.rec("일본뇌염 생백신 2차").ids, set())
        from ttaemachum.records import read_done
        b, a = date(2025, 6, 15), date(2026, 12, 15)
        live = all_items(b, as_of=a, je_vaccine="live", scope="all")
        self.assertEqual(sorted(read_done("일본뇌염 생백신 1차", live, b, a).ids), ["ljev1"])
        self.assertEqual(sorted(self.rec("일본뇌염 불활성화 1차").ids), ["ijev1"])

    def test_dose_ranges_and_impossible_doses(self):
        self.assertEqual(sorted(self.rec("B형간염 1차~3차").ids), ["hepb1", "hepb2", "hepb3"])
        self.assertEqual(self.rec("B형간염 9차").ids, set())
        self.assertEqual(self.rec("B형간염 4차").unknown, ["B형간염 4차"])

    def test_hepa_follow_up_stays_after_first_dose(self):
        md = tools.get_due_now("2025-06-15", "2026-12-15", done="A형간염 1차")["markdown"]
        self.assertIn('"A형간염 1차를 ○월 ○일에 맞았어요"', md)


class AnswerForms(unittest.TestCase):
    """짧은 답(detail=short)과 표 없는 답(format=text)."""

    def test_short_due(self):
        md = tools.get_due_now("2025-06-15", "2026-12-15", detail="short")["markdown"]
        self.assertIn("**먼저 챙길 일**", md)
        self.assertIn("### 지금 권장 기간인 접종·검진", md)
        for gone in ("### 기간이 지난 일", "### 알아둘 점", "### 지금 받을 수 있는 지원금"):
            self.assertNotIn(gone, md)
        self.assertLess(len(md), len(tools.get_due_now("2025-06-15", "2026-12-15")["markdown"]) * 0.7)

    def test_short_schedule(self):
        md = tools.get_child_schedule("2025-06-15", "2026-12-15", detail="short")["markdown"]
        self.assertNotIn("기간 지남", md)
        self.assertIn("기간이 지난 항목", md)
        md = tools.get_child_schedule("2025-06-15", "2026-12-15", detail="short", done="12개월 접종까지 다 맞았어요")["markdown"]
        self.assertIn("건을 이미 마친 것으로 보고 표에서 뺐습니다.", md)
        self.assertNotIn("(맞음)", md)
        self.assertNotIn("**근거**", md)
        self.assertIn("근거: ", md)

    def test_detail_aliases_and_errors(self):
        self.assertEqual(tools.get_due_now("2025-06-15", "2026-12-15", detail="짧게")["markdown"],
                         tools.get_due_now("2025-06-15", "2026-12-15", detail="short")["markdown"])
        # 모르는 길이 값은 막지 않고 전체로 답한다(아플 때 안내가 길이 값 때문에 막히지 않게)
        self.assertEqual(tools.get_due_now("2025-06-15", "2026-12-15", detail="아주 길게")["markdown"],
                         tools.get_due_now("2025-06-15", "2026-12-15", detail="full")["markdown"])

    def test_text_format(self):
        from ttaemachum.dispatch import run_text
        for tool, args in (("get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "detail": "full"}),
                           ("get_due_now", {"birth_date": "2026-11-20", "as_of": "2026-12-15"}),
                           ("get_benefit_deadlines", {"birth_date": "2026-11-20", "as_of": "2026-12-15"})):
            text, failed = run_text(tool, {**args, "format": "text"})
            self.assertFalse(failed)
            self.assertNotIn("|", text)
            self.assertNotIn("**", text)
            self.assertNotIn("## ", text)
            self.assertTrue(text.startswith("📌 "))
        text, _ = run_text("get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "format": "text", "detail": "full"})
        self.assertIn("- 시기: 출생 직후 / 기간: 2025-06-15 ~ 2025-07-14 / 맞을 접종: B형간염 1차 / 상태: 기간 지남", text)
        text, _ = run_text("get_next_dose", {"birth_date": "2025-06-15", "vaccine": "hepa", "first_dose_date": "2026-08-03",
                                             "as_of": "2026-12-15", "format": "text"})
        self.assertIn("- 다음 접종: A형간염 2차 / 맞을 수 있는 가장 이른 날: 2027-02-03 (1차 뒤 6개월) / ", text)

    def test_default_format_switch(self):
        from ttaemachum import dispatch
        args = {"birth_date": "2026-11-20", "as_of": "2026-12-15"}
        original = dispatch.DEFAULT_FORMAT
        try:
            dispatch.DEFAULT_FORMAT = "text"
            self.assertEqual(dispatch.run_text("get_due_now", args)[0],
                             dispatch.run_text("get_due_now", {**args, "format": "text"})[0])
            self.assertIn("**", dispatch.run_text("get_due_now", {**args, "format": "markdown"})[0])
        finally:
            dispatch.DEFAULT_FORMAT = original


if __name__ == "__main__":
    unittest.main()
