#!/usr/bin/env python3
"""
App 监控模块 - 检测用户打开工作类 App，提醒开启番茄钟
使用 NSWorkspace 监听前台应用切换
"""

import time
from datetime import datetime, timedelta
from Cocoa import (
    NSWorkspace, NSWorkspaceDidActivateApplicationNotification,
    NSNotificationCenter, NSObject, NSTimer
)
from PyObjCTools import AppHelper
import objc
import threading
from logger import log_app_event, log_exception, log_state_change


# 默认工作类 App Bundle IDs
DEFAULT_WORK_APPS = {
    # 开发工具
    "com.apple.dt.Xcode": "Xcode",
    "com.microsoft.VSCode": "VS Code",
    "com.todesktop.230313mzl4w4u92": "Cursor",
    "com.github.GitHubClient": "GitHub Desktop",
    "com.sublimetext.4": "Sublime Text",
    "com.jetbrains.intellij.ce": "IntelliJ IDEA",
    "com.jetbrains.pycharm.ce": "PyCharm",
    "com.apple.Terminal": "Terminal",
    "com.googlecode.iterm2": "iTerm2",
    "dev.kdrag0n.MacVirt": "Android Studio",
    
    # 浏览器（可能需要排除娱乐场景）
    "com.google.Chrome": "Chrome",
    "com.apple.Safari": "Safari",
    "company.thebrowser.Browser": "Arc",
    
    # 办公/设计
    "com.notion.id": "Notion",
    "com.figma.Desktop": "Figma",
    "com.adobe.Photoshop": "Photoshop",
    "com.adobe.Illustrator": "Illustrator",
    "com.apple.iWork.Pages": "Pages",
    "com.apple.iWork.Keynote": "Keynote",
    "com.microsoft.Word": "Word",
    "com.microsoft.Excel": "Excel",
    "com.microsoft.Powerpoint": "PowerPoint",
    
    # 效率工具
    "com.tinyspeck.slackmacgap": "Slack",
    "com.microsoft.teams": "Microsoft Teams",
    "us.zoom.xos": "Zoom",
    "com.tencent.meeting": "腾讯会议",
}


class AppMonitor(NSObject):
    """
    App 监控器
    - 监听前台应用切换
    - 检测工作类 App 使用时间
    - 触发提醒回调
    """
    
    def init(self):
        self = objc.super(AppMonitor, self).init()
        if self is None:
            return None
        
        self.work_apps = set(DEFAULT_WORK_APPS.keys())
        self.reminder_threshold_seconds = 300  # 5分钟
        self.cooldown_seconds = 1800  # 30分钟冷却
        self.enabled = True
        
        self._current_work_app = None
        self._work_start_time = None
        self._last_reminder_time = None
        self._reminder_callback = None
        self._check_timer = None
        self._is_running = False
        
        # NSWorkspace 通知
        self._workspace = NSWorkspace.sharedWorkspace()
        self._notification_center = self._workspace.notificationCenter()
        
        return self
    
    def set_config(self, work_apps=None, threshold_minutes=5, 
                   cooldown_minutes=30, enabled=True):
        """配置监控参数"""
        if work_apps:
            self.work_apps = set(work_apps)
        self.reminder_threshold_seconds = threshold_minutes * 60
        self.cooldown_seconds = cooldown_minutes * 60
        self.enabled = enabled
    
    def set_reminder_callback(self, callback):
        """
        设置提醒回调函数
        callback(app_name, app_bundle_id) -> bool
        返回 True 表示用户已响应，停止本次提醒
        """
        self._reminder_callback = callback
    
    def start(self):
        """开始监控"""
        if self._is_running:
            log_app_event("MONITOR", "监控已经在运行")
            return
        
        if not self.enabled:
            log_app_event("MONITOR", "监控被禁用")
            return
        
        try:
            self._is_running = True
            
            # 注册前台应用切换通知
            self._notification_center.addObserver_selector_name_object_(
                self,
                "appDidActivate:",
                NSWorkspaceDidActivateApplicationNotification,
                None
            )
            
            # 启动定时检查器（每秒检查一次）
            self._check_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0,
                self,
                "checkWorkDuration:",
                None,
                True
            )
            
            # 立即检查当前应用（延迟一点避免启动时冲突）
            def delayed_check():
                time.sleep(0.5)
                if self._is_running:
                    self._check_current_app()
            
            threading.Thread(target=delayed_check, daemon=True).start()
            
            log_app_event("MONITOR", f"监控已启动，工作 App: {len(self.work_apps)} 个")
            print(f"[AppMonitor] 监控已启动，工作 App: {len(self.work_apps)} 个")
        except Exception as e:
            log_exception("MONITOR", e, "启动监控")
            print(f"[AppMonitor] 启动失败: {e}")
            self._is_running = False
    
    def stop(self):
        """停止监控"""
        if not self._is_running:
            return
        
        try:
            self._is_running = False
            
            # 移除通知监听（使用 try 避免已移除时出错）
            try:
                self._notification_center.removeObserver_name_object_(
                    self,
                    NSWorkspaceDidActivateApplicationNotification,
                    None
                )
            except Exception:
                pass
            
            # 停止定时器
            if self._check_timer:
                try:
                    self._check_timer.invalidate()
                except Exception:
                    pass
                self._check_timer = None
            
            self._current_work_app = None
            self._work_start_time = None
            
            print("[AppMonitor] 监控已停止")
        except Exception as e:
            print(f"[AppMonitor] 停止时出错: {e}")
    
    def appDidActivate_(self, notification):
        """前台应用切换回调 - 在主线程执行"""
        if not self.enabled or not self._is_running:
            return
        
        try:
            user_info = notification.userInfo()
            if not user_info:
                return
            
            app = user_info.get("NSWorkspaceApplicationKey")
            if app:
                bundle_id = app.bundleIdentifier()
                app_name = app.localizedName()
                # 使用线程安全的方式处理
                threading.Thread(
                    target=self._handle_app_switch,
                    args=(bundle_id, app_name),
                    daemon=True
                ).start()
        except Exception as e:
            print(f"[AppMonitor] 处理应用切换出错: {e}")
    
    def _check_current_app(self):
        """检查当前前台应用"""
        front_app = self._workspace.frontmostApplication()
        if front_app:
            bundle_id = front_app.bundleIdentifier()
            app_name = front_app.localizedName()
            self._handle_app_switch(bundle_id, app_name)
    
    def _handle_app_switch(self, bundle_id, app_name):
        """处理应用切换"""
        # 检查是否是工作 App
        is_work_app = bundle_id in self.work_apps
        
        if is_work_app:
            if self._current_work_app != bundle_id:
                # 切换到新的工作 App，重置计时
                log_state_change("WorkApp", "none/other", app_name)
                print(f"[AppMonitor] 开始工作: {app_name}")
                self._current_work_app = bundle_id
                self._work_start_time = datetime.now()
        else:
            if self._current_work_app is not None:
                # 离开工作 App
                work_duration = datetime.now() - self._work_start_time if self._work_start_time else timedelta(0)
                log_state_change("WorkApp", self._current_work_app, "none/other", f"工作时长: {work_duration}")
                print(f"[AppMonitor] 离开工作 App，本次工作时长: {work_duration}")
                self._current_work_app = None
                self._work_start_time = None
        
        if is_work_app:
            if self._current_work_app != bundle_id:
                # 切换到新的工作 App，重置计时
                print(f"[AppMonitor] 开始工作: {app_name}")
                self._current_work_app = bundle_id
                self._work_start_time = datetime.now()
        else:
            if self._current_work_app is not None:
                # 离开工作 App
                work_duration = datetime.now() - self._work_start_time if self._work_start_time else timedelta(0)
                print(f"[AppMonitor] 离开工作 App，本次工作时长: {work_duration}")
                self._current_work_app = None
                self._work_start_time = None
    
    def checkWorkDuration_(self, timer):
        """定时检查工作时长 - 在主线程执行"""
        if not self.enabled or not self._is_running:
            return
        
        try:
            if not self._current_work_app or not self._work_start_time:
                return
            
            # 检查是否超过阈值
            work_duration = (datetime.now() - self._work_start_time).total_seconds()
            
            if work_duration >= self.reminder_threshold_seconds:
                # 检查冷却时间
                if self._last_reminder_time:
                    time_since_last = (datetime.now() - self._last_reminder_time).total_seconds()
                    if time_since_last < self.cooldown_seconds:
                        return  # 还在冷却中
                
                # 触发提醒（使用主线程）
                self._trigger_reminder()
        except Exception as e:
            print(f"[AppMonitor] 检查工作时长出错: {e}")
    
    def _trigger_reminder(self):
        """触发提醒"""
        log_app_event("MONITOR", f"触发工作提醒，App: {self._current_work_app}")
        self._last_reminder_time = datetime.now()
        
        if self._reminder_callback and self._current_work_app:
            app_name = DEFAULT_WORK_APPS.get(self._current_work_app, "未知应用")
            # 在主线程调用回调
            AppHelper.callAfter(self._reminder_callback, app_name, self._current_work_app)
        else:
            log_app_event("MONITOR", f"提醒未触发: callback={bool(self._reminder_callback)}, app={self._current_work_app}")
    
    def is_monitoring(self):
        """是否正在监控"""
        return self._is_running
    
    def get_current_status(self):
        """获取当前状态（用于调试）"""
        if not self._current_work_app:
            return None
        
        work_duration = datetime.now() - self._work_start_time if self._work_start_time else timedelta(0)
        app_name = DEFAULT_WORK_APPS.get(self._current_work_app, "未知应用")
        
        return {
            "app_name": app_name,
            "bundle_id": self._current_work_app,
            "work_duration_seconds": int(work_duration.total_seconds()),
            "threshold_seconds": self.reminder_threshold_seconds,
        }


# 全局监控器实例
_monitor_instance = None

def get_monitor():
    """获取全局监控器实例"""
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = AppMonitor.alloc().init()
    return _monitor_instance


def start_monitoring(reminder_callback=None, work_apps=None, 
                     threshold_minutes=5, cooldown_minutes=30):
    """
    快捷启动监控
    
    Args:
        reminder_callback: 提醒回调函数 (app_name, bundle_id) -> None
        work_apps: 工作 App Bundle ID 列表
        threshold_minutes: 触发提醒的阈值（分钟）
        cooldown_minutes: 提醒冷却时间（分钟）
    """
    monitor = get_monitor()
    monitor.set_config(work_apps, threshold_minutes, cooldown_minutes)
    if reminder_callback:
        monitor.set_reminder_callback(reminder_callback)
    monitor.start()
    return monitor


def stop_monitoring():
    """停止监控"""
    monitor = get_monitor()
    monitor.stop()


if __name__ == "__main__":
    # 测试代码
    print("测试 App 监控...")
    
    def on_reminder(app_name, bundle_id):
        print(f"\n💡 提醒: 检测到你在使用 {app_name}，是否开启番茄钟？\n")
    
    monitor = start_monitoring(
        reminder_callback=on_reminder,
        threshold_minutes=1,  # 1分钟测试
        cooldown_minutes=1
    )
    
    # 运行 30 秒测试
    import time
    try:
        for i in range(30):
            time.sleep(1)
            status = monitor.get_current_status()
            if status:
                print(f"工作中... {status['work_duration_seconds']}s")
    except KeyboardInterrupt:
        pass
    
    stop_monitoring()
    print("测试结束")
