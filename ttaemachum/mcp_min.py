"""의존성 없는 MCP 처리기 (파이썬 표준 라이브러리만 사용).

MCP 'Streamable HTTP'의 상태 없는(stateless) JSON 응답 방식만 구현한다.
도구 호출이 요청 한 번, 응답 한 번으로 끝나는 서버에는 이것으로 충분하다.

쓰는 곳
  - AWS Lambda 같은 서버리스 환경 (lambda_function.py)
  - 패키지를 설치할 수 없는 환경
  - 로컬에서 바로 돌려 보기:  python -m ttaemachum.mcp_min   (http://0.0.0.0:8000/mcp)

지원하는 것: initialize, ping, tools/list, tools/call (프로토콜 2024-11-05 ~ 2025-11-25)
지원하지 않는 것: 서버가 먼저 보내는 알림(SSE), 세션, 리소스·프롬프트
"""
from __future__ import annotations

import json
import os
from urllib.parse import parse_qs

from . import __version__, rules, spec
from .dispatch import TOOL_FUNCS, UnknownTool, run_raw, run_text

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MCP_PATHS = ("/mcp", "/mcp/")

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Session-Id, Mcp-Protocol-Version, Authorization",
}


def tool_list() -> list[dict]:
    return [{
        "name": t["name"],
        "title": t["title"],
        "description": t["description"],
        "inputSchema": spec.input_schema(t),
        "annotations": ({"readOnlyHint": False, "destructiveHint": t["name"] in ("family_forget", "baby_undo"), "idempotentHint": t["name"] not in ("baby_log", "family_share"), "openWorldHint": False}
                        if t["name"] in spec.WRITE_TOOLS else {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}),
    } for t in spec.TOOLS]


def _error(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle_message(msg, base_url: str | None = None) -> dict | None:
    """JSON-RPC 메시지 하나를 처리한다. 알림에는 None을 돌려준다."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid Request")
    method = msg.get("method")
    if method is None or "id" not in msg:
        return None                                   # 알림이나 클라이언트의 응답: 답하지 않는다
    msg_id, params = msg["id"], msg.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": spec.SERVER_NAME, "title": spec.SERVER_TITLE, "version": __version__},
            "instructions": spec.INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_list()}
    elif method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(msg_id, -32602, "arguments must be an object")
        try:
            text, _ = run_text(name, arguments, base_url)
        except UnknownTool:
            return _error(msg_id, -32602, f"Unknown tool: {name}")
        except Exception as exc:                       # 계산 중 예기치 못한 오류도 글로 돌려준다
            text = f"처리하지 못했습니다: 도구 실행 중 오류가 났습니다({type(exc).__name__}). 입력값을 확인해 주세요."
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    elif method in ("resources/list", "resources/templates/list", "prompts/list"):
        key = {"resources/list": "resources", "resources/templates/list": "resourceTemplates",
               "prompts/list": "prompts"}[method]
        result = {key: []}
    else:
        return _error(msg_id, -32601, f"Method not found: {method}")
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _json(status: int, payload, extra: dict | None = None) -> tuple[int, dict, bytes]:
    headers = {"Content-Type": "application/json; charset=utf-8", **CORS, **(extra or {})}
    return status, headers, json.dumps(payload, ensure_ascii=False).encode("utf-8")


def handle_http(method: str, path: str, query: str = "", body: bytes | str | None = b"",
                base_url: str | None = None) -> tuple[int, dict, bytes]:
    """HTTP 요청 하나를 처리해 (상태 코드, 헤더, 본문)을 돌려준다. 웹 서버 종류와 무관하다."""
    method = (method or "GET").upper()
    path = path or "/"
    if isinstance(body, str):
        body = body.encode("utf-8")
    body = body or b""

    if method == "OPTIONS":
        return 204, dict(CORS), b""

    if path in ("/health", "/") and method == "GET":
        from . import childcare, local, family
        welfare, centers = local.load(), childcare.load()
        return _json(200, {"ok": True, "name": spec.SERVER_NAME, "version": __version__,
                           "data_version": rules.DATA_VERSION,
                           "welfare_data_date": welfare.get("data_date") if welfare else None,
                           "childcare_data_date": centers.get("data_date") if centers else None,
                           "welfare_refresh": {k: v for k, v in local.REFRESH_STATE.items() if v},
                           "family_encrypted": family.encryption_on(),
                           "family_store": "FAMILY_DIR" if os.environ.get("FAMILY_DIR") else "임시(테스트용 — 기록이 사라질 수 있음)",
                           "family_persistent": family.PERSISTENT,
                           "family_writable": family.WRITABLE,
                           "family_salt_set": bool(os.environ.get("FAMILY_SALT")),
                           "errors": dict(__import__("ttaemachum.dispatch", fromlist=["ERRORS"]).ERRORS)})

    if path == "/go" and method == "GET":            # 길안내 고르기(카카오맵·티맵·네이버 지도·전화)
        from . import go
        status, doc = go.page(query)
        return status, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=86400",
                        "Referrer-Policy": "no-referrer"}, doc.encode("utf-8")

    if path == "/calendar.ics" and method == "GET":
        q = {k: v[0] for k, v in parse_qs(query or "").items()}
        result = run_raw("export_calendar", q, None)
        if not result.get("ok"):
            return _json(400, result)
        headers = {"Content-Type": "text/calendar; charset=utf-8", **CORS,
                   "Content-Disposition": 'attachment; filename="child-schedule.ics"'}
        return 200, headers, result["ics"].encode("utf-8")

    if path.startswith("/api/") and method == "POST":
        name = path[len("/api/"):].strip("/")
        if name not in TOOL_FUNCS:
            return _json(404, {"ok": False, "error": "없는 도구입니다.", "tools": sorted(TOOL_FUNCS)})
        try:
            args = json.loads(body.decode("utf-8") or "{}")
            if not isinstance(args, dict):
                raise ValueError
        except ValueError:
            return _json(400, {"ok": False, "error": "본문은 JSON 객체여야 합니다."})
        result = run_raw(name, args, base_url)
        return _json(200 if result.get("ok") else 400, result)

    if path in MCP_PATHS:
        if method != "POST":
            return _json(405, _error(None, -32000, "Method Not Allowed: POST만 받습니다."), {"Allow": "POST, OPTIONS"})
        try:
            message = json.loads(body.decode("utf-8"))
        except ValueError:
            return _json(400, _error(None, -32700, "Parse error"))
        if isinstance(message, list):
            replies = [r for r in (handle_message(m, base_url) for m in message) if r is not None]
            return _json(200, replies) if replies else (202, dict(CORS), b"")
        reply = handle_message(message, base_url)
        return _json(200, reply) if reply is not None else (202, dict(CORS), b"")

    return _json(404, {"ok": False, "error": "없는 주소입니다.",
                       "paths": ["/mcp", "/health", "/calendar.ics", "/api/{tool}"]})


def main() -> None:
    """표준 라이브러리 웹 서버로 실행한다(로컬 확인용)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    host, port = os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", "8000"))
    base_url = os.environ.get("PUBLIC_BASE_URL", "").strip() or None

    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            path, _, query = self.path.partition("?")
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            status, headers, payload = handle_http(self.command, path, query, body, base_url)
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_OPTIONS = do_DELETE = _serve

        protocol_version = "HTTP/1.1"
        timeout = 30

        def log_message(self, fmt, *args):            # 요청 내용(생년월일)을 로그에 남기지 않는다
            pass

    from . import local
    local.start_auto_refresh()
    from . import nightcare as _nc
    _nc.start_auto_refresh()             # 병·의원 자료도 하루 한 번 새로(문 닫은 곳은 빠짐)
    print(f"아이모아 MCP(의존성 없는 서버): http://{host}:{port}/mcp")
    class Server(ThreadingHTTPServer):
        request_queue_size = 256                     # 동시에 몰려도 연결을 끊지 않게(기본 5)
        daemon_threads = True
        allow_reuse_address = True

    Server((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
