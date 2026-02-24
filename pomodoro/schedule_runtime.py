#!/usr/bin/env python3
"""
任务执行态计算与富化：
- 事件聚合为 runtime map
- 计算开始偏差标签
- 生成用于 UI/API 的富化任务视图
"""

import sys
from datetime import datetime
from typing import Any, Optional

from event_store import load_task_events_for_date
from schedule_loader import BEIJING_TZ
from schedule_recommender import (
    infer_task_traits,
    recommend_task_index,
)


def parse_hhmm(value: str) -> Optional[int]:
    try:
        h, m = (value or "").strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None


def now_beijing() -> datetime:
    return datetime.now(BEIJING_TZ)


def compute_task_runtime_map(
    events: list[dict[str, Any]], now: Optional[datetime] = None
) -> dict[str, dict[str, Any]]:
    """
    从事件中提取每个任务的执行事实：
    - actual_start / actual_end
    - is_active（开始后尚未结束）
    - events（原始事件类型序列）
    """
    by_task: dict[str, dict[str, Any]] = {}
    now = now or now_beijing()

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


def live_runtime_state() -> tuple[Optional[str], bool]:
    """
    从当前运行中的 app 读取实时执行状态：
    - active_task_id: 当前绑定任务
    - is_running: 番茄钟是否在运行
    """
    app = None
    main_mod = sys.modules.get("__main__")
    if main_mod is not None:
        app = getattr(main_mod, "_app_instance", None)
    if app is None:
        try:
            from app import app_ref

            app = app_ref()
        except Exception:
            app = None
    if app is None:
        return None, False
    task = getattr(app, "_active_schedule_task", None)
    task_id = (task or {}).get("task_id") if isinstance(task, dict) else None
    return task_id, bool(getattr(app, "_running", False))


def compute_delta_tag(planned_start: str, actual_start_iso: str) -> tuple[str, Optional[int]]:
    """计算开始偏差标签: on_time / early / late。"""
    if not planned_start or not actual_start_iso:
        return "unknown", None
    planned = parse_hhmm(planned_start)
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


def is_terminal_abandoned(events: list[str]) -> bool:
    """
    判断任务是否处于“终态中断”：
    - 存在 abandon
    - 且最后一次 abandon 之后没有 start/resume/complete
    """
    if not events:
        return False
    last_abandon_idx = -1
    for i, et in enumerate(events):
        if et == "abandon":
            last_abandon_idx = i
    if last_abandon_idx < 0:
        return False
    for et in events[last_abandon_idx + 1 :]:
        if et in ("start", "resume", "complete"):
            return False
    return True


def enrich_tasks_with_runtime(tasks: list[dict[str, Any]], now: Optional[datetime] = None) -> list[dict[str, Any]]:
    """
    将任务补齐为执行视图状态：
    status: upcoming / recommended_now / active / overdue / done / abandoned
    """
    now = now or now_beijing()
    today = now.strftime("%Y-%m-%d")
    now_minutes = now.hour * 60 + now.minute
    runtime = compute_task_runtime_map(load_task_events_for_date(today), now=now)
    live_task_id, live_running = live_runtime_state()
    enriched: list[dict[str, Any]] = []

    for t in tasks:
        row = dict(t)
        traits = infer_task_traits(row)
        task_id = row.get("task_id", "")
        rt = runtime.get(task_id, {})
        actual_start = rt.get("actual_start", "")
        actual_end = rt.get("actual_end", "")
        events = rt.get("events") or []
        is_active = bool(live_running and live_task_id and live_task_id == task_id)
        has_complete = "complete" in events
        has_abandon = is_terminal_abandoned(events)

        start_m = parse_hhmm(row.get("start", ""))
        end_m = parse_hhmm(row.get("end", ""))
        done = bool(row.get("done", False)) or has_complete

        if done:
            status = "done"
        elif is_active:
            status = "active"
        elif has_abandon:
            status = "abandoned"
        elif end_m is not None and now_minutes > end_m:
            status = "overdue"
        else:
            status = "upcoming"

        delta_tag, delta_minutes = compute_delta_tag(row.get("start", ""), actual_start)
        row["done"] = done
        row["status"] = status
        row["actual_start"] = actual_start
        row["actual_end"] = actual_end
        row["actual_minutes"] = round((rt.get("total_active_seconds", 0) or 0) / 60.0, 2)
        row["start_delta_tag"] = delta_tag
        row["start_delta_minutes"] = delta_minutes
        row["task_type"] = traits["task_type"]
        row["domain"] = traits["domain"]
        enriched.append(row)

    recommended_idx, recommended_reason = recommend_task_index(enriched, now_minutes, now.weekday())
    if recommended_idx is not None:
        enriched[recommended_idx]["recommendation_reason"] = recommended_reason
        if enriched[recommended_idx]["status"] in ("upcoming", "overdue"):
            enriched[recommended_idx]["status"] = "recommended_now"
    return enriched
