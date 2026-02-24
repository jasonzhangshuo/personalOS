#!/usr/bin/env bash
# 运行 macuitest 菜单 UI 测试
# 使用前：1) 先在一个终端里启动番茄钟: python app.py
#         2) 系统设置 → 隐私与安全性 → 辅助功能 → 勾选 终端/Cursor
set -e
cd "$(dirname "$0")/.."
if [[ ! -d .venv ]]; then
  echo "请先创建 venv: python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi
source .venv/bin/activate
echo "运行菜单 UI 测试（需已启动番茄钟并授权辅助功能）..."
if python -c "import pytest" 2>/dev/null; then
  python -m pytest tests/test_menu_ui_macuitest.py -v "$@"
else
  python -m unittest tests.test_menu_ui_macuitest -v "$@"
fi
