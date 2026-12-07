"""어린이집·유치원: 나이 반, 신청 시기 문구, 요약 숫자를 고정한다(실시간 목록 없이)."""
import pytest

from ttaemachum import tools as t
from ttaemachum.dispatch import run_text


@pytest.mark.parametrize("birth,klass", [("2023-06-15", "만 3세반"), ("2022-01-15", "만 4세반"), ("2021-12-31", "만 5세반")])
def test_next_kindergarten_class_2027(birth, klass):
    plan = t.get_kindergarten(birth, as_of="2026-12-07")["plan"]
    nxt = next(p for p in plan if p["status"] != "지났음")
    assert nxt["class"] == klass and nxt["school_year"] == 2027


@pytest.mark.parametrize("as_of,status", [("2026-06-01", "예정"), ("2026-10-15", "신청 시기"), ("2026-12-07", "신청 시기"),
                                          ("2027-02-10", "신청 시기"), ("2027-03-02", "지났음")])
def test_application_season_status(as_of, status):
    plan = t.get_kindergarten("2022-01-15", as_of=as_of)["plan"]
    p = next(x for x in plan if x["school_year"] == 2027)
    assert p["status"] == status


def test_season_lead_is_not_future_tense():
    out, _ = run_text("get_kindergarten", {"birth_date": "2022-01-15", "as_of": "2026-12-07"})
    assert "지금이 신청 시기" in out and "11월 무렵" not in out.split("\n\n")[1]


def test_summary_does_not_count_partial_kinds():
    from ttaemachum.render import render_childcare
    import inspect
    params = inspect.signature(render_childcare).parameters
    rows = [{"name": f"가{i}", "kind": "국공립" if i < 3 else ""} for i in range(10)]
    kwargs = {k: None for k in params}
    from datetime import date
    kwargs.update({"birth": date(2025, 6, 15), "as_of": date(2026, 12, 7), "expected": False, "rows": rows})
    for k in params:
        if k in ("sido",):
            kwargs[k] = "서울특별시"
        if k in ("sgg",):
            kwargs[k] = "마포구"
    md = render_childcare(**kwargs)
    assert "운영 중 10곳." in md and "국공립 3곳" not in md


@pytest.mark.parametrize("region", ["수원시", "영통구", "잠실역 근처", "광주 북구"])
def test_childcare_without_key_still_guides(region, monkeypatch):
    monkeypatch.delenv("CHILDCARE_LIST_KEY", raising=False)
    monkeypatch.delenv("CHILDCARE_BASIC_KEY", raising=False)
    out, err = run_text("get_childcare_list", {"birth_date": "2025-06-15", "region": region, "as_of": "2026-12-07"})
    assert not err and "아이사랑" in out


def test_kind_table_fills_missing_kind():
    from ttaemachum import childcare
    k = childcare._kinds()
    assert len(k) > 20000 and set(k.values()) <= set(childcare.TYPE_ORDER)


def test_dong_in_region_becomes_keyword(monkeypatch):
    from ttaemachum import tools
    seen = {}
    def fake(region):
        seen["region"] = region
        return None
    monkeypatch.setattr("ttaemachum.childcare.load", lambda: None)
    monkeypatch.setattr("ttaemachum.childcare.resolve", fake)
    monkeypatch.setattr("ttaemachum.childcare.live_data", lambda a, b: None)
    monkeypatch.setattr("ttaemachum.local.resolve_region", lambda r, d: ("경기도", "하남시"))
    tools.get_childcare_list("2025-06-15", "하남시 덕풍동", as_of="2026-12-07")
    assert seen["region"] == "하남시"
