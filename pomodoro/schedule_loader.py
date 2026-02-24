#!/usr/bin/env python3
"""
日程读取与标准化模块：
- 选择日程文件路径
- 读取指定日期任务
- 标准化任务结构
"""

import json
import os
import re
from datetime import datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo

# 默认从用户目录读；也可通过环境变量 POMODORO_SCHEDULE_PATH 指定
DEFAULT_SCHEDULE_PATH = os.path.expanduser("~/.pomodoro_today_schedule.json")

# 项目内数据路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
MOCK_SCHEDULE_PATH = os.path.join(PROJECT_DATA_DIR, "today_schedule_mock.json")
DAILY_PLAN_DIR = os.path.join(PROJECT_DATA_DIR, "tomorrow_plan")
PLAN_OVERRIDE_DIR = os.path.join(PROJECT_DATA_DIR, "plan_overrides")

# 事件与汇总路径（先集中在 loader，后续 event_store/daily_summary 拆分时再迁移）
LEGACY_TASK_EVENTS_LOG_PATH = os.path.expanduser("~/.pomodoro_task_events.jsonl")
LEGACY_DAILY_SUMMARY_DIR = os.path.expanduser("~/.pomodoro_daily_summary")
PROJECT_TASK_EVENTS_LOG_PATH = os.path.join(PROJECT_DATA_DIR, "task_events.jsonl")
PROJECT_DAILY_SUMMARY_DIR = os.path.join(PROJECT_DATA_DIR, "daily_summary")

BEIJING_TZ = ZoneInfo("Asia/Shanghai")


def _load_json(path: str) -> Optional[dict]:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return None


def _load_text(path: str) -> Optional[str]:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    except Exception:
        pass
    return None


def _now_beijing() -> datetime:
    return datetime.now(BEIJING_TZ)


def _to_hhmm(minutes_total: int) -> str:
    minutes_total = max(0, min(23 * 60 + 59, minutes_total))
    return f"{minutes_total // 60:02d}:{minutes_total % 60:02d}"


def _parse_hhmm(value: str) -> Optional[int]:
    try:
        h, m = (value or "").strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _build_dynamic_mock_schedule(now: Optional[datetime] = None) -> dict[str, Any]:
    """
    生成与当前北京时间对齐的示例任务，避免演示数据与真实时段错位。
    """
    now = now or _now_beijing()
    base = now.hour * 60 + now.minute
    # 让样例总是围绕“现在”分布：过去两段、当前一段、未来两段
    slots = [
        (base - 120, 25, "晨间定课"),
        (base - 80, 25, "正念冥想"),
        (base - 30, 45, "深度工作（当前时段）"),
        (base + 25, 30, "深度工作（下一段）"),
        (base + 70, 30, "复盘与规划"),
    ]
    tasks = []
    for idx, (start_min, dur, label) in enumerate(slots):
        start = max(0, min(start_min, 23 * 60 + 30))
        end = min(start + dur, 23 * 60 + 59)
        tasks.append(
            {
                "task_id": f"demo_{idx + 1}",
                "label": label,
                "start": _to_hhmm(start),
                "end": _to_hhmm(end),
                "minutes": min(180, dur),
                "done": False,
            }
        )
    return {"date": now.strftime("%Y-%m-%d"), "tasks": tasks}


def _extract_raw_tasks_for_date(data: dict[str, Any], date_str: str) -> list[Any]:
    if "tasks" in data:
        if data.get("date") == date_str or data.get("date") is None:
            raw = data["tasks"]
        else:
            raw = []
    elif date_str in data:
        raw = data[date_str]
    else:
        raw = data.get("days", {}).get(date_str, [])
    return raw if isinstance(raw, list) else []


def _daily_markdown_plan_path(date_str: str) -> str:
    return os.path.join(DAILY_PLAN_DIR, f"{date_str}.md")


def _daily_override_path(date_str: str) -> str:
    return os.path.join(PLAN_OVERRIDE_DIR, f"{date_str}.json")


def _load_plan_overrides(date_str: str) -> dict[str, dict[str, Any]]:
    path = _daily_override_path(date_str)
    data = _load_json(path) or {}
    rows = data.get("overrides") if isinstance(data, dict) else []
    if not isinstance(rows, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        task_id = (row.get("task_id") or "").strip()
        if not task_id:
            continue
        out[task_id] = row
    return out


def save_plan_override(
    *,
    date_str: str,
    task_id: str,
    new_start: str,
    new_end: str,
    reason: str,
    source: str,
    now: Optional[datetime] = None,
) -> str:
    now = now or _now_beijing()
    path = _daily_override_path(date_str)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing = _load_json(path) or {}
    rows = existing.get("overrides") if isinstance(existing, dict) else []
    if not isinstance(rows, list):
        rows = []

    rec = {
        "task_id": task_id,
        "new_start": new_start,
        "new_end": new_end,
        "reason": reason or "",
        "source": source,
        "updated_at": now.isoformat(timespec="seconds"),
    }

    replaced = False
    for i, row in enumerate(rows):
        if isinstance(row, dict) and (row.get("task_id") or "") == task_id:
            rows[i] = rec
            replaced = True
            break
    if not replaced:
        rows.append(rec)

    ad_hoc = existing.get("ad_hoc_tasks") if isinstance(existing.get("ad_hoc_tasks"), list) else []
    payload = {"date": date_str, "overrides": rows, "ad_hoc_tasks": ad_hoc}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def _load_ad_hoc_tasks(date_str: str) -> list[dict[str, Any]]:
    """读取当日临时任务（与 plan_overrides 同文件下的 ad_hoc_tasks）。"""
    path = _daily_override_path(date_str)
    data = _load_json(path) or {}
    rows = data.get("ad_hoc_tasks") if isinstance(data, dict) else []
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        task_id = (row.get("task_id") or "").strip() or f"ad_hoc_{date_str}_{i + 1}"
        label = (row.get("label") or "").strip() or "未命名"
        start = (row.get("start") or "").strip()
        end = (row.get("end") or "").strip()
        minutes = max(1, min(180, int(row.get("minutes", 25)) if row.get("minutes") is not None else 25))
        out.append({
            "task_id": task_id,
            "label": label,
            "start": start,
            "end": end,
            "minutes": minutes,
            "done": bool(row.get("done", False)),
        })
    return out


def save_ad_hoc_task(
    *,
    date_str: str,
    label: str,
    start: str = "",
    end: str = "",
    minutes: int = 25,
    now: Optional[datetime] = None,
) -> str:
    """追加一条当日临时任务，写入 plan_overrides 同文件的 ad_hoc_tasks。"""
    now = now or _now_beijing()
    path = _daily_override_path(date_str)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing = _load_json(path) or {}
    rows = existing.get("ad_hoc_tasks") if isinstance(existing, dict) else []
    if not isinstance(rows, list):
        rows = []
    n = len(rows) + 1
    task_id = f"ad_hoc_{date_str}_{n}"
    rec = {
        "task_id": task_id,
        "label": (label or "").strip() or "未命名",
        "start": (start or "").strip(),
        "end": (end or "").strip(),
        "minutes": max(1, min(180, minutes)),
        "done": False,
    }
    rows.append(rec)
    payload = {
        "date": date_str,
        "overrides": existing.get("overrides") if isinstance(existing.get("overrides"), list) else [],
        "ad_hoc_tasks": rows,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return task_id


def _apply_plan_overrides(tasks: list[dict[str, Any]], date_str: str) -> list[dict[str, Any]]:
    overrides = _load_plan_overrides(date_str)
    if not overrides:
        return tasks
    out: list[dict[str, Any]] = []
    for t in tasks:
        row = dict(t)
        task_id = row.get("task_id", "")
        ov = overrides.get(task_id)
        if ov:
            new_start = (ov.get("new_start") or "").strip()
            new_end = (ov.get("new_end") or "").strip()
            if new_start:
                row["start"] = new_start
            if new_end:
                row["end"] = new_end
            row["override_reason"] = (ov.get("reason") or "").strip()
            row["override_updated_at"] = ov.get("updated_at", "")
        out.append(row)
    def sort_key(x: dict[str, Any]):
        s = x.get("start") or "00:00"
        try:
            a, b = s.split(":")[:2]
            return int(a) * 60 + int(b)
        except Exception:
            return 0
    out.sort(key=sort_key)
    return out


def _merge_ad_hoc_tasks(tasks: list[dict[str, Any]], date_str: str) -> list[dict[str, Any]]:
    """将当日临时任务并入列表并按开始时间排序。"""
    ad_hoc = _load_ad_hoc_tasks(date_str)
    if not ad_hoc:
        return tasks
    combined = list(tasks) + ad_hoc
    def sort_key(x: dict[str, Any]):
        s = x.get("start") or "23:59"
        try:
            a, b = s.split(":")[:2]
            return int(a) * 60 + int(b)
        except Exception:
            return 0
    combined.sort(key=sort_key)
    return combined


def _match_section_for_date(line: str, date_str: str) -> bool:
    """
    判断一个标题行是否指向目标日期。
    支持:
    - 2026-02-23
    - 2/23、02/23
    - 2月23日、02月23日
    """
    line = line.strip()
    if not line:
        return False
    if date_str in line:
        return True
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except Exception:
        return False
    mm = dt.month
    dd = dt.day
    candidates = [
        f"{mm}/{dd}",
        f"{mm:02d}/{dd:02d}",
        f"{mm}月{dd}日",
        f"{mm:02d}月{dd:02d}日",
    ]
    return any(c in line for c in candidates)


def _heading_contains_other_date(line: str, date_str: str) -> bool:
    """标题行是否包含「非 date_str」的 YYYY-MM-DD，用于在已进入目标日后遇到其他日期时退出 section。"""
    line = line.strip()
    if not line:
        return False
    for m in re.finditer(r"\b(20\d{2})-(\d{2})-(\d{2})\b", line):
        if m.group(0) != date_str:
            return True
    return False


def _parse_time_value(raw: str) -> Optional[str]:
    raw = (raw or "").strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", raw)
    if not m:
        return None
    h = int(m.group(1))
    minute = int(m.group(2))
    if h < 0 or h > 23 or minute < 0 or minute > 59:
        return None
    return f"{h:02d}:{minute:02d}"


def _parse_time_cell(time_cell: str) -> tuple[Optional[str], Optional[str]]:
    """
    支持:
    - 10:00-12:00
    - 10:00–12:00（en dash）
    - 10:00—12:00（em dash）
    - 单点时间 18:00（默认 30 分钟）
    - **6:30–7:00**（表格内加粗）
    """
    token = (time_cell or "").strip()
    token = re.sub(r"\*+", "", token)
    token = token.replace("～", "-").replace("—", "-").replace("–", "-")
    token = token.replace(" ", "")
    if not token:
        return None, None
    if "-" in token:
        left, right = token.split("-", 1)
        start = _parse_time_value(left)
        end = _parse_time_value(right)
        return start, end
    start = _parse_time_value(token)
    if not start:
        return None, None
    start_m = _parse_hhmm(start)
    if start_m is None:
        return start, None
    return start, _to_hhmm(min(start_m + 30, 23 * 60 + 59))


def _sanitize_task_label(label: str) -> str:
    text = (label or "").strip()
    text = re.sub(r"~~(.*?)~~", r"\1", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _extract_markdown_tasks_for_date(md_text: str, date_str: str) -> list[dict[str, Any]]:
    """
    从 markdown 中提取目标日期的任务表。
    规则:
    - 仅提取“标题命中目标日期”的 section 表格行
    - 表格需包含“时间/任务”列
    - 状态列出现取消时跳过
    """
    lines = md_text.splitlines()
    tasks: list[dict[str, Any]] = []
    in_target_section = False
    have_target_heading = False
    current_columns: list[str] = []
    for raw_line in lines:
        line = raw_line.rstrip("\n")
        stripped = line.strip()

        if stripped.startswith("#"):
            if _match_section_for_date(stripped, date_str):
                in_target_section = True
                have_target_heading = True
            elif _heading_contains_other_date(stripped, date_str):
                in_target_section = False
            # 否则（如 ## 明日时间表、## 今日回顾）不切换 section，保持当前 in_target_section
            current_columns = []
            continue

        if not in_target_section and have_target_heading:
            continue

        if "|" not in line:
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if not cells:
            continue

        joined = "".join(cells)
        if re.fullmatch(r"[-:\s]+", joined):
            continue

        if not current_columns and any(k in "".join(cells) for k in ("时间", "任务")):
            current_columns = cells
            continue

        if not current_columns:
            continue

        row = {current_columns[i] if i < len(current_columns) else f"col_{i}": c for i, c in enumerate(cells)}
        time_cell = row.get("时间", "")
        task_cell = row.get("任务", "")
        status_cell = row.get("状态", "")
        status_text = f"{status_cell} {task_cell}"
        if any(k in status_text for k in ("取消", "❌", "跳过")):
            continue

        start, end = _parse_time_cell(time_cell)
        label = _sanitize_task_label(task_cell)
        if not start or not label:
            continue
        start_m = _parse_hhmm(start)
        end_m = _parse_hhmm(end or "")
        minutes = 25
        if start_m is not None and end_m is not None and end_m >= start_m:
            minutes = max(1, min(180, end_m - start_m))
        task_id = f"md_{date_str}_{len(tasks)+1}"
        tasks.append(
            {
                "task_id": task_id,
                "label": label,
                "start": start,
                "end": end or "",
                "minutes": minutes,
                "done": False,
            }
        )
    return tasks


def _load_markdown_plan_tasks_for_date(path: str, date_str: str) -> list[dict[str, Any]]:
    text = _load_text(path)
    if not text:
        return []
    return _extract_markdown_tasks_for_date(text, date_str)


def _normalize_tasks(raw: list[Any]) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for i, t in enumerate(raw):
        if isinstance(t, str):
            tasks.append({"task_id": f"task_{i}", "label": t, "start": "", "end": "", "minutes": 25, "done": False})
            continue
        start = t.get("start", "")
        end = t.get("end", "")
        minutes = t.get("minutes", 25)
        if not minutes and start and end:
            try:
                h1, m1 = map(int, start.split(":")[:2])
                h2, m2 = map(int, end.split(":")[:2])
                minutes = (h2 * 60 + m2) - (h1 * 60 + m1)
            except Exception:
                minutes = 25
        tasks.append(
            {
                "task_id": t.get("task_id", f"task_{i}"),
                "label": t.get("label", t.get("name", "未命名")),
                "start": start,
                "end": end,
                "minutes": max(1, min(180, int(minutes) if minutes else 25)),
                "done": bool(t.get("done", False)),
            }
        )

    def sort_key(x):
        s = x.get("start") or "00:00"
        try:
            a, b = s.split(":")[:2]
            return int(a) * 60 + int(b)
        except Exception:
            return 0

    tasks.sort(key=sort_key)
    return tasks


def get_schedule_path() -> str:
    """返回当前使用的日程表文件路径（优先环境变量，其次按日 markdown，再次 JSON，最后 mock）。"""
    override = os.environ.get("POMODORO_SCHEDULE_PATH", "").strip()
    if override and os.path.exists(override):
        return override
    today = _now_beijing().strftime("%Y-%m-%d")
    daily_md = _daily_markdown_plan_path(today)
    if os.path.exists(daily_md):
        return daily_md
    if os.path.exists(DEFAULT_SCHEDULE_PATH):
        return DEFAULT_SCHEDULE_PATH
    return MOCK_SCHEDULE_PATH


def load_schedule_for_date(date_str: str) -> list[dict[str, Any]]:
    """读取指定日期的任务列表（计划 + 改期 + 临时任务，标准化并排序）。"""
    def merged(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _merge_ad_hoc_tasks(_apply_plan_overrides(tasks, date_str), date_str)

    override = os.environ.get("POMODORO_SCHEDULE_PATH", "").strip()
    if override and os.path.exists(override):
        if override.lower().endswith(".md"):
            return merged(
                _normalize_tasks(_load_markdown_plan_tasks_for_date(override, date_str))
            )
        data = _load_json(override)
        if not data:
            return []
        return merged(_normalize_tasks(_extract_raw_tasks_for_date(data, date_str)))

    daily_md = _daily_markdown_plan_path(date_str)
    if os.path.exists(daily_md):
        return merged(
            _normalize_tasks(_load_markdown_plan_tasks_for_date(daily_md, date_str))
        )

    path = get_schedule_path()
    if path == MOCK_SCHEDULE_PATH:
        data = _build_dynamic_mock_schedule()
    elif path.lower().endswith(".md"):
        return merged(
            _normalize_tasks(_load_markdown_plan_tasks_for_date(path, date_str))
        )
    else:
        data = _load_json(path)
    if not data:
        return []
    return merged(_normalize_tasks(_extract_raw_tasks_for_date(data, date_str)))


def load_today_schedule() -> list[dict[str, Any]]:
    """
    读取今日时间表，返回按时间排序的任务列表。
    每项: { "task_id", "label", "start", "end", "minutes", "done" }
    """
    today = _now_beijing().strftime("%Y-%m-%d")
    return load_schedule_for_date(today)


def tomorrow_date_str() -> str:
    """明日日期 YYYY-MM-DD（北京时区）。"""
    from datetime import timedelta
    return (_now_beijing() + timedelta(days=1)).strftime("%Y-%m-%d")


def has_tomorrow_plan_file() -> bool:
    """第二天的规划文件是否已存在（data/tomorrow_plan/YYYY-MM-DD.md）。"""
    return os.path.exists(_daily_markdown_plan_path(tomorrow_date_str()))
