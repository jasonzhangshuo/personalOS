#!/usr/bin/env python3
"""
Rule A 推荐器：
- 任务类型与领域推断
- 周几加权
- 推荐任务选择
"""

from datetime import datetime
from typing import Any, Optional


def _parse_hhmm(value: str) -> Optional[int]:
    try:
        h, m = (value or "").strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None


def infer_task_traits(task: dict[str, Any]) -> dict[str, str]:
    """根据任务名推断类型与领域，用于规则推荐。"""
    label = (task.get("label") or "").strip()
    if any(k in label for k in ("自修_2", "日更", "内容日更")):
        task_type = "daily_quota"
    elif any(k in label for k in ("左右", "窗口", "轻食", "散步")):
        task_type = "flex_window"
    else:
        task_type = "fixed_slot"

    if any(k in label for k in ("定课", "正念", "自修", "小组修", "班级修")):
        domain = "spirit"
    elif any(k in label for k in ("跑步", "力量", "健康餐", "减脂", "散步", "反思")):
        domain = "body"
    elif any(k in label for k in ("半山", "内容", "工作", "输入", "输出")):
        domain = "vocation"
    else:
        domain = "general"

    return {"task_type": task_type, "domain": domain}


def _weekday_score_adjustment(label: str, weekday: int) -> tuple[float, str]:
    """
    按周计划修正分数（weekday: Monday=0 ... Sunday=6）。
    """
    score = 0.0
    reason = ""
    if "跑步（短距离）" in label and weekday not in (0, 2, 4):
        return -35.0, "非跑步日，降权短跑"
    if "力量" in label and weekday not in (1, 3):
        return -35.0, "非力量日，降权力量训练"
    if "小组修" in label and weekday != 2:
        return -50.0, "非周三，降权小组修"
    if ("班级修" in label or "长距离" in label or "读书会" in label) and weekday != 5:
        return -60.0, "非周六，降权周六专属任务"
    if "辅助员" in label and weekday != 6:
        return -60.0, "非周日，降权周日专属任务"
    return score, reason


def recommend_task_index(
    tasks: list[dict[str, Any]], now_minutes: int, now_weekday: int
) -> tuple[Optional[int], str]:
    """
    规则推荐（方案 A）：
    - 优先 active
    - 其次当前时段内任务
    - 否则按分数选择（结合过期程度、开始临近程度、时段语义匹配）
    """
    for i, t in enumerate(tasks):
        if t.get("status") == "active":
            return i, "当前正在执行"

    for i, t in enumerate(tasks):
        if t.get("status") in ("done", "abandoned"):
            continue
        start_m = _parse_hhmm(t.get("start", ""))
        end_m = _parse_hhmm(t.get("end", ""))
        if start_m is not None and end_m is not None and start_m <= now_minutes <= end_m:
            return i, "处于计划时段内"

    for i, t in enumerate(tasks):
        if t.get("status") in ("done", "abandoned"):
            continue
        if t.get("task_type") != "fixed_slot":
            continue
        start_m = _parse_hhmm(t.get("start", ""))
        if start_m is None:
            continue
        ahead = start_m - now_minutes
        if 0 <= ahead <= 20:
            return i, "即将开始（20分钟预热）"

    best_idx = None
    best_score = -10**9
    best_reason = "按优先级推荐"
    for i, t in enumerate(tasks):
        status = t.get("status")
        if status in ("done", "abandoned"):
            continue
        label = (t.get("label") or "").strip()
        traits = infer_task_traits(t)
        task_type = traits["task_type"]
        start_m = _parse_hhmm(t.get("start", ""))
        end_m = _parse_hhmm(t.get("end", ""))
        score = 0.0
        reason = "按优先级推荐"

        if status == "overdue" and start_m is not None:
            late_minutes = max(0, now_minutes - start_m)
            score += 70 - min(60, late_minutes * 0.3)
            reason = "逾期任务优先补做"
        elif status == "upcoming" and start_m is not None:
            ahead = max(0, start_m - now_minutes)
            score += max(0, 55 - ahead)
            reason = "下一项任务即将开始"
        else:
            score += 40

        if task_type == "daily_quota":
            score += 30
            reason = "日配额任务优先"
        elif task_type == "flex_window":
            near_window = abs(now_minutes - start_m) <= 30 if start_m is not None else False
            if near_window:
                score += 25
                reason = "处于弹性窗口附近"

        wk_score, wk_reason = _weekday_score_adjustment(label, now_weekday)
        if wk_score != 0:
            score += wk_score
            if wk_reason:
                reason = wk_reason

        is_morning_label = ("晨间" in label) or ("早" in label and "早会" not in label)
        if now_minutes >= 18 * 60 and is_morning_label:
            score -= 80
            reason = "晚间降权晨间任务"

        if now_minutes >= 18 * 60 and ("复盘" in label or "总结" in label or "规划" in label):
            score += 20
            reason = "晚间优先复盘类任务"

        if now_minutes >= (21 * 60 + 30) and any(k in label for k in ("跑步", "力量")):
            score -= 50
            reason = "夜间不建议高强度训练"

        if task_type == "fixed_slot" and end_m is not None and now_minutes - end_m > 180:
            score -= 30
            reason = "过期超过3小时，降权硬时段任务"

        if score > best_score:
            best_score = score
            best_idx = i
            best_reason = reason

    return best_idx, best_reason


def current_task_at(tasks: list[dict], now: Optional[datetime] = None) -> Optional[dict]:
    """
    根据当前时间返回「当前该做」的任务（第一个未完成且已到/正在进行时段的任务）。
    若 now 为 None 则用当前时间。
    """
    _ = now
    for t in tasks:
        if t.get("status") in ("active", "recommended_now"):
            return t
    for t in tasks:
        # 已放弃的任务不再作为「当前该做」，避免今日全部终态时仍被当作可执行
        if not t.get("done") and t.get("status") != "abandoned":
            return t
    return None
