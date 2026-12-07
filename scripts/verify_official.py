"""육아 백과 문장이 공식기관 원문에 글자 그대로 있는지 대조한다.

  python scripts/verify_official.py              # 원문 페이지를 내려받아 대조(인터넷 필요)
  python scripts/verify_official.py --cache DIR  # DIR/<cntnts_sn>.html 이 있으면 그것으로 대조

질병관리청 글은 공공누리 제4유형(변경금지)이라 문장을 고치면 안 된다. 하나라도 원문에 없으면 실패(종료 코드 1).
how=search_index(아이사랑) 출처는 이 스크립트로 대조하지 않는다. 사람이 원문 페이지를 열어 확인한다.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ttaemachum.guide import TOPICS  # noqa: E402
from ttaemachum.official import SOURCES  # noqa: E402


def page_text(raw: str) -> str:
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", raw)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", "", t)


def load(sid: str, cache: str | None) -> str:
    url = SOURCES[sid]["url"]
    if cache:
        name = url.rsplit("=", 1)[-1] + ".html"
        path = os.path.join(cache, name)
        if os.path.exists(path):
            return page_text(open(path, encoding="utf-8", errors="ignore").read())
    last = None
    for _ in range(3):                       # 연결이 가끔 끊겨 세 번까지 다시 시도
        try:
            import ssl
            ctx = ssl.create_default_context()
            ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)   # 예방접종도우미 서버가 옛 방식 재협상을 써서(인증서 검증은 그대로)
            with urllib.request.urlopen(url, timeout=40, context=ctx) as r:
                raw = r.read()
            if raw[:4] == b"%PDF":            # 질병관리청 안내문(PDF)은 글자만 뽑아 대조
                import subprocess, tempfile
                with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
                    f.write(raw); f.flush()
                    txt = subprocess.run(["pdftotext", f.name, "-"], capture_output=True).stdout.decode("utf-8", "ignore")
                return re.sub(r"\s+", "", txt)
            return page_text(raw.decode("utf-8", errors="ignore"))
        except OSError as exc:
            last = exc
    raise SystemExit(f"원문을 내려받지 못했습니다: {url} ({last})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    args = ap.parse_args()
    texts: dict[str, str] = {}
    bad = 0
    total = 0
    for key, topic in TOPICS.items():
        ids = [i for i in topic.get("source_ids", []) if SOURCES[i]["how"] == "direct"]
        if not ids:                              # 검색 색인으로만 확인한 출처(건강보험공단 PDF 등)는 사람이 확인
            print(f"[건너뜀] {key}: 직접 대조할 출처 없음({', '.join(topic.get('source_ids', []))})")
            continue
        for i in ids:
            if i not in texts:
                texts[i] = load(i, args.cache)
        lines = list(topic["always"]) + [p for s in topic["sections"] for p in s["points"]]
        for line in lines:
            total += 1
            needle = re.sub(r"\s+", "", line)
            if not any(needle in texts[i] for i in ids):
                bad += 1
                print(f"[원문에 없음] {key}: {line}")
    print(f"대조 {total}문장, 원문에 없음 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
