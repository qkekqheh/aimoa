"""육아 관련 공공 지원을 내려받아 ttaemachum/data/welfare.json에 담는다. 본체는 ttaemachum/welfare_fetch.py.

  DATA_GO_KR_KEY=<공공데이터포털 일반 인증키(Decoding)> python scripts/fetch_welfare.py
  python scripts/fetch_welfare.py --raw          # 각 API 첫 쪽 응답 원문만 보여 준다(필드 이름 확인용)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ttaemachum.welfare_fetch import main  # noqa: E402

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:                 # 받기 실패는 한 줄로 알린다
        print(f"실패: {exc}", file=sys.stderr)
        sys.exit(1)
