"""AWS Lambda 처리기 (함수 URL 또는 API Gateway HTTP API).

올리는 법
  1. 이 파일과 ttaemachum 폴더를 한 zip으로 묶는다:  python scripts/build_lambda_zip.py
  2. Lambda 함수(런타임 Python 3.12 이상, 처리기 lambda_function.lambda_handler)를 만들고 zip을 올린다.
  3. '함수 URL'을 켠다(인증 유형 NONE). 주소가 https://xxxx.lambda-url.<지역>.on.aws/ 로 나온다.
  4. MCP 주소는 그 뒤에 /mcp 를 붙인 것이다.  점검:  python scripts/e2e_check.py https://xxxx.lambda-url.<지역>.on.aws

외부 패키지가 필요 없다(표준 라이브러리만 사용). 환경 변수도 필요 없다.
"""
from __future__ import annotations

import base64
import os

from ttaemachum import mcp_min


def lambda_handler(event, context=None):
    http = (event.get("requestContext") or {}).get("http") or {}
    if http:                                         # 함수 URL · HTTP API (payload 2.0)
        method = http.get("method", "GET")
        path = event.get("rawPath") or "/"
        query = event.get("rawQueryString") or ""
    else:                                            # REST API (payload 1.0)
        method = event.get("httpMethod", "GET")
        path = event.get("path") or "/"
        params = event.get("queryStringParameters") or {}
        query = "&".join(f"{k}={v}" for k, v in params.items())

    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body)

    base_url = os.environ.get("PUBLIC_BASE_URL", "").strip() or None
    if base_url is None:
        domain = (event.get("requestContext") or {}).get("domainName")
        base_url = f"https://{domain}" if domain else None

    had = "PUBLIC_BASE_URL" in os.environ
    if base_url and not os.environ.get("PUBLIC_BASE_URL"):     # 길찾기 링크(/go)도 이 주소로 만든다(요청 동안만)
        os.environ["PUBLIC_BASE_URL"] = base_url
    try:
        status, headers, payload = mcp_min.handle_http(method, path, query, body, base_url)
    finally:
        if not had:
            os.environ.pop("PUBLIC_BASE_URL", None)
    return {"statusCode": status, "headers": headers, "body": payload.decode("utf-8"),
            "isBase64Encoded": False}
