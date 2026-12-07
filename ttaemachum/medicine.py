"""어린이 해열제 1회 양: 식약처 허가 용법·용량(e약은요) 문장에서 그대로 찾는다.

원칙
- 공식(mg/kg)으로 새로 계산하지 않는다. 그 제품의 허가 문장에 적힌 'mL/kg' 또는 나이별 mL만 쓴다.
- 문장에 이 아이의 나이·몸무게에 해당하는 값이 없으면 숫자를 말하지 않는다.
- 생후 3개월 미만은 숫자를 말하지 않는다(질병관리청: 3개월 미만 38℃ 이상은 바로 진료).
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request

_DATA = os.path.join(os.path.dirname(__file__), "data", "med_easy.json")
_API = "https://apis.data.go.kr/1471000/DrbEasyDrugInfoService/getDrbEasyDrugList"
_ING = re.compile(r"\((아세트아미노펜|이부프로펜|덱시부프로펜)\)\s*$")
SOURCE = "식품의약품안전처 의약품개요정보(e약은요)"
_cache: dict | None = None


def _norm(s: str) -> str:
    return re.sub(r"[\s()\[\]·,]|밀리그램|밀리그람", "", str(s or "")).lower()


def load() -> list[dict]:
    global _cache
    if _cache is None:
        try:
            with open(_DATA, encoding="utf-8") as f:
                _cache = json.load(f)
        except (OSError, ValueError):
            _cache = {"items": []}
    return _cache["items"]


def _live(name: str) -> list[dict]:
    key = os.environ.get("MFDS_KEY") or os.environ.get("DATA_GO_KR_KEY")   # 같은 공공데이터포털 키로 된다(빌더 시크릿 5개 제한)
    if not key:
        return []
    url = f"{_API}?serviceKey={key}&type=json&numOfRows=50&itemName={urllib.parse.quote(name)}"
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            body = json.loads(r.read().decode("utf-8")).get("body") or {}
        return [it for it in (body.get("items") or []) if _ING.search(str(it.get("itemName", "")).strip())]
    except Exception:
        return []


def ingredient(item: dict) -> str | None:
    m = _ING.search(str(item.get("itemName", "")).strip())
    return m.group(1) if m else None


def _for_kids(item: dict) -> bool:
    u = item.get("useMethodQesitm") or ""
    return not re.match(r"\s*(만\s*)?12세 이상|\s*성인은 1회 (1|2)", u) or "어린이의 경우" in u or re.search(r"\d+\s*~\s*\d+\s*세는", u) is not None


# 제품 이름이 아닌 말: 이것만으로는 어떤 약인지 알 수 없다
GENERIC = re.compile(r"(어린이|아기|애기|유아|키즈)?(용)?(해열제|해열|시럽|물약|약|현탁액|해열진통제|열내리는약|열나는약|해열시럽|가루약)")
# 성분 이름만 말하면(제품이 여럿이라 고를 수 없다) 상자 이름을 묻는다
INGREDIENT_ONLY = re.compile(r"(어린이|아기|유아|키즈)?(용)?(아세트아미노펜|이부프로펜|덱시부프로펜|파라세타몰)(시럽|현탁액|해열제|성분|약)?")


def suggest(name: str, n: int = 3) -> list[str]:
    """오타('브루펜'·'맥시브펜'·'타이래놀')에 가까운 어린이 해열제 이름. 양은 주지 않고 되묻는 데만 쓴다."""
    import difflib
    q = _norm(name)
    if len(q) < 2:
        return []
    names = {}
    for it in load():
        if _for_kids(it):
            base = re.sub(r"\(.*", "", it["itemName"])
            names.setdefault(_norm(base), base)
    keys = list(names)
    short = {re.sub(r"^(어린이|키즈|유아)", "", re.sub(r"(시럽|현탁액|좌약|좌제|정|츄어블정)$", "", k)): k for k in keys}
    q2 = re.sub(r"^(어린이|키즈|유아)", "", re.sub(r"(시럽|현탁액)$", "", q))
    hit = difflib.get_close_matches(q2, list(short), n=n, cutoff=0.6) or difflib.get_close_matches(q, keys, n=n, cutoff=0.6)
    return [names[short.get(h, h)] for h in hit]


# 여러 성분이 섞인 감기약·기침약·콧물약(여기서 양을 안내하지 않음)
COLD = re.compile(r"감기|콧물|코감기|기침|가래|콜드|코프|노즈|목감기|종합|코막힘|비염|알레르기")
# 처방약
RX = re.compile(r"처방|항생제|병원에서|약국에서\s*지어|조제|가루약\s*지어|약\s*봉투")


_EN_NAMES = {"tylenol": "타이레놀", "maxibufen": "맥시부펜", "champ": "챔프", "brufen": "부루펜", "sethofen": "세토펜"}


def spoken(name: str) -> str:
    """부모가 말한 약 이름을 다듬는다. 색('챔프 빨간거')은 지우고 이름만 남긴다: 색으로 제품을 정하지 않는다(되묻기로 간다).
    통 크기('부루펜 시럽 100ml'), 영어 이름('Tylenol'), 낱말 순서('타이레놀 어린이')도 맞춘다."""
    s = str(name or "").strip()
    low = s.lower()
    for en, ko in _EN_NAMES.items():
        low = low.replace(en, ko)
    s = re.sub(r"\d+(\.\d+)?\s*(ml|미리|cc|밀리리터|밀리)", " ", low)
    s = re.sub(r"(빨간|빨강|파란|파랑|노란|노랑|주황|초록|하얀|흰|분홍)\s*색?\s*(거|꺼|것|병|통|약)?", " ", s)
    toks = [t for t in s.split() if t not in ("거", "꺼", "것", "그거", "이거")]
    if "어린이" in toks and toks[0] != "어린이":
        toks.remove("어린이"); toks.insert(0, "어린이")
    return " ".join(toks) or str(name or "")


def find(name: str) -> list[dict]:
    """이름으로 제품 찾기. 어린이용(시럽·현탁액 등) 해열제 단일 성분만."""
    name = spoken(name)
    q0 = _norm(name)
    if GENERIC.fullmatch(q0) or INGREDIENT_ONLY.fullmatch(q0):   # '시럽'·'해열제'·'이부프로펜'만으로는 제품을 고를 수 없다
        return []
    pool = load()
    full = [it for it in pool if _norm(it["itemName"]).startswith(q0) and len(q0) >= 3]
    kids_full = [h for h in full if _for_kids(h)]
    if kids_full and len({ingredient(h) for h in full}) == 1:    # '챔프시럽'처럼 이름을 다 말하면 그 제품
        return sorted(kids_full, key=lambda h: (not re.search(r"시럽|현탁액", h["itemName"]), len(h["itemName"])))
    q = re.sub(r"(시럽|현탁액|해열제|약)$", "", q0) or q0
    if len(q) < 2:
        return []
    hits = [it for it in pool if q in _norm(it["itemName"])]
    if not hits:
        hits = [it for it in _live(name) if q in _norm(it["itemName"])]
    hits = [h for h in hits if _for_kids(h)]
    exact = [h for h in hits if _norm(h["itemName"]).startswith(q) and re.search(r"시럽|현탁액", h["itemName"])]
    return exact if len(exact) == 1 else sorted(hits, key=lambda h: (not re.search(r"시럽|현탁액", h["itemName"]), len(h["itemName"])))


def _f(x: str) -> float:
    return float(x)


def dose(item: dict, months: int, weight_kg: float | None) -> dict:
    """허가 문장에서 이 아이에게 해당하는 1회 양을 찾는다. 없으면 status로 이유를 알린다."""
    u = re.sub(r"\s+", " ", item.get("useMethodQesitm") or "")
    out = {"item": item["itemName"], "ingredient": ingredient(item), "label": u}
    if months < 3:
        return {**out, "status": "under3m"}
    rows = table_for(item)
    if rows:                                           # 허가 용법용량 표가 있으면 표의 칸만 쓴다(계산하지 않음)
        return _from_table(out, rows, months, weight_kg, u)
    # 1) 몸무게당 mL가 적힌 제품(예: 덱시부프로펜 시럽 '생후 6개월 이상의 소아는 1회 0.4~0.6 mL/kg')
    m = re.search(r"(?:생후\s*(\d+)\s*개월 이상의 소아는\s*)?1회\s*([\d.]+)\s*~\s*([\d.]+)\s*mL/kg", u)
    if m:
        sent = next(s for s in re.split(r"(?<=[.다])\s", u) if "mL/kg" in s)
        min_m = int(m.group(1)) if m.group(1) else None
        if min_m is not None and months < min_m:
            return {**out, "status": "below_label", "min_months": min_m, "sentence": sent}
        if weight_kg is None:
            return {**out, "status": "need_weight", "sentence": sent}
        lo, hi = round(weight_kg * _f(m.group(2)), 1), round(weight_kg * _f(m.group(3)), 1)
        mx = re.search(r"1일 최대\s*(\d+)\s*회", u)
        return {**out, "status": "ok", "basis": "weight", "ml": (lo, hi), "sentence": sent,
                "per_day": int(mx.group(1)) if mx else None,
                "calc": f"{weight_kg:g}kg × {m.group(2)}~{m.group(3)}mL/kg"}
    # 2) 나이별 1회 mL가 적힌 제품. 1회 양 문장만 본다: '1일 최대', '1일량', '최고', 성인·관절염 문장은 버린다.
    rows = []
    for sent in re.split(r"(?<=[.다])\s+", u):
        if not re.search(r"m[lL]", sent) or re.search(r"최대|1일량|최고|성인|관절염", sent):
            continue
        marks = list(re.finditer(r"(?:만\s*)?(\d+)\s*(?:~\s*(\d+)\s*)?(개월|세)(?:는|은)", sent))
        for k, mk in enumerate(marks):
            piece = sent[mk.end(): marks[k + 1].start() if k + 1 < len(marks) else len(sent)]
            ml = re.search(r"([\d.]+)\s*(?:~\s*([\d.]+))?\s*m[lL]", piece)
            if not ml:
                continue
            lo_a = int(mk.group(1)); hi_a = int(mk.group(2) or mk.group(1))
            a, b = (lo_a, hi_a) if mk.group(3) == "개월" else (lo_a * 12, hi_a * 12 + 11)
            lo, hi = _f(ml.group(1)), _f(ml.group(2) or ml.group(1))
            if hi > 30 or lo <= 0:
                continue                                   # 어린이 1회 양으로 볼 수 없는 값은 쓰지 않는다
            rows.append((a, b, lo, hi, (mk.group(0) + piece).strip(" ,")))
    if rows:
        hit = [r for r in rows if r[0] <= months <= r[1]]
        if not hit:
            return {**out, "status": "below_label" if months < min(r[0] for r in rows) else "no_row",
                    "min_months": min(r[0] for r in rows)}
        a, b, lo, hi, txt = hit[0]
        per = re.search(r"1일\s*(\d)\s*[~-]\s*(\d)\s*회", u)
        mx = re.search(r"(?:어린이의 경우 .*?)?" + re.escape(f"{a // 12}~{b // 12}세는 1일 최대") + r"[^,.]*|1일 5회\s*\([^)]*\)", u) if a >= 12 else re.search(r"1일 5회\s*\([^)]*\)", u)
        return {**out, "status": "ok", "basis": "age", "ml": (lo, hi), "sentence": txt,
                "per_day_text": per.group(0) if per else None, "max_text": mx.group(0) if mx else None}
    return {**out, "status": "see_label"}


def alternatives(months: int, weight_kg: float | None, exclude: str = "", limit: int = 3) -> list[str]:
    """이 나이(와 몸무게)에 허가 문장으로 1회 양을 찾을 수 있는 다른 어린이 해열제 이름(성분별로 골고루)."""
    seen, out = set(), []
    known = ("맥시부펜시럽", "세토펜현탁액", "챔프이부펜시럽", "어린이부루펜시럽", "콜대원키즈이부펜시럽")
    rank = lambda i: (next((k for k, n in enumerate(known) if i["itemName"].startswith(n)), len(known)), i["itemName"])
    for it in sorted(load(), key=rank):
        if it["itemName"] == exclude or not re.search(r"시럽|현탁액", it["itemName"]):
            continue
        d = dose(it, months, weight_kg)
        ing = ingredient(it)
        if d["status"] == "ok" and ing not in seen:
            seen.add(ing)
            out.append(f"{it['itemName'].split('(')[0]}({ing})")
        if len(out) >= limit:
            break
    return out


# ── 허가정보(의약품 제품 허가정보 Service08) 용법용량 표 ──────────────────────────
_PERMIT = "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtPrmsnDtlInq08"


def _cells(html_text: str) -> list[list[list[str]]]:
    import html as _h
    out = []
    for m in re.finditer(r'tagName="table"[^>]*><!\[CDATA\[(.*?)\]\]>', html_text or "", re.S):
        rows = []
        for tr in re.findall(r"<tr>(.*?)</tr>", m.group(1), re.S):
            rows.append([re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", td))).strip()
                         for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)])
        out.append(rows)
    return out


def _age_months(text: str) -> tuple[int, int] | None:
    t = text.replace("∼", "~").replace(" ", "").replace("만", "")
    m = re.fullmatch(r"(\d+)(개월|세)?[~\-](\d+)(개월|세)", t)
    if m:
        u1 = m.group(2) or m.group(4)
        a, b = int(m.group(1)), int(m.group(3))
        if u1 == "개월" and m.group(4) == "개월":
            return a, b
        if u1 == "세" and m.group(4) == "세":
            return a * 12, b * 12 + 11
        return None
    m = re.fullmatch(r"(\d+)(개월|세)", t)
    if m:
        a = int(m.group(1))
        return (a, a) if m.group(2) == "개월" else (a * 12, a * 12 + 11)
    return None


def _weight(text: str) -> tuple[float, float] | None:
    t = text.replace("∼", "~").replace(" ", "")
    m = re.fullmatch(r"([\d.]+)kg이상", t)
    if m:
        return float(m.group(1)), 200.0
    m = re.fullmatch(r"([\d.]+)[~\-]([\d.]+)kg", t)
    return (float(m.group(1)), float(m.group(2))) if m else None


def _dose_cell(text: str) -> tuple[float, float, str] | None:
    t = text.replace("∼", "~")
    m = re.search(r"([\d.]+)\s*(?:[~\-]\s*([\d.]+))?\s*m[lL]", t)
    if m:
        return float(m.group(1)), float(m.group(2) or m.group(1)), "mL"
    m = re.fullmatch(r"\s*([\d.½]+)\s*(?:[~\-]\s*([\d.]+))?\s*(정|포|g)\s*", t)
    if m and "½" not in m.group(1):
        return float(m.group(1)), float(m.group(2) or m.group(1)), m.group(3)
    return None


def parse_permit_table(ud_doc: str) -> list[dict]:
    """허가 용법용량 표 → [{"age":(개월,개월), "w":(kg,kg)|None, "dose":(lo,hi), "unit", "max", "row"}]. 1일 최대 칸은 1회 양으로 쓰지 않는다."""
    out = []
    for tbl in _cells(ud_doc):
        if not tbl:
            continue
        head = tbl[0]
        ai = next((i for i, h in enumerate(head) if "연령" in h), None)
        wi = next((i for i, h in enumerate(head) if "몸무게" in h or "체중" in h), None)
        di = next((i for i, h in enumerate(head) if "이 약" in h and "1회" in h), None)
        if di is None:
            di = next((i for i, h in enumerate(head) if "1회" in h and "최대" not in h and "아세트아미노펜으로서" not in h), None)
        mi = next((i for i, h in enumerate(head) if "최대" in h), None)
        if ai is None or di is None:
            continue
        for r in tbl[1:]:
            if len(r) != len(head):
                continue
            age = _age_months(r[ai])
            dose = _dose_cell(r[di])
            if not age or not dose or dose[1] > 30 or dose[0] <= 0:
                continue
            out.append({"age": age, "w": _weight(r[wi]) if wi is not None else None, "dose": dose[:2], "unit": dose[2],
                        "max": r[mi] if mi is not None else None, "row": " · ".join(r)})
    return out


def permit_live(item_seq: str) -> dict | None:
    key = os.environ.get("MFDS_KEY") or os.environ.get("DATA_GO_KR_KEY")   # 같은 공공데이터포털 키로 된다(빌더 시크릿 5개 제한)
    if not key:
        return None
    url = f"{_PERMIT}?serviceKey={key}&type=json&numOfRows=1&item_seq={urllib.parse.quote(str(item_seq))}"
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            items = (json.loads(r.read().decode("utf-8")).get("body") or {}).get("items") or []
        return items[0] if items else None
    except Exception:
        return None


def table_for(item: dict) -> list[dict]:
    if "table" in item:
        return item["table"] or []
    got = permit_live(item.get("itemSeq", ""))
    rows = parse_permit_table((got or {}).get("UD_DOC_DATA") or "") if got else []
    item["table"] = rows
    if got:
        item["material"] = got.get("MATERIAL_NAME")
    return rows



def _material(item: dict) -> str | None:
    """'총량 : 100밀리리터 중|성분명 : 아세트아미노펜|분량 : 3.2|단위 : 그램' → '100밀리리터 중 아세트아미노펜 3.2그램'."""
    m = item.get("material") or ""
    g = dict(re.findall(r"(총량|성분명|분량|단위)\s*:\s*([^|;]*)", m))
    if not g.get("성분명") or not g.get("분량"):
        return None
    total = re.sub(r"^이 약\s*", "", g.get("총량", "").strip())
    total = total if "중" in total else total + " 중"
    return f"{total} {g['성분명'].strip()} {g['분량'].strip()}{g.get('단위', '').strip()}".strip()


def _from_table(out: dict, rows: list[dict], months: int, w: float | None, label: str) -> dict:
    has_w = any(r.get("w") for r in rows)
    lo_age = min(r["age"][0] for r in rows)
    age_rows = [r for r in rows if r["age"][0] <= months <= r["age"][1]]
    base = {**out, "basis": "table"}
    if months < lo_age:
        return {**base, "status": "below_label", "min_months": lo_age}
    pick, note = None, None
    if has_w and w is not None:
        wr = [r for r in rows if r.get("w") and r["w"][0] <= w < r["w"][1] + 0.1]
        if not wr:
            return {**base, "status": "weight_out", "rows": rows}
        pick = wr[0]
        if age_rows and age_rows[0] is not pick:
            note = f"나이 칸({age_rows[0]['row'].split(' · ')[0]})과 몸무게 칸이 달라요. 허가 문장에 따라 몸무게 칸으로 보여 드려요."
        if pick["age"][0] > months + 24:
            return {**base, "status": "weight_out", "rows": rows}   # 몸무게가 나이에 비해 너무 크면 약사 확인
    elif age_rows:
        pick = age_rows[0]
        if has_w:
            note = "나이 칸으로 보여 드려요. 몸무게를 알려 주시면 몸무게 칸으로 더 정확히 찾아 드려요."
    if pick is None:
        return {**base, "status": "no_row"}
    per = re.search(r"1일\s*(\d)\s*[~-]\s*(\d)\s*회|1일\s*(?:최대\s*)?(\d)\s*회", label)
    mx5 = re.search(r"1일\s*5회\s*\([^)]*\)", label)
    return {**base, "status": "ok", "ml": pick["dose"], "unit": pick.get("unit", "mL"), "sentence": pick["row"],
            "max_text": pick.get("max") or (mx5.group(0) if mx5 else None), "per_day_text": per.group(0) if per else None,
            "row_note": note, "used": "weight" if (has_w and w is not None) else "age"}
