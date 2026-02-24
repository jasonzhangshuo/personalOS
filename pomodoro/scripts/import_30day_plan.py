#!/usr/bin/env python3
"""
将 docs/30day.md 的计划模板导入为今日可读任务文件：
~/.pomodoro_today_schedule.json
"""

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo


BEIJING_TZ = ZoneInfo("Asia/Shanghai")
OUT_PATH = os.path.expanduser("~/.pomodoro_today_schedule.json")


def _task(task_id, label, start="", end="", minutes=25):
    return {
        "task_id": task_id,
        "label": label,
        "start": start,
        "end": end,
        "minutes": minutes,
        "done": False,
    }


def build_today_tasks(now: datetime):
    weekday = now.weekday()  # Monday=0 ... Sunday=6

    # 周六
    if weekday == 5:
        return [
            _task("sat_class_practice", "班级修", "05:30", "08:30", 60),
            _task("sat_long_run", "跑步（长距离）", "09:30", "11:30", 60),
            _task("sat_study_1", "自修_1", "11:40", "12:25", 45),
            _task("sat_reading_group", "读书会（义工）", "14:00", "17:00", 60),
            _task("sat_health_meal", "健康餐（减脂餐，自带）", "17:10", "17:40", 30),
            _task("sat_daily_content", "半山日更", "20:00", "20:30", 30),
            _task("sat_study_2", "自修_2", "20:40", "21:25", 45),
            _task("sat_mindfulness", "正念/睡前", "21:30", "21:50", 20),
        ]

    # 周日
    if weekday == 6:
        return [
            _task("sun_fixed_course", "定课", "06:30", "07:00", 30),
            _task("sun_study_1", "自修_1", "07:30", "08:15", 45),
            _task("sun_mindfulness_am", "正念球", "08:15", "08:45", 30),
            _task("sun_daily_content", "半山日更", "10:30", "11:00", 30),
            _task("sun_health_meal", "健康餐（减脂餐，自带）", "17:00", "17:30", 30),
            _task("sun_assistant", "辅助员", "20:00", "22:00", 60),
            _task("sun_study_2", "自修_2", "22:10", "22:55", 45),
            _task("sun_mindfulness_pm", "正念/睡前", "22:55", "23:10", 15),
        ]

    # 工作日公共任务
    tasks = [
        _task("wk_fixed_course", "定课", "06:30", "07:00", 30),
        _task("wk_meal_prep", "早饭准备+健康餐", "07:00", "07:30", 30),
        _task("wk_study_1", "自修_1", "07:30", "08:15", 45),
        _task("wk_mindfulness_am", "正念球", "08:15", "08:45", 30),
        _task("wk_commute_prep", "出门准备", "08:45", "09:30", 45),
        _task("wk_work_or_content", "工作或半山内容/输入", "10:30", "12:00", 60),
    ]

    # 周一三五短跑；周二四力量
    if weekday in (0, 2, 4):
        tasks.append(_task("wk_run_short", "跑步（短距离）", "12:00", "13:00", 45))
    else:
        tasks.append(_task("wk_strength", "力量训练（腿+哑铃）", "12:00", "13:00", 45))

    tasks.extend(
        [
            _task("wk_light_lunch", "午餐轻食", "13:00", "13:20", 20),
            _task("wk_walk_reflect", "散步+反思", "15:30", "16:00", 30),
            _task("wk_health_meal", "健康餐（减脂餐，自带）", "17:00", "17:30", 30),
        ]
    )

    # 周三晚小组修
    if weekday == 2:
        tasks.extend(
            [
                _task("wk_group_practice", "小组修", "20:00", "22:00", 60),
                _task("wk_study_2", "自修_2", "22:10", "22:55", 45),
                _task("wk_mindfulness_pm", "正念/睡前", "22:55", "23:10", 15),
            ]
        )
    else:
        tasks.extend(
            [
                _task("wk_study_2", "自修_2", "20:30", "21:15", 45),
                _task("wk_daily_content", "半山日更", "21:20", "21:50", 30),
                _task("wk_mindfulness_pm", "正念/睡前", "21:50", "22:10", 20),
            ]
        )

    return tasks


def main():
    now = datetime.now(BEIJING_TZ)
    data = {
        "date": now.strftime("%Y-%m-%d"),
        "timezone": "Asia/Shanghai",
        "source": "docs/30day.md",
        "generated_at": now.isoformat(timespec="seconds"),
        "tasks": build_today_tasks(now),
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Imported {len(data['tasks'])} tasks to {OUT_PATH}")
    print(f"Date: {data['date']}  Weekday: {now.weekday()}")


if __name__ == "__main__":
    main()
