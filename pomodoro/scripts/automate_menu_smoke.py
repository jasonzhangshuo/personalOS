#!/usr/bin/env python3
"""
本地菜单「冒烟」自动化：用 AppleScript 模拟点击菜单项，覆盖「菜单不重复」「时长可切换」等。
需要：番茄钟已启动，且系统 系统设置 → 隐私与安全性 → 辅助功能 里已勾选 终端/Script Editor。
用法：
  python scripts/automate_menu_smoke.py           # 跑默认序列
  python scripts/automate_menu_smoke.py --dry-run  # 只打印要点的项
"""
import argparse
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CLICK_SCRIPT = os.path.join(SCRIPT_DIR, "click_menu_item.scpt")

# 默认冒烟序列：开菜单 → 切时长 → 开关全屏/智能提醒（触发 _build_menu）→ 再切时长
DEFAULT_SEQUENCE = [
    "专注 25 分钟",
    "开始",
    "暂停",
    "重置",
    "专注 45 分钟",
    "专注 15 分钟",
    "全屏休息",   # 关
    "全屏休息",   # 开
    "智能提醒",   # 关
    "智能提醒",   # 开
    "休息 5 分钟",
    "休息 10 分钟",
]


def run_click(menu_item_name: str, process_name: str = "Python") -> bool:
    r = subprocess.run(
        ["osascript", CLICK_SCRIPT, menu_item_name, process_name],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if r.returncode != 0:
        print(f"  [失败] {menu_item_name}: returncode={r.returncode}", file=sys.stderr)
        if r.stderr:
            print(r.stderr, file=sys.stderr)
        return False
    return True


def main():
    ap = argparse.ArgumentParser(description="番茄钟菜单冒烟自动化")
    ap.add_argument("--dry-run", action="store_true", help="只打印将要点击的菜单项，不执行")
    ap.add_argument("--process", default="Python", help="进程名（默认 Python；打成 .app 可能是 Pomodoro）")
    ap.add_argument("--delay", type=float, default=0.6, help="每次点击后等待秒数")
    args = ap.parse_args()

    if not os.path.isfile(CLICK_SCRIPT):
        print(f"未找到 {CLICK_SCRIPT}", file=sys.stderr)
        return 1

    sequence = DEFAULT_SEQUENCE
    print("将依次点击:", sequence)
    if args.dry_run:
        return 0

    for i, name in enumerate(sequence):
        print(f"  [{i+1}/{len(sequence)}] {name} ... ", end="", flush=True)
        if not run_click(name, args.process):
            print(" 建议：确认番茄钟已启动，且已授权辅助功能。")
            return 1
        print("ok")
        if args.delay > 0:
            import time
            time.sleep(args.delay)

    print("全部完成。请目视确认：菜单只显示一份、时长已切换、无崩溃。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
