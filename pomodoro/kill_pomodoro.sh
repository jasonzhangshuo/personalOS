#!/bin/bash
# 结束所有 Pomodoro 相关进程（菜单栏卡住、出现多个时用）

LOCK_FILE="$HOME/.pomodoro_app.lock"

# 1. 若存在锁文件，结束锁里记录的进程
if [ -f "$LOCK_FILE" ]; then
  PID=$(cat "$LOCK_FILE" 2>/dev/null | tr -d ' ')
  if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
    echo "结束进程 PID: $PID"
    kill -9 "$PID" 2>/dev/null
  fi
  rm -f "$LOCK_FILE"
fi

# 2. 只结束「命令行里只有 app.py」的进程（避免误杀别的 app.main 等）
# macOS 上进程名常为 Python（大写），匹配: Python app.py 或 .../pomodoro/... app.py
pgrep -fl "Python.*app\.py" 2>/dev/null | while read -r pid _; do
  [ -n "$pid" ] && kill -9 "$pid" 2>/dev/null && echo "已结束 PID: $pid"
done
pkill -9 -f "pomodoro.*app\.py" 2>/dev/null && echo "已按 pomodoro+app.py 结束"
pkill -9 -f " Python app\.py$" 2>/dev/null && echo "已按 'Python app.py' 结束"

# 3. 等 1 秒再查（避免刚杀掉的进程仍出现在列表里）
sleep 1
if pgrep -f "Python app\.py" >/dev/null 2>&1 || pgrep -f "pomodoro.*app\.py" >/dev/null 2>&1; then
  echo "仍有 Pomodoro 相关进程（若状态含 Z 则为僵尸，已死，可忽略）："
  ps aux | grep -E "[Pp]ython.*app\.py" | grep -v grep || true
else
  echo "Pomodoro 相关进程已全部结束。"
fi
