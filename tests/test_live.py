import os
from unittest import mock
from ttaemachum import live, tools


def test_live_off_without_key_or_with_as_of():
    with mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("DATA_GO_KR_KEY", None)
        assert not live.enabled()
    with mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "x"}):
        assert live.enabled()
        assert not live.enabled(as_of="2026-12-15")
        assert not live.enabled(at="23:00")


def test_live_result_used_and_labeled():
    fake = [{"name": "실시간소아청소년과의원", "address": "경기도 하남시 어딘가 1", "tel": "031-0", "kind": "의원",
             "sido": "경기도", "sgg": "하남시", "note": "", "week": {str(d): ["0000", "2400"] for d in range(1, 9)}}]
    with mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "x"}), mock.patch.object(live, "clinics", return_value=fake):
        r = tools.get_night_care("하남시")
    assert r["night_care_data_date"] == "실시간(방금 조회)"
    assert r["open_now"][0]["name"] == "실시간소아청소년과의원"


def test_live_failure_falls_back():
    with mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "x"}), mock.patch.object(live, "clinics", return_value=None):
        r = tools.get_night_care("하남시")
    assert r["ok"] and r["night_care_data_date"] != "실시간(방금 조회)"


def test_parse_clinics_unified_city():
    xml = ("<response><header><resultCode>00</resultCode></header><body><items><item><dutyName>A소아과</dutyName>"
           "<dutyAddr>전남광주통합특별시 서구 대남대로 1</dutyAddr><dutyTime1s>0900</dutyTime1s><dutyTime1c>1800</dutyTime1c>"
           "</item></items></body></response>")
    r = live.parse_clinics(xml)[0]
    assert (r["sido"], r["sgg"]) == ("광주광역시", "서구") and r["week"]["1"] == ["0900", "1800"]
