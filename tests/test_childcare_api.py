import io
from ttaemachum import childcare, tools

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?><response><item>
<sidoname>경기도</sidoname><sigunname>하남시</sigunname><stcode>41450000001</stcode><crname>하남시립감일어린이집</crname>
<crtypename>국공립</crtypename><crstatusname>정상</crstatusname><craddr>경기도 하남시 감일로 1</craddr><crtelno>031-000-0001</crtelno>
<crcapat>99</crcapat><crchcnt>90</crchcnt><crcargbname>운영</crcargbname><la>37.5</la><lo>127.1</lo></item>
<item><sidoname>경기도</sidoname><sigunname>하남시</sigunname><crname>해바라기가정어린이집</crname><crtypename>가정</crtypename>
<crstatusname>정상</crstatusname><craddr>경기도 하남시 미사로 2</craddr><crtelno>031-000-0002</crtelno><crcapat>20</crcapat><crchcnt>18</crchcnt>
<crcargbname>미운영</crcargbname></item>
<item><crname>문닫은어린이집</crname><crtypename>민간</crtypename><crstatusname>폐지</crstatusname></item></response>"""


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_live_list(monkeypatch):
    seen = {}

    def fake_urlopen(url, timeout=0):
        seen["url"] = url
        return _Resp(SAMPLE.encode())
    monkeypatch.setenv("CHILDCARE_LIST_KEY", "test-key")
    monkeypatch.setattr(childcare, "load", lambda *a, **k: None)
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    childcare._live.clear()
    r = tools.get_childcare_list("2025-06-15", "하남시", as_of="2026-11-30")
    md = r["markdown"]
    assert "arcode=41450" in seen["url"] and "cpmsapi021" in seen["url"]
    assert "하남시립감일어린이집" in md and "해바라기가정어린이집" in md and "문닫은어린이집" not in md
    assert md.index("하남시립감일어린이집") < md.index("해바라기가정어린이집")     # 국공립 먼저
    assert "test-key" not in md


def test_live_fallback_without_key(monkeypatch):
    monkeypatch.delenv("CHILDCARE_BASIC_KEY", raising=False)
    monkeypatch.delenv("CHILDCARE_LIST_KEY", raising=False)
    monkeypatch.setattr(childcare, "load", lambda *a, **k: None)
    childcare._live.clear()
    md = tools.get_childcare_list("2025-06-15", "하남시", as_of="2026-11-30")["markdown"]
    assert "입소대기" in md


TEMPLATE = "<response><item><sidoname>01</sidoname><sigunname>02</sigunname><stcode>03</stcode><crname>04</crname></item></response>"


def test_template_answer_is_not_a_list(monkeypatch):
    monkeypatch.setenv("CHILDCARE_BASIC_KEY", "k")
    monkeypatch.delenv("CHILDCARE_LIST_KEY", raising=False)
    monkeypatch.setattr(childcare, "load", lambda *a, **k: None)
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=0: _Resp(TEMPLATE.encode()))
    childcare._live.clear()
    md = tools.get_childcare_list("2025-06-15", "하남시", as_of="2026-11-30")["markdown"]
    assert "| 04 |" not in md and "입소대기" in md


def test_real_021_response(monkeypatch):
    import pathlib
    xml = (pathlib.Path(__file__).parent / "fixtures" / "childcare_021_hanam.xml").read_bytes()
    calls = []

    def fake(url, timeout=0):
        calls.append(url)
        if "cpmsapi021" in url:
            return _Resp(xml)
        return _Resp(TEMPLATE.encode())                 # 어린이집별 조회가 견본만 주어도 목록은 나와야 한다
    monkeypatch.setenv("CHILDCARE_LIST_KEY", "k1")
    monkeypatch.setenv("CHILDCARE_BASIC_KEY", "k2")
    monkeypatch.setattr(childcare, "load", lambda *a, **k: None)
    monkeypatch.setattr("urllib.request.urlopen", fake)
    childcare._live.clear()
    r = tools.get_childcare_list("2025-06-15", "하남시", keyword="참아름", as_of="2026-11-30")
    md = r["markdown"]
    assert "시립참아름어린이집" in md and "031-791-1654" in md and "명·명" not in md
    assert "육아종합지원센터" not in md and "육아종합센터" not in md
    assert any("stcode=" in u for u in calls)


def test_real_operating_key_detail_fills_and_keeps_reopened(monkeypatch):
    """운영키 실제 응답(2026-12-01, 하남 숲속에어린이집): 상태 '재개'도 운영 중으로 보고 정원·현원·교사를 채운다."""
    import pathlib, urllib.request
    from ttaemachum import childcare
    real = pathlib.Path(__file__).parent / "fixtures" / "childcare_030_real.xml"
    rows = childcare.parse_api_xml(real.read_text(encoding="utf-8"), "경기도", "하남시")
    assert rows[0]["status"] == "정상" and rows[0]["capacity"] == "39" and rows[0]["current"] == "24" and rows[0]["teachers"] == "11"
    lst = ("<response><item><stcode>41450000052</stcode><crname>숲속에어린이집</crname></item></response>").encode()
    monkeypatch.setenv("CHILDCARE_LIST_KEY", "x"); monkeypatch.setenv("CHILDCARE_BASIC_KEY", "y")
    childcare._live.clear()
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=0: _Resp(lst if "cpmsapi021" in str(url) else real.read_bytes()))
    got = childcare.enrich(childcare.fetch_region("경기도", "하남시"), "경기도", "하남시")
    assert got and got[0]["current"] == "24" and got[0]["kind"] == "민간" and got[0]["capacity"] == "39"
    childcare._live.clear()


def test_class_age_by_birth_year():
    from datetime import date
    from ttaemachum.childcare import class_age
    # 2026년 0세반 = 2025.1.1 이후 출생, 1세반 = 2024년생(2026년도 보육사업안내)
    assert class_age(date(2025, 6, 15), date(2026, 5, 1))[0] == 0
    assert class_age(date(2024, 12, 31), date(2026, 5, 1))[0] == 1
    a, y, label = class_age(date(2025, 6, 15), date(2026, 12, 1))       # 12월: 다음 3월 신학기 반
    assert (a, y) == (1, 2027) and "2027년 3월부터 만1세반" == label
    assert class_age(date(2025, 6, 15), date(2027, 2, 1))[1] == 2027


def test_by_age_fields_from_spec():
    import pathlib
    from ttaemachum import childcare
    rows = childcare.parse_api_xml((pathlib.Path(__file__).parent / "fixtures" / "childcare_030_real.xml").read_text(encoding="utf-8"), "경기도", "하남시")
    assert rows[0]["by_age"][1] == (1, 5, None) and rows[0]["by_age"][0] == (0, 0, None)


def test_mobile_cards_by_default_and_waitlist_note(monkeypatch):
    import pathlib, urllib.request
    from ttaemachum import childcare, tools
    real = pathlib.Path(__file__).parent / "fixtures" / "childcare_030_real.xml"
    lst = ("<response><item><stcode>41450000052</stcode><crname>숲속에어린이집</crname></item></response>").encode()
    monkeypatch.setenv("CHILDCARE_LIST_KEY", "x"); monkeypatch.setenv("CHILDCARE_BASIC_KEY", "y")
    childcare._live.clear()
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=0: _Resp(lst if "cpmsapi021" in str(url) else real.read_bytes()))
    md = tools.get_childcare_list("2025-06-15", "하남시", as_of="2026-12-01")["markdown"]
    assert "| 어린이집 |" not in md and "**숲속에어린이집** (민간)" in md
    assert "전체 39명 중 24명 다녀요" in md and "만1세반 1개 반 · 정원 약 5명 중 5명 · 꽉 참 · 입소대기 수 미공개" in md and "[길찾기](" in md
    full = tools.get_childcare_list("2025-06-15", "하남시", as_of="2026-12-01", detail="full")["markdown"]
    assert "| 어린이집 |" in full
    childcare._live.clear()


def test_detail_lookup_is_parallel_and_capped(monkeypatch):
    import time, urllib.request
    from ttaemachum import childcare
    lst = ("<response>" + "".join(f"<item><stcode>4145000{i:04d}</stcode><crname>테스트{i}어린이집</crname></item>" for i in range(20)) + "</response>").encode()
    monkeypatch.setenv("CHILDCARE_LIST_KEY", "x"); monkeypatch.setenv("CHILDCARE_BASIC_KEY", "y")
    childcare._live.clear(); childcare._detail_cache.clear()
    def slow(url, timeout=0):
        if "cpmsapi021" in str(url):
            return _Resp(lst)
        time.sleep(1.0)
        return _Resp(TEMPLATE.encode())
    monkeypatch.setattr(urllib.request, "urlopen", slow)
    rows = childcare.fetch_region("경기도", "하남시")
    s = time.time()
    childcare.enrich(rows, "경기도", "하남시")
    assert time.time() - s < childcare.DETAIL_BUDGET + 0.8          # 20곳 × 1초를 차례로 묻지 않는다
    childcare._live.clear(); childcare._detail_cache.clear()


def test_age_class_room_and_ranking():
    from ttaemachum import childcare
    from ttaemachum.render import class_room, _age_class_text
    assert class_room([2, 7, 3], 1) == (10, 3)
    assert "자리 약 3명 · 이 반 입소대기 3명" in _age_class_text([2, 7, 3], 1, 0)
    assert "꽉 참" in _age_class_text([1, 5, 0], 1, 0)
    rows = [{"name": "가", "kind": "국공립", "by_age": {1: [1, 5, 9]}}, {"name": "나", "kind": "민간", "by_age": {1: [2, 6, 1]}},
            {"name": "다", "kind": "국공립"}, {"name": "라", "kind": "가정", "by_age": {1: [0, 0, 0]}}]
    assert [r["name"] for r in childcare.rank_for_age(rows, 1)] == ["나", "가", "라", "다"]


def test_class_room_never_more_than_center_vacancy():
    from ttaemachum.render import class_room, _age_class_text
    assert class_room([4, 8, 3], 1, "20", "20") == (20, 0)
    assert "전체 정원이 다 차서 자리 없음" in _age_class_text([4, 8, 3], 1, 1, "20", "20")
    assert class_room([4, 8, 3], 1, "83", "78") == (20, 5)
