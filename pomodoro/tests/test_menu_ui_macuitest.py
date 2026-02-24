# -*- coding: utf-8 -*-
"""
番茄钟菜单栏 UI 测试（macuitest）
需本机运行：先启动番茄钟（python app.py），再执行：
  pytest tests/test_menu_ui_macuitest.py -v
  或  python -m pytest tests/test_menu_ui_macuitest.py -v
系统需授权 终端/Cursor 的「辅助功能」；首次可能弹出授权框。
"""
from __future__ import annotations

import os
import time
import unittest

# 进程名：python app.py 时为 Python；打成 .app 可为 Pomodoro
PROCESS = os.environ.get("POMODORO_PROCESS", "Python")

# 缓存索引，避免每个用例都查一次
_cached_menu_bar_index: int | None = None


def _get_menu_bar_index():
    """找到番茄钟在菜单栏的索引（标题含 ':' 的那一项）。"""
    global _cached_menu_bar_index
    if _cached_menu_bar_index is not None:
        return _cached_menu_bar_index
    from macuitest.lib.applescript_lib.applescript_wrapper import (
        AppleScriptError,
        as_wrapper,
    )

    script = f'''tell application "System Events" to tell process "{PROCESS}"
  set mb to menu bar 1
  set itemList to menu bar items of mb
  set total to count of itemList
  repeat with i from 1 to total
    try
      set n to name of (item i of itemList)
      if n contains ":" then return i
    end try
  end repeat
  return total
end tell'''
    try:
        idx = as_wrapper.execute(script)
        _cached_menu_bar_index = int(idx) if idx is not None else 2
        return _cached_menu_bar_index
    except AppleScriptError:
        _cached_menu_bar_index = 2  # 常见为第 2 项（左侧 Python，右侧番茄钟）
        return _cached_menu_bar_index


def _open_menu(idx: int):
    from macuitest.lib.elements.applescript_element import ASElement

    mbi = ASElement(f"menu bar item {idx} of menu bar 1", process=PROCESS)
    mbi.click()
    time.sleep(0.5)


def click_pomodoro_menu_item(menu_item_name: str, menu_bar_index: int | None = None) -> bool:
    """打开番茄钟下拉菜单并点击指定菜单项（用 osascript 保证兼容性）。"""
    import subprocess

    script_dir = os.path.join(os.path.dirname(__file__), "..", "scripts")
    scpt = os.path.join(script_dir, "click_menu_item.scpt")
    if not os.path.isfile(scpt):
        return False
    r = subprocess.run(
        ["osascript", scpt, menu_item_name, PROCESS],
        capture_output=True,
        text=True,
        timeout=10,
        cwd=os.path.dirname(__file__),
    )
    time.sleep(0.3)
    return r.returncode == 0


def count_menu_items(menu_bar_index: int | None = None) -> int:
    """打开菜单后统计一级菜单项数量（用于检查是否重复）。"""
    from macuitest.lib.applescript_lib.applescript_wrapper import (
        AppleScriptError,
        as_wrapper,
    )

    idx = menu_bar_index if menu_bar_index is not None else _get_menu_bar_index()
    _open_menu(idx)
    time.sleep(0.3)
    script = f'''tell application "System Events" to tell process "{PROCESS}"
  return count of menu items of menu 1 of menu bar item {idx} of menu bar 1
end tell'''
    try:
        n = as_wrapper.execute(script)
        return int(n) if n is not None else 0
    except AppleScriptError:
        return 0
    finally:
        # 按 Escape 关闭菜单
        try:
            as_wrapper.send_keycode(53)  # 53 = Escape
        except Exception:
            pass
        time.sleep(0.2)


class TestPomodoroMenuUI(unittest.TestCase):
    """菜单栏点击与菜单结构测试。番茄钟需已启动且辅助功能已授权。"""

    @classmethod
    def setUpClass(cls):
        try:
            cls._idx = _get_menu_bar_index()
        except Exception as e:
            raise unittest.SkipTest(f"无法找到番茄钟菜单栏（请先启动 app.py 并授权辅助功能）: {e}")

    def test_click_start(self):
        """能点击「开始」。"""
        self.assertTrue(click_pomodoro_menu_item("开始", self._idx))

    def test_click_pause(self):
        """能点击「暂停」。"""
        self.assertTrue(click_pomodoro_menu_item("暂停", self._idx))

    def test_click_reset(self):
        """能点击「重置」。"""
        self.assertTrue(click_pomodoro_menu_item("重置", self._idx))

    def test_click_focus_25(self):
        """能点击「专注 25 分钟」。"""
        self.assertTrue(click_pomodoro_menu_item("专注 25 分钟", self._idx))

    def test_click_focus_45(self):
        """能点击「专注 45 分钟」。"""
        self.assertTrue(click_pomodoro_menu_item("专注 45 分钟", self._idx))

    def test_click_break_5(self):
        """能点击「休息 5 分钟」。"""
        self.assertTrue(click_pomodoro_menu_item("休息 5 分钟", self._idx))

    def test_menu_item_count_after_toggle_fullscreen(self):
        """开关「全屏休息」两次后，菜单项数量不翻倍（无重复菜单）。"""
        click_pomodoro_menu_item("全屏休息", self._idx)
        time.sleep(0.3)
        click_pomodoro_menu_item("全屏休息", self._idx)
        time.sleep(0.3)
        n = count_menu_items(self._idx)
        # 正常约十几项（开始、暂停、重置、分隔、专注时长、6 个专注、分隔、休息时长、4 个休息、分隔、全屏、智能提醒、分隔、WS、退出）
        # 若重复则可能 30+
        self.assertLess(n, 30, f"菜单项数量异常增多({n})，可能菜单重复")

    def test_menu_item_count_after_toggle_smart_reminder(self):
        """开关「智能提醒」两次后，菜单项数量不翻倍。"""
        click_pomodoro_menu_item("智能提醒", self._idx)
        time.sleep(0.3)
        click_pomodoro_menu_item("智能提醒", self._idx)
        time.sleep(0.3)
        n = count_menu_items(self._idx)
        self.assertLess(n, 30, f"菜单项数量异常增多({n})，可能菜单重复")


if __name__ == "__main__":
    unittest.main()
