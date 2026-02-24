#!/usr/bin/env python3
"""
任务事件存储：
- 事件双写（项目内 + 兼容旧路径）
- 按天读取并去重
"""

import json
import os
from datetime import datetime
from typing import Any, Optional

from schedule_loader import (
    BEIJING_TZ,
    LEGACY_TASK_EVENTS_LOG_PATH,
    PROJECT_TASK_EVENTS_LOG_PATH,
)


def event_log_paths() -> list[str]:
    return [PROJECT_TASK_EVENTS_LOG_PATH, LEGACY_TASK_EVENTS_LOG_PATH]


def now_beijing() -> datetime:
    return datetime.now(BEIJING_TZ)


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
    now = now or now_beijing()
    rec = {
        "event_time": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
        "task_id": task_id,
        "event_type": event_type,
        "label": label or "",
        "planned_start": planned_start or "",
        "planned_end": planned_end or "",
        "reason": reason or "",
        "source": source,
    }
    if isinstance(extra_fields, dict):
        for k, v in extra_fields.items():
            if not k or k in rec:
                continue
            rec[k] = v
    serialized = json.dumps(rec, ensure_ascii=False) + "\n"
    for path in event_log_paths():
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(serialized)
        except Exception:
            # 单路失败不影响另一条
            pass


def load_task_events_for_date(date_str: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    seen = set()
    for path in event_log_paths():
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if rec.get("date") != date_str:
                        continue
                    key = (
                        rec.get("event_time", ""),
                        rec.get("task_id", ""),
                        rec.get("event_type", ""),
                        rec.get("source", ""),
                        rec.get("reason", ""),
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    events.append(rec)
        except Exception:
            continue
    return events
