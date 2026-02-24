#!/usr/bin/env python3
"""
Flow 式初级番茄钟 - 菜单栏应用（纯 rumps，无 Cocoa 窗口）
- 顶栏显示倒计时
- 菜单：开始 / 暂停 / 重置 / 专注时长 / 休息时长 / 退出
- 配置保存在 ~/.pomodoro_config.json
- 到时通知 + 系统提示音，自动切换专注/休息
- 单实例
- 可选：HTTP 服务器（手机控制用）
"""

import argparse
import atexit
import fcntl
import json
import os
import sys
import threading
import queue
import time
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

import rumps
from Cocoa import NSWorkspace, NSDistributedNotificationCenter

from config import load as config_load, save as config_save, set_fullscreen_break, set_smart_reminder
from break_overlay import get_overlay_manager, close_break_overlay
from app_monitor import get_monitor, start_monitoring, stop_monitoring
from schedule import get_today_schedule_for_api
from logger import (
    init_logging, log_app_event, log_state_change, 
    log_exception, PerformanceMonitor, get_recent_logs
)

# 初始化日志
init_logging()

# 测试模式
if os.environ.get("TEST_MODE") == "1":
    DEFAULT_FOCUS = 1
    DEFAULT_BREAK = 1
else:
    DEFAULT_FOCUS = 25
    DEFAULT_BREAK = 5

_LOCK_PATH = os.path.expanduser("~/.pomodoro_app.lock")
_lock_file = None

# 全局番茄钟实例（用于 HTTP API 访问）
_app_instance = None


@rumps.notifications
def _on_notification_clicked(notification):
    """点击通知时：若为「今日计划」则打开今日计划窗口（用 rumps 回调，避免 delegate 被覆盖）"""
    try:
        if notification is None:
            return
        title = getattr(notification, "title", None) or ""
        if "今日计划" not in title:
            return
        from PyObjCTools import AppHelper
        from schedule_window import show_schedule_window
        AppHelper.callAfter(show_schedule_window)
    except Exception as e:
        log_exception("NOTIFICATION", e, "点击通知打开今日计划")


def app_ref():
    """返回当前的 PomodoroApp 实例。"""
    return _app_instance


class PomodoroApp(rumps.App):
    def __init__(self, http_port=None):
        global _app_instance
        _app_instance = self
        
        log_app_event("INIT", "PomodoroApp 初始化开始")

        with PerformanceMonitor("config_load"):
            config = config_load()
        self._focus_minutes = config["focus_minutes"]
        self._break_minutes = config["break_minutes"]
        self._fullscreen_break = config["fullscreen_break"]
        self._smart_reminder = config["smart_reminder"]
        self._reminder_threshold = config["reminder_threshold"]
        self._reminder_cooldown = config["reminder_cooldown"]
        self._work_apps = config["work_apps"]
        
        log_app_event("CONFIG", f"专注:{self._focus_minutes} 休息:{self._break_minutes} 全屏:{self._fullscreen_break} 提醒:{self._smart_reminder}")
        
        try:
            super().__init__(
                name="Pomodoro",
                title=self._format_time(self._focus_minutes * 60),
                icon=None,
                quit_button=None,
            )
        except Exception as e:
            log_exception("INIT", e, "rumps.App 初始化")
            raise
            
        self._remaining_seconds = self._focus_minutes * 60
        self._phase_end_at = None  # 墙钟结束时刻（epoch 秒），锁屏/休眠唤醒后按此重算剩余时间
        self._running = False
        self._phase = "focus"
        self._timer = rumps.Timer(self._tick, 1)
        self._http_port = http_port
        self._http_server = None
        self._http_thread = None
        self._in_fullscreen_break = False
        self._break_finish_called = False
        self._flash_timer = None  # 防止闪烁重复触发
        self._active_schedule_task = None  # 记录当前由今日计划触发的任务
        self._suppress_reset_abandon_log = False
        self._workspace_nc = None
        self._distributed_nc = None
        self._last_unlock_suggest_time = None
        self._last_suggest_sent_at = {}
        self._unlock_fallback_timer = None
        self._schedule_window_visible = False
        self._schedule_window_last_closed_at = None
        
        # 命令队列用于线程间通信（HTTP 线程 -> 主线程）
        self._cmd_queue = queue.Queue()
        self._cmd_timer = rumps.Timer(self._process_cmd_queue, 0.1)
        self._cmd_timer.start()
        log_app_event("INIT", "命令队列定时器已启动")
        
        # 启动 App 监控
        try:
            self._setup_app_monitor()
        except Exception as e:
            log_exception("INIT", e, "App监控初始化")
        try:
            self._setup_session_notifications()
        except Exception as e:
            log_exception("INIT", e, "会话激活通知初始化")
        
        self._build_menu()
        if self._http_port:
            # 启动后约 2 秒发一次「当前建议」提醒（仅一次）
            def _schedule_reminder(timer):
                try:
                    self._notify_current_suggestion(source="startup")
                except Exception:
                    rumps.notification("今日计划", "点击菜单栏「今日计划」查看", "打开今日时间表")
                try:
                    timer.stop()
                except Exception:
                    pass
            rumps.Timer(_schedule_reminder, 2).start()
        log_app_event("INIT", "PomodoroApp 初始化完成")

    def _setup_app_monitor(self):
        """初始化 App 监控。"""
        monitor = get_monitor()
        monitor.set_config(
            work_apps=self._work_apps,
            threshold_minutes=self._reminder_threshold,
            cooldown_minutes=self._reminder_cooldown,
            enabled=self._smart_reminder
        )
        monitor.set_reminder_callback(self._on_work_app_detected)
        
        if self._smart_reminder:
            self._start_app_monitor()

    def _setup_session_notifications(self):
        """
        监听系统会话重新激活（常见于锁屏后解锁），
        每次回到电脑时主动提示“当前建议任务”。
        """
        workspace = NSWorkspace.sharedWorkspace()
        self._workspace_nc = workspace.notificationCenter()
        # 会话激活（部分系统可用）
        self._workspace_nc.addObserver_selector_name_object_(
            self,
            "sessionDidBecomeActive:",
            "NSWorkspaceSessionDidBecomeActiveNotification",
            None,
        )
        # 系统唤醒后也给一次建议
        self._workspace_nc.addObserver_selector_name_object_(
            self,
            "workspaceDidWake:",
            "NSWorkspaceDidWakeNotification",
            None,
        )
        # 锁屏解锁/屏保退出（更稳定）
        self._distributed_nc = NSDistributedNotificationCenter.defaultCenter()
        self._distributed_nc.addObserver_selector_name_object_(
            self,
            "screenDidUnlock:",
            "com.apple.screenIsUnlocked",
            None,
        )
        self._distributed_nc.addObserver_selector_name_object_(
            self,
            "screenDidUnlock:",
            "com.apple.screensaver.didstop",
            None,
        )
        log_app_event("SCHEDULE_HINT", "会话/解锁通知监听已注册")

    def _notify_current_suggestion(self, source="manual", auto_open_fallback=False):
        """
        发送“当前建议任务”通知。点击后可直接打开今日计划窗口。
        """
        # 分来源节流，避免解锁连发；但不阻断正常再次解锁的提醒
        now = datetime.now()
        interval_by_source = {
            "startup": 20,
            "screen_unlock": 6,
            "unlock": 6,
            "wake": 8,
            "manual": 0,
        }
        min_interval = interval_by_source.get(source, 8)
        last_time = self._last_suggest_sent_at.get(source)
        if last_time and (now - last_time) < timedelta(seconds=min_interval):
            log_app_event(
                "SCHEDULE_HINT",
                f"跳过发送（节流） source={source} interval={min_interval}s",
            )
            return
        self._last_suggest_sent_at[source] = now
        try:
            data = get_today_schedule_for_api()
            cur = data.get("current_task")
            ts = now.strftime("%H:%M")
            if cur and not cur.get("done"):
                label = cur.get("label", "当前任务")
                status = cur.get("status", "")
                if status == "overdue":
                    hint = "已过计划时段，建议先补做"
                elif status == "recommended_now":
                    hint = cur.get("recommendation_reason", "当前建议任务")
                elif status == "active":
                    hint = "任务进行中，可继续专注"
                else:
                    hint = "下一项建议任务"
                rumps.notification("今日计划", f"当前建议：{label}", f"{hint}（{ts}）")
            else:
                rumps.notification("今日计划", "当前暂无待执行任务", f"可查看今日计划清单（{ts}）")
            log_app_event("SCHEDULE_HINT", f"已发送当前建议通知 source={source}")
            if auto_open_fallback:
                self._schedule_unlock_window_fallback()
        except Exception as e:
            log_exception("SCHEDULE_HINT", e, "发送当前建议通知")

    def _reconcile_after_wake(self):
        """锁屏/休眠唤醒后按墙钟重算剩余时间，若已到时则触发阶段结束。"""
        try:
            if not self._running or getattr(self, "_phase_end_at", None) is None:
                return
            self._remaining_seconds = max(0, int(self._phase_end_at - time.time()))
            if self._remaining_seconds <= 0:
                log_app_event("TIMER", "唤醒后重算：已到时，触发阶段结束")
                self._on_phase_end()
            else:
                self._update_menu_title()
                log_app_event("TIMER", f"唤醒后重算剩余: {self._remaining_seconds}s")
        except Exception as e:
            log_exception("TIMER", e, "唤醒后重算剩余时间")

    def sessionDidBecomeActive_(self, notification):
        """锁屏/离开后回到电脑，先重算计时再提示当前建议任务。"""
        log_app_event("SCHEDULE_HINT", "收到 session active 通知")
        self._reconcile_after_wake()
        self._notify_current_suggestion(source="unlock", auto_open_fallback=True)

    def workspaceDidWake_(self, notification):
        """机器从睡眠唤醒，先重算计时再提示。"""
        log_app_event("SCHEDULE_HINT", "收到 workspace wake 通知")
        self._reconcile_after_wake()
        self._notify_current_suggestion(source="wake", auto_open_fallback=True)

    def screenDidUnlock_(self, notification):
        """锁屏解锁/屏保退出，先重算计时再提示。"""
        log_app_event("SCHEDULE_HINT", "收到 screen unlock 通知")
        self._reconcile_after_wake()
        self._notify_current_suggestion(source="screen_unlock", auto_open_fallback=True)

    def _schedule_unlock_window_fallback(self):
        """
        解锁后兜底：若通知没有被用户注意到，3 秒后自动弹出今日计划窗口。
        """
        try:
            if self._unlock_fallback_timer and self._unlock_fallback_timer.is_alive():
                try:
                    self._unlock_fallback_timer.stop()
                except Exception:
                    pass
                self._unlock_fallback_timer = None
        except Exception:
            self._unlock_fallback_timer = None

        def _fallback_tick(_):
            try:
                # 兜底仅触发一次，避免循环重开窗口
                try:
                    _.stop()
                except Exception:
                    pass
                from PyObjCTools import AppHelper
                from schedule_window import get_schedule_window, show_schedule_window
                ctrl = get_schedule_window()
                win = getattr(ctrl, "_schedule_win", None) if ctrl else None
                # 用户刚刚手动关掉窗口时，不强行立刻再打开
                if self._schedule_window_last_closed_at and (
                    datetime.now() - self._schedule_window_last_closed_at
                ) < timedelta(seconds=10):
                    log_app_event("SCHEDULE_HINT", "跳过兜底弹窗：用户刚手动关闭")
                    return
                # 已经可见就不重复弹
                if win is not None:
                    try:
                        if win.isVisible():
                            return
                    except Exception:
                        pass
                log_app_event("SCHEDULE_HINT", "触发解锁兜底自动弹窗")
                AppHelper.callAfter(show_schedule_window)
            except Exception as e:
                log_exception("SCHEDULE_HINT", e, "解锁兜底自动弹窗")
            finally:
                self._unlock_fallback_timer = None

        self._unlock_fallback_timer = rumps.Timer(_fallback_tick, 3.0)
        self._unlock_fallback_timer.start()
    
    def _start_app_monitor(self):
        """启动 App 监控。"""
        try:
            monitor = get_monitor()
            monitor.start()
        except Exception as e:
            print(f"[App] 启动 App 监控失败: {e}")
    
    def _stop_app_monitor(self):
        """停止 App 监控。"""
        try:
            stop_monitoring()
        except Exception as e:
            print(f"[App] 停止 App 监控失败: {e}")
    
    def _on_work_app_detected(self, app_name, bundle_id):
        """
        检测到工作 App 使用超过阈值的回调
        在主线程执行
        """
        try:
            # 如果已经在运行番茄钟，不提醒
            if self._running:
                return
            
            print(f"[App] 检测到工作 App: {app_name}，提醒开启番茄钟")
            
            try:
                # 显示通知提醒
                rumps.notification(
                    "💡 检测到你在专注工作",
                    f"已在 {app_name} 工作 {self._reminder_threshold} 分钟",
                    "点击菜单栏 Pomodoro 开始番茄钟"
                )
            except Exception as e:
                print(f"[App] 通知失败: {e}")
            
            try:
                # 菜单栏标题闪烁提醒
                self._flash_title()
            except Exception as e:
                print(f"[App] 闪烁提醒失败: {e}")
        except Exception as e:
            print(f"[App] 处理工作 App 检测失败: {e}")
    
    def _flash_title(self, count=3):
        """菜单栏标题闪烁提醒 - 使用非递归方式避免栈溢出"""
        log_app_event("FLASH", "开始标题闪烁提醒")
        
        # 如果已有闪烁定时器在运行，先停止
        if self._flash_timer and self._flash_timer.is_alive():
            try:
                self._flash_timer.stop()
            except:
                pass
        
        flash_count = [0]  # 使用列表来在闭包中修改
        flash_max = count * 2
        
        def flash_tick(_):
            # 如果番茄钟已启动，停止闪烁
            if self._running:
                log_app_event("FLASH", "检测到番茄钟已启动，停止闪烁")
                self._flash_timer = None
                return
            
            if flash_count[0] >= flash_max:
                # 闪烁结束，恢复显示当前倒计时（而不是捕获的旧值）
                if not self._running:
                    self._update_menu_title()
                    log_app_event("FLASH", f"闪烁结束，恢复显示: {self.title}")
                self._flash_timer = None
                return
            
            if flash_count[0] % 2 == 0:
                self.title = "💡 开始专注?"
            else:
                # 显示当前倒计时，而不是固定的旧值
                if not self._running:
                    self._update_menu_title()
            
            flash_count[0] += 1
            # 重新启动定时器进行下一次闪烁
            if flash_count[0] < flash_max:
                self._flash_timer = rumps.Timer(flash_tick, 0.5)
                self._flash_timer.start()
            else:
                self._flash_timer = None
        
        flash_tick(None)
    
    def _open_schedule_window(self, _):
        """打开今日计划原生窗口（与番茄钟一体）。必须在主线程显示 Cocoa 窗口。"""
        try:
            from PyObjCTools import AppHelper
            from schedule_window import show_schedule_window
            AppHelper.callAfter(show_schedule_window)
        except Exception as e:
            log_exception("SCHEDULE", e, "打开今日计划窗口")
            try:
                rumps.notification("今日计划", "打开失败", str(e))
            except Exception:
                pass

    def toggle_smart_reminder(self, sender):
        """切换智能提醒开关。"""
        self._smart_reminder = not self._smart_reminder
        set_smart_reminder(self._smart_reminder)
        sender.state = 1 if self._smart_reminder else 0
        status = "已开启" if self._smart_reminder else "已关闭"
        
        # 启动或停止监控
        if self._smart_reminder:
            self._start_app_monitor()
        else:
            self._stop_app_monitor()
        
        try:
            rumps.notification("设置", f"智能提醒{status}", "检测到工作 App 使用超过5分钟将提醒您开启番茄钟" if self._smart_reminder else "已停止检测工作 App")
        except Exception:
            pass
        self._build_menu()

    def _format_time(self, seconds):
        m, s = divmod(max(0, seconds), 60)
        return f"{m:02d}:{s:02d}"

    def _active_task_label(self):
        task = getattr(self, "_active_schedule_task", None)
        if isinstance(task, dict):
            return (task.get("label") or "").strip()
        return ""

    def _trim_label(self, label, max_len=4):
        if not label:
            return ""
        return label if len(label) <= max_len else (label[:max_len] + "…")

    def _update_menu_title(self):
        """统一更新菜单栏标题（强约束短文案，避免状态项被系统挤掉）"""
        time_text = self._format_time(self._remaining_seconds)
        task_label = self._trim_label(self._active_task_label())
        if self._phase == "break":
            self.title = f"☕ {time_text}"
            return
        if task_label:
            if self._running:
                self.title = f"{task_label} {time_text}"
            else:
                self.title = f"⏸{task_label} {time_text}"
            return
        self.title = f"⏱ {time_text}"

    def _build_menu(self):
        # 先清空菜单，避免重复调用时重复追加（rumps 的 menu 赋值是追加而非替换）
        try:
            self.menu.clear()
        except Exception:
            pass
        # 动态生成时长选项
        focus_items = [rumps.MenuItem(f"专注 {m} 分钟", callback=lambda _, m=m: self.set_focus(m)) for m in [15, 20, 25, 30, 45, 60, 90, 120]]
        break_items = [rumps.MenuItem(f"休息 {m} 分钟", callback=lambda _, m=m: self.set_break(m)) for m in [3, 5, 10, 15]]

        ws_status = f"WS: 关闭" if self._http_port is None else f"WS: {self._http_port}"
        
        # 功能开关菜单项
        fullscreen_item = rumps.MenuItem("全屏休息", callback=self.toggle_fullscreen_break)
        fullscreen_item.state = 1 if self._fullscreen_break else 0
        
        smart_reminder_item = rumps.MenuItem("智能提醒", callback=self.toggle_smart_reminder)
        smart_reminder_item.state = 1 if self._smart_reminder else 0

        self.menu = [
            rumps.MenuItem("开始", callback=self.start),
            rumps.MenuItem("暂停", callback=self.pause),
            rumps.MenuItem("重置", callback=self.reset),
            None,
            rumps.MenuItem("专注时长", callback=None, icon=None),
            *focus_items,
            None,
            rumps.MenuItem("休息时长", callback=None, icon=None),
            *break_items,
            None,
            fullscreen_item,
            smart_reminder_item,
            None,
            rumps.MenuItem("今日计划", callback=self._open_schedule_window),
            None,
            rumps.MenuItem(ws_status, callback=None),
            rumps.MenuItem("退出", callback=self.quit_app),
        ]

    def _tick(self, _):
        """计时器每秒回调；按墙钟重算剩余，避免锁屏/休眠期间未扣时间。"""
        try:
            if not self._running:
                return
            if getattr(self, "_phase_end_at", None) is not None:
                self._remaining_seconds = max(0, int(self._phase_end_at - time.time()))
            else:
                self._remaining_seconds -= 1
            if self._remaining_seconds <= 0:
                log_app_event("TIMER", f"倒计时结束，当前阶段: {self._phase}")
                self._on_phase_end()
                return
            self._update_menu_title()
        except Exception as e:
            log_exception("TIMER", e, "计时器回调")
            print(f"[App] 计时器回调出错: {e}")

    def _on_phase_end(self):
        """阶段结束处理 - 增加异常保护"""
        log_app_event("PHASE", f"阶段结束: {self._phase}")
        try:
            self._running = False
            try:
                self._timer.stop()
                log_app_event("TIMER", "Timer 已在阶段结束时停止")
            except Exception as e:
                log_exception("PHASE", e, "停止 timer")
            
            if self._phase == "focus":
                log_state_change("Phase", "focus", "break")
                completed_task_label = ""
                completed_task_id = ""
                if self._active_schedule_task:
                    completed_task_label = (self._active_schedule_task.get("label") or "").strip()
                    completed_task_id = (self._active_schedule_task.get("task_id") or "").strip()
                    try:
                        from schedule import log_task_event
                        t = self._active_schedule_task
                        log_task_event(
                            t.get("task_id", ""),
                            "complete",
                            label=t.get("label", ""),
                            planned_start=t.get("start", ""),
                            planned_end=t.get("end", ""),
                            source="timer_phase_end",
                        )
                    except Exception as e:
                        log_exception("PHASE", e, "记录任务完成事件")
                    self._active_schedule_task = None
                try:
                    if completed_task_label:
                        rumps.notification(
                            "任务完成",
                            f"恭喜完成：{completed_task_label}",
                            f"休息 {self._break_minutes} 分钟，再继续下一项",
                        )
                    else:
                        rumps.notification("专注结束", "该休息一下啦～", f"休息 {self._break_minutes} 分钟")
                except Exception:
                    pass
                print("\a", end="", flush=True)
                self._phase = "break"
                self._remaining_seconds = self._break_minutes * 60
                self._phase_end_at = time.time() + self._remaining_seconds
                self._update_menu_title()
                log_app_event("PHASE", f"切换到休息阶段，时长: {self._break_minutes}分钟")
                self._log_break_event(
                    "break_start",
                    source="phase_focus_to_break",
                    reason=f"after_task:{completed_task_id or completed_task_label or 'unknown'}",
                )
                
                # 触发全屏休息界面
                if self._fullscreen_break and not self._in_fullscreen_break:
                    log_app_event("BREAK", "准备显示全屏休息界面")
                    self._show_fullscreen_break()
                    return  # 不自动开始休息计时，由全屏界面控制
            else:
                log_state_change("Phase", "break", "focus")
                try:
                    rumps.notification("休息结束", "继续下一轮专注吧", f"专注 {self._focus_minutes} 分钟")
                except Exception:
                    pass
                print("\a", end="", flush=True)
                self._phase = "focus"
                self._remaining_seconds = self._focus_minutes * 60
                self._phase_end_at = time.time() + self._remaining_seconds
                self._update_menu_title()
                log_app_event("PHASE", f"切换到专注阶段，时长: {self._focus_minutes}分钟")
                self._log_break_event("break_end", source="phase_break_to_focus")
            
            # 重新创建 timer 以确保可以正常启动
            try:
                if not self._timer.is_alive():
                    try:
                        self._timer.start()
                        log_app_event("TIMER", "Timer 在阶段结束后已启动")
                    except Exception:
                        self._timer = rumps.Timer(self._tick, 1)
                        self._timer.start()
                        log_app_event("TIMER", "Timer 在阶段结束后已重新创建并启动")
            except Exception as e:
                log_exception("PHASE", e, "阶段结束后启动 timer")
        except Exception as e:
            log_exception("PHASE", e, "阶段结束处理")
            print(f"[App] 阶段结束处理出错: {e}")
    
    def _show_fullscreen_break(self):
        """显示全屏休息界面 - 增加异常保护"""
        log_app_event("OVERLAY", "开始显示全屏休息界面")
        try:
            self._in_fullscreen_break = True
            self._break_finish_called = False  # 防止重复调用
            
            def on_break_finish():
                """休息结束回调 - 切换到专注阶段"""
                log_app_event("OVERLAY", "休息结束回调被触发")
                # 防止多显示器重复调用
                if self._break_finish_called or not self._in_fullscreen_break:
                    log_app_event("OVERLAY", f"回调被忽略: called={self._break_finish_called}, in_break={self._in_fullscreen_break}")
                    return
                self._break_finish_called = True
                log_app_event("OVERLAY", "休息结束回调开始执行")
                
                try:
                    self._in_fullscreen_break = False
                    self._running = False
                    
                    # 手动切换到专注阶段
                    self._phase = "focus"
                    self._remaining_seconds = self._focus_minutes * 60
                    log_app_event("OVERLAY", f"切换到专注阶段，时长: {self._focus_minutes}分钟")
                    self._log_break_event("break_end", source="overlay_break_finish")
                    
                    # 使用 AppHelper 确保在主线程更新 UI
                    from PyObjCTools import AppHelper
                    def update_ui():
                        try:
                            self._update_menu_title()
                            log_app_event("OVERLAY", f"UI 已更新: {self.title}")
                        except Exception as e:
                            log_exception("OVERLAY", e, "更新 UI")
                            print(f"[App] 更新 UI 失败: {e}")
                    AppHelper.callAfter(update_ui)
                    
                    # 发送通知
                    try:
                        rumps.notification("休息结束", "继续下一轮专注吧", f"专注 {self._focus_minutes} 分钟")
                    except Exception:
                        pass
                    print("\a", end="", flush=True)
                    
                    # 重新创建 timer
                    try:
                        self._timer = rumps.Timer(self._tick, 1)
                        log_app_event("OVERLAY", "Timer 已在回调中重新创建")
                    except Exception as e:
                        log_exception("OVERLAY", e, "重新创建 timer")
                        
                except Exception as e:
                    log_exception("OVERLAY", e, "休息结束回调")
                    print(f"[App] 休息结束回调出错: {e}")
            
            try:
                # 在主线程显示全屏休息
                manager = get_overlay_manager()
                log_app_event("OVERLAY", f"调用 manager.show_break，休息时长: {self._break_minutes}分钟")
                manager.show_break(self._break_minutes * 60, on_break_finish)
                log_app_event("OVERLAY", "manager.show_break 已返回")
            except Exception as e:
                log_exception("OVERLAY", e, "显示全屏休息")
                print(f"[App] 全屏休息显示失败: {e}")
                self._in_fullscreen_break = False
                self._break_finish_called = False
                # 失败则正常开始休息计时 - 重新创建 timer
                try:
                    self._phase_end_at = time.time() + self._remaining_seconds
                    self._timer = rumps.Timer(self._tick, 1)
                    self._timer.start()
                    log_app_event("OVERLAY", "全屏休息失败，已回退到正常 timer")
                except Exception:
                    pass
        except Exception as e:
            log_exception("OVERLAY", e, "显示全屏休息最外层")
            print(f"[App] 显示全屏休息出错: {e}")
            self._in_fullscreen_break = False
            self._break_finish_called = False

    def _log_break_event(self, event_type: str, *, source: str, reason: str = ""):
        """
        记录休息阶段事件（break_start / break_end）到统一任务事件日志。
        以虚拟 task_id = __break__ 记录，便于日汇总统计休息时长。
        """
        try:
            from schedule import log_task_event

            log_task_event(
                "__break__",
                event_type,
                label="休息",
                source=source,
                reason=reason,
            )
        except Exception as e:
            log_exception("BREAK", e, f"记录休息事件失败: {event_type}")

    def start(self, _=None):
        """开始计时 - 修复 timer 重启问题；用墙钟结束时刻避免休眠后时间不准。"""
        log_state_change("Timer", "stopped" if not self._running else "running", "running", f"剩余:{self._remaining_seconds}s")
        self._running = True
        self._phase_end_at = time.time() + self._remaining_seconds
        # rumps.Timer 一旦被 stop 就不能再 start，需要重新创建
        if not self._timer.is_alive():
            try:
                self._timer.start()
                log_app_event("TIMER", "Timer 已启动")
            except Exception as e:
                log_exception("TIMER", e, "启动 timer 失败，重新创建")
                # 重新创建 timer
                self._timer = rumps.Timer(self._tick, 1)
                self._timer.start()
                log_app_event("TIMER", "Timer 已重新创建并启动")
        self._update_menu_title()

    def pause(self, _=None):
        log_state_change("Timer", "running", "paused")
        self._running = False
        self._update_menu_title()
        if self._active_schedule_task:
            try:
                from schedule import log_task_event
                t = self._active_schedule_task
                log_task_event(
                    t.get("task_id", ""),
                    "pause",
                    label=t.get("label", ""),
                    planned_start=t.get("start", ""),
                    planned_end=t.get("end", ""),
                    source="menu_pause",
                )
            except Exception as e:
                log_exception("TIMER", e, "记录任务暂停事件")

    def reset(self, _=None):
        """重置计时器"""
        log_state_change("Timer", "running/paused", "reset", f"阶段:{self._phase}")
        self._running = False
        if self._active_schedule_task and not self._suppress_reset_abandon_log:
            try:
                from schedule import log_task_event
                t = self._active_schedule_task
                log_task_event(
                    t.get("task_id", ""),
                    "abandon",
                    label=t.get("label", ""),
                    planned_start=t.get("start", ""),
                    planned_end=t.get("end", ""),
                    source="menu_reset",
                )
            except Exception as e:
                log_exception("TIMER", e, "记录任务放弃事件")
        self._active_schedule_task = None
        try:
            self._timer.stop()
            log_app_event("TIMER", "Timer 已停止")
        except Exception as e:
            log_exception("TIMER", e, "停止 timer")
        # 重新创建 timer，避免 stop 后无法 start
        self._timer = rumps.Timer(self._tick, 1)
        self._phase_end_at = None
        log_app_event("TIMER", "Timer 已重新创建")
        
        if self._phase == "focus":
            self._remaining_seconds = self._focus_minutes * 60
        else:
            self._remaining_seconds = self._break_minutes * 60
        self._update_menu_title()
        log_app_event("TIMER", f"已重置到 {self.title}")

    def set_focus(self, minutes, _=None):
        """设置专注时长并保存。"""
        config = config_save(focus_minutes=minutes)
        self._focus_minutes = config["focus_minutes"]
        if self._phase == "focus":
            self._remaining_seconds = self._focus_minutes * 60
            self._update_menu_title()
        try:
            rumps.notification("设置", "已保存", f"专注 {self._focus_minutes} 分钟")
        except Exception:
            pass

    def set_break(self, minutes, _=None):
        """设置休息时长并保存。"""
        config = config_save(break_minutes=minutes)
        self._break_minutes = config["break_minutes"]
        if self._phase == "break":
            self._remaining_seconds = self._break_minutes * 60
            self._update_menu_title()
        try:
            rumps.notification("设置", "已保存", f"休息 {self._break_minutes} 分钟")
        except Exception:
            pass

    def toggle_fullscreen_break(self, sender):
        """切换全屏休息开关。"""
        self._fullscreen_break = not self._fullscreen_break
        set_fullscreen_break(self._fullscreen_break)
        sender.state = 1 if self._fullscreen_break else 0
        status = "已开启" if self._fullscreen_break else "已关闭"
        try:
            rumps.notification("设置", f"全屏休息{status}", "专注结束后将显示全屏休息界面" if self._fullscreen_break else "专注结束后只显示通知")
        except Exception:
            pass
        self._build_menu()
    
    def quit_app(self, _=None):
        # 关闭全屏休息窗口（如果有）
        try:
            close_break_overlay()
        except Exception:
            pass
        # 清理会话通知监听
        try:
            if self._workspace_nc:
                self._workspace_nc.removeObserver_name_object_(
                    self,
                    "NSWorkspaceSessionDidBecomeActiveNotification",
                    None,
                )
                self._workspace_nc.removeObserver_name_object_(
                    self,
                    "NSWorkspaceDidWakeNotification",
                    None,
                )
        except Exception:
            pass
        try:
            if self._distributed_nc:
                self._distributed_nc.removeObserver_name_object_(self, "com.apple.screenIsUnlocked", None)
                self._distributed_nc.removeObserver_name_object_(self, "com.apple.screensaver.didstop", None)
        except Exception:
            pass
        try:
            if self._unlock_fallback_timer and self._unlock_fallback_timer.is_alive():
                self._unlock_fallback_timer.stop()
        except Exception:
            pass
        
        # 停止命令处理 timer
        if hasattr(self, '_cmd_timer'):
            self._cmd_timer.stop()
        
        def _force_exit(_):
            os._exit(0)
        rumps.Timer(_force_exit, 1).start()
        rumps.quit_application()
    
    def _run_on_main_thread(self, func):
        """在主线程执行一个函数（用于 HTTP 线程调用）。"""
        self._cmd_queue.put(func)

    def _run_on_main_thread_wait(self, func, timeout: float = 2.0):
        """
        在主线程执行函数并等待完成（用于需要强一致返回的 HTTP 调用）。
        返回 (ok, error_message)。
        """
        done = threading.Event()
        err: dict[str, str] = {"message": ""}

        def wrapped():
            try:
                func()
            except Exception as e:
                err["message"] = str(e)
            finally:
                done.set()

        self._cmd_queue.put(wrapped)
        ok = done.wait(timeout=max(0.1, float(timeout)))
        if not ok:
            return False, "main thread command timeout"
        if err["message"]:
            return False, err["message"]
        return True, ""
    
    def _process_cmd_queue(self, _):
        """处理命令队列中的函数。"""
        try:
            while True:
                func = self._cmd_queue.get_nowait()
                try:
                    func()
                except Exception as e:
                    print(f"[App] Error executing function: {e}")
        except queue.Empty:
            pass


def _stale_lock_cleanup():
    """若锁文件里的进程已不存在，删掉陈旧锁文件。"""
    try:
        if os.path.exists(_LOCK_PATH):
            with open(_LOCK_PATH, "r") as f:
                pid_str = f.read().strip()
            if pid_str.isdigit():
                pid = int(pid_str)
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    try:
                        os.remove(_LOCK_PATH)
                    except Exception:
                        pass
    except Exception:
        pass


def _acquire_single_instance():
    """只允许一个实例。"""
    global _lock_file
    for attempt in range(2):
        try:
            _stale_lock_cleanup()
            _lock_file = open(_LOCK_PATH, "w")
            fcntl.flock(_lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            _lock_file.write(str(os.getpid()))
            _lock_file.flush()
            break
        except (OSError, BlockingIOError):
            if _lock_file is not None:
                try:
                    _lock_file.close()
                except Exception:
                    pass
                _lock_file = None
            if attempt == 0:
                _stale_lock_cleanup()
                continue
            try:
                rumps.notification("Pomodoro", "已在运行", "请用菜单栏「退出」关闭")
            except Exception:
                pass
            sys.exit(0)

    def _release():
        global _lock_file
        if _lock_file is not None:
            try:
                fcntl.flock(_lock_file.fileno(), fcntl.LOCK_UN)
                _lock_file.close()
                try:
                    os.remove(_LOCK_PATH)
                except FileNotFoundError:
                    pass
            except Exception:
                pass
            _lock_file = None

    atexit.register(_release)


# ============== HTTP 服务器部分 ==============

HTTP_CONTROL_PAGE = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Pomodoro 控制器</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, sans-serif;
            background: #f5f5f5;
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 20px;
        }
        .timer {
            font-size: 72px;
            font-weight: 300;
            color: #333;
            margin: 40px 0 20px;
        }
        .phase {
            font-size: 18px;
            color: #666;
            margin-bottom: 40px;
        }
        .buttons {
            display: flex;
            gap: 20px;
            margin-bottom: 40px;
        }
        button {
            width: 100px;
            height: 100px;
            border-radius: 50%;
            border: none;
            font-size: 18px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s;
        }
        .btn-start { background: #34c759; color: white; }
        .btn-pause { background: #ff9500; color: white; }
        .btn-reset { background: #ff3b30; color: white; }
        button:active { transform: scale(0.95); }
        .settings {
            background: white;
            padding: 20px;
            border-radius: 12px;
            width: 100%;
            max-width: 320px;
        }
        .settings h3 {
            margin-bottom: 15px;
            color: #333;
        }
        .option-group {
            margin-bottom: 15px;
        }
        .option-group label {
            display: block;
            margin-bottom: 8px;
            color: #666;
        }
        .options {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }
        .option-btn {
            width: auto;
            height: 36px;
            border-radius: 18px;
            background: #e8e8e8;
            color: #333;
            font-size: 14px;
            padding: 0 16px;
        }
        .option-btn.active {
            background: #007aff;
            color: white;
        }
        .debug {
            font-size: 12px;
            color: #999;
            margin-bottom: 10px;
            word-break: break-all;
            text-align: center;
        }
    </style>
</head>
<body>
    <div class="debug" id="debug">调试信息</div>
    <div class="timer" id="timer">--:--</div>
    <div class="phase" id="phase">等待开始</div>

        <div class="buttons">
        <button class="btn-start" onclick="control('start')">开始</button>
        <button class="btn-pause" onclick="control('pause')">暂停</button>
        <button class="btn-reset" onclick="control('reset')">重置</button>
    </div>

    <div class="settings">
        <h3>设置</h3>
        <div class="option-group">
            <label>专注时长</label>
            <div class="options" id="focus-options"></div>
        </div>
        <div class="option-group">
            <label>休息时长</label>
            <div class="options" id="break-options"></div>
        </div>
    </div>

    <script>
        let currentFocus = 25;
        let currentBreak = 5;

        async function api(url, method = 'GET', data = {}) {
            const opts = { method, headers: { 'Content-Type': 'application/json' } };
            if (method === 'POST') opts.body = JSON.stringify(data);
            const resp = await fetch(url, opts);
            return await resp.json();
        }

        async function updateStatus() {
            const status = await api('/status');
            if (status.phase) {
                const mins = Math.floor(status.remaining_seconds / 60);
                const secs = status.remaining_seconds % 60;
                document.getElementById('timer').textContent =
                    `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
                document.getElementById('phase').textContent =
                    (status.phase === 'focus' ? '专注中' : '休息中') +
                    (status.running ? '' : ' (已暂停)');
            }
        }

        function debug(msg) {
            document.getElementById('debug').textContent = msg;
        }

        async function control(action) {
            debug('点击: ' + action);
            try {
                const response = await fetch('/' + action, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ action: action })
                });
                debug('响应: ' + response.status + ' ' + response.statusText);
                const result = await response.json();
                debug('结果: ' + JSON.stringify(result));
            } catch (e) {
                debug('错误: ' + e.message);
            }
            updateStatus();
        }

        async function setFocus(minutes) {
            await api('/set-focus', 'POST', { minutes });
            currentFocus = minutes;
            updateOptions();
            updateStatus();
        }

        async function setBreak(minutes) {
            await api('/set-break', 'POST', { minutes });
            currentBreak = minutes;
            updateOptions();
            updateStatus();
        }

        function updateOptions() {
            document.querySelectorAll('#focus-options .option-btn').forEach(btn => {
                btn.classList.toggle('active', parseInt(btn.dataset.value) === currentFocus);
            });
            document.querySelectorAll('#break-options .option-btn').forEach(btn => {
                btn.classList.toggle('active', parseInt(btn.dataset.value) === currentBreak);
            });
        }

        async function init() {
            // 加载选项
            const focusOpts = await api('/focus-options');
            const breakOpts = await api('/break-options');

            document.getElementById('focus-options').innerHTML = focusOpts.map(m =>
                `<button class="option-btn ${m === currentFocus ? 'active' : ''}"
                        data-value="${m}" onclick="setFocus(${m})">${m} 分钟</button>`
            ).join('');

            document.getElementById('break-options').innerHTML = breakOpts.map(m =>
                `<button class="option-btn ${m === currentBreak ? 'active' : ''}"
                        data-value="${m}" onclick="setBreak(${m})">${m} 分钟</button>`
            ).join('');

            // 定时更新状态
            updateStatus();
            setInterval(updateStatus, 1000);
        }

        init();
    </script>
</body>
</html>
"""


# 今日计划页面：macOS 系统风格（darwin 25 / macOS 15 Sequoia）
SCHEDULE_PAGE = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>今日计划 - Pomodoro</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", sans-serif;
            background: #e8e8ed;
            min-height: 100vh;
            padding: 20px;
            color: #1d1d1f;
            -webkit-font-smoothing: antialiased;
        }
        .container { max-width: 400px; margin: 0 auto; }
        h1 {
            font-size: 20px;
            font-weight: 600;
            margin-bottom: 2px;
            letter-spacing: -0.02em;
        }
        .date {
            font-size: 13px;
            color: #6e6e73;
            margin-bottom: 16px;
        }
        .timer-group {
            background: #ffffff;
            border-radius: 10px;
            padding: 16px 16px 20px;
            margin-bottom: 16px;
        }
        .timer-big {
            font-size: 36px;
            font-weight: 300;
            letter-spacing: -0.03em;
            margin-bottom: 2px;
        }
        .timer-phase {
            font-size: 13px;
            color: #6e6e73;
            margin-bottom: 14px;
        }
        .btn-start {
            display: block;
            width: 100%;
            padding: 10px 16px;
            font-size: 13px;
            font-weight: 500;
            color: #fff;
            background: #007aff;
            border: none;
            border-radius: 6px;
            cursor: pointer;
            font-family: inherit;
        }
        .btn-start:hover:not(:disabled) { background: #0056cc; }
        .btn-start:disabled { background: #a0a0a5; color: #e5e5ea; cursor: default; }
        .btn-start:active:not(:disabled) { opacity: 0.85; }
        .action-row {
            display: flex;
            gap: 8px;
            margin-top: 10px;
        }
        .btn-secondary {
            flex: 1;
            padding: 8px 10px;
            font-size: 12px;
            font-weight: 500;
            color: #1d1d1f;
            background: #f2f2f7;
            border: 1px solid #e5e5ea;
            border-radius: 6px;
            cursor: pointer;
            font-family: inherit;
        }
        .btn-secondary:hover:not(:disabled) { background: #e9e9ef; }
        .btn-secondary:disabled { color: #a0a0a5; background: #f7f7f9; cursor: default; }
        .hint {
            margin-top: 8px;
            font-size: 12px;
            color: #6e6e73;
        }
        .last-action {
            margin-top: 6px;
            font-size: 12px;
            color: #8e8e93;
        }
        .task-group {
            background: #ffffff;
            border-radius: 10px;
            overflow: hidden;
            list-style: none;
        }
        .task {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 10px 12px;
            border-bottom: 1px solid #e5e5ea;
            font-size: 13px;
        }
        .task:last-child { border-bottom: none; }
        .task.done .task-label { text-decoration: line-through; color: #8e8e93; }
        .task.current { background: #e8f4fd; }
        .task.current .task-label { color: #1d1d1f; font-weight: 500; }
        .task-time { color: #6e6e73; min-width: 72px; font-variant-numeric: tabular-nums; }
        .task-label { flex: 1; }
        .task-check { color: #8e8e93; font-size: 14px; }
        .task.current .task-check { color: #007aff; }
        .task.done .task-check { color: #34c759; }
        .btn-reason { margin-left: 8px; padding: 2px 8px; font-size: 12px; border: 1px solid #e5e5ea; border-radius: 4px; background: #f2f2f7; cursor: pointer; }
        .btn-reason:hover { background: #e5e5ea; }
        .empty { text-align: center; color: #8e8e93; padding: 24px 16px; font-size: 13px; }
        .blocking { text-align: center; color: #6e6e73; padding: 24px 16px; font-size: 14px; }
        .tomorrow-preview { font-size: 12px; color: #8e8e93; padding: 4px 0; }
    </style>
</head>
<body>
    <div class="container">
        <h1>今日计划</h1>
        <div class="date" id="date">加载中…</div>

        <div class="timer-group">
            <div class="timer-big" id="timer">--:--</div>
            <div class="timer-phase" id="phase">等待开始</div>
            <button class="btn-start" id="btnStart" disabled>开始当前任务</button>
            <div class="action-row">
                <button class="btn-secondary" id="btnComplete" disabled>已完成</button>
                <button class="btn-secondary" id="btnPostpone" disabled>延后</button>
            </div>
            <div class="hint" id="hint">提示：网页端任务操作已与桌面端日志同步</div>
            <div class="last-action" id="lastAction">上次动作：暂无</div>
        </div>

        <ul class="task-group" id="taskList"></ul>
    </div>

    <script>
        const btnStart = document.getElementById('btnStart');
        const btnComplete = document.getElementById('btnComplete');
        const btnPostpone = document.getElementById('btnPostpone');
        const taskList = document.getElementById('taskList');
        const dateEl = document.getElementById('date');
        const timerEl = document.getElementById('timer');
        const phaseEl = document.getElementById('phase');
        const hintEl = document.getElementById('hint');
        const lastActionEl = document.getElementById('lastAction');

        let schedule = { tasks: [], current_task: null, last_action: null };
        let currentTaskId = null;

        async function fetchSchedule() {
            const r = await fetch('/schedule.json');
            return await r.json();
        }

        async function fetchStatus() {
            const r = await fetch('/status');
            return await r.json();
        }

        async function postJson(path, payload) {
            const r = await fetch(path, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload || {})
            });
            const data = await r.json();
            if (!r.ok || data.error) {
                throw new Error(data.error || ('请求失败: ' + path));
            }
            return data;
        }

        function renderTasks() {
            const t = schedule.tasks || [];
            dateEl.textContent = schedule.date || '';
            const showTomorrowPreviewOnly = !!schedule.show_tomorrow_preview_only;
            const tomorrowAvailable = !!schedule.tomorrow_plan_available;
            const tomorrowPreview = schedule.tomorrow_tasks_preview || [];

            if (showTomorrowPreviewOnly) {
                btnStart.disabled = true;
                btnComplete.disabled = true;
                btnPostpone.disabled = true;
                if (!tomorrowAvailable) {
                    taskList.innerHTML = '<li class="blocking">今日已全部完成<br>期待第二天的规划，稍后再展示</li>';
                    hintEl.textContent = '今日已全部完成，期待明日规划，稍后再展示';
                } else {
                    const dateStr = schedule.tomorrow_date || '';
                    const previewRows = tomorrowPreview.slice(0, 10).map(p => {
                        const timeStr = (p.start || '') + (p.end ? ' - ' + p.end : '');
                        return '<li class="tomorrow-preview">' + escapeHtml(timeStr) + ' ' + escapeHtml(p.label || '') + '</li>';
                    }).join('');
                    taskList.innerHTML = '<li class="blocking">明日规划已就绪（' + escapeHtml(dateStr) + '），明天再执行</li>' +
                        (previewRows ? '<ul style="list-style:none;margin:8px 0 0 0;padding:0;">' + previewRows + '</ul>' : '');
                    hintEl.textContent = '今日已全部完成，明日规划已就绪，明天再执行';
                }
                lastActionEl.textContent = schedule.last_action && schedule.last_action.text
                    ? '上次动作：' + (schedule.last_action.event_time || '').replace('T', ' ').slice(11, 16) + ' ' + schedule.last_action.text
                    : '上次动作：暂无';
                return;
            }

            if (t.length === 0) {
                taskList.innerHTML = '<li class="empty">暂无今日计划，请配置时间表</li>';
                btnStart.disabled = true;
                btnComplete.disabled = true;
                btnPostpone.disabled = true;
                return;
            }

            taskList.innerHTML = t.map((task, idx) => {
                const isDone = task.done;
                const isCurrent = schedule.current_task && schedule.current_task.task_id === task.task_id;
                const isOverdue = (task.status || '') === 'overdue';
                const timeStr = task.start ? task.start + (task.end ? ' - ' + task.end : '') : '';
                let row = '<li class="task' + (isDone ? ' done' : '') + (isCurrent ? ' current' : '') + '">' +
                    '<span class="task-check">' + (isDone ? '✓' : '○') + '</span>' +
                    '<span class="task-time">' + timeStr + '</span>' +
                    '<span class="task-label">' + escapeHtml(task.label) + '</span>';
                if (isOverdue) {
                    row += '<button type="button" class="btn-reason" data-task-id="' + escapeHtml(task.task_id || '') + '" data-task-label="' + escapeHtml(task.label || '') + '">原因</button>';
                }
                row += '</li>';
                return row;
            }).join('');
            taskList.querySelectorAll('.btn-reason').forEach(btn => {
                btn.addEventListener('click', function() {
                    const taskId = this.getAttribute('data-task-id');
                    const label = this.getAttribute('data-task-label') || '';
                    const reason = prompt('填写该任务的过期原因（将记录到当日事件日志）\n任务：' + label, '') || '';
                    if (reason.trim() === '') return;
                    postJson('/schedule/overdue-reason', { task_id: taskId, reason: reason.trim() }).then(() => {
                        hintEl.textContent = '已记录过期原因';
                        refresh();
                    }).catch(e => {
                        hintEl.textContent = '记录失败：' + (e.message || e);
                    });
                });
            });

            const cur = schedule.current_task;
            const lastAction = schedule.last_action || null;
            const actionable = !!(cur && !cur.done);
            btnStart.disabled = !actionable;
            btnComplete.disabled = !actionable;
            btnPostpone.disabled = !actionable;
            if (lastAction && lastAction.text) {
                const ts = (lastAction.event_time || '').replace('T', ' ').slice(11, 16);
                lastActionEl.textContent = '上次动作：' + (ts ? (ts + ' ') : '') + lastAction.text;
            } else {
                lastActionEl.textContent = '上次动作：暂无';
            }
            if (cur && !cur.done) {
                const handoffTypes = ['complete', 'postpone', 'abandon'];
                const isHandoff = !!(
                    lastAction &&
                    handoffTypes.includes(lastAction.event_type || '') &&
                    (lastAction.task_id || '') &&
                    (lastAction.task_id !== cur.task_id)
                );
                btnStart.textContent = (isHandoff ? '开始下一项：' : '开始：') + cur.label + '（' + cur.minutes + ' 分钟）';
                currentTaskId = cur.task_id;
                hintEl.textContent = '当前建议：' + cur.label + '（计划 ' + cur.start + (cur.end ? ' - ' + cur.end : '') + '）';
            } else {
                btnStart.textContent = '开始当前任务';
                currentTaskId = null;
                hintEl.textContent = '当前暂无可执行任务';
            }
        }

        function escapeHtml(s) {
            const div = document.createElement('div');
            div.textContent = s;
            return div.innerHTML;
        }

        async function startCurrentTask() {
            const cur = schedule.current_task;
            if (!cur || cur.done) return;
            try {
                await postJson('/schedule/start-current', {});
                hintEl.textContent = '已开始：' + cur.label;
            } catch (e) {
                console.error(e);
                hintEl.textContent = '开始失败：' + e.message;
            }
            refresh();
        }

        async function completeCurrentTask() {
            const cur = schedule.current_task;
            if (!cur || cur.done) return;
            const reason = prompt('可选填写完成说明（例如：线下已完成 / 手机端已完成）', '') || '';
            try {
                await postJson('/schedule/complete-current', { reason: reason.trim() });
                hintEl.textContent = '已标记完成：' + cur.label;
            } catch (e) {
                console.error(e);
                hintEl.textContent = '标记完成失败：' + e.message;
            }
            refresh();
        }

        async function postponeCurrentTask() {
            const cur = schedule.current_task;
            if (!cur || cur.done) return;
            const defaultTime = cur.start || '18:00';
            const newStart = prompt('请输入延后到的时间（HH:MM）', defaultTime);
            if (newStart === null) return;
            const t = newStart.trim();
            if (!/^[0-9]{1,2}:[0-9]{2}$/.test(t)) {
                hintEl.textContent = '时间格式错误，请输入 HH:MM';
                return;
            }
            const reason = prompt('请输入延后原因（必填）', '');
            if (reason === null) return;
            if (!reason.trim()) {
                hintEl.textContent = '请填写延后原因';
                return;
            }
            try {
                await postJson('/schedule/postpone-current', { new_start: t, reason: reason.trim() });
                hintEl.textContent = '已延后到 ' + t + '（原因已记录）';
            } catch (e) {
                console.error(e);
                hintEl.textContent = '延后失败：' + e.message;
            }
            refresh();
        }

        async function updateStatus() {
            try {
                const st = await fetchStatus();
                const m = Math.floor(st.remaining_seconds / 60), s = st.remaining_seconds % 60;
                timerEl.textContent = (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
                const phaseText = st.phase === 'focus'
                    ? '专注中（本轮 ' + st.focus_minutes + ' 分钟）'
                    : '休息中（本轮 ' + st.break_minutes + ' 分钟）';
                phaseEl.textContent = phaseText + (st.running ? '' : ' (已暂停)');
            } catch (e) {
                timerEl.textContent = '--:--';
                phaseEl.textContent = '未连接';
            }
        }

        async function refresh() {
            try {
                schedule = await fetchSchedule();
                renderTasks();
            } catch (e) {
                dateEl.textContent = '加载失败';
                taskList.innerHTML = '<li class="empty">无法加载计划</li>';
            }
            updateStatus();
        }

        btnStart.addEventListener('click', startCurrentTask);
        btnComplete.addEventListener('click', completeCurrentTask);
        btnPostpone.addEventListener('click', postponeCurrentTask);
        refresh();
        setInterval(refresh, 30000);
        setInterval(updateStatus, 1000);
    </script>
</body>
</html>
"""


class _PomodoroHandler(BaseHTTPRequestHandler):
    """HTTP 处理器。"""

    def log_message(self, format, *args):
        """自定义日志。"""
        print(f"[HTTP] {self.address_string()} - {format % args}")

    def send_json(self, data, status=200):
        """返回 JSON。"""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def send_html(self, html):
        """返回 HTML。"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/":
            self.send_html(HTTP_CONTROL_PAGE)
        elif path == "/schedule":
            self.send_html(SCHEDULE_PAGE)
        elif path == "/schedule.json":
            try:
                self.send_json(get_today_schedule_for_api())
            except Exception as e:
                self.send_json({"error": str(e), "tasks": [], "current_task": None, "date": ""}, 500)
        elif path == "/status":
            app = app_ref()
            if app:
                self.send_json({
                    "phase": app._phase,
                    "remaining_seconds": app._remaining_seconds,
                    "running": app._running,
                    "focus_minutes": app._focus_minutes,
                    "break_minutes": app._break_minutes,
                })
            else:
                self.send_json({"error": "Pomodoro 未运行"}, 500)
        elif path == "/focus-options":
            self.send_json([15, 20, 25, 30, 45, 60, 90, 120])
        elif path == "/break-options":
            self.send_json([3, 5, 10, 15])
        else:
            self.send_json({"error": "Not Found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        app = app_ref()

        if not app:
            self.send_json({"error": "Pomodoro 未运行"}, 500)
            return

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode() if content_length > 0 else "{}"

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self.send_json({"error": "无效 JSON"}, 400)
            return

        def _sync_idle_focus_to_current_task():
            """
            当任务状态变化后，若计时器当前未运行且处于专注阶段，
            将显示中的专注时长同步为最新推荐任务时长，避免停留在上一任务时长。
            """
            try:
                schedule = get_today_schedule_for_api()
                cur = schedule.get("current_task") or {}
                if not cur or cur.get("done"):
                    return
                minutes = max(1, min(180, int(cur.get("minutes") or 25)))
            except Exception:
                return

            def _apply_runtime_focus():
                if getattr(app, "_running", False):
                    return
                if getattr(app, "_phase", "focus") != "focus":
                    return
                app._focus_minutes = minutes
                app._remaining_seconds = minutes * 60
                app._update_menu_title()

            app._run_on_main_thread_wait(_apply_runtime_focus)

        if path == "/start":
            ok, err = app._run_on_main_thread_wait(app.start)
            if not ok:
                self.send_json({"error": err, "action": "start"}, 500)
                return
            self.send_json({"status": "ok", "action": "start"})
        elif path == "/schedule/start-current":
            try:
                from schedule import log_task_event
                schedule = get_today_schedule_for_api()
                cur = schedule.get("current_task") or {}
                if not cur or cur.get("done"):
                    self.send_json({"error": "当前无可开始任务"}, 400)
                    return
                task_id = cur.get("task_id", "")
                label = cur.get("label", "")
                planned_start = cur.get("start", "")
                planned_end = cur.get("end", "")
                minutes = max(1, min(180, int(cur.get("minutes") or 25)))
            except Exception as e:
                self.send_json({"error": f"读取当前任务失败: {e}"}, 500)
                return

            def _start_current():
                log_task_event(
                    task_id,
                    "start",
                    label=label,
                    planned_start=planned_start,
                    planned_end=planned_end,
                    source="schedule_web_start",
                )
                app._active_schedule_task = cur
                app.set_focus(minutes)
                app.start()

            ok, err = app._run_on_main_thread_wait(_start_current)
            if not ok:
                self.send_json({"error": err, "action": "schedule-start-current"}, 500)
                return
            self.send_json({"status": "ok", "action": "schedule-start-current", "task_id": task_id, "minutes": minutes})
        elif path == "/schedule/complete-current":
            reason = (data.get("reason", "") or "").strip()
            try:
                from schedule import log_task_event
                schedule = get_today_schedule_for_api()
                cur = schedule.get("current_task") or {}
                if not cur or cur.get("done"):
                    self.send_json({"error": "当前无可完成任务"}, 400)
                    return
                task_id = cur.get("task_id", "")
                label = cur.get("label", "")
                planned_start = cur.get("start", "")
                planned_end = cur.get("end", "")
            except Exception as e:
                self.send_json({"error": f"读取当前任务失败: {e}"}, 500)
                return

            def _complete_current():
                log_task_event(
                    task_id,
                    "complete",
                    label=label,
                    planned_start=planned_start,
                    planned_end=planned_end,
                    reason=reason,
                    source="schedule_web_manual_complete",
                )
                active_task = getattr(app, "_active_schedule_task", None)
                if isinstance(active_task, dict) and active_task.get("task_id") == task_id:
                    app._suppress_reset_abandon_log = True
                    try:
                        app.reset()
                    finally:
                        app._suppress_reset_abandon_log = False

            ok, err = app._run_on_main_thread_wait(_complete_current)
            if not ok:
                self.send_json({"error": err, "action": "schedule-complete-current"}, 500)
                return
            _sync_idle_focus_to_current_task()
            self.send_json({"status": "ok", "action": "schedule-complete-current", "task_id": task_id})
        elif path == "/schedule/postpone-current":
            new_start = (data.get("new_start", "") or "").strip()
            reason = (data.get("reason", "") or "").strip()
            if not new_start:
                self.send_json({"error": "new_start 不能为空"}, 400)
                return
            if not reason:
                self.send_json({"error": "reason 不能为空"}, 400)
                return
            try:
                schedule = get_today_schedule_for_api()
                cur = schedule.get("current_task") or {}
                if not cur or cur.get("done"):
                    self.send_json({"error": "当前无可延后任务"}, 400)
                    return
                task_id = cur.get("task_id", "")
                from schedule import postpone_task
                ok_postpone = postpone_task(
                    task_id,
                    new_start=new_start,
                    reason=reason,
                    source="schedule_web_postpone",
                )
                if not ok_postpone:
                    self.send_json({"error": "延后失败，请检查时间格式 HH:MM"}, 400)
                    return
            except Exception as e:
                self.send_json({"error": f"延后失败: {e}"}, 500)
                return
            _sync_idle_focus_to_current_task()
            self.send_json({"status": "ok", "action": "schedule-postpone-current", "task_id": task_id, "new_start": new_start})
        elif path == "/schedule/overdue-reason":
            task_id = (data.get("task_id", "") or "").strip()
            reason = (data.get("reason", "") or "").strip()
            if not task_id:
                self.send_json({"error": "task_id 不能为空"}, 400)
                return
            try:
                schedule = get_today_schedule_for_api()
                tasks = schedule.get("tasks") or []
                t = next((x for x in tasks if (x.get("task_id") or "") == task_id), None)
                if not t or t.get("status") != "overdue":
                    self.send_json({"error": "该任务不是已过期状态或不存在"}, 400)
                    return
                from schedule import log_task_event
                def _log():
                    log_task_event(
                        task_id,
                        "overdue_reason",
                        label=t.get("label", ""),
                        planned_start=t.get("start", ""),
                        planned_end=t.get("end", ""),
                        reason=reason,
                        source="schedule_web_overdue_reason",
                    )
                ok, err = app._run_on_main_thread_wait(_log)
                if not ok:
                    self.send_json({"error": err or "记录失败"}, 500)
                    return
            except Exception as e:
                self.send_json({"error": f"记录过期原因失败: {e}"}, 500)
                return
            self.send_json({"status": "ok", "action": "schedule-overdue-reason", "task_id": task_id})
        elif path == "/pause":
            ok, err = app._run_on_main_thread_wait(app.pause)
            if not ok:
                self.send_json({"error": err, "action": "pause"}, 500)
                return
            self.send_json({"status": "ok", "action": "pause"})
        elif path == "/reset":
            ok, err = app._run_on_main_thread_wait(app.reset)
            if not ok:
                self.send_json({"error": err, "action": "reset"}, 500)
                return
            self.send_json({"status": "ok", "action": "reset"})
        elif path == "/set-focus":
            try:
                minutes = int(data.get("minutes", 25))
            except Exception:
                self.send_json({"error": "minutes 必须是整数"}, 400)
                return
            ok, err = app._run_on_main_thread_wait(lambda: app.set_focus(minutes))
            if not ok:
                self.send_json({"error": err, "action": "set-focus"}, 500)
                return
            self.send_json({"status": "ok", "action": "set-focus", "minutes": minutes})
        elif path == "/set-break":
            try:
                minutes = int(data.get("minutes", 5))
            except Exception:
                self.send_json({"error": "minutes 必须是整数"}, 400)
                return
            ok, err = app._run_on_main_thread_wait(lambda: app.set_break(minutes))
            if not ok:
                self.send_json({"error": err, "action": "set-break"}, 500)
                return
            self.send_json({"status": "ok", "action": "set-break", "minutes": minutes})
        else:
            self.send_json({"error": "Not Found"}, 404)


def _run_http_server(port):
    """在新线程里运行 HTTP 服务器。"""
    import threading

    server = HTTPServer(("0.0.0.0", port), _PomodoroHandler)
    print(f"[App] HTTP 控制服务器已启动: http://0.0.0.0:{port}")
    print(f"[App] 手机访问: http://<你的电脑IP>:{port}/")

    # 在后台线程运行
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    return server


def main():
    parser = argparse.ArgumentParser(description="Pomodoro 番茄钟")
    parser.add_argument("--http", type=int, default=None, help="启用 HTTP 控制服务器（指定端口号）")
    args = parser.parse_args()

    _acquire_single_instance()
    app = PomodoroApp(http_port=args.http)

    # 从 .app 启动时可选自动弹出“今日计划”窗口，避免用户误以为未启动
    if os.environ.get("POMODORO_OPEN_SCHEDULE_ON_START") == "1":
        try:
            from PyObjCTools import AppHelper
            from schedule_window import show_schedule_window
            AppHelper.callAfter(show_schedule_window)
            log_app_event("INIT", "启动后自动打开今日计划窗口")
        except Exception as e:
            log_exception("INIT", e, "启动后自动打开今日计划窗口失败")

    # 启动 HTTP 服务器
    if args.http:
        _run_http_server(args.http)

    app.run()


if __name__ == "__main__":
    main()
