#!/usr/bin/env python3
"""
今日计划 - 原生 macOS 窗口（与番茄钟一体）
使用 PyObjC：NSWindow + NSScrollView 内垂直堆叠 NSTextField（避免 NSTableView 在部分系统上崩溃）
"""

import objc
from datetime import datetime
from Cocoa import (
    NSWindow, NSWindowStyleMaskTitled, NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable, NSBackingStoreBuffered,
    NSColor, NSTextField, NSFont, NSView, NSMakeRect,
    NSButton, NSScrollView, NSTimer, NSObject, NSAlert, NSAlertFirstButtonReturn,
)
from logger import log_app_event, log_exception


def _get_app():
    """获取番茄钟 app 实例。用 __main__ 的 _app_instance，因以 python app.py 启动时实例在 __main__ 里。"""
    import sys
    main_mod = sys.modules.get("__main__")
    if main_mod is not None:
        app = getattr(main_mod, "_app_instance", None)
        if app is not None:
            return app
    try:
        from app import app_ref
        return app_ref()
    except Exception:
        return None


class TaskListContainerView(NSView):
    """任务列表容器：使用 flipped 坐标，便于从上到下排版。"""

    def isFlipped(self):
        return True


class ScheduleWindowController(NSObject):
    """今日计划窗口：原生列表 + 计时 + 开始按钮"""

    def init(self):
        self = objc.super(ScheduleWindowController, self).init()
        if self is None:
            return None
        self._schedule_win = None  # 不用 _window，避免与 Cocoa window 属性冲突
        self._tasks = []
        self._current_task = None
        self._resumable_tasks = []
        self._timer_label = None
        self._phase_label = None
        self._start_btn = None
        self._complete_btn = None
        self._resume_task_btn = None
        self._pause_btn = None
        self._postpone_btn = None
        self._more_btn = None
        self._recommend_hint_label = None
        self._last_action_label = None
        self._resume_hint_label = None
        self._postpone_feedback_text = ""
        self._postpone_feedback_until = None
        self._last_action = None
        self._task_list_container = None  # NSScrollView 的 documentView，用于放任务行
        self._date_label = None
        self._refresh_timer = None
        self._all_today_done = False
        self._show_tomorrow_preview_only = False  # 仅当今天<明日日期时为 True，到当天后为 False 即可操作
        self._tomorrow_plan_available = False
        self._tomorrow_date = ""
        self._tomorrow_tasks_preview = []
        return self

    def _build_window(self):
        """创建带标题栏的标准窗口"""
        if self._schedule_win is not None:
            return self._schedule_win  # 防止重复创建

        width, height = 420, 520
        frame = NSMakeRect(0, 0, width, height)
        style = (
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskMiniaturizable
        )
        self._schedule_win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, style, NSBackingStoreBuffered, False
        )
        self._schedule_win.setTitle_("今日计划")
        self._schedule_win.setBackgroundColor_(NSColor.windowBackgroundColor())
        # 不让窗口在关闭时释放，避免 PyObjC 持有过期对象导致的原生崩溃
        self._schedule_win.setReleasedWhenClosed_(False)
        # 使用窗口 delegate 拦截关闭行为：点击关闭只隐藏，不销毁
        self._schedule_win.setDelegate_(self)
        content = self._schedule_win.contentView()

        y = height - 24
        # 标题
        title = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 22, 200, 22))
        title.setStringValue_("今日计划")
        title.setFont_(NSFont.boldSystemFontOfSize_(18))
        title.setBordered_(False)
        title.setEditable_(False)
        title.setDrawsBackground_(False)
        content.addSubview_(title)

        # 日期
        self._date_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 44, 300, 18))
        self._date_label.setFont_(NSFont.systemFontOfSize_(13))
        self._date_label.setTextColor_(NSColor.secondaryLabelColor())
        self._date_label.setBordered_(False)
        self._date_label.setEditable_(False)
        self._date_label.setDrawsBackground_(False)
        content.addSubview_(self._date_label)

        y -= 70
        # 计时区
        self._timer_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 36, 120, 36))
        self._timer_label.setStringValue_("--:--")
        self._timer_label.setFont_(NSFont.monospacedDigitSystemFontOfSize_weight_(28, 0.3))
        self._timer_label.setBordered_(False)
        self._timer_label.setEditable_(False)
        self._timer_label.setDrawsBackground_(False)
        content.addSubview_(self._timer_label)

        self._phase_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 54, 280, 18))
        self._phase_label.setStringValue_("等待开始")
        self._phase_label.setFont_(NSFont.systemFontOfSize_(13))
        self._phase_label.setTextColor_(NSColor.secondaryLabelColor())
        self._phase_label.setBordered_(False)
        self._phase_label.setEditable_(False)
        self._phase_label.setDrawsBackground_(False)
        content.addSubview_(self._phase_label)

        self._start_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, y - 88, 150, 32))
        self._start_btn.setTitle_("开始当前任务")
        self._start_btn.setBezelStyle_(1)  # NSBezelStyleRounded = 1
        self._start_btn.setTarget_(self)
        self._start_btn.setAction_("startCurrentTask:")
        content.addSubview_(self._start_btn)

        self._complete_btn = NSButton.alloc().initWithFrame_(NSMakeRect(176, y - 88, 52, 32))
        self._complete_btn.setTitle_("已完成")
        self._complete_btn.setBezelStyle_(1)
        self._complete_btn.setTarget_(self)
        self._complete_btn.setAction_("markCurrentTaskDone:")
        content.addSubview_(self._complete_btn)

        self._pause_btn = NSButton.alloc().initWithFrame_(NSMakeRect(234, y - 88, 52, 32))
        self._pause_btn.setTitle_("暂停")
        self._pause_btn.setBezelStyle_(1)
        self._pause_btn.setTarget_(self)
        self._pause_btn.setAction_("pauseOrResumeTask:")
        content.addSubview_(self._pause_btn)

        self._postpone_btn = NSButton.alloc().initWithFrame_(NSMakeRect(292, y - 88, 52, 32))
        self._postpone_btn.setTitle_("延后")
        self._postpone_btn.setBezelStyle_(1)
        self._postpone_btn.setTarget_(self)
        self._postpone_btn.setAction_("postponeCurrentTask:")
        content.addSubview_(self._postpone_btn)

        self._more_btn = NSButton.alloc().initWithFrame_(NSMakeRect(350, y - 88, 52, 32))
        self._more_btn.setTitle_("更多")
        self._more_btn.setBezelStyle_(1)
        self._more_btn.setTarget_(self)
        self._more_btn.setAction_("showMoreActions:")
        content.addSubview_(self._more_btn)

        self._recommend_hint_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 112, width - 40, 18))
        self._recommend_hint_label.setFont_(NSFont.systemFontOfSize_(12))
        self._recommend_hint_label.setTextColor_(NSColor.secondaryLabelColor())
        self._recommend_hint_label.setBordered_(False)
        self._recommend_hint_label.setEditable_(False)
        self._recommend_hint_label.setDrawsBackground_(False)
        self._recommend_hint_label.setStringValue_("推荐原因：-")
        content.addSubview_(self._recommend_hint_label)

        self._last_action_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 136, width - 40, 18))
        self._last_action_label.setFont_(NSFont.systemFontOfSize_(12))
        self._last_action_label.setTextColor_(NSColor.tertiaryLabelColor())
        self._last_action_label.setBordered_(False)
        self._last_action_label.setEditable_(False)
        self._last_action_label.setDrawsBackground_(False)
        self._last_action_label.setStringValue_("上次动作：暂无")
        content.addSubview_(self._last_action_label)

        self._resume_hint_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, y - 160, width - 120, 18))
        self._resume_hint_label.setFont_(NSFont.systemFontOfSize_(12))
        self._resume_hint_label.setTextColor_(NSColor.secondaryLabelColor())
        self._resume_hint_label.setBordered_(False)
        self._resume_hint_label.setEditable_(False)
        self._resume_hint_label.setDrawsBackground_(False)
        self._resume_hint_label.setStringValue_("继续完成：当前无可恢复任务")
        content.addSubview_(self._resume_hint_label)

        self._resume_task_btn = NSButton.alloc().initWithFrame_(NSMakeRect(width - 94, y - 164, 74, 24))
        self._resume_task_btn.setTitle_("继续完成")
        self._resume_task_btn.setBezelStyle_(1)
        self._resume_task_btn.setTarget_(self)
        self._resume_task_btn.setAction_("startResumableTask:")
        self._resume_task_btn.setEnabled_(False)
        content.addSubview_(self._resume_task_btn)

        y -= 178
        self._add_ad_hoc_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, y - 32, 100, 24))
        self._add_ad_hoc_btn.setTitle_("＋ 添加临时任务")
        self._add_ad_hoc_btn.setBezelStyle_(1)
        self._add_ad_hoc_btn.setTarget_(self)
        self._add_ad_hoc_btn.setAction_("addAdHocTask:")
        content.addSubview_(self._add_ad_hoc_btn)
        y -= 36
        # 任务列表：NSScrollView + 容器 NSView（内为垂直堆叠的 NSTextField，不用 NSTableView 避免崩溃）
        scroll_rect = NSMakeRect(20, 20, width - 40, y - 20)
        scroll = NSScrollView.alloc().initWithFrame_(scroll_rect)
        scroll.setHasVerticalScroller_(True)
        scroll.setHasHorizontalScroller_(False)
        scroll.setAutohidesScrollers_(True)
        scroll.setBorderType_(1)
        scroll.setDrawsBackground_(True)
        doc_w = scroll_rect.size.width - 24
        container = TaskListContainerView.alloc().initWithFrame_(NSMakeRect(0, 0, doc_w, 400))
        container.setAutoresizesSubviews_(False)
        scroll.setDocumentView_(container)
        content.addSubview_(scroll)
        self._task_list_container = container

        return self._schedule_win

    def _rebuild_task_list_ui(self):
        """根据 self._tasks 重建任务行（NSTextField 堆叠）；今日全部完成时显示阻碍/明日预览"""
        if self._task_list_container is None:
            return
        for sub in list(self._task_list_container.subviews()):
            sub.removeFromSuperview()
        row_h = 28
        doc_w = self._task_list_container.frame().size.width
        y = 0
        if self._show_tomorrow_preview_only:
            # 仅当今天<明日日期时进入：不展示今日任务列表，禁止再操作
            if not self._tomorrow_plan_available:
                msg = "期待第二天的规划，稍后再展示"
                sub = NSTextField.alloc().initWithFrame_(NSMakeRect(0, y, doc_w, row_h * 2))
                sub.setStringValue_(msg)
                sub.setFont_(NSFont.systemFontOfSize_(14))
                sub.setTextColor_(NSColor.secondaryLabelColor())
                sub.setBordered_(False)
                sub.setEditable_(False)
                sub.setDrawsBackground_(False)
                sub.setAlignment_(1)  # NSCenterTextAlignment
                self._task_list_container.addSubview_(sub)
                y += row_h * 2
            else:
                try:
                    from datetime import datetime
                    dt = datetime.strptime(self._tomorrow_date, "%Y-%m-%d")
                    day_str = dt.strftime("%Y年%m月%d日")
                except Exception:
                    day_str = self._tomorrow_date or "明日"
                msg = f"明日规划已就绪（{day_str}），明天再执行"
                sub = NSTextField.alloc().initWithFrame_(NSMakeRect(0, y, doc_w, row_h))
                sub.setStringValue_(msg)
                sub.setFont_(NSFont.systemFontOfSize_(13))
                sub.setTextColor_(NSColor.secondaryLabelColor())
                sub.setBordered_(False)
                sub.setEditable_(False)
                sub.setDrawsBackground_(False)
                self._task_list_container.addSubview_(sub)
                y += row_h
                for t in (self._tomorrow_tasks_preview or [])[:10]:
                    time_str = (t.get("start") or "") + ((" - " + t.get("end")) if t.get("end") else "")
                    label_str = (t.get("label") or "").strip() or "未命名"
                    line = NSTextField.alloc().initWithFrame_(NSMakeRect(0, y, doc_w, row_h - 4))
                    line.setStringValue_(f"  {time_str}  {label_str}")
                    line.setFont_(NSFont.systemFontOfSize_(12))
                    line.setTextColor_(NSColor.tertiaryLabelColor())
                    line.setBordered_(False)
                    line.setEditable_(False)
                    line.setDrawsBackground_(False)
                    self._task_list_container.addSubview_(line)
                    y += row_h - 4
            self._task_list_container.setFrame_(NSMakeRect(0, 0, doc_w, max(y, 1)))
            return
        btn_w = 44
        for idx, t in enumerate(self._tasks or []):
            status = t.get("status", "")
            time_str = ""
            if t.get("start"):
                time_str = (t.get("start") or "") + ((" - " + t.get("end")) if t.get("end") else "")
            if t.get("done"):
                prefix = "【已完成】"
            elif status == "active":
                prefix = "【进行中】"
            elif status == "recommended_now":
                prefix = "【当前建议】"
            elif status == "overdue":
                prefix = "【已过期】"
            elif status == "abandoned":
                prefix = "【已中断】"
            else:
                prefix = "【待开始】"
            label_str = prefix + (t.get("label") or "")
            row = NSView.alloc().initWithFrame_(NSMakeRect(0, y, doc_w, row_h))
            time_tf = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 2, 92, row_h - 4))
            time_tf.setStringValue_(time_str)
            time_tf.setFont_(NSFont.systemFontOfSize_(13))
            time_tf.setTextColor_(NSColor.secondaryLabelColor())
            time_tf.setBordered_(False)
            time_tf.setEditable_(False)
            time_tf.setDrawsBackground_(False)
            row.addSubview_(time_tf)
            label_width = (doc_w - 96 - btn_w) if status == "overdue" else (doc_w - 96)
            label_tf = NSTextField.alloc().initWithFrame_(NSMakeRect(96, 2, label_width, row_h - 4))
            label_tf.setStringValue_(label_str)
            label_tf.setFont_(NSFont.systemFontOfSize_(13))
            label_tf.setBordered_(False)
            label_tf.setEditable_(False)
            label_tf.setDrawsBackground_(False)
            if t.get("done"):
                label_tf.setTextColor_(NSColor.secondaryLabelColor())
            elif status == "overdue":
                label_tf.setTextColor_(NSColor.systemRedColor())
            elif status == "recommended_now":
                label_tf.setTextColor_(NSColor.systemBlueColor())
            row.addSubview_(label_tf)
            if status == "overdue":
                reason_btn = NSButton.alloc().initWithFrame_(NSMakeRect(doc_w - btn_w, 2, btn_w, row_h - 4))
                reason_btn.setTitle_("原因")
                reason_btn.setBezelStyle_(1)
                reason_btn.setTag_(idx)
                reason_btn.setTarget_(self)
                reason_btn.setAction_("recordOverdueReason:")
                row.addSubview_(reason_btn)
            self._task_list_container.addSubview_(row)
            y += row_h
        self._task_list_container.setFrame_(NSMakeRect(0, 0, doc_w, max(y, 1)))

    def _load_schedule(self):
        try:
            from schedule import get_today_schedule_for_api
            data = get_today_schedule_for_api()
            self._tasks = data.get("tasks") or []
            self._current_task = data.get("current_task")
            self._resumable_tasks = data.get("resumable_tasks") or []
            self._last_action = data.get("last_action")
            self._all_today_done = bool(data.get("all_today_done"))
            self._show_tomorrow_preview_only = bool(data.get("show_tomorrow_preview_only"))
            self._tomorrow_plan_available = bool(data.get("tomorrow_plan_available"))
            self._tomorrow_date = (data.get("tomorrow_date") or "").strip()
            self._tomorrow_tasks_preview = data.get("tomorrow_tasks_preview") or []
            date_str = data.get("date") or ""
            if date_str:
                try:
                    from datetime import datetime
                    dt = datetime.strptime(date_str, "%Y-%m-%d")
                    self._date_label.setStringValue_(dt.strftime("%Y年%m月%d日"))
                except Exception:
                    self._date_label.setStringValue_(date_str)
            else:
                self._date_label.setStringValue_("")
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "加载时间表")
            self._tasks = []
            self._current_task = None
            self._resumable_tasks = []
            self._last_action = None
            self._all_today_done = False
            self._show_tomorrow_preview_only = False
            self._tomorrow_plan_available = False
            self._tomorrow_date = ""
            self._tomorrow_tasks_preview = []
            self._date_label.setStringValue_("加载失败")

    def _sync_idle_timer_with_current_task(self):
        """
        桌面端兜底：未运行且处于专注阶段时，将计时器时长对齐当前推荐任务。
        仅在没有活动任务（避免覆盖“暂停后继续”场景）时执行。
        """
        app = _get_app()
        cur = self._current_task
        if not app or not isinstance(cur, dict) or cur.get("done"):
            return
        if bool(getattr(app, "_running", False)):
            return
        if getattr(app, "_phase", "focus") != "focus":
            return
        active_task = getattr(app, "_active_schedule_task", None)
        if (
            isinstance(active_task, dict)
            and active_task.get("task_id")
            and active_task.get("task_id") == cur.get("task_id")
        ):
            # 当前任务只是暂停待继续，不覆盖该任务的计时进度。
            return
        try:
            minutes = max(1, min(180, int(cur.get("minutes") or 25)))
        except Exception:
            minutes = 25
        target_seconds = minutes * 60
        if int(getattr(app, "_focus_minutes", 25)) == minutes and int(getattr(app, "_remaining_seconds", 0)) == target_seconds:
            return
        app._focus_minutes = minutes
        app._remaining_seconds = target_seconds
        try:
            app._update_menu_title()
        except Exception:
            pass

    def _update_timer_display(self):
        app = _get_app()
        if getattr(self, "_add_ad_hoc_btn", None) is not None:
            self._add_ad_hoc_btn.setEnabled_(not self._show_tomorrow_preview_only)
        self._sync_idle_timer_with_current_task()
        if app:
            m, s = divmod(max(0, app._remaining_seconds), 60)
            self._timer_label.setStringValue_(f"{m:02d}:{s:02d}")
            phase = "专注中" if app._phase == "focus" else "休息中"
            if not app._running:
                phase += " (已暂停)"
            self._phase_label.setStringValue_(phase)
        else:
            self._timer_label.setStringValue_("--:--")
            self._phase_label.setStringValue_("未连接")

        cur = self._current_task
        resumable = (self._resumable_tasks or [None])[0]
        if cur and not cur.get("done"):
            tag = cur.get("status", "")
            reason = cur.get("recommendation_reason", "")
            if tag == "overdue":
                hint = "（已过计划时段）"
            elif tag == "recommended_now":
                hint = f"（当前建议：{reason}）" if reason else "（当前建议）"
            elif tag == "active":
                hint = "（进行中）"
            else:
                hint = ""
            is_running = bool(getattr(app, "_running", False)) if app else False
            active_task = getattr(app, "_active_schedule_task", None) if app else None
            is_current_active = bool(
                is_running and isinstance(active_task, dict) and active_task.get("task_id") == cur.get("task_id")
            )
            if is_current_active:
                self._start_btn.setTitle_(f"进行中：{cur.get('label', '')}")
                self._pause_btn.setTitle_("暂停")
                self._start_btn.setEnabled_(False)
                try:
                    self._start_btn.setContentTintColor_(NSColor.systemGreenColor())
                except Exception:
                    pass
            else:
                last_action = self._last_action or {}
                handoff_types = ("complete", "postpone", "abandon")
                is_handoff = bool(
                    isinstance(last_action, dict)
                    and (last_action.get("event_type") in handoff_types)
                    and last_action.get("task_id")
                    and last_action.get("task_id") != cur.get("task_id")
                )
                start_prefix = "开始下一项：" if is_handoff else "开始："
                self._start_btn.setTitle_(f"{start_prefix}{cur.get('label', '')}（{cur.get('minutes', 25)} 分钟）{hint}")
                # 已暂停且有活动任务时，显示继续
                has_active_task = isinstance(active_task, dict) and active_task.get("task_id")
                if has_active_task and not is_running:
                    self._pause_btn.setTitle_("继续")
                else:
                    self._pause_btn.setTitle_("暂停")
                self._start_btn.setEnabled_(True)
                try:
                    if tag == "overdue":
                        self._start_btn.setContentTintColor_(NSColor.systemRedColor())
                    elif tag == "recommended_now":
                        self._start_btn.setContentTintColor_(NSColor.systemBlueColor())
                    else:
                        self._start_btn.setContentTintColor_(NSColor.controlAccentColor())
                except Exception:
                    pass
            self._pause_btn.setEnabled_(True)
            if self._complete_btn is not None:
                self._complete_btn.setEnabled_(True)
            if self._postpone_btn is not None:
                self._postpone_btn.setEnabled_(True)
            if self._more_btn is not None:
                self._more_btn.setEnabled_(True)
            if self._recommend_hint_label is not None:
                now_dt = datetime.now()
                if (
                    self._postpone_feedback_until is not None
                    and now_dt <= self._postpone_feedback_until
                    and self._postpone_feedback_text
                ):
                    self._recommend_hint_label.setStringValue_(self._postpone_feedback_text)
                else:
                    self._postpone_feedback_until = None
                    self._postpone_feedback_text = ""
                    self._recommend_hint_label.setStringValue_(f"推荐原因：{reason or '按规则综合推荐'}")
            if self._last_action_label is not None:
                last_action = self._last_action or {}
                text = (last_action.get("text", "") or "").strip()
                ts = (last_action.get("event_time", "") or "").replace("T", " ")
                hm = ts[11:16] if len(ts) >= 16 else ""
                if text:
                    prefix = f"{hm} " if hm else ""
                    self._last_action_label.setStringValue_(f"上次动作：{prefix}{text}")
                else:
                    self._last_action_label.setStringValue_("上次动作：暂无")
        else:
            self._start_btn.setTitle_("开始当前任务")
            self._start_btn.setEnabled_(False)
            try:
                self._start_btn.setContentTintColor_(NSColor.controlAccentColor())
            except Exception:
                pass
            self._pause_btn.setTitle_("暂停")
            self._pause_btn.setEnabled_(False)
            if self._complete_btn is not None:
                self._complete_btn.setEnabled_(False)
            if self._postpone_btn is not None:
                self._postpone_btn.setEnabled_(False)
            if self._more_btn is not None:
                self._more_btn.setEnabled_(False)
            if self._recommend_hint_label is not None:
                now_dt = datetime.now()
                if (
                    self._postpone_feedback_until is not None
                    and now_dt <= self._postpone_feedback_until
                    and self._postpone_feedback_text
                ):
                    self._recommend_hint_label.setStringValue_(self._postpone_feedback_text)
                elif self._show_tomorrow_preview_only:
                    if self._tomorrow_plan_available:
                        self._recommend_hint_label.setStringValue_("今日已全部完成，明日规划已就绪，明天再执行")
                    else:
                        self._recommend_hint_label.setStringValue_("今日已全部完成，期待明日规划，稍后再展示")
                else:
                    self._postpone_feedback_until = None
                    self._postpone_feedback_text = ""
                    self._recommend_hint_label.setStringValue_("推荐原因：当前暂无待执行任务")
            if self._last_action_label is not None:
                last_action = self._last_action or {}
                text = (last_action.get("text", "") or "").strip()
                ts = (last_action.get("event_time", "") or "").replace("T", " ")
                hm = ts[11:16] if len(ts) >= 16 else ""
                if text:
                    prefix = f"{hm} " if hm else ""
                    self._last_action_label.setStringValue_(f"上次动作：{prefix}{text}")
                else:
                    self._last_action_label.setStringValue_("上次动作：暂无")

        if self._resume_hint_label is not None and self._resume_task_btn is not None:
            if self._show_tomorrow_preview_only:
                self._resume_hint_label.setStringValue_("今日已全部完成，明日再执行")
                self._resume_task_btn.setTitle_("继续完成")
                self._resume_task_btn.setEnabled_(False)
            elif resumable:
                resume_label = resumable.get("label", "")
                self._resume_hint_label.setStringValue_(
                    f"继续完成：{resume_label}（已投入 {resumable.get('actual_minutes', 0)} 分钟）"
                )
                is_resume_active = bool(
                    app
                    and getattr(app, "_running", False)
                    and isinstance(getattr(app, "_active_schedule_task", None), dict)
                    and getattr(app, "_active_schedule_task", {}).get("task_id") == resumable.get("task_id")
                )
                if is_resume_active:
                    self._resume_task_btn.setTitle_("继续中")
                    self._resume_task_btn.setEnabled_(False)
                else:
                    self._resume_task_btn.setTitle_("继续完成")
                    self._resume_task_btn.setEnabled_(True)
            else:
                self._resume_hint_label.setStringValue_("继续完成：当前无可恢复任务")
                self._resume_task_btn.setTitle_("继续完成")
                self._resume_task_btn.setEnabled_(False)

    def _start_task(self, task: dict, *, source: str):
        app = _get_app()
        if not app or not isinstance(task, dict):
            return
        from schedule import log_task_event

        minutes = max(1, min(180, int(task.get("minutes") or 25)))
        log_task_event(
            task.get("task_id", ""),
            "start",
            label=task.get("label", ""),
            planned_start=task.get("start", ""),
            planned_end=task.get("end", ""),
            source=source,
        )
        # 供阶段结束时落 complete 事件
        app._active_schedule_task = task
        app.set_focus(minutes)
        app.start()
        self._load_schedule()
        self._rebuild_task_list_ui()
        self._update_timer_display()

    def startCurrentTask_(self, sender):
        cur = self._current_task
        if not cur or cur.get("done"):
            return
        try:
            self._start_task(cur, source="schedule_window")
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "开始任务")

    def startResumableTask_(self, sender):
        resumable = (self._resumable_tasks or [None])[0]
        if not resumable:
            return
        try:
            self._start_task(resumable, source="schedule_window_resume_abandoned")
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "继续完成任务")

    def pauseOrResumeTask_(self, sender):
        app = _get_app()
        if not app:
            return
        try:
            from schedule import log_task_event
            active_task = getattr(app, "_active_schedule_task", None)
            if app._running:
                app.pause()
            elif isinstance(active_task, dict) and active_task.get("task_id"):
                log_task_event(
                    active_task.get("task_id", ""),
                    "resume",
                    label=active_task.get("label", ""),
                    planned_start=active_task.get("start", ""),
                    planned_end=active_task.get("end", ""),
                    source="schedule_window_resume",
                )
                app.start()
            self._load_schedule()
            self._rebuild_task_list_ui()
            self._update_timer_display()
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "暂停/继续任务")

    def _ask_skip_reason(self) -> tuple[bool, str]:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("确认跳过该任务？")
        alert.setInformativeText_("可填写跳过原因（用于后续分析）")
        alert.addButtonWithTitle_("确认跳过")
        alert.addButtonWithTitle_("取消")
        reason_input = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 260, 24))
        reason_input.setPlaceholderString_("例如：临时会议 / 身体不适 / 优先级调整")
        alert.setAccessoryView_(reason_input)
        resp = alert.runModal()
        if resp == NSAlertFirstButtonReturn:
            return True, (reason_input.stringValue() or "").strip()
        return False, ""

    def _ask_complete_reason(self) -> tuple[bool, str]:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("标记该任务为已完成？")
        alert.setInformativeText_("可选填写完成说明（用于后续分析）")
        alert.addButtonWithTitle_("确认完成")
        alert.addButtonWithTitle_("取消")
        reason_input = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 260, 24))
        reason_input.setPlaceholderString_("例如：线下已完成 / 已在手机端完成")
        alert.setAccessoryView_(reason_input)
        resp = alert.runModal()
        if resp == NSAlertFirstButtonReturn:
            return True, (reason_input.stringValue() or "").strip()
        return False, ""

    def _ask_overdue_reason(self, task_label: str) -> tuple[bool, str]:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("填写该任务的过期原因")
        alert.setInformativeText_(f"任务：{task_label or '未命名'}\n原因将记录到当日事件日志，便于后续分析。")
        alert.addButtonWithTitle_("保存")
        alert.addButtonWithTitle_("取消")
        reason_input = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 260, 24))
        reason_input.setPlaceholderString_("例如：临时会议 / 优先级调整 / 身体不适")
        alert.setAccessoryView_(reason_input)
        resp = alert.runModal()
        if resp == NSAlertFirstButtonReturn:
            return True, (reason_input.stringValue() or "").strip()
        return False, ""

    def _ask_ad_hoc_task(self) -> tuple[bool, str, str, int]:
        """添加临时任务：任务名称、开始时间（可选）、时长。"""
        from datetime import datetime
        from schedule_loader import _now_beijing
        now = _now_beijing()
        default_start = now.strftime("%H:%M")
        alert = NSAlert.alloc().init()
        alert.setMessageText_("添加临时任务（计划外事项）")
        alert.setInformativeText_("可记录当前正在做或即将做的计划外事项，与今日计划一起展示并可开始/完成。")
        alert.addButtonWithTitle_("添加")
        alert.addButtonWithTitle_("取消")
        container = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 280, 80))
        label_tf = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 52, 280, 24))
        label_tf.setPlaceholderString_("任务名称（必填）")
        label_tf.setStringValue_("")
        container.addSubview_(label_tf)
        start_tf = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 28, 80, 24))
        start_tf.setPlaceholderString_("HH:MM 可选")
        start_tf.setStringValue_(default_start)
        container.addSubview_(start_tf)
        min_tf = NSTextField.alloc().initWithFrame_(NSMakeRect(100, 28, 60, 24))
        min_tf.setPlaceholderString_("分钟")
        min_tf.setStringValue_("25")
        container.addSubview_(min_tf)
        container.addSubview_(NSTextField.alloc().initWithFrame_(NSMakeRect(168, 30, 120, 18)))  # 占位
        mins_label = NSTextField.alloc().initWithFrame_(NSMakeRect(168, 30, 120, 18))
        mins_label.setStringValue_("分钟")
        mins_label.setBordered_(False)
        mins_label.setEditable_(False)
        mins_label.setDrawsBackground_(False)
        container.addSubview_(mins_label)
        alert.setAccessoryView_(container)
        resp = alert.runModal()
        if resp != NSAlertFirstButtonReturn:
            return False, "", "", 25
        label = (label_tf.stringValue() or "").strip()
        if not label:
            return False, "", "", 25
        start = (start_tf.stringValue() or "").strip()
        try:
            minutes = max(1, min(180, int(min_tf.stringValue() or "25")))
        except Exception:
            minutes = 25
        return True, label, start, minutes

    def addAdHocTask_(self, sender):
        """添加临时任务（计划外事项）。"""
        if self._show_tomorrow_preview_only:
            return
        try:
            ok, label, start, minutes = self._ask_ad_hoc_task()
            if not ok:
                return
            from schedule import save_ad_hoc_task
            from schedule_loader import _now_beijing
            date_str = _now_beijing().strftime("%Y-%m-%d")
            if start and len(start) >= 4 and ":" in start:
                parts = start.strip().split(":", 1)
                h, m = parts[0].strip(), (parts[1] if len(parts) > 1 else "0").strip()
                if h.isdigit() and m.isdigit():
                    start = f"{int(h):02d}:{int(m):02d}"
                else:
                    start = ""
            if start:
                from datetime import timedelta
                try:
                    from datetime import datetime
                    dt = datetime.strptime(f"{date_str} {start}", "%Y-%m-%d %H:%M")
                    end_dt = dt + timedelta(minutes=minutes)
                    end = end_dt.strftime("%H:%M")
                except Exception:
                    end = ""
            else:
                end = ""
            save_ad_hoc_task(date_str=date_str, label=label, start=start, end=end, minutes=minutes)
            self._load_schedule()
            self._rebuild_task_list_ui()
            self._update_timer_display()
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "添加临时任务")

    def _ask_postpone_info(self, default_time: str) -> tuple[bool, str, str]:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("延后该任务")
        alert.setInformativeText_("请输入新的开始时间与原因（便于后续分析）")
        alert.addButtonWithTitle_("确认延后")
        alert.addButtonWithTitle_("取消")

        container = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 280, 56))
        time_input = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 30, 120, 24))
        time_input.setPlaceholderString_("HH:MM")
        time_input.setStringValue_(default_time or "")
        container.addSubview_(time_input)

        reason_input = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 280, 24))
        reason_input.setPlaceholderString_("例如：先吃饭，下午再跑步")
        container.addSubview_(reason_input)

        alert.setAccessoryView_(container)
        resp = alert.runModal()
        if resp != NSAlertFirstButtonReturn:
            return False, "", ""
        return True, (time_input.stringValue() or "").strip(), (reason_input.stringValue() or "").strip()

    def postponeCurrentTask_(self, sender):
        cur = self._current_task
        if not cur or cur.get("done"):
            return
        try:
            ok, new_start, reason = self._ask_postpone_info(cur.get("start", ""))
            if not ok:
                return
            if len(new_start) != 5 or new_start[2] != ":":
                return
            hh, mm = new_start.split(":", 1)
            if not (hh.isdigit() and mm.isdigit()):
                return
            h = int(hh)
            m = int(mm)
            if h < 0 or h > 23 or m < 0 or m > 59:
                return
            if not reason:
                return
            from schedule import postpone_task

            postpone_task(
                cur.get("task_id", ""),
                new_start=f"{h:02d}:{m:02d}",
                reason=reason,
                source="schedule_window_postpone",
            )
            self._postpone_feedback_text = f"已延后到 {h:02d}:{m:02d}（原因已记录）"
            self._postpone_feedback_until = datetime.now().replace(microsecond=0)
            try:
                from datetime import timedelta
                self._postpone_feedback_until = self._postpone_feedback_until + timedelta(seconds=8)
            except Exception:
                self._postpone_feedback_until = None
            self._load_schedule()
            self._rebuild_task_list_ui()
            self._update_timer_display()
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "延后任务")

    def markCurrentTaskDone_(self, sender):
        cur = self._current_task
        if not cur or cur.get("done"):
            return
        app = _get_app()
        if not app:
            return
        try:
            ok, reason = self._ask_complete_reason()
            if not ok:
                return
            from schedule import log_task_event
            log_task_event(
                cur.get("task_id", ""),
                "complete",
                label=cur.get("label", ""),
                planned_start=cur.get("start", ""),
                planned_end=cur.get("end", ""),
                reason=reason,
                source="schedule_window_manual_complete",
            )
            active_task = getattr(app, "_active_schedule_task", None)
            if isinstance(active_task, dict) and active_task.get("task_id") == cur.get("task_id"):
                app._suppress_reset_abandon_log = True
                try:
                    app.reset()
                finally:
                    app._suppress_reset_abandon_log = False
            self._load_schedule()
            self._rebuild_task_list_ui()
            self._update_timer_display()
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "手动完成任务")

    def _skip_task(self, cur: dict, app) -> None:
        ok, reason = self._ask_skip_reason()
        if not ok:
            return
        from schedule import log_task_event
        log_task_event(
            cur.get("task_id", ""),
            "abandon",
            label=cur.get("label", ""),
            planned_start=cur.get("start", ""),
            planned_end=cur.get("end", ""),
            reason=reason,
            source="schedule_window_skip",
        )
        active_task = getattr(app, "_active_schedule_task", None)
        if isinstance(active_task, dict) and active_task.get("task_id") == cur.get("task_id"):
            app._suppress_reset_abandon_log = True
            try:
                app.reset()
            finally:
                app._suppress_reset_abandon_log = False
        self._load_schedule()
        self._rebuild_task_list_ui()
        self._update_timer_display()

    def recordOverdueReason_(self, sender):
        """已过期任务行点击「原因」后填写并记录过期原因。"""
        try:
            idx = sender.tag()
            tasks = self._tasks or []
            if idx < 0 or idx >= len(tasks):
                return
            t = tasks[idx]
            if t.get("status") != "overdue":
                return
            ok, reason = self._ask_overdue_reason(t.get("label", ""))
            if not ok:
                return
            from schedule import log_task_event
            log_task_event(
                t.get("task_id", ""),
                "overdue_reason",
                label=t.get("label", ""),
                planned_start=t.get("start", ""),
                planned_end=t.get("end", ""),
                reason=reason,
                source="schedule_window_overdue_reason",
            )
            self._load_schedule()
            self._rebuild_task_list_ui()
            self._update_timer_display()
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "填写过期原因")

    def showMoreActions_(self, sender):
        cur = self._current_task
        if not cur or cur.get("done"):
            return
        app = _get_app()
        if not app:
            return
        try:
            alert = NSAlert.alloc().init()
            alert.setMessageText_("更多操作")
            alert.setInformativeText_(f"当前任务：{cur.get('label', '')}")
            alert.addButtonWithTitle_("跳过任务")
            alert.addButtonWithTitle_("取消")
            resp = alert.runModal()
            if resp == NSAlertFirstButtonReturn:
                self._skip_task(cur, app)
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "更多操作")

    def skipCurrentTask_(self, sender):
        cur = self._current_task
        if not cur or cur.get("done"):
            return
        app = _get_app()
        if not app:
            return
        try:
            self._skip_task(cur, app)
        except Exception as e:
            log_exception("SCHEDULE_WINDOW", e, "跳过任务")

    def refreshLoop_(self, timer):
        """定时刷新：计时显示（NSTimer 回调）"""
        if not self._schedule_win or not self._schedule_win.isVisible():
            return
        # 同步执行状态，避免按钮文案停留在旧状态
        self._load_schedule()
        self._rebuild_task_list_ui()
        self._update_timer_display()

    def show(self):
        """显示窗口（创建一次，之后复用）"""
        app = _get_app()
        if app is not None:
            try:
                app._schedule_window_visible = True
            except Exception:
                pass
        if self._schedule_win is None:
            self._build_window()
            if self._schedule_win is None:
                return

        self._load_schedule()
        self._rebuild_task_list_ui()
        self._update_timer_display()
        self._schedule_win.makeKeyAndOrderFront_(None)

        if self._refresh_timer is None or not self._refresh_timer.isValid():
            self._refresh_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0, self, "refreshLoop:", None, True
            )
        log_app_event("SCHEDULE_WINDOW", "今日计划窗口已显示")

    def windowShouldClose_(self, sender):
        """拦截关闭按钮：隐藏窗口而不是销毁，避免释放后复用导致崩溃。"""
        log_app_event("SCHEDULE_WINDOW", "收到关闭请求，改为隐藏窗口")
        app = _get_app()
        if app is not None:
            try:
                app._schedule_window_visible = False
                app._schedule_window_last_closed_at = datetime.now()
            except Exception:
                pass
        if self._refresh_timer and self._refresh_timer.isValid():
            self._refresh_timer.invalidate()
            self._refresh_timer = None
        try:
            sender.orderOut_(None)
        except Exception:
            pass
        log_app_event("SCHEDULE_WINDOW", "窗口已隐藏（未销毁）")
        return False


# 单例，供 app 调用
_schedule_window_controller = None


def get_schedule_window():
    global _schedule_window_controller
    if _schedule_window_controller is None:
        _schedule_window_controller = ScheduleWindowController.alloc().init()
        # 不在这里调用 _build_window()，让 show() 来创建窗口
        # 这样确保窗口在主线程创建
    return _schedule_window_controller


def show_schedule_window():
    """从 app 主线程调用：显示今日计划原生窗口"""
    import traceback
    try:
        log_app_event("SCHEDULE_WINDOW", "show_schedule_window() 被调用")
        ctrl = get_schedule_window()
        if ctrl is None:
            log_app_event("SCHEDULE_WINDOW", "get_schedule_window() 返回 None")
            return
        log_app_event("SCHEDULE_WINDOW", f"controller: {ctrl}, _schedule_win: {ctrl._schedule_win}")
        ctrl.show()
        log_app_event("SCHEDULE_WINDOW", "ctrl.show() 完成")
    except Exception as e:
        log_exception("SCHEDULE_WINDOW", e, "show_schedule_window")
        traceback.print_exc()
