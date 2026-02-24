#!/usr/bin/env python3
"""
全屏休息遮罩窗口 - Phase 1
使用 PyObjC 创建覆盖全屏的休息提醒窗口
"""

import threading
import time

from logger import log_app_event, log_exception, log_state_change

from Cocoa import (
    NSApplication, NSWindow, NSWindowStyleMaskBorderless,
    NSBackingStoreBuffered, NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorStationary, NSWindowCollectionBehaviorFullScreenNone,
    NSWindowCollectionBehaviorIgnoresCycle,
    NSScreen, NSColor, NSTextField, NSFont,
    NSView, NSMakeRect, NSAttributedString, NSMutableParagraphStyle,
    NSCenterTextAlignment, NSForegroundColorAttributeName,
    NSFontAttributeName, NSParagraphStyleAttributeName,
    NSButton, NSRoundedBezelStyle, NSModalResponseCancel,
    NSApplicationActivationPolicyRegular, NSApp,
    NSTimer, NSObject, NSViewController
)

# NSWindow 层级常量 (定义在 CoreGraphics/CGWindowLevel.h)
NSWindowLevelNormal = 0
NSWindowLevelFloating = 3
NSWindowLevelTornOffMenu = 3
NSWindowLevelModalPanel = 8
NSWindowLevelMainMenu = 20
NSWindowLevelStatusBar = 21
NSWindowLevelPopUpMenu = 101
NSWindowLevelScreenSaver = 1000
from PyObjCTools import AppHelper
import objc


class BreakOverlayWindow(NSObject):
    """单显示器全屏休息窗口"""
    
    def initWithScreen_duration_callback_(self, screen, duration, callback):
        self = objc.super(BreakOverlayWindow, self).init()
        if self is None:
            log_app_event("OVERLAY_WINDOW", "NSObject init 返回 None", level='error')
            return None
        
        self.screen = screen
        self.duration = duration
        self.remaining = duration
        self.on_close = callback
        self._close_called = False  # 防止重复关闭
        self.window = None
        self.timer_label = None
        self.message_label = None
        self.timer_obj = None
        self.close_button = None
        self._window_id = id(self)  # 用于日志识别
        
        try:
            self._create_window()
            log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 创建成功")
        except Exception as e:
            log_exception("OVERLAY_WINDOW", e, "创建窗口")
            return None
        
        return self
    
    def _create_window(self):
        """创建全屏无边框窗口"""
        frame = self.screen.frame()
        
        # 创建窗口
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame,
            NSWindowStyleMaskBorderless,  # 无边框
            NSBackingStoreBuffered,
            False
        )
        
        # 设置窗口层级 - 使用 ScreenSaver 级别覆盖 Dock 和菜单栏
        self.window.setLevel_(NSWindowLevelScreenSaver)
        
        # 设置窗口行为
        self.window.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces |
            NSWindowCollectionBehaviorStationary |
            NSWindowCollectionBehaviorIgnoresCycle
        )
        
        # 设置背景色 - 深色半透明
        self.window.setBackgroundColor_(
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.1, 0.1, 0.15, 0.95)
        )
        
        # 创建内容视图
        content_view = self.window.contentView()
        self._setup_ui(content_view, frame)
        
        # 接受鼠标事件
        self.window.setAcceptsMouseMovedEvents_(True)
        self.window.setIgnoresMouseEvents_(False)
    
    def _setup_ui(self, content_view, frame):
        """设置 UI 元素"""
        width = frame.size.width
        height = frame.size.height
        center_x = width / 2
        center_y = height / 2
        
        # 大标题 - "休息时间"
        title_label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(center_x - 200, center_y + 100, 400, 60)
        )
        title_label.setStringValue_("休息时间")
        title_label.setFont_(NSFont.systemFontOfSize_(48))
        title_label.setTextColor_(NSColor.whiteColor())
        title_label.setBackgroundColor_(NSColor.clearColor())
        title_label.setBordered_(False)
        title_label.setEditable_(False)
        title_label.setSelectable_(False)
        title_label.setAlignment_(NSCenterTextAlignment)
        content_view.addSubview_(title_label)
        
        # 倒计时显示
        self.timer_label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(center_x - 250, center_y - 30, 500, 100)
        )
        self.timer_label.setStringValue_(self._format_time(self.remaining))
        self.timer_label.setFont_(NSFont.monospacedDigitSystemFontOfSize_weight_(72, 0.3))
        self.timer_label.setTextColor_(NSColor.whiteColor())
        self.timer_label.setBackgroundColor_(NSColor.clearColor())
        self.timer_label.setBordered_(False)
        self.timer_label.setEditable_(False)
        self.timer_label.setSelectable_(False)
        self.timer_label.setAlignment_(NSCenterTextAlignment)
        content_view.addSubview_(self.timer_label)
        
        # 提示文字
        self.message_label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(center_x - 200, center_y - 120, 400, 40)
        )
        self.message_label.setStringValue_("让眼睛和大脑休息一下")
        self.message_label.setFont_(NSFont.systemFontOfSize_(18))
        self.message_label.setTextColor_(NSColor.colorWithCalibratedRed_green_blue_alpha_(
            0.7, 0.7, 0.75, 1.0
        ))
        self.message_label.setBackgroundColor_(NSColor.clearColor())
        self.message_label.setBordered_(False)
        self.message_label.setEditable_(False)
        self.message_label.setSelectable_(False)
        self.message_label.setAlignment_(NSCenterTextAlignment)
        content_view.addSubview_(self.message_label)
        
        # 结束休息按钮
        self.close_button = NSButton.alloc().initWithFrame_(
            NSMakeRect(center_x - 80, center_y - 200, 160, 44)
        )
        self.close_button.setTitle_("结束休息")
        self.close_button.setFont_(NSFont.systemFontOfSize_(16))
        self.close_button.setBezelStyle_(NSRoundedBezelStyle)
        self.close_button.setTarget_(self)
        self.close_button.setAction_("closeBreak:")
        content_view.addSubview_(self.close_button)
    
    def _format_time(self, seconds):
        """格式化时间显示"""
        m, s = divmod(max(0, seconds), 60)
        return f"{m:02d}:{s:02d}"
    
    def show(self):
        """显示窗口"""
        try:
            if self.window:
                log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 显示中")
                self.window.makeKeyAndOrderFront_(None)
                self._start_timer()
        except Exception as e:
            log_exception("OVERLAY_WINDOW", e, "显示窗口")
    
    def _start_timer(self):
        """启动倒计时"""
        try:
            # 使用 NSTimer 而不是 threading.Timer，因为它在主线程运行
            self.timer_obj = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0,  # 每秒
                self,
                "tick:",
                None,
                True   # 重复
            )
        except Exception as e:
            print(f"[BreakOverlay] 启动定时器失败: {e}")
    
    def tick_(self, timer):
        """每秒更新"""
        try:
            # 防止重复触发或已关闭时更新
            if self._close_called or not self.timer_obj:
                return
            
            self.remaining -= 1
            
            # 安全地更新标签
            try:
                if self.timer_label and not self._close_called:
                    self.timer_label.setStringValue_(self._format_time(self.remaining))
            except Exception:
                pass
            
            # 时间到，关闭窗口
            if self.remaining <= 0 and not self._close_called:
                log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 倒计时结束，自动关闭")
                self.closeBreak_(None)
        except Exception as e:
            log_exception("OVERLAY_WINDOW", e, "tick 更新")
    
    def closeBreak_(self, sender):
        """关闭休息窗口 - 线程安全"""
        # 防止重复调用
        if self._close_called:
            log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 重复关闭被忽略")
            return
        self._close_called = True
        log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 开始关闭")
        
        try:
            # 停止定时器
            if self.timer_obj:
                try:
                    self.timer_obj.invalidate()
                    log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 定时器已停止")
                except Exception:
                    pass
                self.timer_obj = None
            
            # 关闭窗口
            if self.window:
                try:
                    self.window.orderOut_(None)
                    log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 已隐藏")
                except Exception:
                    pass
                self.window = None
            
            # 执行回调（只执行一次，且只在有回调时执行）
            if self.on_close:
                log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 执行回调")
                callback = self.on_close
                self.on_close = None  # 先清空，防止递归
                try:
                    callback()
                    log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 回调完成")
                except Exception as e:
                    log_exception("OVERLAY_WINDOW", e, f"窗口 {self._window_id} 回调")
            else:
                log_app_event("OVERLAY_WINDOW", f"窗口 {self._window_id} 无回调")
        except Exception as e:
            log_exception("OVERLAY_WINDOW", e, f"窗口 {self._window_id} 关闭")


class BreakOverlayManager:
    """
    全屏休息管理器
    管理多显示器的全屏休息窗口
    """
    
    def __init__(self):
        self.windows = []
        self.is_showing = False
        self.on_finish = None
        self._closing = False  # 防止递归关闭
        self._callback_fired = False  # 防止重复回调
        log_app_event("OVERLAY_MGR", "管理器初始化")
    
    def show_break(self, duration_seconds, on_finish=None):
        """
        显示全屏休息界面
        
        Args:
            duration_seconds: 休息时长（秒）
            on_finish: 休息结束回调函数
        """
        log_app_event("OVERLAY_MGR", f"请求显示休息界面，时长: {duration_seconds}s")
        
        if self.is_showing:
            log_app_event("OVERLAY_MGR", "已经在显示中，忽略请求")
            return
        
        try:
            self.is_showing = True
            self._closing = False
            self._callback_fired = False
            self.on_finish = on_finish
            self.windows = []
            
            # 获取所有屏幕
            screens = NSScreen.screens()
            log_app_event("OVERLAY_MGR", f"检测到 {len(screens)} 个屏幕")
            
            if not screens:
                log_app_event("OVERLAY_MGR", "未找到屏幕", level='error')
                self.is_showing = False
                return
            
            # 为每个屏幕创建窗口，但只有一个窗口有回调
            # 这样避免多窗口重复触发回调
            first_window = True
            for i, screen in enumerate(screens):
                try:
                    # 只有第一个窗口绑定真实回调，其他窗口不传回调
                    callback = self._on_window_close if first_window else None
                    log_app_event("OVERLAY_MGR", f"创建屏幕 {i+1} 窗口，有回调: {first_window}")
                    
                    window = BreakOverlayWindow.alloc().initWithScreen_duration_callback_(
                        screen,
                        duration_seconds,
                        callback
                    )
                    if window:
                        window.show()
                        self.windows.append(window)
                        first_window = False
                        log_app_event("OVERLAY_MGR", f"屏幕 {i+1} 窗口已显示")
                    else:
                        log_app_event("OVERLAY_MGR", f"屏幕 {i+1} 窗口创建返回 None", level='warning')
                except Exception as e:
                    log_exception("OVERLAY_MGR", e, f"创建屏幕 {i+1} 窗口")
            
            if not self.windows:
                log_app_event("OVERLAY_MGR", "没有成功创建任何窗口", level='error')
                self.is_showing = False
            else:
                log_app_event("OVERLAY_MGR", f"成功创建 {len(self.windows)} 个窗口")
        except Exception as e:
            log_exception("OVERLAY_MGR", e, "显示休息界面")
            self.is_showing = False
    
    def _on_window_close(self):
        """单个窗口关闭时的处理 - 触发关闭所有窗口和回调"""
        log_app_event("OVERLAY_MGR", "窗口关闭回调被触发")
        
        # 防止重复触发回调
        if self._callback_fired:
            log_app_event("OVERLAY_MGR", "回调已被触发过，忽略")
            return
        self._callback_fired = True
        
        # 关闭所有窗口（不触发回调）
        self._close_all_windows_only()
        
        # 执行完成回调
        if self.on_finish:
            log_app_event("OVERLAY_MGR", "执行 on_finish 回调")
            callback = self.on_finish
            self.on_finish = None
            try:
                callback()
                log_app_event("OVERLAY_MGR", "on_finish 回调完成")
            except Exception as e:
                log_exception("OVERLAY_MGR", e, "on_finish 回调")
        else:
            log_app_event("OVERLAY_MGR", "无 on_finish 回调")
    
    def _close_all_windows_only(self):
        """仅关闭所有窗口，不触发回调"""
        if self._closing:
            return
        self._closing = True
        
        # 复制列表，避免迭代时修改
        windows_copy = list(self.windows)
        self.windows = []
        
        for window in windows_copy:
            try:
                if window:
                    # 清空回调再关闭，防止重复触发
                    window.on_close = None
                    window.closeBreak_(None)
            except Exception as e:
                print(f"[BreakOverlay] 关闭窗口失败: {e}")
        
        self.is_showing = False
        self._closing = False
    
    def close_all(self):
        """关闭所有休息窗口（外部调用）"""
        if self._closing and not self.is_showing:
            return
        
        self._closing = True
        self.is_showing = False
        self._callback_fired = True  # 标记已处理，防止回调
        
        # 复制列表，避免迭代时修改
        windows_copy = list(self.windows)
        self.windows = []
        
        for window in windows_copy:
            try:
                if window:
                    window.on_close = None
                    window.closeBreak_(None)
            except Exception as e:
                print(f"[BreakOverlay] 关闭窗口失败: {e}")
        
        # 执行完成回调
        if self.on_finish:
            callback = self.on_finish
            self.on_finish = None
            try:
                callback()
            except Exception as e:
                print(f"[BreakOverlay] 完成回调出错: {e}")
        
        self._closing = False
    
    def is_active(self):
        """检查是否正在显示休息界面"""
        return self.is_showing


# 全局管理器实例
_overlay_manager = None

def get_overlay_manager():
    """获取全局休息遮罩管理器"""
    global _overlay_manager
    if _overlay_manager is None:
        _overlay_manager = BreakOverlayManager()
    return _overlay_manager


def show_break_overlay(duration_seconds, on_finish=None):
    """
    显示全屏休息遮罩
    
    使用示例：
        show_break_overlay(300, on_finish=lambda: print("休息结束"))
    """
    manager = get_overlay_manager()
    
    def show():
        manager.show_break(duration_seconds, on_finish)
    
    # 使用 AppHelper 确保在主线程执行
    AppHelper.callAfter(show)


def close_break_overlay():
    """关闭全屏休息遮罩"""
    manager = get_overlay_manager()
    AppHelper.callAfter(manager.close_all)


if __name__ == "__main__":
    # 测试代码
    print("测试全屏休息遮罩...")
    
    def on_finish():
        print("休息结束！")
        AppHelper.stopEventLoop()
    
    show_break_overlay(10, on_finish)  # 10秒测试
    
    # 运行事件循环
    AppHelper.runEventLoop()
