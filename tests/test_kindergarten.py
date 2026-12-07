"""유치원 입학(get_kindergarten). 반·학년도 규칙과 시험용 가짜 목록 자료로 검증한다."""
import pathlib
import unittest

from ttaemachum import kindergarten, tools

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "kindergarten_sample.json"


class KindergartenTest(unittest.TestCase):
    def setUp(self):
        self._old = kindergarten.DATA_PATH
        kindergarten.DATA_PATH = FIXTURE

    def tearDown(self):
        kindergarten.DATA_PATH = self._old

    def test_class_years_match_2027_plan(self):
        # 2027학년도 3세반 2023년생, 4세반 2022년생, 5세반 2021년생(교육청 유아모집 계획)
        self.assertEqual(kindergarten.classes(2023)[0], ("만 3세반", 2027))
        self.assertEqual(kindergarten.classes(2022)[1], ("만 4세반", 2027))
        self.assertEqual(kindergarten.classes(2021)[2], ("만 5세반", 2027))

    def test_plan_without_region(self):
        r = tools.get_kindergarten("2025-06-15", as_of="2026-12-15")
        self.assertEqual([(p["class"], p["school_year"], p["status"]) for p in r["plan"]],
                         [("만 3세반", 2029, "예정"), ("만 4세반", 2030, "예정"), ("만 5세반", 2031, "예정")])
        md = r["markdown"]
        self.assertIn("만 3세반은 2029학년도", md)
        self.assertIn("2028년 11월 무렵", md)
        self.assertIn("유보통합포털", md)
        self.assertIn("유치원알리미", md)

    def test_status_changes_with_date(self):
        r = tools.get_kindergarten("2023-05-01", as_of="2026-11-10")
        self.assertEqual(r["plan"][0]["status"], "신청 시기")
        r = tools.get_kindergarten("2021-05-01", as_of="2026-11-10")
        self.assertEqual([p["status"] for p in r["plan"]], ["지났음", "지났음", "신청 시기"])

    def test_list_public_first(self):
        r = tools.get_kindergarten("2025-06-15", region="하남", as_of="2026-12-15")
        self.assertEqual([k["name"] for k in r["items"]], ["시험영통초병설유치원", "시험하남사립유치원"])
        self.assertIn("### 경기도 하남시 유치원", r["markdown"])
        r = tools.get_kindergarten("2025-06-15", region="하남", kind="병설", as_of="2026-12-15")
        self.assertEqual(r["count"], 1)

    def test_no_list_data(self):
        kindergarten.DATA_PATH = FIXTURE.with_name("none.json")
        r = tools.get_kindergarten("2025-06-15", region="하남", as_of="2026-12-15")
        self.assertTrue(r["ok"])                                   # 입학 시기는 자료 없이도 계산한다
        self.assertIn("유치원알리미", r["markdown"])


if __name__ == "__main__":
    unittest.main()
