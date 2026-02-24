#!/usr/bin/env python3
"""
按天汇总构建与写入：
- 从计划与事件生成标准化 daily-summary.v1
- 双写到项目目录与兼容旧目录
"""

import json
import os
from datetime import datetime
from typing import Any, Optional

from event_store import event_log_paths, load_task_events_for_date
from schedule_loader import (
    BEIJING_TZ,
    LEGACY_DAILY_SUMMARY_DIR,
    PROJECT_DAILY_SUMMARY_DIR,
    get_schedule_path,
    load_schedule_for_date,
)

DAILY_SUMMARY_SCHEMA = "personalos.pomodoro.daily-summary.v1"


def summary_dirs() -> list[str]:
    return [PROJECT_DAILY_SUMMARY_DIR, LEGACY_DAILY_SUMMARY_DIR]


def now_beijing() -> datetime:
    return datetime.now(BEIJING_TZ)


def default_daily_summary_path(date_str: str) -> str:
    return os.path.join(PROJECT_DAILY_SUMMARY_DIR, f"{date_str}.json")


def _parse_hhmm(value: str) -> Optional[int]:
    try:
        h, m = (value or "").strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _compute_delta_tag(planned_start: str, actual_start_iso: str) -> tuple[str, Optional[int]]:
    if not planned_start or not actual_start_iso:
        return "unknown", None
    planned = _parse_hhmm(planned_start)
    if planned is None:
        return "unknown", None
    try:
        actual_dt = datetime.fromisoformat(actual_start_iso)
    except Exception:
        return "unknown", None
    actual = actual_dt.hour * 60 + actual_dt.minute
    delta = actual - planned
    if -5 <= delta <= 10:
        return "on_time", delta
    if delta < -5:
        return "early", delta
    return "late", delta


def _compute_task_runtime_map(events: list[dict[str, Any]], now: datetime) -> dict[str, dict[str, Any]]:
    by_task: dict[str, dict[str, Any]] = {}

    def event_sort_key(e: dict[str, Any]):
        try:
            return datetime.fromisoformat(e.get("event_time", ""))
        except Exception:
            return datetime.min.replace(tzinfo=BEIJING_TZ)

    sorted_events = sorted(events, key=event_sort_key)
    open_starts: dict[str, Optional[datetime]] = {}
    for e in sorted_events:
        task_id = e.get("task_id")
        if not task_id:
            continue
        item = by_task.setdefault(
            task_id,
            {
                "actual_start": "",
                "actual_end": "",
                "is_active": False,
                "events": [],
                "event_count": 0,
                "last_event_type": "",
                "total_active_seconds": 0,
                "skip_reason": "",
            },
        )
        et = e.get("event_type", "")
        item["events"].append(et)
        item["event_count"] += 1
        item["last_event_type"] = et
        ts = e.get("event_time", "")
        reason = (e.get("reason") or "").strip()
        if et == "abandon" and reason:
            item["skip_reason"] = reason
        try:
            parsed_ts = datetime.fromisoformat(ts)
        except Exception:
            parsed_ts = None
        if et in ("start", "resume"):
            if not item["actual_start"]:
                item["actual_start"] = ts
            item["is_active"] = True
            open_starts[task_id] = parsed_ts
        elif et in ("complete", "abandon"):
            item["actual_end"] = ts
            item["is_active"] = False
            open_ts = open_starts.get(task_id)
            if open_ts and parsed_ts and parsed_ts >= open_ts:
                item["total_active_seconds"] += int((parsed_ts - open_ts).total_seconds())
            open_starts[task_id] = None
        elif et == "pause":
            item["is_active"] = False
            open_ts = open_starts.get(task_id)
            if open_ts and parsed_ts and parsed_ts >= open_ts:
                item["total_active_seconds"] += int((parsed_ts - open_ts).total_seconds())
            open_starts[task_id] = None

    for task_id, open_ts in open_starts.items():
        if not open_ts:
            continue
        item = by_task.get(task_id)
        if not item or not item.get("is_active"):
            continue
        if now >= open_ts:
            item["total_active_seconds"] += int((now - open_ts).total_seconds())
    return by_task


def _compute_break_stats(events: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    def event_sort_key(e: dict[str, Any]):
        try:
            return datetime.fromisoformat(e.get("event_time", ""))
        except Exception:
            return datetime.min.replace(tzinfo=BEIJING_TZ)

    sorted_events = sorted(events, key=event_sort_key)
    break_start_count = 0
    break_end_count = 0
    open_start: Optional[datetime] = None
    sessions_seconds: list[int] = []
    for e in sorted_events:
        et = e.get("event_type", "")
        if et == "break_start":
            break_start_count += 1
            try:
                open_start = datetime.fromisoformat(e.get("event_time", ""))
            except Exception:
                open_start = None
        elif et == "break_end":
            break_end_count += 1
            if not open_start:
                continue
            try:
                end_at = datetime.fromisoformat(e.get("event_time", ""))
            except Exception:
                end_at = None
            if end_at and end_at >= open_start:
                sessions_seconds.append(int((end_at - open_start).total_seconds()))
            open_start = None

    break_in_progress = bool(open_start)
    if open_start and now >= open_start:
        sessions_seconds.append(int((now - open_start).total_seconds()))

    total_seconds = sum(sessions_seconds)
    count = len(sessions_seconds)
    avg_minutes = round((total_seconds / 60.0 / count), 2) if count else 0.0
    longest_minutes = round((max(sessions_seconds) / 60.0), 2) if sessions_seconds else 0.0
    return {
        "break_start_count": break_start_count,
        "break_end_count": break_end_count,
        "break_count": count,
        "break_total_minutes": round(total_seconds / 60.0, 2),
        "avg_break_minutes": avg_minutes,
        "longest_break_minutes": longest_minutes,
        "break_in_progress": break_in_progress,
    }


def _compute_postpone_map(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_task: dict[str, dict[str, Any]] = {}

    def event_sort_key(e: dict[str, Any]):
        try:
            return datetime.fromisoformat(e.get("event_time", ""))
        except Exception:
            return datetime.min.replace(tzinfo=BEIJING_TZ)

    for e in sorted(events, key=event_sort_key):
        if e.get("event_type") != "postpone":
            continue
        task_id = (e.get("task_id") or "").strip()
        if not task_id:
            continue
        item = by_task.setdefault(task_id, {"count": 0, "latest_reason": "", "latest_to_start": "", "latest_to_end": ""})
        item["count"] += 1
        item["latest_reason"] = (e.get("reason") or "").strip()
        item["latest_to_start"] = e.get("postpone_to_start", "")
        item["latest_to_end"] = e.get("postpone_to_end", "")
    return by_task


def build_daily_summary(date_str: Optional[str] = None, now: Optional[datetime] = None) -> dict[str, Any]:
    now = now or now_beijing()
    date_str = date_str or now.strftime("%Y-%m-%d")
    tasks = load_schedule_for_date(date_str)
    events = load_task_events_for_date(date_str)
    runtime = _compute_task_runtime_map(events, now)
    break_stats = _compute_break_stats(events, now)
    postpone_map = _compute_postpone_map(events)
    today_str = now.strftime("%Y-%m-%d")
    now_minutes = now.hour * 60 + now.minute

    summary_tasks: list[dict[str, Any]] = []
    for t in tasks:
        task_id = t.get("task_id", "")
        rt = runtime.get(task_id, {})
        actual_start = rt.get("actual_start", "")
        actual_end = rt.get("actual_end", "")
        done = bool(t.get("done", False)) or ("complete" in (rt.get("events") or []))
        abandoned = "abandon" in (rt.get("events") or [])
        active = bool(rt.get("is_active", False))
        start_m = _parse_hhmm(t.get("start", ""))
        end_m = _parse_hhmm(t.get("end", ""))

        if done:
            status = "done"
        elif abandoned:
            status = "abandoned"
        elif active:
            status = "active"
        elif date_str < today_str and end_m is not None:
            status = "missed"
        elif date_str == today_str and end_m is not None and now_minutes > end_m:
            status = "missed"
        elif date_str == today_str and start_m is not None and now_minutes > start_m:
            status = "overdue_not_started"
        else:
            status = "pending"

        delta_tag, delta_minutes = _compute_delta_tag(t.get("start", ""), actual_start)
        result = "pending"
        if status == "done":
            if end_m is not None and actual_start:
                try:
                    ast = datetime.fromisoformat(actual_start)
                    a_minutes = ast.hour * 60 + ast.minute
                    if a_minutes > end_m:
                        result = "make_up"
                    else:
                        result = delta_tag
                except Exception:
                    result = delta_tag
            else:
                result = delta_tag
        elif status == "abandoned":
            result = "abandoned"
        elif status == "missed":
            result = "missed"
        elif status == "active":
            result = "in_progress"

        summary_tasks.append(
            {
                "task_id": task_id,
                "label": t.get("label", ""),
                "planned_start": t.get("start", ""),
                "planned_end": t.get("end", ""),
                "planned_minutes": t.get("minutes", 0),
                "actual_start": actual_start,
                "actual_end": actual_end,
                "actual_minutes": int(rt.get("total_active_seconds", 0) // 60),
                "status": status,
                "result": result,
                "start_delta_tag": delta_tag,
                "start_delta_minutes": delta_minutes,
                "skip_reason": rt.get("skip_reason", ""),
                "last_event_type": rt.get("last_event_type", ""),
                "event_count": rt.get("event_count", 0),
                "interruptions_count": (rt.get("events", []) or []).count("pause"),
                "postpone_count": (postpone_map.get(task_id) or {}).get("count", 0),
                "latest_postpone_reason": (postpone_map.get(task_id) or {}).get("latest_reason", ""),
                "latest_postpone_to_start": (postpone_map.get(task_id) or {}).get("latest_to_start", ""),
                "latest_postpone_to_end": (postpone_map.get(task_id) or {}).get("latest_to_end", ""),
            }
        )

    planned_count = len(summary_tasks)
    completed_count = sum(1 for x in summary_tasks if x["status"] == "done")
    abandoned_count = sum(1 for x in summary_tasks if x["status"] == "abandoned")
    active_count = sum(1 for x in summary_tasks if x["status"] == "active")
    missed_count = sum(1 for x in summary_tasks if x["status"] == "missed")
    overdue_count = sum(1 for x in summary_tasks if x["status"] == "overdue_not_started")
    completion_rate = round((completed_count / planned_count), 4) if planned_count else 0.0
    postpone_count = sum((x.get("postpone_count") or 0) for x in summary_tasks)

    return {
        "schema_version": DAILY_SUMMARY_SCHEMA,
        "date": date_str,
        "timezone": "Asia/Shanghai",
        "generated_at": now.isoformat(timespec="seconds"),
        "source": {
            "plan_file": get_schedule_path(),
            "events_files": event_log_paths(),
        },
        "metrics": {
            "planned_task_count": planned_count,
            "completed_count": completed_count,
            "abandoned_count": abandoned_count,
            "active_count": active_count,
            "missed_count": missed_count,
            "overdue_not_started_count": overdue_count,
            "completion_rate": completion_rate,
            "postpone_count": postpone_count,
            **break_stats,
        },
        "tasks": summary_tasks,
    }


def write_daily_summary(date_str: Optional[str] = None, now: Optional[datetime] = None) -> str:
    now = now or now_beijing()
    date_str = date_str or now.strftime("%Y-%m-%d")
    summary = build_daily_summary(date_str=date_str, now=now)
    out_path = default_daily_summary_path(date_str)
    for d in summary_dirs():
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, f"{date_str}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
            if d == PROJECT_DAILY_SUMMARY_DIR:
                out_path = p
        except Exception:
            continue
    return out_path
