#!/usr/bin/env python3
"""
配置边界测试：专注/休息时长钳位、异常值加载
可单独运行：python test_config_boundary.py
或在 run_tests 中作为单元测试调用
"""

import json
import os
import sys
import tempfile

# 保证能 import 项目模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 允许的专注/休息范围（与 config 一致）
FOCUS_MIN, FOCUS_MAX = 1, 180
BREAK_MIN, BREAK_MAX = 1, 60


def run_with_temp_config(config_overrides, test_name, assert_fn):
    """在临时配置文件下执行 load，并用 assert_fn 校验结果。"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(config_overrides, f, ensure_ascii=False)
        temp_path = f.name
    try:
        import config as config_mod
        orig_path = config_mod.CONFIG_PATH
        config_mod.CONFIG_PATH = temp_path
        try:
            data = config_mod.load()
            assert_fn(data, test_name)
            return True, test_name
        finally:
            config_mod.CONFIG_PATH = orig_path
    except Exception as e:
        return False, f"{test_name}: {e}"
    finally:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass


def test_load_focus_999_clamped_to_180():
    """配置里 focus_minutes=999 时，加载后应为 180。"""
    def assert_fn(data, _):
        assert data["focus_minutes"] == 180, f"focus_minutes 应为 180，实际 {data['focus_minutes']}"
        assert data["break_minutes"] == 60, f"break_minutes 应为 60，实际 {data['break_minutes']}"
    return run_with_temp_config(
        {"focus_minutes": 999, "break_minutes": 99},
        "load focus 999 -> 180, break 99 -> 60",
        assert_fn,
    )


def test_load_focus_0_and_negative_clamped_to_1():
    """配置里 0 或负数时，加载后应为 1。"""
    def assert_fn(data, _):
        assert data["focus_minutes"] == 1, f"focus_minutes 应为 1，实际 {data['focus_minutes']}"
        assert data["break_minutes"] == 1, f"break_minutes 应为 1，实际 {data['break_minutes']}"
    ok1, msg1 = run_with_temp_config(
        {"focus_minutes": 0, "break_minutes": 0},
        "load 0 -> 1",
        assert_fn,
    )
    if not ok1:
        return False, msg1
    ok2, msg2 = run_with_temp_config(
        {"focus_minutes": -1, "break_minutes": -5},
        "load negative -> 1",
        assert_fn,
    )
    return (True, "load 0/negative -> 1") if ok2 else (False, msg2)


def test_load_60_unchanged():
    """配置里 60 时，加载后仍为 60。"""
    def assert_fn(data, _):
        assert data["focus_minutes"] == 60
        assert data["break_minutes"] == 60
    return run_with_temp_config(
        {"focus_minutes": 60, "break_minutes": 60},
        "load 60 -> 60",
        assert_fn,
    )


def test_save_99_clamped_to_60():
    """save(focus_minutes=999) 后，再 load 得到 180（break 仍钳位 60）。"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump({"focus_minutes": 25, "break_minutes": 5}, f, ensure_ascii=False)
        temp_path = f.name
    try:
        import config as config_mod
        orig_path = config_mod.CONFIG_PATH
        config_mod.CONFIG_PATH = temp_path
        try:
            config_mod.save(focus_minutes=999, break_minutes=99)
            data = config_mod.load()
            assert data["focus_minutes"] == 180, f"save(999) 后 load 应为 180，实际 {data['focus_minutes']}"
            assert data["break_minutes"] == 60, f"save(99) 后 load 应为 60，实际 {data['break_minutes']}"
            return True, "save focus 999 -> load 180; break 99 -> load 60"
        finally:
            config_mod.CONFIG_PATH = orig_path
    except Exception as e:
        return False, f"save 999/99 clamp: {e}"
    finally:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass


def run_all():
    """跑全部边界测试，返回 (通过数, 失败列表)。"""
    tests = [
        test_load_focus_999_clamped_to_180,
        test_load_focus_0_and_negative_clamped_to_1,
        test_load_60_unchanged,
        test_save_99_clamped_to_60,
    ]
    passed = 0
    failed = []
    for t in tests:
        ok, msg = t()
        if ok is True:
            passed += 1
            print(f"  ✓ {msg}")
        else:
            failed.append(msg)
            print(f"  ✗ {msg}")
    return passed, failed


if __name__ == "__main__":
    print("配置边界测试")
    print("-" * 40)
    passed, failed = run_all()
    print("-" * 40)
    print(f"通过: {passed}, 失败: {len(failed)}")
    sys.exit(0 if not failed else 1)
