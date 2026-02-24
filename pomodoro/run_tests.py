#!/usr/bin/env python3
"""
自动化测试脚本
运行测试用例并生成报告
"""

import os
import sys
import time
import subprocess
import signal
from datetime import datetime

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from logger import log_app_event, log_exception, get_recent_logs, LOG_DIR


class TestResult:
    """测试结果"""
    def __init__(self):
        self.passed = []
        self.failed = []
        self.errors = []
    
    def add_pass(self, test_name):
        self.passed.append(test_name)
        print(f"✓ {test_name}")
    
    def add_fail(self, test_name, reason):
        self.failed.append((test_name, reason))
        print(f"✗ {test_name}: {reason}")
    
    def add_error(self, test_name, error):
        self.errors.append((test_name, error))
        print(f"✗ {test_name}: ERROR - {error}")
    
    def summary(self):
        total = len(self.passed) + len(self.failed) + len(self.errors)
        print(f"\n{'='*60}")
        print(f"测试完成: {total} 个")
        print(f"  通过: {len(self.passed)}")
        print(f"  失败: {len(self.failed)}")
        print(f"  错误: {len(self.errors)}")
        print(f"{'='*60}")
        
        if self.failed:
            print("\n失败的测试:")
            for name, reason in self.failed:
                print(f"  - {name}: {reason}")
        
        if self.errors:
            print("\n错误的测试:")
            for name, error in self.errors:
                print(f"  - {name}: {error}")


def test_logger():
    """测试日志系统"""
    try:
        from logger import app_logger, get_recent_logs, log_app_event

        log_app_event("TEST", "测试日志系统")
        # RotatingFileHandler 可能存在短暂缓冲，主动 flush 避免偶发误报
        for h in getattr(app_logger, "handlers", []):
            try:
                h.flush()
            except Exception:
                pass
        logs = get_recent_logs('app', 5)
        if "测试日志系统" in logs:
            return True, "日志系统正常"
        return False, "日志未写入"
    except Exception as e:
        return None, str(e)


def test_config():
    """测试配置加载"""
    try:
        from config import load, save
        # 清理配置
        config_path = os.path.expanduser("~/.pomodoro_config.json")
        if os.path.exists(config_path):
            os.remove(config_path)
        
        # 加载默认配置
        config = load()
        if config.get("focus_minutes") == 25:
            return True, "配置加载正常"
        return False, f"配置异常: {config}"
    except Exception as e:
        return None, str(e)


def test_config_boundary():
    """配置边界测试：99→60、0/负数→1、save 钳位"""
    try:
        from test_config_boundary import run_all
        passed, failed = run_all()
        if not failed:
            return True, f"配置边界通过 ({passed} 项)"
        return False, "; ".join(failed)
    except Exception as e:
        return None, str(e)


def test_timer_creation():
    """测试 Timer 创建"""
    try:
        import rumps
        timer = rumps.Timer(lambda _: None, 1)
        if timer:
            return True, "Timer 创建正常"
        return False, "Timer 创建失败"
    except Exception as e:
        return None, str(e)


def test_overlay_manager():
    """测试全屏管理器"""
    try:
        from break_overlay import get_overlay_manager
        manager = get_overlay_manager()
        if manager:
            return True, "管理器创建正常"
        return False, "管理器创建失败"
    except Exception as e:
        return None, str(e)


def test_app_monitor():
    """测试 App 监控"""
    try:
        from app_monitor import get_monitor
        monitor = get_monitor()
        if monitor:
            return True, "监控器创建正常"
        return False, "监控器创建失败"
    except Exception as e:
        return None, str(e)


def test_app_import():
    """测试应用导入"""
    try:
        import app
        return True, "应用模块导入正常"
    except Exception as e:
        return None, str(e)


def run_unit_tests():
    """运行单元测试"""
    print("="*60)
    print("运行单元测试")
    print("="*60 + "\n")
    
    result = TestResult()
    
    tests = [
        ("日志系统", test_logger),
        ("配置加载", test_config),
        ("配置边界(99→60等)", test_config_boundary),
        ("Timer 创建", test_timer_creation),
        ("全屏管理器", test_overlay_manager),
        ("App 监控", test_app_monitor),
        ("应用导入", test_app_import),
    ]
    
    for name, test_func in tests:
        try:
            success, msg = test_func()
            if success is True:
                result.add_pass(name)
            elif success is False:
                result.add_fail(name, msg)
            else:
                result.add_error(name, msg)
        except Exception as e:
            result.add_error(name, str(e))
    
    return result


def check_recent_errors():
    """检查最近的错误"""
    print("\n" + "="*60)
    print("检查最近错误")
    print("="*60 + "\n")
    
    error_log = os.path.join(LOG_DIR, "error.log")
    if not os.path.exists(error_log):
        print("暂无错误日志")
        return
    
    try:
        with open(error_log, 'r') as f:
            content = f.read().strip()
            if content:
                print("发现错误记录:")
                print(content[-2000:])  # 显示最后 2000 字符
            else:
                print("暂无错误记录")
    except Exception as e:
        print(f"读取错误日志失败: {e}")


def generate_report():
    """生成测试报告"""
    report_file = os.path.join(LOG_DIR, f"test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
    
    with open(report_file, 'w') as f:
        f.write("番茄钟测试报告\n")
        f.write("="*60 + "\n")
        f.write(f"时间: {datetime.now()}\n\n")
        
        f.write("最近的日志:\n")
        f.write("-"*60 + "\n")
        for log_type in ['app', 'error']:
            f.write(f"\n{log_type}.log:\n")
            f.write(get_recent_logs(log_type, 30))
            f.write("\n")
    
    print(f"\n报告已保存: {report_file}")


def main():
    print("\n" + "="*60)
    print("番茄钟自动化测试")
    print("="*60)
    
    # 清理旧日志内容（不要删除文件；logger 在导入时已持有文件句柄）
    for log_file in ['app.log', 'error.log']:
        path = os.path.join(LOG_DIR, log_file)
        if os.path.exists(path):
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write("")
            except:
                pass
    
    # 运行单元测试
    result = run_unit_tests()
    
    # 检查错误
    check_recent_errors()
    
    # 生成报告
    generate_report()
    
    # 打印总结
    result.summary()
    
    # 返回退出码
    return 0 if len(result.failed) == 0 and len(result.errors) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
