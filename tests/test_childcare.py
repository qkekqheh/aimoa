"""우리 동네 어린이집(get_childcare_list). 시험용 가짜 자료로 검증한다."""
import importlib.util
import pathlib
import unittest

from ttaemachum import childcare, tools
from ttaemachum.dispatch import run_text

HERE = pathlib.Path(__file__).parent
FIXTURE = HERE / "fixtures" / "childcare_sample.json"


class ChildcareTest(unittest.TestCase):
    def setUp(self):
        self._old = childcare.DATA_PATH
        childcare.DATA_PATH = FIXTURE

    def tearDown(self):
        childcare.DATA_PATH = self._old

    def test_public_first_and_closed_hidden(self):
        r = tools.get_childcare_list("2025-06-15", "하남", as_of="2026-12-15", detail="full")
        self.assertTrue(r["ok"])
        self.assertEqual([c["name"] for c in r["items"]],
                         ["시험하남시립어린이집", "시험햇살어린이집", "시험꿈나무가정어린이집"])   # 폐지는 빠짐
        md = r["markdown"]
        self.assertIn("운영 중 3곳", md)
        self.assertIn("| 시험하남시립어린이집 | 국공립 | 60명 중 58명 | 미운영 |", md)
        self.assertIn("아이사랑", md)
        self.assertIn("등록대기 신청현황", md)

    def test_keyword_and_kind(self):
        r = tools.get_childcare_list("2025-06-15", "경기도 하남시", keyword="덕풍동", as_of="2026-12-15", detail="full")
        self.assertEqual(r["count"], 2)
        r = tools.get_childcare_list("2025-06-15", "하남시", kind="국공립", as_of="2026-12-15", detail="full")
        self.assertEqual([c["name"] for c in r["items"]], ["시험하남시립어린이집"])

    def test_ambiguous_region(self):
        text, err = run_text("get_childcare_list", {"birth_date": "2025-06-15", "region": "중구", "as_of": "2026-12-15"})
        self.assertTrue(err)
        self.assertIn("서울특별시 중구", text)

    def test_long_list_is_cut(self):
        old = childcare.LIST_LIMIT
        childcare.LIST_LIMIT = 2
        try:
            md = tools.get_childcare_list("2025-06-15", "하남", as_of="2026-12-15", detail="full")["markdown"]
        finally:
            childcare.LIST_LIMIT = old
        self.assertIn("3곳 가운데 2곳만 보였어요", md)

    def test_no_data(self):
        childcare.DATA_PATH = HERE / "fixtures" / "none.json"
        r = tools.get_childcare_list("2025-06-15", "하남", as_of="2026-12-15", detail="full")
        self.assertTrue(r["ok"])                      # 끊지 않고 찾는 곳·입소대기 안내
        self.assertEqual(r["items"], [])
        self.assertIn("info.childcare.go.kr", r["markdown"])
        self.assertIn("입소대기", r["markdown"])

    def test_csv_converter(self):
        spec = importlib.util.spec_from_file_location("fc", HERE.parent / "scripts" / "fetch_childcare.py")
        fc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fc)
        rows = fc.convert(fc._read(HERE / "fixtures" / "childcare_sample.csv"))
        self.assertEqual(len(rows), 7)
        closed = [r for r in rows if r["name"] == "시험폐지어린이집"][0]
        self.assertEqual(closed["status"], "폐지")
        self.assertEqual(rows[0]["capacity"], 20)


if __name__ == "__main__":
    unittest.main()


def test_resolve_region_words_and_code_fallbacks():
    from ttaemachum import childcare as c
    assert c.resolve("대구 수성구") == ("대구광역시", "수성구")
    assert c.resolve("고양시 일산동구") == ("경기도", "고양시 일산동구")
    assert c.resolve("일산") == ("경기도", "고양시 일산동구") and c.resolve("분당") == ("경기도", "성남시 분당구")
    assert c.resolve("춘천") == ("강원특별자치도", "춘천시")          # 지금 이름(강원특별자치도)
    assert c.resolve("전남광주통합특별시 북구") == ("광주광역시", "북구")
    assert c.resolve("중구") is None                                   # 여러 시도에 있으면 되묻는다
    assert c._code_tries("50110")[:2] == ["50110", "49110"]             # 제주: 공개 API는 옛 코드
    assert set(c._code_tries("41110")) >= {"41111", "41113", "41115", "41117"}   # 구가 있는 시는 구마다
