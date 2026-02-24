#!/usr/bin/env python3
"""
全屏休息功能测试
手动触发测试
"""

import sys
import time
sys.path.insert(0, '/Users/zhangshuo/personalOS/pomodoro')

from logger import init_logging, log_app_event
from break_overlay import get_overlay_manager, close_break_overlay
from PyObjCTools import AppHelper

init_logging()

print("="*60)
print("全屏休息功能测试")
print("="*60)

# 测试回调
callback_executed = False
def test_callback():
    global callback_executed
    callback_executed = True
    log_app_event("TEST", "回调被执行！")
    print("✓ 回调被执行！")
    # 停止事件循环
    AppHelper.stopEventLoop()

print("\n测试 1: 显示全屏休息界面（5秒自动关闭）")
print("-"*60)

mgr = get_overlay_manager()
print(f"管理器: {mgr}")
print(f"初始状态 - is_showing: {mgr.is_showing}")

# 显示3秒的休息界面
mgr.show_break(3, test_callback)
print(f"show_break 调用后 - is_showing: {mgr.is_showing}")
print(f"窗口数: {len(mgr.windows)}")

print("\n等待 5 秒...")
# 使用 AppHelper 的事件循环
AppHelper.runEventLoop(timeout=5.0)

time.sleep(0.5)
print(f"\n5秒后 - is_showing: {mgr.is_showing}")
print(f"回调是否执行: {callback_executed}")

if callback_executed:
    print("\n✓ 测试通过：全屏休息功能正常")
else:
    print("\n✗ 测试失败：回调未执行")
    # 强制关闭
    close_break_overlay()
