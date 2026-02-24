"""番茄钟配置：专注/休息时长，存于 ~/.pomodoro_config.json"""

import json
import os

CONFIG_PATH = os.path.expanduser("~/.pomodoro_config.json")
DEFAULT_FOCUS = 25
DEFAULT_BREAK = 5
DEFAULT_FULLSCREEN_BREAK = True  # 默认启用全屏休息
DEFAULT_SMART_REMINDER = True    # 默认启用智能提醒
DEFAULT_REMINDER_THRESHOLD = 5   # 提醒阈值（分钟）
DEFAULT_REMINDER_COOLDOWN = 30   # 提醒冷却（分钟）

# 默认工作类 App
DEFAULT_WORK_APPS = [
    # 开发工具
    "com.apple.dt.Xcode",
    "com.microsoft.VSCode",
    "com.todesktop.230313mzl4w4u92",  # Cursor
    "com.github.GitHubClient",
    "com.apple.Terminal",
    "com.googlecode.iterm2",
    # 浏览器
    "com.google.Chrome",
    "com.apple.Safari",
    "company.thebrowser.Browser",  # Arc
    # 效率工具
    "com.notion.id",
    "com.figma.Desktop",
    "com.tinyspeck.slackmacgap",
    "us.zoom.xos",
]


def load():
    """读取配置，返回字典形式的所有配置。"""
    # 测试模式下使用更短的时间
    test_mode = os.environ.get("TEST_MODE") == "1"
    
    if test_mode:
        default_focus = 1
        default_break = 1
    else:
        default_focus = DEFAULT_FOCUS
        default_break = DEFAULT_BREAK
    
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            return {
                "focus_minutes": max(1, min(180, int(data.get("focus_minutes", default_focus)))),
                "break_minutes": max(1, min(60, int(data.get("break_minutes", default_break)))),
                "fullscreen_break": bool(data.get("fullscreen_break", DEFAULT_FULLSCREEN_BREAK)),
                "smart_reminder": bool(data.get("smart_reminder", DEFAULT_SMART_REMINDER)),
                "reminder_threshold": max(1, min(60, int(data.get("reminder_threshold", DEFAULT_REMINDER_THRESHOLD)))),
                "reminder_cooldown": max(5, min(120, int(data.get("reminder_cooldown", DEFAULT_REMINDER_COOLDOWN)))),
                "work_apps": data.get("work_apps", DEFAULT_WORK_APPS),
            }
    except Exception:
        pass
    
    return {
        "focus_minutes": default_focus,
        "break_minutes": default_break,
        "fullscreen_break": DEFAULT_FULLSCREEN_BREAK,
        "smart_reminder": DEFAULT_SMART_REMINDER,
        "reminder_threshold": DEFAULT_REMINDER_THRESHOLD,
        "reminder_cooldown": DEFAULT_REMINDER_COOLDOWN,
        "work_apps": DEFAULT_WORK_APPS,
    }


def save(focus_minutes: int = None, break_minutes: int = None, **kwargs):
    """写入配置，保留未提供的字段。"""
    # 读取现有配置
    data = load()
    
    # 更新提供的字段
    if focus_minutes is not None:
        data["focus_minutes"] = max(1, min(180, focus_minutes))
    if break_minutes is not None:
        data["break_minutes"] = max(1, min(60, break_minutes))
    
    # 更新其他可选字段
    for key in ["fullscreen_break", "smart_reminder", "reminder_threshold", 
                "reminder_cooldown", "work_apps"]:
        if key in kwargs:
            data[key] = kwargs[key]
    
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    
    return data


def set_fullscreen_break(enabled: bool):
    """单独设置全屏休息开关。"""
    return save(fullscreen_break=enabled)


def set_smart_reminder(enabled: bool):
    """单独设置智能提醒开关。"""
    return save(smart_reminder=enabled)


def set_reminder_threshold(minutes: int):
    """设置提醒阈值（分钟）。"""
    return save(reminder_threshold=max(1, min(60, minutes)))


def set_reminder_cooldown(minutes: int):
    """设置提醒冷却时间（分钟）。"""
    return save(reminder_cooldown=max(5, min(120, minutes)))
