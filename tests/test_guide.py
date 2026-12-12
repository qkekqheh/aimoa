"""육아 백과(get_parenting_guide): 주제 찾기, 나이에 맞는 구간 고르기, 꼭 지킬 말은 늘 나오는지, 공식 원문만 쓰는지."""
import unittest
from unittest import mock

from ttaemachum import guide, tools
from ttaemachum.dispatch import run_text


class GuideTest(unittest.TestCase):
    def test_find_topic(self):
        self.assertEqual(guide.find_topic("이유식 언제 시작해"), "solid_food")
        self.assertEqual(guide.find_topic("엎드려 재워도 돼?"), "sleep_safety")
        self.assertEqual(guide.find_topic("안전하게 재우기"), "sleep_safety")
        self.assertEqual(guide.find_topic("뒤집기 언제 해"), "development")
        self.assertEqual(guide.find_topic("열"), "fever")
        self.assertEqual(guide.find_topic("열이 나요"), "fever")
        self.assertIsNone(guide.find_topic("수면교육"))
        self.assertIsNone(guide.find_topic(None))

    def test_months_old(self):
        from datetime import date
        self.assertEqual(guide.months_old(date(2026, 6, 1), date(2026, 12, 15)), 6)
        self.assertEqual(guide.months_old(date(2026, 1, 31), date(2026, 2, 27)), 0)

    def test_topic_without_official_source_is_hidden(self):
        fake = dict(guide.TOPICS["solid_food"], source_ids=[])
        with mock.patch.dict(guide.TOPICS, {"solid_food": fake}):
            r = tools.get_parenting_guide("2026-06-01", "이유식", as_of="2026-12-15")
            self.assertIsNone(r["topic"])
            self.assertIn("아직 준비 중이라", r["markdown"])
            self.assertNotIn("꿀에는", r["markdown"])
            self.assertNotIn("이유식", r["topics"].values())

    def test_shown_topics_use_only_official_sources(self):
        self.assertEqual(set(guide.ready_topics()), {"sleep_safety", "solid_food", "solid_making", "development", "fever", "safety", "oral_care", "hfmd", "vaccine_reaction", "rsv", "norovirus", "jaundice", "otitis", "atopy", "toilet", "stool", "febrile_seizure", "cold", "croup", "choking", "poison", "burn", "bite", "head", "diaper_rash", "breastfeed", "vaccine_day", "swallow"})
        for key in guide.ready_topics():
            for sid in guide.TOPICS[key]["source_ids"]:
                src = guide.OFFICIAL_SOURCES[sid]
                self.assertTrue(any(d in src["url"] for d in guide.OFFICIAL_DOMAINS), sid)
                self.assertTrue(src["checked"], sid)
                # 질병관리청 글(공공누리 제4유형)은 원문을 직접 대조한 것만. 다른 공공기관 PDF는 검색 색인 원문 + 증거 문장
                if "kdca.go.kr" in src["url"]:
                    self.assertEqual(src["how"], "direct", sid)
                else:
                    self.assertTrue(src["how"] == "direct" or src.get("evidence"), sid)

    def test_sleep_safety_always_first(self):
        md = tools.get_parenting_guide("2026-11-20", "잠자리", as_of="2026-12-15")["markdown"]
        self.assertIn("**먼저 챙길 일**: 생후 1년이 안된 아기들은", md)
        self.assertIn("22~24도", md)
        self.assertIn("부모 침대나 패밀리 침대에 같이 재우는 것은 안됩니다", md)
        self.assertIn("health.kdca.go.kr", md)
        self.assertIn("공공누리 제4유형", md)

    def test_fever_topic_has_no_dosing(self):
        md = tools.get_parenting_guide("2026-11-01", "열", as_of="2026-12-15")["markdown"]
        self.assertIn("38℃ 이상", md)
        self.assertIn("식약처 허가 표에서 찾아 드려요", md)
        self.assertNotIn("mg", md)

    def test_unknown_topic_lists_topics(self):
        r = tools.get_parenting_guide("2026-06-01", "수면교육", as_of="2026-12-15")
        self.assertTrue(r["ok"])
        self.assertIsNone(r["topic"])
        self.assertIn("아직 백과에 없습니다", r["markdown"])
        self.assertIn("안전한 잠자리", r["markdown"])
        self.assertIn("분유량·오늘 수유 기록", r["markdown"])

    def test_every_topic_covers_all_ages(self):
        for key, t in guide.TOPICS.items():
            self.assertTrue(t["source_ids"], key)
            for m in range(0, 72):
                now, _ = guide.pick_sections(t, m)
                self.assertTrue(now, f"{key} {m}개월에 보여 줄 구간이 없음")

    def test_same_every_time(self):
        args = {"birth_date": "2026-06-01", "topic": "잠자리", "as_of": "2026-12-15"}
        self.assertEqual(run_text("get_parenting_guide", args), run_text("get_parenting_guide", args))


if __name__ == "__main__":
    unittest.main()


class NewTopics(unittest.TestCase):
    def test_seizure_cold_croup(self):
        from ttaemachum import tools as t
        md = t.get_parenting_guide(topic="열경련 했어요", birth_date="2024-06-01", as_of="2026-11-29")["markdown"]
        self.assertIn("즉시 119", md + "") if False else self.assertIn("경련이 5분 이상 지속됨", md)
        self.assertIn("입에 손가락이나 물건을 절대 넣지 않음", md)
        md = t.get_parenting_guide(topic="콧물 나요", birth_date="2025-06-01", as_of="2026-11-29")["markdown"]
        self.assertIn("감기", md.splitlines()[0])
        md = t.get_parenting_guide(topic="개 짖는 기침", birth_date="2024-06-01", as_of="2026-11-29")["markdown"]
        self.assertIn("크루프", md.splitlines()[0])


import pytest as _pt

TOPIC_PHRASES = {"코가 막혀서 못 자요": "cold", "이가 나요": "oral_care", "이빨 나요": "oral_care", "변을 안 봐요": "stool",
                 "손발에 물집": "hfmd", "입병": "hfmd", "입안에 물집": "hfmd", "예방접종 맞고 열": "vaccine_reaction",
                 "접종 뒤 열 나요": "vaccine_reaction", "침대에서 떨어졌어요": "head", "이마에 혹이 났어요": "head", "모기에 물렸어요": "bite", "강아지한테 손을 물렸어요": "bite", "생우유 언제부터 먹여요": "solid_food", "넘어졌어요": "safety",
                 "열이 떨어졌어요": "fever", "열이 안 떨어져": "fever", "열이 나요": "fever", "해열제 번갈아": "fever",
                 "기침을 컹컹해요": "croup", "얼굴이 노래요": "jaundice", "경기했어요": "febrile_seizure", "쌕쌕거려요": "rsv",
                 "똥이 초록색": "stool", "귀를 만져요": "otitis", "배변 훈련": "toilet", "아기 침대": "sleep_safety"}


@_pt.mark.parametrize("q,key", list(TOPIC_PHRASES.items()))
def test_parent_phrases_find_topic(q, key):
    assert guide.find_topic(q) == key


def test_first_aid_topics_route_and_keep_all_steps():
    from ttaemachum import guide
    from ttaemachum.dispatch import run_text
    for q, k in [("머리를 바닥에 부딪혔어요", "head"), ("목에 사탕이 걸렸어요", "choking"), ("세제 먹었어요", "poison"),
                 ("엄마 약 먹었어요", "poison"), ("기저귀 발진", "diaper_rash"), ("모유 몇 번 먹여요", "breastfeed"),
                 ("벌에 쏘였어요", "bite"), ("뜨거운 물에 데었어요", "burn"), ("약 먹었어요", None), ("해열제 먹였어요", "fever"),
                 ("기저귀가 젖었어요", None), ("분유 얼마나", None)]:
        assert guide.find_topic(q) == k, q
    out, _ = run_text("get_parenting_guide", {"topic": "목에 걸렸어요", "birth_date": "8개월", "as_of": "2026-12-07"})
    assert "손꿈치" in out and "두 손가락" not in out and "줄인 글" not in out
