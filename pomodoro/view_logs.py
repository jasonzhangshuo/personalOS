#!/usr/bin/env python3
"""
日志查看工具
方便查看和分析应用日志
"""

import os
import sys
from datetime import datetime, timedelta

LOG_DIR = os.path.expanduser("~/.pomodoro_logs")


def print_help():
    """打印帮助信息"""
    print("""
番茄钟日志查看工具

用法: python view_logs.py [命令] [参数]

命令:
    app [行数]       查看应用日志 (默认 50 行)
    error [行数]     查看错误日志 (默认 50 行)
    perf [行数]      查看性能日志 (默认 50 行)
    follow           实时跟踪日志 (类似 tail -f)
    today            查看今天的所有日志
    errors           查看所有错误
    grep <关键词>    搜索日志
    clear            清空所有日志
    path             显示日志目录路径
    
示例:
    python view_logs.py app 100          # 查看最近 100 行应用日志
    python view_logs.py follow           # 实时跟踪
    python view_logs.py grep "崩溃"       # 搜索关键词
    python view_logs.py today            # 查看今天的日志
""")


def view_log(log_type='app', lines=50):
    """查看指定类型的日志"""
    log_files = {
        'app': 'app.log',
        'error': 'error.log',
        'perf': 'performance.log'
    }
    
    filename = log_files.get(log_type, 'app.log')
    filepath = os.path.join(LOG_DIR, filename)
    
    if not os.path.exists(filepath):
        print(f"日志文件不存在: {filepath}")
        return
    
    print(f"=== {filename} (最近 {lines} 行) ===\n")
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
            target_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
            for line in target_lines:
                print(line.rstrip())
    except Exception as e:
        print(f"读取日志失败: {e}")


def follow_logs():
    """实时跟踪日志"""
    import time
    
    app_log = os.path.join(LOG_DIR, 'app.log')
    error_log = os.path.join(LOG_DIR, 'error.log')
    
    print("实时跟踪日志 (按 Ctrl+C 退出)...")
    print("="*60)
    
    # 获取当前文件大小
    app_pos = os.path.getsize(app_log) if os.path.exists(app_log) else 0
    error_pos = os.path.getsize(error_log) if os.path.exists(error_log) else 0
    
    try:
        while True:
            # 检查应用日志
            if os.path.exists(app_log):
                current_size = os.path.getsize(app_log)
                if current_size > app_pos:
                    with open(app_log, 'r', encoding='utf-8') as f:
                        f.seek(app_pos)
                        new_content = f.read()
                        if new_content:
                            print(new_content, end='')
                    app_pos = current_size
            
            # 检查错误日志
            if os.path.exists(error_log):
                current_size = os.path.getsize(error_log)
                if current_size > error_pos:
                    with open(error_log, 'r', encoding='utf-8') as f:
                        f.seek(error_pos)
                        new_content = f.read()
                        if new_content:
                            print(f"\033[91m{new_content}\033[0m", end='')  # 红色显示错误
                    error_pos = current_size
            
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n\n已退出跟踪")


def view_today():
    """查看今天的日志"""
    today = datetime.now().strftime('%Y-%m-%d')
    print(f"=== 今天的日志 ({today}) ===\n")
    
    for log_type in ['app', 'error', 'perf']:
        filepath = os.path.join(LOG_DIR, f'{log_type}.log')
        if os.path.exists(filepath):
            print(f"\n--- {log_type}.log ---")
            with open(filepath, 'r', encoding='utf-8') as f:
                for line in f:
                    if today in line:
                        print(line.rstrip())


def view_errors():
    """查看所有错误"""
    error_log = os.path.join(LOG_DIR, 'error.log')
    
    if not os.path.exists(error_log):
        print("错误日志不存在")
        return
    
    print("=== 所有错误记录 ===\n")
    with open(error_log, 'r', encoding='utf-8') as f:
        content = f.read()
        if content.strip():
            print(content)
        else:
            print("暂无错误记录")


def grep_logs(keyword):
    """搜索日志"""
    print(f"=== 搜索关键词: '{keyword}' ===\n")
    
    found = False
    for log_type in ['app', 'error', 'perf']:
        filepath = os.path.join(LOG_DIR, f'{log_type}.log')
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                for i, line in enumerate(lines, 1):
                    if keyword in line:
                        if not found:
                            found = True
                        print(f"[{log_type}:{i}] {line.rstrip()}")
    
    if not found:
        print(f"未找到包含 '{keyword}' 的日志")


def clear_logs():
    """清空日志"""
    confirm = input("确定要清空所有日志吗? (yes/no): ")
    if confirm.lower() == 'yes':
        for filename in ['app.log', 'error.log', 'performance.log']:
            filepath = os.path.join(LOG_DIR, filename)
            if os.path.exists(filepath):
                try:
                    os.remove(filepath)
                    print(f"已删除: {filename}")
                except Exception as e:
                    print(f"删除失败 {filename}: {e}")
        print("日志清理完成")
    else:
        print("已取消")


def show_path():
    """显示日志路径"""
    print(f"日志目录: {LOG_DIR}")
    print("\n日志文件:")
    for filename in ['app.log', 'error.log', 'performance.log']:
        filepath = os.path.join(LOG_DIR, filename)
        if os.path.exists(filepath):
            size = os.path.getsize(filepath)
            print(f"  {filename}: {size/1024:.1f} KB")
        else:
            print(f"  {filename}: 不存在")


def main():
    if len(sys.argv) < 2:
        # 默认显示应用日志
        view_log('app', 50)
        return
    
    command = sys.argv[1].lower()
    
    if command == 'help' or command == '-h':
        print_help()
    
    elif command == 'app':
        lines = int(sys.argv[2]) if len(sys.argv) > 2 else 50
        view_log('app', lines)
    
    elif command == 'error':
        lines = int(sys.argv[2]) if len(sys.argv) > 2 else 50
        view_log('error', lines)
    
    elif command == 'perf':
        lines = int(sys.argv[2]) if len(sys.argv) > 2 else 50
        view_log('perf', lines)
    
    elif command == 'follow':
        follow_logs()
    
    elif command == 'today':
        view_today()
    
    elif command == 'errors':
        view_errors()
    
    elif command == 'grep':
        if len(sys.argv) < 3:
            print("请提供搜索关键词")
            return
        grep_logs(sys.argv[2])
    
    elif command == 'clear':
        clear_logs()
    
    elif command == 'path':
        show_path()
    
    else:
        print(f"未知命令: {command}")
        print("使用 'help' 查看帮助")


if __name__ == "__main__":
    main()
