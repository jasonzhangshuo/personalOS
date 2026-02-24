#!/usr/bin/env python3
"""
查看按天汇总日志入口与内容摘要。
"""

import argparse
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUMMARY_DIRS = [
    os.path.join(PROJECT_ROOT, "data", "daily_summary"),
    os.path.expanduser("~/.pomodoro_daily_summary"),
]


def main():
    parser = argparse.ArgumentParser(description="Show pomodoro daily summary")
    parser.add_argument("--date", help="YYYY-MM-DD, 默认今天(北京时间)")
    args = parser.parse_args()

    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    date_str = args.date or now.strftime("%Y-%m-%d")
    path = None
    for d in SUMMARY_DIRS:
        p = os.path.join(d, f"{date_str}.json")
        if os.path.exists(p):
            path = p
            break
    if path is None:
        path = os.path.join(SUMMARY_DIRS[0], f"{date_str}.json")
    print(f"Daily summary path: {path}")
    if not os.path.exists(path):
        print("Summary file not found.")
        return 1

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    print("schema_version:", data.get("schema_version"))
    print("date:", data.get("date"), "timezone:", data.get("timezone"))
    print("metrics:", json.dumps(data.get("metrics", {}), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
