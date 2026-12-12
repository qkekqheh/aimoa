"""아이모아 MCP 서버 (공식 MCP Python SDK 사용).

실행
  python -m ttaemachum.server            # Streamable HTTP, http://0.0.0.0:8000/mcp
  python -m ttaemachum.server --stdio    # 표준 입출력(로컬 MCP 클라이언트용)

환경 변수
  PORT             포트 (기본 8000)
  HOST             바인드 주소 (기본 0.0.0.0)
  PUBLIC_BASE_URL  바깥에서 보이는 주소. 넣으면 캘린더 파일 내려받기 링크를 만들어 준다.
  ANSWER_FORMAT    답의 기본 형식: markdown(기본) 또는 text(표를 그리지 못하는 대화 화면용)
  DATA_GO_KR_KEY   넣으면 지역 지원 자료를 WELFARE_REFRESH_HOURS(기본 24)마다 새로 받는다. 실패하면 마지막 자료로 답한다.

비밀값(API 키·토큰)은 쓰지 않는다(지역 지원 자료는 미리 내려받아 묶어 둔다). 개인정보를 저장하지 않는다(요청마다 계산만 한다).
SDK를 설치할 수 없는 환경에서는 같은 기능을 표준 라이브러리만으로 내는 mcp_min.py를 쓴다.
"""
from __future__ import annotations

import os
import sys
from typing import Annotated, Any

from pydantic import Field, WithJsonSchema
from starlette.requests import Request
from starlette.responses import Response

from . import __version__, mcp_min, spec
from .dispatch import run_text

try:                                    # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server
    _MCP_V2 = True
except ImportError:                     # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    _MCP_V2 = False
from mcp.types import ToolAnnotations

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip() or None

if _MCP_V2:
    server = _Server(spec.SERVER_NAME, instructions=spec.INSTRUCTIONS, version=__version__)
else:
    server = _Server(spec.SERVER_NAME, instructions=spec.INSTRUCTIONS)

# 읽기만 하고, 같은 입력이면 같은 결과이며, 바깥 세계를 건드리지 않는 도구라는 표시
if "read_only_hint" in ToolAnnotations.model_fields:
    _HINTS = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
else:
    _HINTS = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)
try:
    _WRITE_HINTS = ToolAnnotations(readOnlyHint=False, idempotentHint=True, openWorldHint=False)
except Exception:          # 이름 규칙이 다른 SDK
    _WRITE_HINTS = ToolAnnotations(read_only_hint=False, idempotent_hint=True, open_world_hint=False)


def _arg(key: str):
    """인자 선언. 모델에게 보이는 스키마에는 명세(spec)의 형식을 그대로 알리고, 값 검사는 도구에 맡긴다.

    형식이 어긋난 값(숫자 자리에 글자 등)이 와도 SDK의 영어 검증 오류 대신
    도구가 만드는 한국어 안내 문장이 나가고, 설치 없는 서버(mcp_min)와 같은 결과가 된다.
    """
    kind, description, default = spec.PARAMS[key]
    schema: dict = {"type": kind, "description": description}
    if default is not None and default is not spec.REQUIRED:
        schema["default"] = default
    return Annotated[Any, Field(description=description), WithJsonSchema(schema)]


BirthDate, AsOf, Scope, Category = _arg("birth_date"), _arg("as_of"), _arg("scope"), _arg("category")
Vaccine, FirstDoseDate = _arg("vaccine"), _arg("first_dose_date")
DaysAhead, MonthsAhead = _arg("days_ahead"), _arg("months_ahead")
JeVaccine, RotaDoses, BirthOrder = _arg("je_vaccine"), _arg("rota_doses"), _arg("birth_order")
Format, CalendarFormat = _arg("format"), _arg("calendar_format")
Done, Detail = _arg("done"), _arg("detail")
Region, Keyword = _arg("region"), _arg("keyword")
ChildcareKeyword, ChildcareKind = _arg("childcare_keyword"), _arg("childcare_kind")
RegionOptional, KindergartenKind = _arg("region_optional"), _arg("kindergarten_kind")
WeightKg, FeedsToday, MlToday, MaxFeedMl = _arg("weight_kg"), _arg("feeds_today"), _arg("ml_today"), _arg("max_feed_ml")
WetToday, StoolsToday, HoursSinceWet = _arg("wet_diapers_today"), _arg("stools_today"), _arg("hours_since_wet")
TemperatureC, Signs = _arg("temperature_c"), _arg("signs")
Sex, HeightCm, GrowthWeightKg = _arg("sex"), _arg("height_cm"), _arg("growth_weight_kg")
Task, BirthDateHowto, At = _arg("task"), _arg("birth_date_howto"), _arg("at")
BirthDateGuide = _arg("birth_date_guide")
BirthDateOptional, RegionNight, RegionBrief = _arg("birth_date_optional"), _arg("region_night"), _arg("region_brief")
Location, Lat, Lon = _arg("location"), _arg("lat"), _arg("lon")
UserKey, Child, ChildLabel, Consent, DoneRecord = _arg("user_key"), _arg("child"), _arg("child_label"), _arg("consent"), _arg("done_record")
BriefDays, AlertDays, DoneOpt, UserKeyOpt = _arg("brief_days"), _arg("alert_days"), _arg("done_opt"), _arg("user_key_opt")
Daycare, MonthlyWage, LeaveMonths = _arg("daycare"), _arg("monthly_wage"), _arg("leave_months")
PartnerLeaveMonths, SingleParent, PublicServant = _arg("partner_leave_months"), _arg("single_parent"), _arg("public_servant")
Topic = _arg("topic")
LogKind, LogAt, AmountMl, LogMinutes, Side = _arg("log_kind"), _arg("log_at"), _arg("amount_ml"), _arg("log_minutes"), _arg("side")
LogValue, Note, HealthConsent, LogDay, StatDays, ShareCode = _arg("log_value"), _arg("note"), _arg("health_consent"), _arg("log_day"), _arg("stat_days"), _arg("share_code")


def _tool(name: str):
    return server.tool(name=name, description=spec.description_of(name),
                       annotations=_WRITE_HINTS if name in spec.WRITE_TOOLS else _HINTS, structured_output=False)


@_tool("get_due_now")
def get_due_now(
    birth_date: BirthDate,
    as_of: AsOf = None,
    days_ahead: DaysAhead = 90,
    category: Category = "all",
    done: Done = None,
    detail: Detail = None,
    je_vaccine: JeVaccine = "inactivated",
    rota_doses: RotaDoses = 0,
    birth_order: BirthOrder = 1,
    format: Format = None,
) -> str:
    return run_text("get_due_now", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_child_schedule")
def get_child_schedule(
    birth_date: BirthDate,
    as_of: AsOf = None,
    scope: Scope = "preschool",
    category: Category = "all",
    done: Done = None,
    detail: Detail = "short",
    je_vaccine: JeVaccine = "inactivated",
    rota_doses: RotaDoses = 0,
    birth_order: BirthOrder = 1,
    format: Format = None,
) -> str:
    return run_text("get_child_schedule", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_benefit_deadlines")
def get_benefit_deadlines(
    birth_date: BirthDate,
    as_of: AsOf = None,
    birth_order: BirthOrder = 1,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_benefit_deadlines", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_next_dose")
def get_next_dose(
    birth_date: BirthDate,
    vaccine: Vaccine,
    first_dose_date: FirstDoseDate,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_next_dose", locals(), PUBLIC_BASE_URL)[0]


@_tool("export_calendar")
def export_calendar(
    birth_date: BirthDate,
    as_of: AsOf = None,
    months_ahead: MonthsAhead = 12,
    done: Done = None,
    je_vaccine: JeVaccine = "inactivated",
    rota_doses: RotaDoses = 0,
    birth_order: BirthOrder = 1,
    format: CalendarFormat = None,
    detail: Detail = None,
) -> str:
    return run_text("export_calendar", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_local_benefits")
def get_local_benefits(
    birth_date: BirthDate,
    region: Region,
    as_of: AsOf = None,
    keyword: Keyword = None,
    detail: Detail = "short",
    format: Format = None,
) -> str:
    return run_text("get_local_benefits", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_childcare_list")
def get_childcare_list(
    region: Region,
    birth_date: BirthDate = None,
    keyword: ChildcareKeyword = None,
    kind: ChildcareKind = None,
    as_of: AsOf = None,
    detail: Detail = None,
    format: Format = None,
) -> str:
    return run_text("get_childcare_list", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_kindergarten")
def get_kindergarten(
    birth_date: BirthDate,
    region: RegionOptional = None,
    keyword: ChildcareKeyword = None,
    kind: KindergartenKind = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_kindergarten", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_feeding_guide")
def get_feeding_guide(
    birth_date: BirthDate,
    weight_kg: WeightKg = None,
    feeds_today: FeedsToday = None,
    ml_today: MlToday = None,
    max_feed_ml: MaxFeedMl = None,
    wet_diapers_today: WetToday = None,
    stools_today: StoolsToday = None,
    hours_since_wet: HoursSinceWet = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_feeding_guide", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_crying_check")
def get_crying_check(
    birth_date: BirthDate,
    temperature_c: TemperatureC = None,
    signs: Signs = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_crying_check", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_parenting_guide")
def get_parenting_guide(
    birth_date: BirthDateGuide = None,
    topic: Topic = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_parenting_guide", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_briefing")
def get_briefing(
    birth_date: BirthDate,
    region: RegionBrief = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_briefing", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_growth_check")
def get_growth_check(
    birth_date: BirthDate,
    sex: Sex,
    height_cm: HeightCm = None,
    weight_kg: GrowthWeightKg = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_growth_check", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_parent_pay")
def get_parent_pay(
    birth_date: BirthDate,
    daycare: Daycare = None,
    monthly_wage: MonthlyWage = None,
    leave_months: LeaveMonths = None,
    partner_leave_months: PartnerLeaveMonths = None,
    single_parent: SingleParent = None,
    public_servant: PublicServant = None,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_parent_pay", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_night_care")
def get_night_care(
    region: RegionNight = None,
    location: Location = None,
    lat: Lat = None,
    lon: Lon = None,
    user_key: UserKeyOpt = None,
    child: Child = None,
    birth_date: BirthDateOptional = None,
    signs: Signs = None,
    temperature_c: TemperatureC = None,
    as_of: AsOf = None,
    at: At = None,
    detail: Detail = None,
    format: Format = None,
) -> str:
    return run_text("get_night_care", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_how_to")
def get_how_to(
    task: Task = None,
    birth_date: BirthDateHowto = None,
    birth_order: BirthOrder = 1,
    as_of: AsOf = None,
    format: Format = None,
    detail: Detail = None,
) -> str:
    return run_text("get_how_to", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_remember")
def family_remember(user_key: _arg("user_key_remember") = None, birth_date: BirthDate = None, child: ChildLabel = None,
                    birth_order: BirthOrder = 1, region: RegionBrief = None, consent: Consent = None,
                    health_consent: HealthConsent = None, done: DoneOpt = None) -> str:
    return run_text("family_remember", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_record")
def family_record(user_key: UserKey = None, done: DoneRecord = None, child: Child = None) -> str:
    return run_text("family_record", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_briefing")
def family_briefing(user_key: UserKey = None, as_of: AsOf = None, days: BriefDays = None, child: Child = None,
                    format: Format = None) -> str:
    return run_text("family_briefing", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_alerts")
def family_alerts(user_key: UserKey = None, as_of: AsOf = None, days: AlertDays = None, format: Format = None) -> str:
    return run_text("family_alerts", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_show")
def family_show(user_key: UserKey = None, format: Format = None) -> str:
    return run_text("family_show", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_forget")
def family_forget(user_key: UserKey = None, child: Child = None, confirm: _arg("confirm") = None, format: Format = None) -> str:
    return run_text("family_forget", locals(), PUBLIC_BASE_URL)[0]


@_tool("baby_log")
def baby_log(user_key: UserKey = None, kind: LogKind = None, at: LogAt = None, amount_ml: AmountMl = None,
             minutes: LogMinutes = None, side: Side = None, value: LogValue = None, note: Note = None,
             child: Child = None, health_consent: HealthConsent = None, format: Format = None) -> str:
    return run_text("baby_log", locals(), PUBLIC_BASE_URL)[0]


@_tool("baby_today")
def baby_today(user_key: UserKey = None, child: Child = None, day: LogDay = None, format: Format = None) -> str:
    return run_text("baby_today", locals(), PUBLIC_BASE_URL)[0]


@_tool("baby_stats")
def baby_stats(user_key: UserKey = None, child: Child = None, days: StatDays = None, detail: Detail = None, format: Format = None) -> str:
    return run_text("baby_stats", locals(), PUBLIC_BASE_URL)[0]


@_tool("get_idolbom")
def get_idolbom(birth_date: BirthDateOptional = None, household_size: _arg("household_size") = None, monthly_income: _arg("monthly_income") = None,
                hours: _arg("idolbom_hours") = None, service: _arg("idolbom_service") = None, children: _arg("children_count") = None,
                as_of: AsOf = None, format: Format = None) -> str:
    return run_text("get_idolbom", locals(), PUBLIC_BASE_URL)[0]


@_tool("check_recall")
def check_recall(product: _arg("product"), format: Format = None) -> str:
    return run_text("check_recall", locals(), PUBLIC_BASE_URL)[0]


@_tool("baby_visit_summary")
def baby_visit_summary(user_key: UserKey = None, child: Child = None, hours: _arg("summary_hours") = None, format: Format = None) -> str:
    return run_text("baby_visit_summary", locals(), PUBLIC_BASE_URL)[0]


@_tool("baby_growth")
def baby_growth(user_key: UserKey = None, child: Child = None, format: Format = None) -> str:
    return run_text("baby_growth", locals(), PUBLIC_BASE_URL)[0]


@_tool("baby_undo")
def baby_undo(user_key: UserKey = None, child: Child = None, format: Format = None) -> str:
    return run_text("baby_undo", locals(), PUBLIC_BASE_URL)[0]


PlaceName, ReportStatus = _arg("place_name"), _arg("report_status")
Medicine = _arg("medicine")


@_tool("get_med_dose")
def get_med_dose(medicine: Medicine, birth_date: _arg("birth_date_optional") = None, weight_kg: WeightKg = None, user_key: _arg("user_key_opt") = None,
                 child: Child = None, as_of: AsOf = None, format: Format = None) -> str:
    return run_text("get_med_dose", locals(), PUBLIC_BASE_URL)[0]


@_tool("place_report")
def place_report(place_name: PlaceName, status: ReportStatus = None, format: Format = None) -> str:
    return run_text("place_report", locals(), PUBLIC_BASE_URL)[0]


EditAt, EditKind, NewMl, NewAt, NewValue, NewMin, NewKind = (_arg("edit_at"), _arg("edit_kind"), _arg("new_amount_ml"), _arg("new_at"),
                                                           _arg("new_value"), _arg("new_minutes"), _arg("new_kind"))


@_tool("baby_edit")
def baby_edit(user_key: UserKey = None, at: EditAt = None, kind: EditKind = None, new_amount_ml: NewMl = None, new_at: NewAt = None,
              new_value: NewValue = None, new_minutes: NewMin = None, new_kind: NewKind = None, child: Child = None, format: Format = None) -> str:
    return run_text("baby_edit", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_share")
def family_share(user_key: UserKey = None, format: Format = None) -> str:
    return run_text("family_share", locals(), PUBLIC_BASE_URL)[0]


@_tool("family_join")
def family_join(user_key: _arg("user_key_remember") = None, code: ShareCode = None, format: Format = None) -> str:
    return run_text("family_join", locals(), PUBLIC_BASE_URL)[0]


# ── MCP 밖에서 쓰는 보조 주소: mcp_min과 같은 처리기를 쓴다 ────────────
async def _plain(request: Request) -> Response:
    status, headers, body = mcp_min.handle_http(
        request.method, request.url.path, request.url.query, await request.body(), PUBLIC_BASE_URL)
    return Response(body, status_code=status, headers=headers)


server.custom_route("/health", methods=["GET"])(_plain)
server.custom_route("/calendar.ics", methods=["GET"])(_plain)
server.custom_route("/go", methods=["GET"])(_plain)
server.custom_route("/api/{tool_name}", methods=["POST"])(_plain)


def http_app():
    """ASGI 앱(uvicorn에 넘길 때 쓴다)."""
    from mcp.server.transport_security import TransportSecuritySettings
    security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    if _MCP_V2:
        return server.streamable_http_app(json_response=True, stateless_http=True,
                                          host=HOST, transport_security=security)
    server.settings.json_response = True
    server.settings.stateless_http = True
    server.settings.transport_security = security
    return server.streamable_http_app()


def main() -> None:
    if "--stdio" in sys.argv:
        server.run("stdio")
        return
    import uvicorn

    from . import local
    local.start_auto_refresh()
    from . import nightcare as _nc
    _nc.start_auto_refresh()             # 병·의원 자료도 하루 한 번 새로(문 닫은 곳은 빠짐)            # DATA_GO_KR_KEY가 있을 때만 지역 지원 자료를 정해진 시간마다 새로 받는다
    uvicorn.run(http_app(), host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
