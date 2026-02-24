#!/usr/bin/env python3
"""
schedule facade:
- 暴露对外稳定 API（app.py / schedule_window.py 继续从这里 import）
- 将实现细节委托给 loader / event_store / daily_summary / runtime / recommender
"""

from datetime import datetime, timedelta
from typing import Any, Optional

from daily_summary import default_daily_summary_path, write_daily_summary as _write_daily_summary_impl
from event_store import (
    load_task_events_for_date,
    log_task_event as _store_log_task_event,
)
from schedule_loader import (
    get_schedule_path,
    has_tomorrow_plan_file,
    load_schedule_for_date,
    load_today_schedule,
    save_ad_hoc_task as _save_ad_hoc_task,
    save_plan_override,
    tomorrow_date_str,
)
from schedule_recommender import current_task_at
from schedule_runtime import enrich_tasks_with_runtime, now_beijing as _now_beijing


def log_task_event(
    task_id: str,
    event_type: str,
    *,
    label: str = "",
    planned_start: str = "",
    planned_end: str = "",
    reason: str = "",
    source: str = "unknown",
    now: Optional[datetime] = None,
    extra_fields: Optional[dict[str, Any]] = None,
) -> None:
    """
    记录任务执行事件（jsonl）。
    event_type: start / pause / resume / complete / abandon
    """
    now = now or _now_beijing()
    _store_log_task_event(
        task_id,
        event_type,
        label=label,
        planned_start=planned_start,
        planned_end=planned_end,
        reason=reason,
        source=source,
        now=now,
        extra_fields=extra_fields,
    )
    # 事件落盘后同步刷新当日日志汇总
    try:
        write_daily_summary(now.strftime("%Y-%m-%d"), now=now)
    except Exception:
        pass


def write_daily_summary(date_str: Optional[str] = None, now: Optional[datetime] = None) -> str:
    """Facade: 写入按天汇总文件，返回文件路径。"""
    return _write_daily_summary_impl(date_str=date_str, now=now)


def postpone_task(
    task_id: str,
    *,
    new_start: str,
    reason: str,
    source: str = "schedule_window_postpone",
    date_str: Optional[str] = None,
    now: Optional[datetime] = None,
) -> bool:
    """
    将任务延后到新的开始时间，并记录原因。
    """
    now = now or _now_beijing()
    date_str = date_str or now.strftime("%Y-%m-%d")
    tasks = load_schedule_for_date(date_str)
    task = next((t for t in tasks if (t.get("task_id") or "") == task_id), None)
    if not task:
        return False

    old_start = task.get("start", "")
    old_end = task.get("end", "")
    minutes = max(1, int(task.get("minutes") or 25))
    try:
        start_dt = datetime.strptime(f"{date_str} {new_start}", "%Y-%m-%d %H:%M").replace(tzinfo=now.tzinfo)
    except Exception:
        return False
    end_dt = start_dt + timedelta(minutes=minutes)
    new_end = end_dt.strftime("%H:%M")

    save_plan_override(
        date_str=date_str,
        task_id=task_id,
        new_start=new_start,
        new_end=new_end,
        reason=reason,
        source=source,
        now=now,
    )
    log_task_event(
        task_id,
        "postpone",
        label=task.get("label", ""),
        planned_start=old_start,
        planned_end=old_end,
        reason=reason,
        source=source,
        now=now,
        extra_fields={
            "postpone_from_start": old_start,
            "postpone_from_end": old_end,
            "postpone_to_start": new_start,
            "postpone_to_end": new_end,
        },
    )
    return True


def save_ad_hoc_task(
    *,
    date_str: str,
    label: str,
    start: str = "",
    end: str = "",
    minutes: int = 25,
    now: Optional[datetime] = None,
) -> str:
    """追加一条当日临时任务（计划外事项），返回 task_id。"""
    return _save_ad_hoc_task(
        date_str=date_str,
        label=label,
        start=start,
        end=end,
        minutes=minutes,
        now=now,
    )


def get_today_schedule_for_api() -> dict:
    """供 HTTP API 使用：返回今日任务列表 + 当前任务 + 元信息。"""
    now = _now_beijing()
    summary_path = default_daily_summary_path(now.strftime("%Y-%m-%d"))
    try:
        summary_path = write_daily_summary(now.strftime("%Y-%m-%d"), now=now)
    except Exception:
        pass
    tasks = enrich_tasks_with_runtime(load_today_schedule(), now=now)
    current = current_task_at(tasks)
    events = load_task_events_for_date(now.strftime("%Y-%m-%d"))
    last_action = None
    if events:
        events_sorted = sorted(events, key=lambda e: e.get("event_time", ""))
        for rec in reversed(events_sorted):
            event_type = (rec.get("event_type") or "").strip()
            if event_type in ("break_start", "break_end"):
                continue
            if event_type == "start":
                text = f"开始 {rec.get('label') or rec.get('task_id') or '任务'}"
            elif event_type == "resume":
                text = f"继续 {rec.get('label') or rec.get('task_id') or '任务'}"
            elif event_type == "pause":
                text = f"暂停 {rec.get('label') or rec.get('task_id') or '任务'}"
            elif event_type == "complete":
                text = f"完成 {rec.get('label') or rec.get('task_id') or '任务'}"
            elif event_type == "abandon":
                text = f"跳过 {rec.get('label') or rec.get('task_id') or '任务'}"
            elif event_type == "postpone":
                to_start = rec.get("postpone_to_start", "")
                suffix = f" 到 {to_start}" if to_start else ""
                text = f"延后 {rec.get('label') or rec.get('task_id') or '任务'}{suffix}"
            elif event_type == "overdue_reason":
                text = f"填写过期原因 {rec.get('label') or rec.get('task_id') or '任务'}"
            else:
                text = f"{event_type} {rec.get('label') or rec.get('task_id') or '任务'}"
            last_action = {
                "event_time": rec.get("event_time", ""),
                "event_type": event_type,
                "task_id": rec.get("task_id", ""),
                "label": rec.get("label", ""),
                "reason": rec.get("reason", ""),
                "source": rec.get("source", ""),
                "text": text,
            }
            break
    resumable_tasks = [
        t
        for t in tasks
        if t.get("status") == "abandoned" and float(t.get("actual_minutes") or 0) > 0
    ]
    # 今日任务是否全部终态：有任务且全部为 done 或 abandoned，且无当前可执行任务（abandoned 不计入可执行）
    all_today_done = (
        len(tasks) > 0
        and all(t.get("status") in ("done", "abandoned") for t in tasks)
        and (current is None or current.get("done"))
    )
    tomorrow_available = has_tomorrow_plan_file()
    tomorrow_date = tomorrow_date_str()
    tomorrow_tasks_preview: list[dict[str, Any]] = []
    if tomorrow_available:
        try:
            tomorrow_tasks_preview = load_schedule_for_date(tomorrow_date)
        except Exception:
            pass
    today_str = now.strftime("%Y-%m-%d")
    # 仅当「今天」严格早于「明日规划日期」时才展示明日预览并禁止操作；到了当天 0 点后即可操作
    show_tomorrow_preview_only = (
        all_today_done and tomorrow_available and (today_str < tomorrow_date)
    )
    return {
        "date": today_str,
        "tasks": tasks,
        "current_task": current,
        "last_action": last_action,
        "resumable_tasks": resumable_tasks,
        "source": get_schedule_path(),
        "timezone": "Asia/Shanghai",
        "daily_summary_path": summary_path,
        "all_today_done": all_today_done,
        "tomorrow_plan_available": tomorrow_available,
        "tomorrow_date": tomorrow_date,
        "tomorrow_tasks_preview": tomorrow_tasks_preview,
        "show_tomorrow_preview_only": show_tomorrow_preview_only,
    }
