#!/usr/bin/env python3
"""测试：明日预览逻辑、当日可操作、2026-02-24 任务解析。"""
import os
import sys
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BEIJING = ZoneInfo("Asia/Shanghai")


def test_parse_2026_02_24_tasks():
    """2026-02-24.md 应解析出多条任务，且时间列 **6:30–7:00** 正常。"""
    from schedule_loader import load_schedule_for_date

    tasks = load_schedule_for_date("2026-02-24")
    assert len(tasks) >= 10, f"期望至少 10 条任务，实际 {len(tasks)}"
    first = tasks[0]
    assert first.get("start") == "06:30" and first.get("end") == "07:00", first
    assert "定课" in (first.get("label") or ""), first
    print("  [OK] 2026-02-24 解析任务数:", len(tasks), "首条: 06:30 定课")


def test_parse_time_cell_bold():
    """时间格 **6:30–7:00** 应解析为 06:30, 07:00。"""
    from schedule_loader import _parse_time_cell

    start, end = _parse_time_cell("**6:30–7:00**")
    assert start == "06:30" and end == "07:00", (start, end)
    print("  [OK] _parse_time_cell(**6:30–7:00**) -> 06:30, 07:00")


def test_show_tomorrow_preview_only_when_today_lt_tomorrow():
    """当「今天」<「明日日期」时应为明日预览态；到了当天应为可操作。"""
    from schedule import get_today_schedule_for_api
    import schedule_loader

    fake_2026_02_23 = datetime(2026, 2, 23, 23, 0, 0, tzinfo=BEIJING)
    fake_2026_02_24 = datetime(2026, 2, 24, 6, 30, 0, tzinfo=BEIJING)

    # 模拟 2026-02-23 23:00 北京 -> 今日 2026-02-23，明日 2026-02-24
    with patch("schedule._now_beijing", return_value=fake_2026_02_23), patch(
        "schedule_loader._now_beijing", return_value=fake_2026_02_23
    ):
        data = get_today_schedule_for_api()
        assert data["date"] == "2026-02-23"
        assert data["tomorrow_date"] == "2026-02-24"
        assert "show_tomorrow_preview_only" in data
        assert isinstance(data["show_tomorrow_preview_only"], bool)
        print("  [OK] 2026-02-23 时 API 含 show_tomorrow_preview_only, tomorrow_date=2026-02-24")

    # 模拟 2026-02-24 06:30 北京 -> 今日 2026-02-24，应可操作（非明日预览）
    with patch("schedule._now_beijing", return_value=fake_2026_02_24), patch(
        "schedule_loader._now_beijing", return_value=fake_2026_02_24
    ):
        data = get_today_schedule_for_api()
        assert data["date"] == "2026-02-24"
        assert data["tomorrow_date"] == "2026-02-25"
        assert data["show_tomorrow_preview_only"] is False, "到 2/24 当天应可操作，不应为明日预览"
        assert len(data.get("tasks") or []) >= 10, "当日应有 2026-02-24 的任务列表"
        print("  [OK] 2026-02-24 06:30 show_tomorrow_preview_only=False, 任务数:", len(data.get("tasks") or []))


def main():
    print("schedule tomorrow + 2026-02-24 解析测试")
    print("-" * 50)
    test_parse_time_cell_bold()
    test_parse_2026_02_24_tasks()
    test_show_tomorrow_preview_only_when_today_lt_tomorrow()
    print("-" * 50)
    print("全部通过.")


if __name__ == "__main__":
    main()
