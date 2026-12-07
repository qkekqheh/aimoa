#!/usr/bin/env bash
# 자료를 새로 받고 모든 결과물을 다시 맞춘다. 인증키만 넣으면 된다.
#   DATA_GO_KR_KEY=<공공데이터포털 인증키> bash scripts/refresh_data.sh [어린이집표준데이터.csv] [유치원일반현황.csv]
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DATA_GO_KR_KEY:?공공데이터포털 인증키를 DATA_GO_KR_KEY에 넣어 주세요}"

echo "1) 복지로·보조금24 육아 지원 내려받기"
python scripts/fetch_welfare.py
if [ "${1:-}" != "" ]; then
  echo "2) 어린이집 자료 담기: $1"
  python scripts/fetch_childcare.py "$1"
else
  echo "2) 어린이집 CSV를 주지 않아 건너뜀"
fi
if [ "${2:-}" != "" ]; then
  echo "2-1) 유치원 자료 담기: $2"
  python scripts/fetch_kindergarten.py "$2"
fi
echo "3) 단위 테스트"
python -m unittest discover -s tests
echo "4) 시나리오 문서(docs/test_scenarios.md) 다시 만들기"
PYTHONPATH=. python scripts/make_scenarios.py
echo "5) 체험 화면 계산 일치(자바스크립트) 확인"
python scripts/export_rules.py && python scripts/check_web.py 3000 && python scripts/build_web.py
echo "6) Lambda 묶음 다시 만들기"
python scripts/build_lambda_zip.py
echo "끝. docs/welfare_counts.md(건수 검증)와 docs/test_scenarios.md(시나리오 11·12)를 확인하세요."
