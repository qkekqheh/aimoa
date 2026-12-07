"""2단계 참고 링크 점검: 주소가 열리는지, 페이지 제목에 자료 이름이 들어 있는지 확인한다.

제출 직전과 한 달에 한 번 돌린다. 실패한 링크는 official.REFERENCES에서 빼거나 고치고 REF_CHECKED 날짜를 바꾼다.
네트워크가 막힌 곳에서는 '연결 실패'로 나온다(링크가 틀렸다는 뜻은 아님).
    python scripts/check_references.py
"""
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ttaemachum.official import REFERENCES, REF_CHECKED  # noqa: E402


def norm(t: str) -> str:
    return re.sub(r"[\s()·]", "", t)


def main() -> int:
    bad = 0
    seen = set()
    for topic, refs in REFERENCES.items():
        for org, title, url, _ in refs:
            if url in seen:
                continue
            seen.add(url)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "aimoa-link-check"})
                html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
            except Exception as exc:  # noqa: BLE001
                print(f"✗ 연결 실패 [{topic}] {title} {url} ({type(exc).__name__})")
                bad += 1
                continue
            key = norm(title.split("(")[0])
            if key and key not in norm(html):
                print(f"△ 제목 불일치 [{topic}] '{title}'이(가) 페이지에 없음 {url}")
                bad += 1
            else:
                print(f"✓ [{topic}] {title}")
    print(f"점검 {len(seen)}개, 문제 {bad}개 (마지막 확인일 {REF_CHECKED})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
