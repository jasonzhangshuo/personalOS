#!/usr/bin/env python3
"""
日志系统 - 长期监控和诊断
记录所有关键操作和异常，便于排查死机问题
"""

import logging
import os
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler

# 日志目录
LOG_DIR = os.path.expanduser("~/.pomodoro_logs")
os.makedirs(LOG_DIR, exist_ok=True)

# 日志文件路径
APP_LOG = os.path.join(LOG_DIR, "app.log")
ERROR_LOG = os.path.join(LOG_DIR, "error.log")
PERFORMANCE_LOG = os.path.join(LOG_DIR, "performance.log")


def setup_logger(name, log_file, level=logging.INFO, max_bytes=5*1024*1024, backup_count=5):
    """设置一个带轮转的文件日志器"""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # 如果已有处理器，不再添加
    if logger.handlers:
        return logger
    
    # 文件处理器（轮转）
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(level)
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.WARNING)
    
    # 格式化
    formatter = logging.Formatter(
        '%(asctime)s [%(name)s] [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S.%f'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger


# 全局日志器
app_logger = setup_logger('pomodoro.app', APP_LOG)
error_logger = setup_logger('pomodoro.error', ERROR_LOG, level=logging.ERROR)
perf_logger = setup_logger('pomodoro.perf', PERFORMANCE_LOG)


def log_app_event(event_type, message, level='info'):
    """记录应用事件"""
    full_message = f"[{event_type}] {message}"
    if level == 'error':
        app_logger.error(full_message)
        error_logger.error(full_message)
    elif level == 'warning':
        app_logger.warning(full_message)
    elif level == 'debug':
        app_logger.debug(full_message)
    else:
        app_logger.info(full_message)


def log_performance(operation, duration_ms, extra_info=None):
    """记录性能数据"""
    msg = f"{operation}: {duration_ms:.2f}ms"
    if extra_info:
        msg += f" | {extra_info}"
    perf_logger.info(msg)


def log_state_change(component, old_state, new_state, extra=None):
    """记录状态变更"""
    msg = f"{component}: {old_state} -> {new_state}"
    if extra:
        msg += f" ({extra})"
    app_logger.info(f"[STATE] {msg}")


def log_exception(component, exception, context=None):
    """记录异常详情"""
    import traceback
    
    ctx = f" [{context}]" if context else ""
    error_logger.error(f"[EXCEPTION] {component}{ctx}: {type(exception).__name__}: {exception}")
    
    # 记录堆栈
    stack_trace = traceback.format_exc()
    error_logger.error(f"[STACK]{ctx}\n{stack_trace}")


def get_recent_logs(log_type='app', lines=50):
    """获取最近的日志"""
    log_file = {
        'app': APP_LOG,
        'error': ERROR_LOG,
        'perf': PERFORMANCE_LOG
    }.get(log_type, APP_LOG)
    
    if not os.path.exists(log_file):
        return f"日志文件不存在: {log_file}"
    
    try:
        with open(log_file, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
            return ''.join(all_lines[-lines:])
    except Exception as e:
        return f"读取日志失败: {e}"


def clear_old_logs(days=7):
    """清理旧日志文件"""
    import time
    
    cutoff = time.time() - (days * 24 * 60 * 60)
    
    for filename in os.listdir(LOG_DIR):
        filepath = os.path.join(LOG_DIR, filename)
        if os.path.isfile(filepath):
            if os.path.getmtime(filepath) < cutoff:
                try:
                    os.remove(filepath)
                    app_logger.info(f"[CLEANUP] 删除旧日志: {filename}")
                except Exception as e:
                    error_logger.error(f"[CLEANUP] 删除失败 {filename}: {e}")


class PerformanceMonitor:
    """性能监控上下文管理器"""
    
    def __init__(self, operation_name):
        self.operation = operation_name
        self.start_time = None
    
    def __enter__(self):
        self.start_time = datetime.now()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = (datetime.now() - self.start_time).total_seconds() * 1000
        
        if exc_type:
            log_performance(self.operation, duration, f"FAILED: {exc_type.__name__}")
        else:
            log_performance(self.operation, duration)
        
        return False  # 不吞掉异常


def init_logging():
    """初始化日志系统"""
    app_logger.info("="*60)
    app_logger.info("番茄钟应用启动")
    app_logger.info(f"Python: {sys.version}")
    app_logger.info(f"工作目录: {os.getcwd()}")
    app_logger.info("="*60)
    
    # 清理旧日志
    clear_old_logs()


if __name__ == "__main__":
    # 测试日志系统
    init_logging()
    
    log_app_event("TEST", "日志系统测试")
    log_state_change("Timer", "stopped", "running")
    
    try:
        raise ValueError("测试异常")
    except Exception as e:
        log_exception("TEST", e, "测试上下文")
    
    with PerformanceMonitor("test_operation"):
        import time
        time.sleep(0.1)
    
    print("\n最近的日志:")
    print(get_recent_logs('app', 10))
