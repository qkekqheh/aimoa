from ttaemachum import medicine as M
from ttaemachum import tools as T

A = "2026-12-01"


def ml(r):
    return tuple(r["ml"]) if r.get("ml") else None


def test_official_table_row_by_weight():
    # 맥시부펜시럽 허가 표: '12-23개월 · 10.0-11.9 kg · 4~7 mL' (공식은 쓰지 않는다)
    r = T.get_med_dose("맥시부펜", birth_date="2025-06-15", weight_kg=11, as_of=A)
    assert r["status"] == "ok" and ml(r) == (4.0, 7.0)
    assert "🚨" in r["markdown"] and "10.0-11.9 kg" in r["markdown"] and "1.2그램" in r["markdown"]
    # 몸무게 칸이 나이 칸보다 우선(허가 문장: 몸무게를 아는 경우 몸무게에 따른 용량이 더 적절)
    assert ml(T.get_med_dose("맥시부펜", birth_date="2025-06-15", weight_kg=13, as_of=A)) == (5.0, 9.0)


def test_tylenol_and_champ_now_have_numbers():
    r = T.get_med_dose("어린이타이레놀현탁액", birth_date="2025-06-15", weight_kg=11, as_of=A)
    assert ml(r) == (3.5, 3.5) and "8 ~ 11.9kg" in r["markdown"]
    r = T.get_med_dose("챔프시럽", birth_date="2025-06-15", weight_kg=13, as_of=A)
    assert r["item"] == "챔프시럽(아세트아미노펜)" and ml(r) == (5.0, 5.0)


def test_age_table_uses_single_dose_not_daily_max():
    assert ml(T.get_med_dose("콜대원키즈이부펜", birth_date="2025-06-15", as_of=A)) == (2.5, 5.0)
    assert ml(T.get_med_dose("이브듀오", birth_date="2025-06-15", as_of=A)) == (1.25, 2.5)   # 농도가 달라 양이 다르다


def test_no_number_cases():
    assert ml(T.get_med_dose("어린이타이레놀현탁액", birth_date="2026-11-01", as_of=A)) is None      # 3개월 미만
    assert T.get_med_dose("맥시부펜", birth_date="2026-07-01", weight_kg=7, as_of=A)["status"] == "below_label"
    assert T.get_med_dose("챔프", birth_date="2025-06-15", as_of=A)["status"] == "ambiguous"
    assert T.get_med_dose("판콜에이", birth_date="2025-06-15", as_of=A)["status"] == "not_found"
    assert T.get_med_dose("챔프시럽", birth_date="2026-05-01", weight_kg=6.5, as_of=A)["status"] == "weight_out"
    assert T.get_med_dose("어린이용타스펜정", birth_date="2025-06-15", as_of=A)["status"] == "below_label"   # 알약은 만 2세부터


def test_range_explained_and_alternatives():
    r = T.get_med_dose("맥시부펜", birth_date="2025-06-15", weight_kg=11, as_of=A)
    assert "범위 안이면 모두 허가된 양" in r["markdown"] and "7mL를 넘기지" in r["markdown"]
    r = T.get_med_dose("챔프이부펜", birth_date="2026-03-01", weight_kg=9, as_of=A)
    assert r["status"] == "below_label" and "맥시부펜시럽(덱시부프로펜)" in r["markdown"] and "세토펜현탁액" in r["markdown"]
    assert "mL" not in r["markdown"].split("다른 해열제")[1].split("\n")[0]     # 대안은 이름만


def test_every_table_row_is_single_dose_and_sane():
    for it in M.load():
        for row in it.get("table") or []:
            lo, hi = row["dose"]
            assert 0 < lo <= hi <= 30, (it["itemName"], row)
            assert row["age"][0] <= row["age"][1]
        for months in (3, 6, 12, 24, 48, 96, 140):
            for w in (None, 5.0, 9.0, 14.0, 25.0):
                d = M.dose(it, months, w)
                if d["status"] == "ok":
                    assert 0 < d["ml"][0] <= d["ml"][1] <= 30, (it["itemName"], months, w, d["ml"])


def test_every_ml_row_matches_product_strength():
    """허가 표의 1회 mL × 제품 함량(mg/mL) = 같은 줄의 mg. 잘못 읽은 칸(1일 최대 등)이 있으면 어긋난다."""
    import re
    checked = 0
    for it in M.load():
        g = dict(re.findall(r"(총량|성분명|분량|단위)\s*:\s*([^|;]*)", it.get("material") or ""))
        tot = re.search(r"([\d.]+)\s*(mL|ml|밀리리터)", g.get("총량", ""))
        if not tot or not g.get("분량"):
            continue
        conc = float(g["분량"]) * (1000 if g.get("단위", "").strip() in ("그램", "g") else 1) / float(tot.group(1))
        for r in it.get("table") or []:
            if r["unit"] != "mL":
                continue
            cells = [c for c in r["row"].split(" · ") if c != (r.get("max") or "")]
            m = re.search(r"([\d.]+)\s*(?:~\s*[\d.]+)?\s*mg", " ".join(c for c in cells if "mg" in c))
            if m:
                assert abs(r["dose"][0] * conc - float(m.group(1))) / float(m.group(1)) <= 0.12, (it["itemName"], r["row"])
                checked += 1
    assert checked >= 300


def test_suppository_no_number():
    r = T.get_med_dose("써스펜 좌약", birth_date="2025-06-15", weight_kg=11, as_of=A)
    assert r["status"] == "suppository" and "mL" not in r["markdown"].split("🚨")[0].replace("1회 양", "")


def test_tylenol_short_name_finds_kids_product():
    from ttaemachum import medicine as M
    names = [h["itemName"] for h in M.find("타이레놀")]
    assert names and all("어린이" in n for n in names)


def test_out_of_scope_medicine_messages():
    from ttaemachum import tools as T
    kw = dict(birth_date="2025-03-10", weight_kg=11, as_of="2026-12-01")
    assert T.get_med_dose("콧물약", **kw)["status"] == "combination"
    assert T.get_med_dose("콜대원 콜드", **kw)["status"] == "combination"
    assert T.get_med_dose("항생제 시럽", **kw)["status"] == "prescription"
    for q in ("해열제", "시럽", "어린이 해열제"):
        r = T.get_med_dose(q, **kw)
        assert r["status"] == "need_name" and "ml" not in r["markdown"].lower().replace("몇 ml", "")
    r = T.get_med_dose("콧물약", **kw)
    assert "여기서 양을 찾아 드리는 약" in r["markdown"] and "성분" in r["markdown"]


def test_ingredient_only_asks_brand_and_typos_get_suggestions():
    from ttaemachum.dispatch import run_raw
    r = run_raw("get_med_dose", {"medicine": "이부프로펜", "weight_kg": 11, "birth_date": "2025-06-15"})
    assert r["status"] == "need_name" and "1회" not in r["markdown"].split("근거")[0].replace("1회 양", "")
    r = run_raw("get_med_dose", {"medicine": "타이래놀", "weight_kg": 11, "birth_date": "2025-06-15"})
    assert r["status"] == "not_found" and "혹시" in r["markdown"] and "mL" not in r["markdown"].split("혹시")[0]


def test_unborn_child_dose_says_not_born_yet():
    from ttaemachum.dispatch import run_raw
    r = run_raw("get_med_dose", {"medicine": "챔프시럽", "birth_date": "2027-03-01", "as_of": "2026-12-03"})
    assert r["status"] == "under3m" and "태어나기 전" in r["markdown"] and "# 1회" not in r["markdown"]


def test_crossover_question_goes_to_fever_guide():
    from ttaemachum import dispatch
    t, _ = dispatch.run_text("get_med_dose", {"medicine": "해열제 번갈아 먹여도 돼?", "birth_date": "2025-09-01", "as_of": "2026-12-04"})
    assert "교차복용은 일반적으로 권장하지 않습니다" in t
    assert "mL" not in t.split("###")[0]


import pytest as _pytest


@_pytest.mark.parametrize("said,want", [("챔프 빨간거", "여러 개"), ("챔프 파란거", "여러 개"), ("타이레놀 어린이", "3.5mL"),
                                        ("maxibufen", "4~7mL"), ("부루펜 시럽 100ml", "2.5~5mL"), ("빨간 해열제", "양을 말씀드리지 않을게요")])
def test_spoken_medicine_names(said, want):
    from ttaemachum.dispatch import run_text
    out, _ = run_text("get_med_dose", {"medicine": said, "weight_kg": 11, "birth_date": "2025-09-01", "as_of": "2026-12-07"})
    assert want in out
    if "여러 개" in want or "않을게요" in want:
        assert "# 1회" not in out                 # 색깔로는 제품을 정하지 않는다
