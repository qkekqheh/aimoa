"""우리 지역 육아 지원(get_local_benefits). 시험용 가짜 자료(tests/fixtures/welfare_sample.json)로 검증한다."""
import pathlib
import unittest

from ttaemachum import local, tools
from ttaemachum.dispatch import run_text

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "welfare_sample.json"


class LocalBase(unittest.TestCase):
    def setUp(self):
        self._old = local.DATA_PATH
        local.DATA_PATH = FIXTURE
        self.data = local.load()

    def tearDown(self):
        local.DATA_PATH = self._old


class RegionTest(LocalBase):
    def r(self, text):
        return local.resolve_region(text, self.data)

    def test_plain_names(self):
        self.assertEqual(self.r("하남시"), ("경기도", "하남시"))
        self.assertEqual(self.r("하남"), ("경기도", "하남시"))
        self.assertEqual(self.r("경기도 하남시"), ("경기도", "하남시"))
        self.assertEqual(self.r("경기 하남"), ("경기도", "하남시"))
        self.assertEqual(self.r("중랑구"), ("서울특별시", "중랑구"))
        self.assertEqual(self.r("서울 중랑구"), ("서울특별시", "중랑구"))
        self.assertEqual(self.r("서울특별시중랑구"), ("서울특별시", "중랑구"))

    def test_sido_only(self):
        self.assertEqual(self.r("세종"), ("세종특별자치시", None))
        self.assertEqual(self.r("경기도"), ("경기도", None))

    def test_tricky(self):
        self.assertEqual(self.r("부산진구"), ("부산광역시", "부산진구"))      # '부산'+'진구'로 잘못 읽지 않는다
        self.assertEqual(self.r("수원시 영통구"), ("경기도", "수원시"))       # 일반구는 시로 본다
        self.assertEqual(self.r("제주시"), ("제주특별자치도", "제주시"))
        self.assertEqual(self.r("광주광역시 북구"), ("광주광역시", "북구"))
        self.assertEqual(self.r("경기도 광주시"), ("경기도", "광주시"))

    def test_ambiguous_asks_back(self):
        for text in ("중구", "광주", "광주시"):
            with self.assertRaises(local.RegionError) as cm:
                self.r(text)
            self.assertIn("알려 주세요", cm.exception.hint)
        self.assertEqual(self.r("서울 중구"), ("서울특별시", "중구"))

    def test_unknown(self):
        for text in ("", "아틀란티스", "서울 하남시"):
            with self.assertRaises(local.RegionError):
                self.r(text)


class ToolTest(LocalBase):
    def test_infant_in_hanam(self):
        r = tools.get_local_benefits("2025-06-15", "하남시", as_of="2026-12-15")
        self.assertTrue(r["ok"])
        self.assertEqual(r["life"], ["영유아"])
        names = [i["name"] for i in r["items"]]
        self.assertEqual(names, ["하남 시험 영유아 장난감 대여", "시험 부모급여"])   # 출산·아동 대상은 빠짐
        md = r["markdown"]
        self.assertIn("### 📍 하남시 지원 (1건)", md)
        self.assertIn("### 🏙️ 경기도 지원 (0건)", md)
        self.assertIn("2026-12-01 기준", md)
        self.assertNotIn("‘", md)

    def test_newborn_gets_birth_support(self):
        r = tools.get_local_benefits("2026-11-20", "경기도 하남시", as_of="2026-12-15")
        self.assertEqual(r["life"], ["임신·출산", "영유아"])
        self.assertEqual(r["counts"], {"sgg": 2, "sido": 1, "national": 2})

    def test_expected_date(self):
        r = tools.get_local_benefits("2027-03-02", "세종", as_of="2026-12-15")
        self.assertEqual(r["life"], ["임신·출산"])
        self.assertEqual([i["name"] for i in r["items"]], ["세종 시험 출산장려금", "시험 첫만남이용권"])
        self.assertNotIn("시·군·구를 알려 주시면", r["markdown"])   # 세종은 시·군·구가 없다

    def test_school_age(self):
        r = tools.get_local_benefits("2018-03-01", "경기 하남", as_of="2026-12-15")
        self.assertEqual(r["life"], ["아동"])
        self.assertEqual([i["name"] for i in r["items"]], ["경기 시험 아동 돌봄", "시험 초등돌봄"])

    def test_keyword(self):
        r = tools.get_local_benefits("2025-06-15", "중랑구", as_of="2026-12-15", keyword="어린이집")
        self.assertEqual([i["name"] for i in r["items"]], ["중랑 시험 어린이집 지원"])

    def test_short(self):
        r = tools.get_local_benefits("2025-06-15", "중랑구", as_of="2026-12-15", detail="short")
        self.assertIn("- [중랑 시험 출산지원금](https://example.test/5)\n", r["markdown"])
        self.assertNotIn("[자세히]", r["markdown"])

    def test_same_every_time(self):
        a = run_text("get_local_benefits", {"birth_date": "2026-11-20", "region": "하남", "as_of": "2026-12-15"})
        b = run_text("get_local_benefits", {"birth_date": "2026-11-20", "region": "하남", "as_of": "2026-12-15"})
        self.assertEqual(a, b)

    def test_errors_are_sentences(self):
        text, err = run_text("get_local_benefits", {"birth_date": "2025-06-15", "as_of": "2026-12-15"})
        self.assertTrue(err)
        self.assertIn("사는 지역", text)
        text, err = run_text("get_local_benefits", {"birth_date": "2025-06-15", "region": "중구", "as_of": "2026-12-15"})
        self.assertTrue(err)
        self.assertIn("서울특별시 중구", text)

    def test_no_data_file(self):
        local.DATA_PATH = FIXTURE.with_name("none.json")
        r = tools.get_local_benefits("2025-06-15", "하남", as_of="2026-12-15")
        self.assertFalse(r["ok"])
        self.assertIn("준비되지 않았습니다", r["error"])


if __name__ == "__main__":
    unittest.main()


class RefreshTest(unittest.TestCase):
    def setUp(self):
        import json, tempfile
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.path = self.dir / "welfare.json"
        self.path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
        from ttaemachum import welfare_fetch
        self.wf = welfare_fetch
        self._build = welfare_fetch.build
        self.json = json

    def tearDown(self):
        self.wf.build = self._build

    def test_refresh_swaps_data(self):
        old = local.load(self.path)
        new = dict(old, data_date="2026-12-09")
        self.wf.build = lambda key, skip_gov24=False: (new, 0)
        self.assertTrue(local.refresh_now("k", self.path))
        self.assertEqual(local.load(self.path)["data_date"], "2026-12-09")

    def test_failure_keeps_last_data(self):
        def boom(key, skip_gov24=False):
            raise RuntimeError("점검 중")
        self.wf.build = boom
        before = self.path.read_text(encoding="utf-8")
        self.assertFalse(local.refresh_now("k", self.path))
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        self.assertIn("점검 중", local.REFRESH_STATE["last_error"])

    def test_suspicious_shrink_is_rejected(self):
        old = local.load(self.path)
        self.wf.build = lambda key, skip_gov24=False: (dict(old, local=old["local"][:2], data_date="2026-12-09"), 0)
        self.assertFalse(local.refresh_now("k", self.path))
        self.assertEqual(local.load(self.path)["data_date"], "2026-12-01")


class RelevanceTest(unittest.TestCase):
    def test_filters(self):
        from datetime import date
        from ttaemachum import local as L
        mk = lambda name, **kw: {"name": name, "summary": kw.get("summary", ""), "deadline": kw.get("deadline", ""), "dept": kw.get("dept", "")}
        self.assertTrue(L._off_topic(mk("노인 장수수당 지원")))
        self.assertFalse(L._off_topic(mk("장애인가정 출산지원금")))
        self.assertTrue(L._off_topic(mk("초등돌봄"), ["영유아"]))
        self.assertFalse(L._off_topic(mk("초등돌봄"), ["아동"]))
        self.assertTrue(L._expired(mk("x", deadline="2026.8.18. ~ 2026.9.18."), date(2026, 11, 29)))
        self.assertFalse(L._expired(mk("x", deadline="상시신청"), date(2026, 11, 29)))
        self.assertTrue(L._other_region(mk("(광진구) 여권민원")))
        self.assertTrue(L._other_region(mk("2026년 경상북도 장애인 평생교육이용권")))
        self.assertFalse(L._other_region(mk("부모급여 지원")))
        self.assertTrue(L._before_birth_only(mk("임산부 등록관리 지원")))
        self.assertFalse(L._before_birth_only(mk("산모·신생아 건강관리")))
        a = {"name": "하남시 출산장려금 지원", "ctpv": "경기도", "sgg": "하남시"}
        b = {"name": "출산장려금 지원", "ctpv": "경기도", "sgg": "하남시"}
        self.assertEqual(L._dedupe_key(a), L._dedupe_key(b))


def test_incheon_2026_districts():
    import pytest
    from ttaemachum import local
    d = local.load()
    for name in ("제물포구", "영종구", "서해구", "검단구"):
        assert local.resolve_region(f"인천 {name}", d) == ("인천광역시", name)
    assert local.resolve_region("인천 동구", d) == ("인천광역시", "제물포구")
    with pytest.raises(local.RegionError) as e:
        local.resolve_region("인천 중구", d)
    assert "영종구" in str(e.value)
    assert local.resolve_region("서울 중구", d) == ("서울특별시", "중구")


def test_region_without_welfare_rows_still_found():
    from ttaemachum import local
    assert local.resolve_region("대구 수성구", local.load()) == ("대구광역시", "수성구")
