#!/usr/bin/env python3
"""
深度功能测试脚本 - 自动化验证核心功能
根据 pomodoro-deep-test-cases.md 的测试用例
"""

import os
import sys
import time
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import load, save, set_fullscreen_break, set_smart_reminder
from logger import get_recent_logs, LOG_DIR, log_app_event

class DeepTestResult:
    def __init__(self):
        self.passed = []
        self.failed = []
        self.errors = []
    
    def add_pass(self, test_id, test_name):
        self.passed.append((test_id, test_name))
        print(f"✓ {test_id}: {test_name}")
    
    def add_fail(self, test_id, test_name, reason):
        self.failed.append((test_id, test_name, reason))
        print(f"✗ {test_id}: {test_name} - {reason}")
    
    def add_error(self, test_id, test_name, error):
        self.errors.append((test_id, test_name, error))
        print(f"✗ {test_id}: {test_name} - ERROR: {error}")
    
    def summary(self):
        total = len(self.passed) + len(self.failed) + len(self.errors)
        print(f"\n{'='*60}")
        print(f"深度测试完成: {total} 个")
        print(f"  通过: {len(self.passed)}")
        print(f"  失败: {len(self.failed)}")
        print(f"  错误: {len(self.errors)}")
        print(f"{'='*60}")
        
        if self.failed:
            print("\n失败的测试:")
            for test_id, name, reason in self.failed:
                print(f"  - {test_id} {name}: {reason}")
        
        if self.errors:
            print("\n错误的测试:")
            for test_id, name, error in self.errors:
                print(f"  - {test_id} {name}: {error}")


def test_f001_config_persistence():
    """TC-F-007/008: 专注时长选项与持久化"""
    test_id = "TC-F-007"
    test_name = "专注时长选项与持久化"
    
    try:
        # 测试不同的专注时长
        test_minutes = [15, 20, 25, 30, 45, 60]
        for minutes in test_minutes:
            config = save(focus_minutes=minutes)
            loaded_config = load()
            
            if loaded_config.get("focus_minutes") != minutes:
                return False, f"保存 {minutes} 分钟后，加载得到 {loaded_config.get('focus_minutes')} 分钟"
        
        # 测试休息时长持久化
        test_break_minutes = [3, 5, 10, 15]
        for minutes in test_break_minutes:
            config = save(break_minutes=minutes)
            loaded_config = load()
            
            if loaded_config.get("break_minutes") != minutes:
                return False, f"保存休息 {minutes} 分钟后，加载得到 {loaded_config.get('break_minutes')} 分钟"
        
        return True, "专注和休息时长持久化正常"
    except Exception as e:
        return None, str(e)


def test_f002_fullscreen_break_switch():
    """TC-F-011: 全屏休息开关"""
    test_id = "TC-F-011"
    test_name = "全屏休息开关"
    
    try:
        # 测试全屏休息开关
        for enabled in [True, False]:
            config = set_fullscreen_break(enabled)
            loaded_config = load()
            
            if loaded_config.get("fullscreen_break") != enabled:
                return False, f"设置全屏休息为 {enabled} 后，加载得到 {loaded_config.get('fullscreen_break')}"
        
        return True, "全屏休息开关正常"
    except Exception as e:
        return None, str(e)


def test_f003_smart_reminder_switch():
    """TC-F-014: 智能提醒开关"""
    test_id = "TC-F-014"
    test_name = "智能提醒开关"
    
    try:
        # 测试智能提醒开关
        for enabled in [True, False]:
            config = set_smart_reminder(enabled)
            loaded_config = load()
            
            if loaded_config.get("smart_reminder") != enabled:
                return False, f"设置智能提醒为 {enabled} 后，加载得到 {loaded_config.get('smart_reminder')}"
        
        return True, "智能提醒开关正常"
    except Exception as e:
        return None, str(e)


def test_e001_focus_minutes_boundaries():
    """TC-E-001: 专注时长边界 1 分钟与 99 分钟"""
    test_id = "TC-E-001"
    test_name = "专注时长边界"
    
    try:
        # 测试边界值
        for minutes in [1, 99]:
            config = save(focus_minutes=minutes)
            loaded_config = load()
            
            if loaded_config.get("focus_minutes") != minutes:
                return False, f"边界值 {minutes} 分钟未正确保存"
        
        # 测试钳位
        for minutes in [0, 100, -5, 150]:
            expected = max(1, min(99, minutes))
            config = save(focus_minutes=minutes)
            loaded_config = load()
            
            if loaded_config.get("focus_minutes") != expected:
                return False, f"值 {minutes} 应钳位到 {expected}，实际得到 {loaded_config.get('focus_minutes')}"
        
        return True, "专注时长边界和钳位正常"
    except Exception as e:
        return None, str(e)


def test_e002_break_minutes_boundaries():
    """TC-E-002: 休息时长边界 1 与 15 分钟"""
    test_id = "TC-E-002"
    test_name = "休息时长边界"
    
    try:
        # 测试边界值
        for minutes in [1, 15]:
            config = save(break_minutes=minutes)
            loaded_config = load()
            
            if loaded_config.get("break_minutes") != minutes:
                return False, f"边界值 {minutes} 分钟未正确保存"
        
        # 测试钳位
        for minutes in [0, 20, -5, 150]:
            expected = max(1, min(99, minutes))
            config = save(break_minutes=minutes)
            loaded_config = load()
            
            if loaded_config.get("break_minutes") != expected:
                return False, f"值 {minutes} 应钳位到 {expected}，实际得到 {loaded_config.get('break_minutes')}"
        
        return True, "休息时长边界和钳位正常"
    except Exception as e:
        return None, str(e)


def test_e003_reminder_threshold_and_cooldown():
    """TC-E-003: 提醒阈值与冷却边界"""
    test_id = "TC-E-003"
    test_name = "提醒阈值与冷却边界"
    
    try:
        # 测试阈值边界
        for threshold in [1, 60]:
            config = save(reminder_threshold=threshold)
            loaded_config = load()
            
            if loaded_config.get("reminder_threshold") != threshold:
                return False, f"阈值 {threshold} 未正确保存"
        
        # 测试冷却时间边界
        for cooldown in [5, 120]:
            config = save(reminder_cooldown=cooldown)
            loaded_config = load()
            
            if loaded_config.get("reminder_cooldown") != cooldown:
                return False, f"冷却 {cooldown} 未正确保存"
        
        # 测试钳位
        config = save(reminder_threshold=0, reminder_cooldown=1)
        loaded_config = load()
        if loaded_config.get("reminder_threshold") != 1 or loaded_config.get("reminder_cooldown") != 5:
            return False, f"阈值/冷却钳位失败: {loaded_config}"
        
        return True, "提醒阈值与冷却边界和钳位正常"
    except Exception as e:
        return None, str(e)


def test_err001_config_missing():
    """TC-ERR-001: 配置文件缺失"""
    test_id = "TC-ERR-001"
    test_name = "配置文件缺失"
    
    try:
        config_path = os.path.expanduser("~/.pomodoro_config.json")
        
        # 备份现有配置
        backup = None
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                backup = f.read()
            os.remove(config_path)
        
        # 测试加载默认配置
        config = load()
        
        # 恢复配置
        if backup:
            with open(config_path, 'w') as f:
                f.write(backup)
        
        # 验证默认值
        expected_focus = 1 if os.environ.get("TEST_MODE") == "1" else 25
        expected_break = 1 if os.environ.get("TEST_MODE") == "1" else 5
        
        if config.get("focus_minutes") != expected_focus:
            return False, f"配置缺失时默认专注时长应为 {expected_focus}，实际 {config.get('focus_minutes')}"
        if config.get("break_minutes") != expected_break:
            return False, f"配置缺失时默认休息时长应为 {expected_break}，实际 {config.get('break_minutes')}"
        
        return True, "配置文件缺失时使用默认值"
    except Exception as e:
        return None, str(e)


def test_err002_config_invalid_json():
    """TC-ERR-002: 配置文件 JSON 格式错误"""
    test_id = "TC-ERR-002"
    test_name = "配置文件 JSON 格式错误"
    
    try:
        config_path = os.path.expanduser("~/.pomodoro_config.json")
        
        # 备份现有配置
        backup = None
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                backup = f.read()
        
        # 写入无效 JSON
        with open(config_path, 'w') as f:
            f.write("{ invalid json }")
        
        # 测试加载默认配置
        config = load()
        
        # 恢复配置
        if backup:
            with open(config_path, 'w') as f:
                f.write(backup)
        
        # 验证默认值
        expected_focus = 1 if os.environ.get("TEST_MODE") == "1" else 25
        if config.get("focus_minutes") != expected_focus:
            return False, f"JSON 错误时应使用默认值，实际 {config.get('focus_minutes')}"
        
        return True, "JSON 格式错误时使用默认值"
    except Exception as e:
        return None, str(e)


def test_err003_config_partial_missing():
    """TC-ERR-003: 配置文件部分字段缺失或类型错误"""
    test_id = "TC-ERR-003"
    test_name = "配置文件部分字段缺失或类型错误"
    
    try:
        config_path = os.path.expanduser("~/.pomodoro_config.json")
        
        # 备份现有配置
        backup = None
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                backup = f.read()
        
        # 测试空配置
        with open(config_path, 'w') as f:
            f.write("{}")
        config = load()
        
        expected_focus = 1 if os.environ.get("TEST_MODE") == "1" else 25
        if config.get("focus_minutes") != expected_focus:
            return False, f"空配置时应使用默认值"
        
        # 测试类型错误
        with open(config_path, 'w') as f:
            json.dump({"focus_minutes": "twenty"}, f)
        config = load()
        
        # 应该钳位到有效范围
        try:
            focus = config.get("focus_minutes")
            if not isinstance(focus, int) or not (1 <= focus <= 99):
                return False, f"类型错误时应钳位，实际 {focus}"
        except:
            pass
        
        # 测试部分字段
        with open(config_path, 'w') as f:
            json.dump({"focus_minutes": 30}, f)
        config = load()
        
        expected_break = 1 if os.environ.get("TEST_MODE") == "1" else 5
        if config.get("focus_minutes") != 30 or config.get("break_minutes") != expected_break:
            return False, f"部分字段缺失时应使用默认值"
        
        # 恢复配置
        if backup:
            with open(config_path, 'w') as f:
                f.write(backup)
        
        return True, "部分字段缺失或类型错误时容错正常"
    except Exception as e:
        return None, str(e)


def test_log_functionality():
    """TC-F-015: 日志与诊断 - 日志写入与查看"""
    test_id = "TC-F-015"
    test_name = "日志写入与查看"
    
    try:
        # 写入测试日志
        log_app_event("TEST", "深度测试日志条目")
        
        # 读取日志
        logs = get_recent_logs('app', 10)
        
        if "深度测试日志条目" not in logs:
            return False, "日志未写入或未正确读取"
        
        return True, "日志写入与查看正常"
    except Exception as e:
        return None, str(e)


def run_deep_tests():
    """运行深度测试"""
    print("\n" + "="*60)
    print("番茄钟深度功能测试")
    print("="*60 + "\n")
    
    result = DeepTestResult()
    
    tests = [
        ("TC-F-007", "专注时长选项与持久化", test_f001_config_persistence),
        ("TC-F-011", "全屏休息开关", test_f002_fullscreen_break_switch),
        ("TC-F-014", "智能提醒开关", test_f003_smart_reminder_switch),
        ("TC-E-001", "专注时长边界", test_e001_focus_minutes_boundaries),
        ("TC-E-002", "休息时长边界", test_e002_break_minutes_boundaries),
        ("TC-E-003", "提醒阈值与冷却边界", test_e003_reminder_threshold_and_cooldown),
        ("TC-ERR-001", "配置文件缺失", test_err001_config_missing),
        ("TC-ERR-002", "配置文件 JSON 格式错误", test_err002_config_invalid_json),
        ("TC-ERR-003", "配置文件部分字段缺失或类型错误", test_err003_config_partial_missing),
        ("TC-F-015", "日志写入与查看", test_log_functionality),
    ]
    
    for test_id, test_name, test_func in tests:
        try:
            success, msg = test_func()
            if success is True:
                result.add_pass(test_id, test_name)
            elif success is False:
                result.add_fail(test_id, test_name, msg)
            else:
                result.add_error(test_id, test_name, msg)
        except Exception as e:
            result.add_error(test_id, test_name, str(e))
    
    result.summary()
    return result


def generate_report():
    """生成测试报告"""
    report_file = os.path.join(LOG_DIR, f"deep_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
    
    with open(report_file, 'w') as f:
        f.write("番茄钟深度功能测试报告\n")
        f.write("="*60 + "\n")
        f.write(f"时间: {datetime.now()}\n")
        f.write(f"测试模式: {'是' if os.environ.get('TEST_MODE') == '1' else '否'}\n\n")
        
        f.write("最近的日志:\n")
        f.write("-"*60 + "\n")
        for log_type in ['app', 'error']:
            f.write(f"\n{log_type}.log:\n")
            f.write(get_recent_logs(log_type, 50))
            f.write("\n")
    
    print(f"\n报告已保存: {report_file}")


if __name__ == "__main__":
    # 运行测试
    result = run_deep_tests()
    
    # 生成报告
    generate_report()
    
    # 返回退出码
    sys.exit(0 if len(result.failed) == 0 and len(result.errors) == 0 else 1)
