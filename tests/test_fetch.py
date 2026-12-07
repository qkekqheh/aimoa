"""자료 내려받기 스크립트(scripts/fetch_welfare.py)를 가짜 응답으로 검증한다. 네트워크를 쓰지 않는다."""
import json
import unittest

from ttaemachum import welfare_fetch as fw

LOCAL_XML = """<?xml version="1.0" encoding="UTF-8"?><wantedList><resultCode>0</resultCode><totalCount>2</totalCount>
<servList><servId>WLF1</servId><servNm>하남시 출산축하금</servNm><servDgst>출산 가정에 축하금</servDgst>
<ctpvNm>경기도</ctpvNm><sggNm>하남시</sggNm><bizChrDeptNm>하남시 여성보육과</bizChrDeptNm>
<lifeNmArray>임신 · 출산</lifeNmArray><aplyMtdNm>방문</aplyMtdNm><srvPvsnNm>현금</srvPvsnNm>
<servDtlLink>https://www.bokjiro.go.kr/x1</servDtlLink></servList>
<servList><servId>WLF2</servId><servNm>경기도 산후조리비</servNm><servDgst>산후조리비 지원</servDgst>
<ctpvNm>경기도</ctpvNm><sggNm></sggNm><lifeNmArray>임신 · 출산</lifeNmArray></servList></wantedList>"""
NATIONAL_XML = """<wantedList><resultCode>0</resultCode><totalCount>1</totalCount>
<servList><servId>WLF9</servId><servNm>부모급여</servNm><servDgst>만 0~1세 아동 양육</servDgst>
<jurMnofNm>보건복지부</jurMnofNm><lifeArray>영유아</lifeArray></servList></wantedList>"""
GOV24 = {"page": 1, "perPage": 1000, "totalCount": 4, "data": [
    {"서비스ID": "G1", "서비스명": "하남시 출산축하금", "서비스목적요약": "출산 축하", "소관기관명": "경기도 하남시",
     "소관기관유형": "지자체", "신청기한": "출생일로부터 1년 이내", "상세조회URL": "https://www.gov.kr/g1", "서비스분야": "임신·출산"},
    {"서비스ID": "G2", "서비스명": "유아학비 지원", "지원대상": "만 3~5세 유아", "소관기관명": "경기도교육청",
     "소관기관유형": "교육청", "서비스분야": "보육·교육"},
    {"서비스ID": "G3", "서비스명": "부모급여", "지원대상": "영아", "소관기관명": "보건복지부", "소관기관유형": "중앙행정기관"},
    {"서비스ID": "G4", "서비스명": "노인 일자리", "지원대상": "만 65세 이상", "소관기관명": "보건복지부", "소관기관유형": "중앙행정기관"},
]}


class FetchTest(unittest.TestCase):
    def setUp(self):
        def fake_get(url, params, tries=4):
            if url == fw.LOCAL_URL:
                return LOCAL_XML
            if url == fw.NATIONAL_URL:
                return NATIONAL_XML
            return json.dumps(GOV24, ensure_ascii=False)
        self._get = fw._get
        fw._get = fake_get

    def tearDown(self):
        fw._get = self._get

    def test_merge_two_sources(self):
        b_local = fw.fetch_bokjiro("k", fw.LOCAL_URL, {}, "local")
        b_nat = fw.fetch_bokjiro("k", fw.NATIONAL_URL, {}, "national")
        table = fw.local.regions({"local": b_local})
        g_nat, g_local, seen = fw.fetch_gov24("k", table)
        self.assertEqual(seen, 4)
        self.assertEqual([s["name"] for s in g_nat], ["부모급여"])            # 노인 일자리는 빠짐
        places = {s["name"]: (s["ctpv"], s["sgg"]) for s in g_local}
        self.assertEqual(places["하남시 출산축하금"], ("경기도", "하남시"))
        self.assertEqual(places["유아학비 지원"], ("경기도", ""))               # 교육청은 시·도 단위
        local_list = fw.merge(b_local, g_local)
        hanam = [s for s in local_list if s["name"] == "하남시 출산축하금"][0]
        self.assertEqual(hanam["sources"], ["복지로", "보조금24"])
        self.assertEqual(hanam["deadline"], "출생일로부터 1년 이내")             # 빈칸은 보조금24로 채움
        self.assertEqual(hanam["link"], "https://www.bokjiro.go.kr/x1")        # 복지로 값이 먼저
        self.assertEqual(len(local_list), 3)
        national = fw.merge(b_nat, g_nat)
        self.assertEqual(len(national), 1)
        self.assertEqual(national[0]["sources"], ["복지로", "보조금24"])
        text = fw.report("2026-12-01", national, local_list, seen)
        self.assertIn("| 지자체 | 3 | 1 | 1 | 1 |", text)
        self.assertIn("| 경기도 | 3 |", text)

    def test_life_words(self):
        self.assertEqual(fw.gov24_life({"서비스명": "산후조리 지원"}), ["임신·출산"])
        self.assertEqual(fw.gov24_life({"서비스명": "다자녀 상하수도 감면"}), [])
        self.assertEqual(fw.gov24_life({"서비스명": "청년 월세"}), [])


if __name__ == "__main__":
    unittest.main()
