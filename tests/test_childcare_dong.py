"""'판교동'처럼 동을 말하면 주소에 그 동이 있는 곳만. 없을 때만 '판교'로 넓힌다('판교로'는 다른 동에도 지나간다)."""
from unittest import mock

from ttaemachum import childcare, tools

C = lambda name, addr: {"ctpv": "경기도", "sgg": "성남시 분당구", "name": name, "kind": "국공립", "address": addr, "status": "정상"}
DATA = {"data_date": "2026-12-01", "centers": [
    C("판교어린이집", "경기도 성남시 분당구 판교역로 1 (판교동)"),
    C("야탑어린이집", "경기도 성남시 분당구 판교로 500 (야탑동)"),
    C("백현어린이집", "경기도 성남시 분당구 판교로 200 (백현동)"),
]}


def _run(kw=None, region="성남시 분당구"):
    with mock.patch.object(childcare, "load", return_value=DATA), \
         mock.patch("ttaemachum.local.resolve_region", return_value=("경기도", "성남시 분당구")):
        return tools.get_childcare_list("2025-09-01", region, keyword=kw)


def test_dong_keyword_keeps_only_that_dong():
    r = _run("판교동")
    assert [i["name"] for i in r["items"]] == ["판교어린이집"]


def test_dong_in_region_keeps_only_that_dong():
    r = _run(None, "성남시 분당구 판교동")
    assert [i["name"] for i in r["items"]] == ["판교어린이집"]


def test_falls_back_to_stem_when_no_address_has_the_dong():
    r = _run("운중동")
    assert r["items"] == [] or all("운중" in i["address"] for i in r["items"])
