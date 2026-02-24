#!/usr/bin/env python3
"""
今日计划窗口冒烟回归：
自动执行 打开 -> 关闭 -> 再打开 -> 再关闭，验证无崩溃退出。
"""

import sys
from pathlib import Path

import objc
from Cocoa import NSApplication, NSObject, NSTimer
from PyObjCTools import AppHelper

# 允许从 scripts/ 目录直接执行
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from schedule_window import get_schedule_window


class _WindowSmokeRunner(NSObject):
    def init(self):
        self = objc.super(_WindowSmokeRunner, self).init()
        if self is None:
            return None
        self._step = 0
        self._ctrl = get_schedule_window()
        return self

    def tick_(self, timer):
        self._step += 1
        if self._step == 1:
            self._ctrl.show()
            print("SMOKE step1: open", flush=True)
        elif self._step == 2:
            if self._ctrl._schedule_win is not None:
                self._ctrl._schedule_win.performClose_(None)
            print("SMOKE step2: close", flush=True)
        elif self._step == 3:
            self._ctrl.show()
            print("SMOKE step3: reopen", flush=True)
        elif self._step == 4:
            if self._ctrl._schedule_win is not None:
                self._ctrl._schedule_win.performClose_(None)
            print("SMOKE step4: close", flush=True)
            try:
                timer.invalidate()
            except Exception:
                pass
            AppHelper.stopEventLoop()


def main():
    NSApplication.sharedApplication()
    runner = _WindowSmokeRunner.alloc().init()
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        0.6, runner, "tick:", None, True
    )
    AppHelper.runEventLoop()
    print("SMOKE done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
