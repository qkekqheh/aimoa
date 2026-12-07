"""유치원 일반현황 CSV(유치원알리미·교육청 공개 자료)를 읽어 ttaemachum/data/kindergarten.json에 담는다.

  python scripts/fetch_kindergarten.py 유치원일반현황.csv [다른파일.csv ...]

머리글 이름이 조금 달라도 '유치원명', '설립유형', '주소', '전화', '정원', '현원', '통학차량'이 들어간 열을 찾는다.
시·도와 시·군·구는 '시도'·'시군구' 열이 있으면 쓰고, 없으면 주소 앞부분으로 정한다.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ttaemachum import local  # noqa: E402

OUT = ROOT / "ttaemachum" / "data" / "kindergarten.json"
COLUMNS = {
    "ctpv": ("시도명", "시도"),
    "sgg": ("시군구명", "시군구"),
    "name": ("유치원명",),
    "kind": ("설립유형", "설립구분", "설립"),
    "address": ("도로명주소", "주소"),
    "phone": ("전화번호", "전화"),
    "capacity": ("인가총정원", "정원"),
    "current": ("현원",),
    "bus": ("통학차량운영여부", "차량운영여부", "통학차량"),
    "homepage": ("홈페이지",),
}


def _read(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return list(csv.DictReader(io.StringIO(raw.decode(enc))))
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"{path}: 글자 코드를 읽지 못했습니다.")


def _col(headers, words):
    for w in words:
        for h in headers:
            if w in h.replace(" ", ""):
                return h
    return None


def _place(address: str) -> tuple[str, str]:
    """주소 앞부분으로 (시·도, 시·군·구). '경기도 수원시 영통구 …'는 수원시로 본다. 세종은 시·군·구가 없다."""
    parts = address.split()
    if not parts:
        return "", ""
    sido = next((full for full, aliases in local.SIDO.items()
                 if local._norm(parts[0]) in (local._norm(full), *aliases)), "")
    if not sido:
        return "", ""
    sgg = parts[1] if len(parts) > 1 and parts[1][-1:] in ("시", "군", "구") else ""
    return sido, sgg


def convert(rows: list[dict]) -> list[dict]:
    if not rows:
        return []
    headers = list(rows[0].keys())
    cols = {k: _col(headers, w) for k, w in COLUMNS.items()}
    if not cols["name"]:
        raise SystemExit(f"'유치원명' 열을 찾지 못했습니다 (머리글: {headers})")
    out = []
    for r in rows:
        k = {key: (r.get(h) or "").strip() if h else "" for key, h in cols.items()}
        if not k["ctpv"] or not k["sgg"]:
            sido, sgg = _place(k["address"])
            k["ctpv"] = k["ctpv"] or sido
            k["sgg"] = k["sgg"] or sgg
        for full, aliases in local.SIDO.items():
            if local._norm(k["ctpv"]) in (local._norm(full), *aliases):
                k["ctpv"] = full
        for key in ("capacity", "current"):
            k[key] = int(k[key]) if k[key].isdigit() else None
        out.append(k)
    return sorted(out, key=lambda k: (k["ctpv"], k["sgg"], k["name"], k["address"]))


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    rows = []
    for p in sys.argv[1:]:
        rows += _read(Path(p))
    items = convert(rows)
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).date().isoformat()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"data_date": today, "source": "유치원알리미 유치원 일반현황", "kindergartens": items},
                              ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"저장: {OUT} (유치원 {len(items)}곳)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
