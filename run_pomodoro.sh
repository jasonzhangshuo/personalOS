#!/bin/bash
# 从仓库根目录用虚拟环境启动番茄钟（含今日计划 HTTP）
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "正在创建虚拟环境并安装依赖…"
  python3 -m venv .venv
  .venv/bin/pip install -r pomodoro/requirements.txt
fi
cd pomodoro && exec ../.venv/bin/python app.py --http 8766
