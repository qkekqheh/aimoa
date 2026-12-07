"""한눈에 보기, 성장 백분위, 부모급여·육아휴직 급여, 밤·휴일에 아플 때."""
import unittest

from ttaemachum import growth, money, tools
from ttaemachum.dispatch import run_text
from ttaemachum.official import SOURCES, is_official


class GrowthTest(unittest.TestCase):
    def test_median_is_50th(self):
        lms = growth._data()["weight_M"][0]
        self.assertAlmostEqual(growth.percentile(growth.z_score(lms[1], lms)), 50.0, places=6)

    def test_who_reference_values(self):
        # WHO 표 0개월 남아 몸무게: -2SD 2.5kg, +2SD 4.4kg (원표 SD2neg·SD2)
        lms = growth._data()["weight_M"][0]
        self.assertAlmostEqual(growth.z_score(2.5, lms), -2, delta=0.15)
        self.assertAlmostEqual(growth.z_score(4.4, lms), 2, delta=0.15)

    def test_tool(self):
        r = tools.get_growth_check("2025-06-15", "남아", height_cm=81, weight_kg=11, as_of="2026-12-15")
        self.assertTrue(r["ok"])
        self.assertEqual(r["months"], 18)
        self.assertTrue(20 < r["height"]["percentile"] < 45)
        self.assertIn("3백분위수 미만", r["markdown"])
        short = tools.get_growth_check("2025-06-15", "여아", height_cm=72, as_of="2026-12-15")
        self.assertIn("소아청소년과에서 다시 재고 상담", short["markdown"])

    def test_over_3_years_points_to_kdca_calculator(self):
        r = tools.get_growth_check("2022-01-01", "여", height_cm=100, as_of="2026-12-15")
        self.assertTrue(r["ok"])
        self.assertIn(growth.CALC_URL, r["markdown"])

    def test_bad_inputs(self):
        self.assertFalse(tools.get_growth_check("2025-06-15", "모름", height_cm=80)["ok"])
        self.assertFalse(tools.get_growth_check("2025-06-15", "남", as_of="2026-12-15")["ok"])
        self.assertFalse(tools.get_growth_check("2025-06-15", "남", height_cm=300)["ok"])


class MoneyTest(unittest.TestCase):
    def test_parent_allowance(self):
        from datetime import date
        a = money.parent_allowance(date(2026, 11, 20), date(2026, 12, 15), None)
        self.assertEqual((a["monthly"], a["months_left"], a["total_left"]), (1_000_000, 24, 18_000_000))
        a = money.parent_allowance(date(2026, 1, 10), date(2026, 12, 15), True)    # 11개월, 어린이집
        self.assertEqual((a["voucher"], a["cash"]), (584_000, 416_000))
        a = money.parent_allowance(date(2025, 6, 15), date(2026, 12, 15), True)    # 18개월, 어린이집
        self.assertEqual((a["monthly"], a["voucher"], a["cash"], a["months_left"]), (500_000, 515_000, 0, 6))
        self.assertIsNone(money.parent_allowance(date(2024, 1, 1), date(2026, 12, 15), None)["monthly"])

    def test_leave_pay_follows_decree_95(self):
        r = money.leave_pay(3_000_000, 12)
        self.assertEqual(r["monthly"][:3], [2_500_000] * 3)
        self.assertEqual(r["monthly"][3:6], [2_000_000] * 3)
        self.assertEqual(r["monthly"][6:], [1_600_000] * 6)
        self.assertEqual(r["total"], 23_100_000)
        low = money.leave_pay(600_000, 7)                      # 하한 70만원
        self.assertEqual(set(low["monthly"]), {700_000})
        mid = money.leave_pay(1_800_000, 7)                    # 7개월째 80% = 144만원
        self.assertEqual(mid["monthly"][6], 1_440_000)

    def test_six_plus_six_and_single_parent(self):
        r = money.leave_pay(5_000_000, 6, partner_months=6)
        self.assertEqual(r["six_six"]["monthly"], [2_500_000, 2_500_000, 3_000_000, 3_500_000, 4_000_000, 4_500_000])
        r = money.leave_pay(5_000_000, 6, partner_months=3)    # 함께 쓴 3개월만 특례
        self.assertEqual(r["six_six"]["monthly"][3:], [2_000_000] * 3)
        r = money.leave_pay(5_000_000, 6, partner_months=6, child_under_18m=False)
        self.assertIsNone(r["six_six"])
        r = money.leave_pay(5_000_000, 4, single_parent=True)
        self.assertEqual(r["monthly"], [3_000_000] * 3 + [2_000_000])

    def test_public_servant_allowance(self):
        r = money.servant_leave_pay(2_800_000, 12)
        self.assertEqual(r["monthly"][:3], [2_500_000] * 3)
        self.assertEqual(r["monthly"][3:6], [2_000_000] * 3)
        self.assertEqual(r["monthly"][6], 1_600_000)
        self.assertEqual(r["limit"], 12)
        r = money.servant_leave_pay(5_000_000, 18)                 # 혼자 쉬면 12개월까지만 지급
        self.assertEqual(r["paid_months"], 12)
        r = money.servant_leave_pay(5_000_000, 18, partner_months=3)  # 부모 모두 3개월 이상 → 18개월
        self.assertEqual(r["paid_months"], 18)
        self.assertEqual(r["second"]["monthly"][:6], [2_500_000, 2_500_000, 3_000_000, 3_500_000, 4_000_000, 4_500_000])
        r = money.servant_leave_pay(3_500_000, 4, single_parent=True)
        self.assertEqual(r["monthly"], [3_000_000] * 3 + [2_000_000])
        md = tools.get_parent_pay("2025-06-15", monthly_wage="280만원", public_servant="예", as_of="2026-12-15")["markdown"]
        self.assertIn("공무원 육아휴직수당", md)
        self.assertIn("지방공무원 수당 등에 관한 규정", md)

    def test_tool_parses_wage(self):
        for w in ("300만원", "300", "3,000,000", "300만"):
            r = tools.get_parent_pay("2026-11-20", monthly_wage=w, leave_months=3, as_of="2026-12-15")
            self.assertEqual(r["leave"]["wage"], 3_000_000, w)
        self.assertFalse(tools.get_parent_pay("2026-11-20", monthly_wage="많이")["ok"])
        self.assertFalse(tools.get_parent_pay("2026-11-20", daycare="글쎄")["ok"])


class NightCareTest(unittest.TestCase):
    def test_red_flag_first(self):
        r = tools.get_night_care("하남시", birth_date="2026-11-20", temperature_c=38.3, as_of="2026-12-15", detail="full")
        md = r["markdown"]
        self.assertTrue(r["urgent"])
        self.assertLess(md.index("119에 연락"), md.index("문 연 곳 찾기"))

    def test_routes_without_data(self):
        md = tools.get_night_care("하남시", detail="full")["markdown"]
        self.assertIn("e-gen.or.kr", md)
        self.assertNotIn("응급똑똑", md)          # 앱 안내는 하지 않는다
        self.assertNotIn("아e안심", md)


    def test_lists_local_hospitals_from_data(self):
        import os
        from unittest import mock
        from ttaemachum import nightcare
        path = os.path.join(os.path.dirname(__file__), "fixtures", "night_care.json")
        with mock.patch.object(nightcare, "DATA_PATH", path):
            md = tools.get_night_care("하남시", as_of="2026-12-15", at="22:00", detail="full")["markdown"]
        self.assertIn("테스트아동병원", md)
        self.assertNotIn("다른병원", md)
        self.assertIn("전화로 확인", md)

    def _night(self, **kw):
        import os
        from unittest import mock
        from ttaemachum import nightcare
        path = os.path.join(os.path.dirname(__file__), "fixtures", "night_care.json")
        with mock.patch.object(nightcare, "DATA_PATH", path):
            return tools.get_night_care("하남시", **kw, detail="full")

    def test_open_now_tuesday_night(self):
        r = self._night(as_of="2026-12-15", at="오후 10시 30분")      # 화요일 22:30
        names = [x["name"] for x in r["open_now"]]
        self.assertEqual(names, ["새벽소아청소년과", "테스트아동병원"])  # 늦게 닫는 곳부터
        self.assertEqual(r["open_now"][0]["closes"], "02:00 (다음 날)")
        self.assertNotIn("낮소아과", names)
        self.assertIn("### 지금 문 연 곳", r["markdown"])

    def test_after_midnight_uses_yesterday_hours(self):
        r = self._night(as_of="2026-12-16", at="01:30")               # 수요일 01:30 → 화요일 19~02시
        self.assertEqual([x["name"] for x in r["open_now"]], ["새벽소아청소년과"])

    def test_none_open(self):
        r = self._night(as_of="2026-12-16", at="04:00")
        self.assertEqual(r["open_now"], [])
        self.assertIn("이 시각에 진료하는 곳이 없습니다", r["markdown"])

    def test_bad_time(self):
        self.assertFalse(self._night(as_of="2026-12-15", at="25:00")["ok"])

    def test_holiday_uses_column_8(self):
        import json, os, tempfile
        from unittest import mock
        from ttaemachum import nightcare
        h = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"days": {"2026-12-25": "기독탄신일"}}, h); h.close()
        path = os.path.join(os.path.dirname(__file__), "fixtures", "night_care.json")
        with mock.patch.object(nightcare, "DATA_PATH", path), mock.patch.object(nightcare, "HOLIDAY_PATH", h.name):
            r = tools.get_night_care("하남시", as_of="2026-12-25", at="17:00", detail="full")   # 금요일이지만 공휴일 칸(10~18시)
        self.assertEqual([x["name"] for x in r["open_now"]], ["테스트아동병원"])
        self.assertIn("공휴일(기독탄신일)", r["markdown"])

    def test_open_status_unit(self):
        from ttaemachum.nightcare import open_status
        wk = {"2": ["0900", "1800"]}
        self.assertEqual(open_status(wk, 2, 9 * 60), (True, "18:00"))
        self.assertEqual(open_status(wk, 2, 18 * 60), (False, ""))
        self.assertIsNone(open_status(None, 2, 600))


class BriefingTest(unittest.TestCase):
    def test_combines_parts(self):
        r = tools.get_briefing("2025-06-15", "하남시", as_of="2026-12-15")
        md = r["markdown"]
        for part in ("**먼저 챙길 일**", "### 돈", "### 우리 지역 지원", "### 어린이집", "### 유치원", "### 이 시기 육아"):
            self.assertIn(part, md)

    def test_without_region_and_expected(self):
        md = tools.get_briefing("2027-03-02", as_of="2026-12-15")["markdown"]
        self.assertIn("사는 시·군·구를 알려 주시면", md)
        self.assertNotIn("### 이 시기 육아", md)

    def test_same_every_time(self):
        args = {"birth_date": "2025-06-15", "region": "하남시", "as_of": "2026-12-15"}
        self.assertEqual(run_text("get_briefing", args), run_text("get_briefing", args))


class OfficialSourcesTest(unittest.TestCase):
    def test_every_new_source_is_official(self):
        from ttaemachum import nightcare
        for sid in growth.SOURCE_IDS + money.SOURCE_IDS_ALLOWANCE + money.SOURCE_IDS_LEAVE + nightcare.SOURCE_IDS:
            self.assertIn(sid, SOURCES)
            self.assertTrue(is_official(sid), sid)


if __name__ == "__main__":
    unittest.main()


class GrowthPlainTest(unittest.TestCase):
    def test_plain_wording(self):
        from ttaemachum import growth as G
        self.assertIn("94명", G.plain(22, "height"))
        self.assertIn("작은 쪽에서 22번째", G.plain(22, "height"))
        self.assertIn("큰 쪽에서 20번째", G.plain(80, "weight"))
        self.assertIn("저신장", G.plain(1, "height"))
        self.assertNotIn("저신장", G.plain(1, "weight"))
        self.assertIn("97백분위수보다 커요", G.plain(98.5, "weight"))
