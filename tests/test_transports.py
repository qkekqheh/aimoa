"""어느 길로 불러도 같은 결과가 나오는지 검증한다.

길 세 가지: (1) 순수 함수(dispatch) (2) 의존성 없는 MCP 처리기(mcp_min, Lambda) (3) SDK 서버.
"""
import asyncio
import base64
import json
import unittest

import lambda_function
from ttaemachum import mcp_min, spec
from ttaemachum.dispatch import run_text

CASES = [
    ("get_due_now", {"birth_date": "2026-11-20", "as_of": "2026-12-15"}),
    ("get_due_now", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "days_ahead": 30}),
    ("get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "scope": "all"}),
    ("get_child_schedule", {"birth_date": "2024-02-29", "as_of": "2026-12-15", "je_vaccine": "live", "rota_doses": 2}),
    ("get_benefit_deadlines", {"birth_date": "2026-11-20", "as_of": "2026-12-15", "birth_order": 2}),
    ("export_calendar", {"birth_date": "2026-11-20", "as_of": "2026-12-15", "months_ahead": 12}),
    ("export_calendar", {"birth_date": "2026-11-20", "as_of": "2026-12-15", "format": "ics"}),
    ("get_due_now", {"birth_date": "2027-03-02", "as_of": "2026-12-15"}),
    ("get_due_now", {"birth_date": "2001-01-01", "as_of": "2026-12-15"}),
    ("get_due_now", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "format": "json"}),
    ("get_due_now", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "category": "vaccine"}),
    ("get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "category": "checkup"}),
    ("get_next_dose", {"birth_date": "2025-06-15", "vaccine": "hepa", "first_dose_date": "2026-08-03",
                       "as_of": "2026-12-15"}),
    ("get_next_dose", {"birth_date": "2025-06-15", "vaccine": "je_inactivated", "first_dose_date": "2026-07-01",
                       "as_of": "2026-12-15"}),
    ("get_next_dose", {"birth_date": "2025-06-15", "vaccine": "dtap", "first_dose_date": "2026-07-01"}),
]


def rpc(method, params=None, msg_id=1):
    body = json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}})
    status, headers, payload = mcp_min.handle_http("POST", "/mcp", "", body)
    return status, headers, json.loads(payload)


class MinimalMcp(unittest.TestCase):
    def test_initialize_negotiates_version(self):
        for asked, expected in (("2025-06-18", "2025-06-18"), ("2024-11-05", "2024-11-05"),
                                ("2026-07-28", "2025-11-25"), ("1999-01-01", "2025-11-25")):
            _, _, reply = rpc("initialize", {"protocolVersion": asked, "capabilities": {},
                                             "clientInfo": {"name": "t", "version": "1"}})
            self.assertEqual(reply["result"]["protocolVersion"], expected)
            self.assertEqual(reply["result"]["serverInfo"]["name"], "aimoa")
            self.assertIn("tools", reply["result"]["capabilities"])

    def test_tools_list_matches_spec(self):
        _, _, reply = rpc("tools/list")
        tools = reply["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], [t["name"] for t in spec.TOOLS])
        self.assertEqual(len(tools), 35)
        by_name = {t["name"]: t for t in tools}
        self.assertEqual(by_name["get_next_dose"]["inputSchema"]["required"],
                         ["birth_date", "vaccine", "first_dose_date"])
        for t in tools:
            if t["name"] == "family_join":
                self.assertEqual(t["inputSchema"]["required"], ["code"])
            elif t["name"] == "family_remember":                                     # 처음 이용자는 user_key 없이 불러 기억 코드를 받는다
                self.assertEqual(t["inputSchema"]["required"], ["birth_date"])
            elif t["name"].startswith(("family_", "baby_")):                          # 육아 비서 도구는 user_key가 필수
                self.assertIn("user_key", t["inputSchema"]["required"])
            elif t["name"] == "check_recall":
                self.assertEqual(t["inputSchema"]["required"], ["product"])
            elif t["name"] == "get_med_dose":                                          # 약 이름만 있으면 된다(나이는 생년월일 또는 기억 코드로)
                self.assertEqual(t["inputSchema"]["required"], ["medicine"])
            elif t["name"] == "place_report":                                          # 제보는 이름만 있으면 된다(누가 알렸는지 저장 안 함)
                self.assertEqual(t["inputSchema"]["required"], ["place_name"])
            elif t["name"] not in ("get_night_care", "get_how_to", "get_idolbom", "get_parenting_guide"):   # 밤·휴일 도구는 생년월일 없이도 119 신호와 갈 곳을, 아이돌봄은 비용을 알려 준다
                self.assertIn("birth_date", t["inputSchema"]["required"])
            self.assertTrue(set(t["inputSchema"]["required"]) <= set(t["inputSchema"]["properties"]))
            self.assertEqual(t["annotations"]["readOnlyHint"], t["name"] not in spec.WRITE_TOOLS)

    def test_tools_call_equals_direct_call(self):
        for tool, args in CASES:
            status, headers, reply = rpc("tools/call", {"name": tool, "arguments": args})
            self.assertEqual(status, 200)
            self.assertIn("application/json", headers["Content-Type"])
            self.assertEqual(reply["result"]["content"][0]["text"], run_text(tool, args)[0], (tool, args))

    def test_protocol_edges(self):
        status, _, payload = mcp_min.handle_http(
            "POST", "/mcp", "", json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual((status, payload), (202, b""))                     # 알림에는 본문 없이 202
        self.assertEqual(mcp_min.handle_http("GET", "/mcp")[0], 405)        # SSE 스트림은 내지 않는다
        self.assertEqual(mcp_min.handle_http("POST", "/mcp", "", "{not json")[0], 400)
        self.assertEqual(mcp_min.handle_http("OPTIONS", "/mcp")[0], 204)
        self.assertEqual(rpc("ping")[2]["result"], {})
        self.assertEqual(rpc("no/such")[2]["error"]["code"], -32601)
        self.assertEqual(rpc("tools/call", {"name": "nope", "arguments": {}})[2]["error"]["code"], -32602)
        batch = json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"},
                            {"jsonrpc": "2.0", "method": "notifications/initialized"},
                            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])
        status, _, payload = mcp_min.handle_http("POST", "/mcp", "", batch)
        self.assertEqual([r["id"] for r in json.loads(payload)], [1, 2])

    def test_missing_birth_date_is_a_friendly_answer(self):
        _, _, reply = rpc("tools/call", {"name": "get_due_now", "arguments": {}})
        self.assertTrue(reply["result"]["content"][0]["text"].startswith("처리하지 못했습니다"))

    def test_plain_http_routes(self):
        status, _, payload = mcp_min.handle_http("GET", "/health")
        self.assertTrue(status == 200 and json.loads(payload)["ok"])
        status, headers, payload = mcp_min.handle_http(
            "GET", "/calendar.ics", "birth_date=2026-11-20&as_of=2026-12-15&months_ahead=12")
        self.assertEqual(status, 200)
        self.assertIn("text/calendar", headers["Content-Type"])
        self.assertEqual(payload.decode(), run_text("export_calendar", {
            "birth_date": "2026-11-20", "as_of": "2026-12-15", "format": "ics"})[0])
        status, _, payload = mcp_min.handle_http(
            "POST", "/api/get_due_now", "", json.dumps({"birth_date": "2026-11-20", "as_of": "2026-12-15"}))
        self.assertTrue(status == 200 and json.loads(payload)["ok"])
        self.assertEqual(mcp_min.handle_http("POST", "/api/nope", "", "{}")[0], 404)


class LambdaHandler(unittest.TestCase):
    def event(self, method, path, body=None, query="", encode=False):
        raw = json.dumps(body) if body is not None else ""
        return {"version": "2.0", "rawPath": path, "rawQueryString": query,
                "requestContext": {"domainName": "abc123.lambda-url.ap-northeast-2.on.aws",
                                   "http": {"method": method, "path": path}},
                "body": base64.b64encode(raw.encode()).decode() if encode else raw,
                "isBase64Encoded": encode}

    def test_function_url_event(self):
        for encode in (False, True):
            out = lambda_function.lambda_handler(self.event("POST", "/mcp", {
                "jsonrpc": "2.0", "id": 7, "method": "tools/call",
                "params": {"name": "get_due_now", "arguments": CASES[0][1]}}, encode=encode))
            self.assertEqual(out["statusCode"], 200)
            self.assertEqual(json.loads(out["body"])["result"]["content"][0]["text"], run_text(*CASES[0])[0])

    def test_calendar_link_uses_function_domain(self):
        out = lambda_function.lambda_handler(self.event("POST", "/mcp", {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "export_calendar", "arguments": CASES[5][1]}}))
        text = json.loads(out["body"])["result"]["content"][0]["text"]
        self.assertIn("https://abc123.lambda-url.ap-northeast-2.on.aws/calendar.ics?birth_date=2026-11-20", text)

    def test_rest_api_v1_event(self):
        out = lambda_function.lambda_handler({"httpMethod": "GET", "path": "/calendar.ics",
                                              "queryStringParameters": {"birth_date": "2026-11-20",
                                                                        "as_of": "2026-12-15"}})
        self.assertEqual(out["statusCode"], 200)
        self.assertTrue(out["body"].startswith("BEGIN:VCALENDAR"))


class SdkServerParity(unittest.TestCase):
    """SDK 서버가 같은 글과 같은 도구 설명을 내는지. SDK가 없으면 건너뛴다."""

    @classmethod
    def setUpClass(cls):
        try:
            from ttaemachum import server
        except ImportError:
            raise unittest.SkipTest("mcp SDK가 설치되어 있지 않음")
        cls.server = server

    def test_same_text(self):
        for tool, args in CASES:
            self.assertEqual(getattr(self.server, tool)(**args), run_text(tool, args)[0], (tool, args))

    def test_same_tool_descriptions(self):
        listed = {t.name: t for t in asyncio.run(self.server.server.list_tools())}
        for t in mcp_min.tool_list():
            sdk = listed[t["name"]]
            self.assertEqual(sdk.description, t["description"])
            sdk_props = sdk.inputSchema["properties"] if hasattr(sdk, "inputSchema") else sdk.input_schema["properties"]
            self.assertEqual(sorted(sdk_props), sorted(t["inputSchema"]["properties"]))
            for name, prop in t["inputSchema"]["properties"].items():
                self.assertEqual(sdk_props[name]["description"], prop["description"], (t["name"], name))


if __name__ == "__main__":
    unittest.main()


def test_storage_failure_message_is_honest(monkeypatch):
    from ttaemachum import family
    from ttaemachum.dispatch import run_text

    def boom(*a, **k):
        raise OSError("read-only file system")
    monkeypatch.setattr(family, "_save", boom)
    out, err = run_text("family_remember", {"birth_date": "2025-09-01", "consent": "예", "health_consent": "예"})
    assert err and "저장" in out and "생년월일과 기준일" not in out


def test_ics_follows_rfc5545():
    import pytest
    Calendar = pytest.importorskip("icalendar").Calendar        # 시험용 라이브러리(서버 실행에는 필요 없음)
    from ttaemachum import tools as T
    ics = T.export_calendar("2026-11-20", "2026-11-21", months_ahead=24)["ics"]
    raw = ics.encode()
    lines = raw.split(b"\r\n")
    assert all(len(l) <= 75 for l in lines)
    assert all(l.decode("utf-8") is not None for l in lines)          # 한글 글자 중간에서 접지 않는다
    cal = Calendar.from_ical(ics)
    evs = list(cal.walk("VEVENT"))
    assert evs and all(k in e for e in evs for k in ("UID", "DTSTAMP", "DTSTART", "SUMMARY"))
    assert len({str(e["UID"]) for e in evs}) == len(evs)
    assert all(k in a for e in evs for a in e.walk("VALARM") for k in ("ACTION", "TRIGGER", "DESCRIPTION"))
