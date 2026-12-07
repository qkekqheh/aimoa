"""명령줄에서 바로 써 보기.

  python -m ttaemachum due 2025-06-15                      # 지금 챙길 일(오늘 기준)
  python -m ttaemachum due 2025-06-15 --as-of 2026-12-15   # 기준일 지정
  python -m ttaemachum schedule 2025-06-15 --scope all     # 전체 일정표(만 12세까지)
  python -m ttaemachum benefits 2026-11-20 --birth-order 2 # 출생신고·지원금 기한
  python -m ttaemachum calendar 2026-11-20 --format ics > child.ics
  python -m ttaemachum next 2025-06-15 hepa 2026-08-03      # A형간염 1차를 8월 3일에 맞았을 때 2차
  python -m ttaemachum call get_due_now '{"birth_date": "2025-06-15"}'   # 도구 이름과 JSON 인자로 부르기
"""
from __future__ import annotations

import argparse
import json
import sys

from .dispatch import TOOL_FUNCS, UnknownTool, run_text

COMMANDS = {"due": "get_due_now", "schedule": "get_child_schedule",
            "benefits": "get_benefit_deadlines", "calendar": "export_calendar", "next": "get_next_dose"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ttaemachum", description="아이모아: 접종·검진·지원금 일정 계산")
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd, tool in COMMANDS.items():
        p = sub.add_parser(cmd, help=tool)
        p.add_argument("birth_date", help="생년월일 또는 출산 예정일 (예: 2025-06-15)")
        if cmd == "next":
            p.add_argument("vaccine", help="hepa, je_inactivated, je_live, flu")
            p.add_argument("first_dose_date", help="1차 접종일 (예: 2026-08-03)")
            p.add_argument("--as-of", dest="as_of", help="기준일 (비우면 오늘, 한국 시간)")
            p.add_argument("--format", dest="format", help="markdown(기본), json")
            continue
        p.add_argument("--as-of", dest="as_of", help="기준일 (비우면 오늘, 한국 시간)")
        p.add_argument("--birth-order", dest="birth_order", type=int, help="출생 순위 (1=첫째)")
        p.add_argument("--je-vaccine", dest="je_vaccine", help="inactivated(기본) 또는 live")
        p.add_argument("--rota-doses", dest="rota_doses", type=int, help="0(모름), 2, 3")
        p.add_argument("--format", dest="format", help="markdown(기본), text, json" + (", ics" if cmd == "calendar" else ""))
        if cmd in ("due", "schedule"):
            p.add_argument("--category", dest="category", help="all(기본), vaccine, checkup, benefit")
            p.add_argument("--detail", dest="detail", help="full(기본) 또는 short")
        if cmd in ("due", "schedule", "calendar"):
            p.add_argument("--done", dest="done", help="이미 맞은 접종 (예: '생후 6개월까지', 'B형간염, BCG')")
        if cmd == "due":
            p.add_argument("--days-ahead", dest="days_ahead", type=int, help="앞으로 며칠 (기본 90)")
        if cmd == "schedule":
            p.add_argument("--scope", dest="scope", help="preschool(기본) 또는 all")
        if cmd == "calendar":
            p.add_argument("--months-ahead", dest="months_ahead", type=int, help="앞으로 몇 개월 (기본 12)")
    c = sub.add_parser("call", help="도구 이름과 JSON 인자로 부르기")
    c.add_argument("tool", choices=sorted(TOOL_FUNCS))
    c.add_argument("arguments", nargs="?", default="{}", help='JSON 객체 (예: \'{"birth_date": "2025-06-15"}\')')

    ns = parser.parse_args(argv)
    if ns.command == "call":
        try:
            arguments = json.loads(ns.arguments)
        except ValueError:
            print("인자는 JSON 객체여야 합니다.", file=sys.stderr)
            return 2
        tool = ns.tool
    else:
        tool = COMMANDS[ns.command]
        arguments = {k: v for k, v in vars(ns).items() if k != "command" and v is not None}
    try:
        text, failed = run_text(tool, arguments)
    except UnknownTool:
        print(f"없는 도구입니다: {tool}", file=sys.stderr)
        return 2
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
