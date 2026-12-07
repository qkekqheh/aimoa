"""도구 설명에 부모가 쓰는 말이 빠지지 않았는지(글자 조각 유사도 근사 시험). 빌더 AI의 실제 선택 시험은 docs/routing_cases.json으로 따로 한다."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import routing_check as R  # noqa: E402


def test_routing_proxy_main_and_holdout():
    d = R.load_cases()
    h1, hk = R.score(d["cases"])
    assert hk == len(d["cases"]) and h1 >= 48
    h1, hk = R.score(d["holdout"])
    assert hk >= len(d["holdout"]) - 1 and h1 >= 27
