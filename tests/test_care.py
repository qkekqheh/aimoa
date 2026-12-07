"""육아 백과(분유량, 아기가 울 때). 숫자는 공식 원문(아이사랑·질병관리청)과 같은지, 위험 신호는 먼저 나오는지,
부정문은 위험으로 읽지 않는지, 공식 출처가 아닌 근거는 없는지."""
import unittest

from ttaemachum import care, tools
from ttaemachum.dispatch import run_text
from ttaemachum.official import OFFICIAL_DOMAINS, SOURCES


class OfficialOnlyTest(unittest.TestCase):
    def test_every_care_source_is_official(self):
        self.assertTrue(care.all_sources_official())
        for sid, src in SOURCES.items():
            self.assertTrue(any(d in src["url"] for d in OFFICIAL_DOMAINS), sid)
            self.assertTrue(src["checked"], sid)
            self.assertIn(src["how"], ("direct", "search_index"), sid)

    def test_no_foreign_or_secondary_sources_in_answers(self):
        for args in ({"birth_date": "2026-10-01", "weight_kg": 5, "as_of": "2026-12-15"},):
            md = tools.get_feeding_guide(**args)["markdown"] + tools.get_crying_check("2026-10-01", as_of="2026-12-15")["markdown"]
            self.assertNotIn("NHS", md)
            self.assertNotIn("국민보건서비스", md)


class FeedingTest(unittest.TestCase):
    def stage(self, birth, as_of):
        return tools.get_feeding_guide(birth, as_of=as_of)["stage"]

    def test_stages_follow_aisarang_table(self):
        s = self.stage("2026-12-01", "2026-12-15")                                   # 신생아
        self.assertEqual((s["per_feed"], s["times"], s["interval"]), ("50~100mL", "하루 8~12회", "2~3시간마다"))
        s = self.stage("2026-10-01", "2026-12-15")                                   # 2개월
        self.assertEqual((s["per_feed"], s["times"]), ("100~200mL", "하루 4~10회"))
        s = self.stage("2026-07-01", "2026-12-15")                                   # 5개월
        self.assertEqual((s["per_feed"], s["daily"]), ("160~200mL", "800~1,000mL"))
        s = self.stage("2026-05-01", "2026-12-15")                                   # 7개월
        self.assertEqual((s["per_feed"], s["daily"]), ("160~240mL", "700~800mL"))
        s = self.stage("2025-11-01", "2026-12-15")                                   # 13개월
        self.assertEqual(s["daily"], "400~600mL")

    def test_weight_based_daily(self):
        r = tools.get_feeding_guide("2026-11-01", weight_kg=4, as_of="2026-12-15")  # 3개월 전: 1kg당 150~180mL
        self.assertEqual(r["daily_range_ml"], [600, 720])
        r = tools.get_feeding_guide("2026-07-01", weight_kg=7, feeds_today=6, as_of="2026-12-15")  # 3~6개월: 약 120mL
        self.assertEqual(r["daily_range_ml"], [840, 840])
        self.assertEqual(r["per_feed_by_count_ml"], [140, 140])
        r = tools.get_feeding_guide("2026-07-01", weight_kg=9, as_of="2026-12-15")  # 960mL 상한
        self.assertEqual(r["daily_range_ml"], [960, 960])
        r = tools.get_feeding_guide("2026-04-01", weight_kg=8.5, as_of="2026-12-15")  # 6~12개월: 90~100mL
        self.assertEqual(r["daily_range_ml"], [760, 850])
        r = tools.get_feeding_guide("2025-06-01", weight_kg=11, as_of="2026-12-15")  # 18개월: 체중 기준 없음
        self.assertIsNone(r["daily_range_ml"])

    def test_record_comparison(self):
        r = tools.get_feeding_guide("2026-11-20", wet_diapers_today=4, stools_today=2, as_of="2026-12-15")
        self.assertIn("6~8회", r["notes"][0])
        self.assertIn("적습니다", r["notes"][0])
        self.assertIn("3~5회", r["notes"][1])
        r = tools.get_feeding_guide("2026-09-01", wet_diapers_today=5, as_of="2026-12-15")   # 2개월 이후: 5~6회
        self.assertIn("5~6회", r["notes"][0])
        self.assertIn("안팎", r["notes"][0])
        r = tools.get_feeding_guide("2026-07-01", weight_kg=7, ml_today=1000, as_of="2026-12-15")
        self.assertTrue(any("960mL" in n for n in r["notes"]))
        r = tools.get_feeding_guide("2025-11-01", ml_today=800, as_of="2026-12-15")          # 월령표 하루 양과 비교
        self.assertIn("월령표 기준 하루 400~600mL보다 200mL 많습니다", r["notes"][0])

    def test_no_wet_6h_is_see_doctor_first(self):
        r = tools.get_feeding_guide("2026-11-20", hours_since_wet=7, as_of="2026-12-15")
        md = r["markdown"]
        self.assertTrue(r["see_doctor"])
        self.assertIn("6시간 이상", r["see_doctor"][0])
        self.assertLess(md.index("먼저 진료를 받으세요"), md.index("먼저 볼 것"))
        r = tools.get_feeding_guide("2026-11-20", hours_since_wet=5, as_of="2026-12-15")
        self.assertFalse(r["see_doctor"])

    def test_sources_listed_are_the_ones_used(self):
        md = tools.get_feeding_guide("2026-07-01", weight_kg=7, as_of="2026-12-15")["markdown"]
        self.assertIn("menuno=437", md)
        self.assertNotIn("menuno=429", md)

    def test_bad_inputs(self):
        for kw in ({"weight_kg": "다섯"}, {"weight_kg": 80}, {"ml_today": -1}):
            r = tools.get_feeding_guide("2026-10-01", as_of="2026-12-15", **kw)
            self.assertFalse(r["ok"])
        r = tools.get_feeding_guide("2027-03-02", as_of="2026-12-15")
        self.assertFalse(r["ok"])


class CryingTest(unittest.TestCase):
    def check(self, birth, **kw):
        return tools.get_crying_check(birth, as_of="2026-12-15", **kw)

    def test_fever_under_3_months_goes_first(self):
        r = self.check("2026-11-01", temperature_c=38.2)
        self.assertTrue(r["urgent"])
        md = r["markdown"]
        self.assertIn("지금 바로 연락하세요", md)
        self.assertNotIn("차례로 확인할 것", md)            # 응급이면 달래는 법은 접는다
        self.assertIn("응급실", r["urgent"][0])

    def test_armpit_threshold_under_3_months(self):
        r = self.check("2026-11-01", temperature_c=37.5)
        self.assertFalse(r["urgent"])
        self.assertIn("겨드랑이 37.2℃", r["see_doctor"][0])

    def test_fever_3_to_6_months_39(self):
        r = self.check("2026-08-01", temperature_c=39.1)
        self.assertFalse(r["urgent"])
        self.assertIn("3~6개월", r["see_doctor"][0])

    def test_fever_older_baby_is_see_doctor(self):
        r = self.check("2025-06-15", temperature_c=38.5)
        self.assertFalse(r["urgent"])
        self.assertTrue(r["see_doctor"])
        r = self.check("2025-06-15", temperature_c=40.2)                 # 숫자만으로 응급으로 올리지 않음(질병관리청)
        self.assertFalse(r["urgent"])

    def test_signs_and_negation(self):
        def urgent(text):
            return self.check("2026-10-01", signs=text)["urgent"]

        def see(text):
            return self.check("2026-10-01", signs=text)["see_doctor"]
        self.assertTrue(urgent("입술이 파래요"))
        self.assertTrue(urgent("축 늘어져서 반응이 없어요"))
        self.assertTrue(urgent("숨이 가빠요"))
        self.assertTrue(urgent("눌러도 안 없어지는 발진이 있어요"))
        self.assertTrue(urgent("경련을 했어요"))
        self.assertFalse(urgent("경련은 없어요"))
        self.assertFalse(urgent("숨소리는 괜찮아요"))
        self.assertFalse(urgent("발진은 없어요"))
        self.assertFalse(urgent("토닥여도 울어요"))
        self.assertTrue(see("기저귀가 안 젖어요"))
        self.assertTrue(see("분유를 잘 안 먹어요"))
        self.assertTrue(see("아무리 달래도 안 그쳐요"))
        self.assertFalse(see("기저귀 갈았는데도 울어요"))

    def test_always_has_shaking_warning_and_checklist(self):
        md = self.check("2026-10-01")["markdown"]
        self.assertIn("흔들지 마세요", md)
        self.assertIn("| 배고픔 |", md)
        self.assertIn("영아산통", md)                                 # 3개월 전
        md = self.check("2025-06-15")["markdown"]
        self.assertNotIn("### 영아산통", md)

    def test_same_every_time(self):
        args = {"birth_date": "2026-11-01", "temperature_c": 38.2, "as_of": "2026-12-15"}
        self.assertEqual(run_text("get_crying_check", args), run_text("get_crying_check", args))


if __name__ == "__main__":
    unittest.main()
