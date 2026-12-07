"""육아 비서(기억·브리핑·알림·지우기)."""
import json, os, tempfile, time, unittest
from unittest import mock
from ttaemachum import family, tools as t, dispatch

U = "kakao-user-abcdef123"


class FamilyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.p = mock.patch.object(family, "FAMILY_DIR", self.dir); self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_needs_consent_and_key(self):
        r = t.family_remember(U, "2025-06-15")
        self.assertEqual(r["status"], "need_consent")
        for word in ("보호자(법정대리인)", "목적", "항목", "보유 기간", "동의하지 않아도 돼요", "② 건강 기록"):
            self.assertIn(word, r["markdown"])
        self.assertFalse(t.family_remember("short", "2025-06-15", consent="예")["ok"])
        self.assertEqual([f for f in os.listdir(self.dir) if not f.startswith(".")], [])

    def test_key_is_hashed_and_no_raw_key_in_file(self):
        t.family_remember(U, "2025-06-15", region="하남시", consent="예")
        files = [f for f in os.listdir(self.dir) if not f.startswith(".")]
        self.assertEqual(len(files), 1)
        self.assertNotIn(U, files[0])
        self.assertNotIn(U, open(os.path.join(self.dir, files[0])).read())

    def test_remember_two_children_and_briefing(self):
        t.family_remember(U, "2026-10-05", child="첫째", region="하남시", consent="예")
        t.family_remember(U, "2027-03-01", child="둘째", birth_order=2, consent="예")
        r = t.family_briefing(U, as_of="2026-11-30")
        self.assertIn("### 첫째", r["markdown"]); self.assertIn("### 둘째 (출산 예정)", r["markdown"])
        self.assertIn("⚠️ 기한 임박", r["markdown"])
        self.assertEqual(r["alerts"][0]["days_left"], 3)
        a = t.family_alerts(U, as_of="2026-11-30")
        self.assertEqual(len(a["messages"]), 1)
        self.assertIn("3일 뒤", a["messages"][0])

    def test_record_done_removes_items(self):
        t.family_remember(U, "2025-06-15", consent="예")
        before = t.family_briefing(U, as_of="2026-11-30")["markdown"]
        t.family_record(U, "A형간염 1차")
        after = t.family_briefing(U, as_of="2026-11-30")["markdown"]
        self.assertIn("A형간염 1차", before); self.assertNotIn("A형간염 1차", after)

    def test_child_required_when_many(self):
        t.family_remember(U, "2025-06-15", child="첫째", consent="예")
        t.family_remember(U, "2026-09-01", child="둘째", birth_order=2, consent="예")
        self.assertFalse(t.family_record(U, "DTaP 1차")["ok"])
        self.assertTrue(t.family_record(U, "DTaP 1차", child="둘째")["ok"])

    def test_forget_one_and_all(self):
        t.family_remember(U, "2025-06-15", child="첫째", consent="예")
        t.family_remember(U, "2026-09-01", child="둘째", birth_order=2, consent="예")
        t.family_forget(U, "둘째")
        self.assertEqual([k["label"] for k in t.family_show(U)["children"]], ["첫째"])
        t.family_forget(U)
        self.assertEqual([f for f in os.listdir(self.dir) if not f.startswith(".")], [])

    def test_ttl_expiry(self):
        t.family_remember(U, "2025-06-15", consent="예")
        p = os.path.join(self.dir, [f for f in os.listdir(self.dir) if not f.startswith(".")][0])
        d = json.load(open(p)); d["updated"] = time.time() - 400 * 86400; json.dump(d, open(p, "w"))
        self.assertEqual(t.family_show(U)["children"], [])

    def test_rejects_real_looking_label(self):
        self.assertFalse(t.family_remember(U, "2025-06-15", child="010-1234-5678", consent="예")["ok"])

    def test_dispatch_requires_user_key(self):
        r = dispatch.run_raw("family_briefing", {})
        self.assertFalse(r["ok"])


class NightWithFamily(unittest.TestCase):
    def test_night_uses_memory_and_mentions_sibling_deadline(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(family, "FAMILY_DIR", d):
            t.family_remember(U, "2023-08-20", child="첫째", region="하남시", consent="예")
            t.family_remember(U, "2026-10-03", child="둘째", birth_order=2, region="하남시", consent="예")
            r = t.get_night_care(user_key=U, child="첫째", location="감일동", temperature_c=39, as_of="2026-11-30", at="23:00")
            self.assertIn("### 육아비서가 함께 챙길 일", r["markdown"])
            self.assertIn("둘째", r["markdown"].split("### 육아비서가 함께 챙길 일")[1])
            self.assertNotIn("생후 3개월 미만인데 38", r["markdown"])
            self.assertTrue(r["open_now"])


def test_purge_expired_removes_untouched_files(tmp_path, monkeypatch):
    import time
    from ttaemachum import family
    monkeypatch.setattr(family, "FAMILY_DIR", str(tmp_path))
    from datetime import date
    family.save_child("old-user", date(2025, 6, 15), label=None, birth_order=1, region=None, consent={"at": 0, "version": "t", "guardian": True})
    family.save_child("new-user", date(2025, 6, 15), label=None, birth_order=1, region=None, consent={"at": 0, "version": "t", "guardian": True})
    old = family._path("old-user")
    d = family._read_json(old); d["updated"] = time.time() - 400 * 86400; family._write_json(old, d)
    assert family.purge_expired(force=True) == 1
    import os
    assert not os.path.exists(old) and os.path.exists(family._path("new-user"))
