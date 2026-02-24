# 番茄钟 · 本地菜单自动化

## 为什么 GitHub 上跑不了「模拟点击」？

- GitHub Actions 的 macOS  runner **没有真实图形界面**（无显示器、无菜单栏），所以：
  - 没法启动番茄钟的菜单栏界面；
  - 也没法用 AppleScript / 辅助功能去「点菜单」。
- 能在 CI 里稳定跑的只有：**不依赖界面的测试**（例如 `test_config_boundary.py`、HTTP API 测试）。

所以：**菜单相关的检查只能在你本机跑**，用下面这一套脚本可以少动手、一次跑完。

---

## 本机怎么用（模拟点击）

### 1. 授权辅助功能

第一次前要做一次：

- **系统设置** → **隐私与安全性** → **辅助功能**
- 勾选你用来跑脚本的 **终端**（Terminal / iTerm）或 **Cursor**（若在 Cursor 里执行）

否则 AppleScript 点不到菜单。

### 2. 先启动番茄钟

```bash
cd ~/personalOS/pomodoro
source .venv/bin/activate
python app.py
```

保持运行，不要关。

### 3. 跑菜单冒烟自动化

**再开一个终端**，在同一台机器上：

```bash
cd ~/personalOS/pomodoro
python scripts/automate_menu_smoke.py
```

脚本会依次：点「专注 25 分钟」→「开始」→「暂停」→「重置」→ 切专注/休息时长 → 开关「全屏休息」「智能提醒」→ 再切时长。  
跑完后你**目视确认**：菜单只一份、时长能切换、没崩溃即可。

只打印步骤不执行：

```bash
python scripts/automate_menu_smoke.py --dry-run
```

### 4. 只点某一个菜单项（自己写流程时用）

```bash
osascript scripts/click_menu_item.scpt "开始"
osascript scripts/click_menu_item.scpt "专注 45 分钟"
```

若番茄钟打成 **.app** 且进程名不是 `Python`，可传第二个参数：

```bash
osascript scripts/click_menu_item.scpt "开始" "Pomodoro"
```

---

## 5. macuitest 菜单 UI 测试（推荐）

用 [macuitest](https://github.com/andriykislitsyn/macuitest) 写的**可断言**菜单测试，覆盖：点击开始/暂停/重置、专注/休息时长、开关全屏/智能提醒后**菜单项数量不翻倍**。

**依赖**：已随 `pip install -r requirements.txt` 安装（含 macuitest）。

**步骤**：

1. 一个终端里启动番茄钟：`python app.py`
2. 另一终端执行：
   ```bash
   cd ~/personalOS/pomodoro
   source .venv/bin/activate
   pytest tests/test_menu_ui_macuitest.py -v
   ```
   或（不装 pytest 也可）：`python -m unittest tests.test_menu_ui_macuitest -v`  
   或：`bash scripts/run_menu_ui_tests.sh`

未启动番茄钟或未授权辅助功能时，用例会 Skip，不会报错。

---

## 小结

| 做什么           | 在哪做     | 怎么跑 |
|------------------|------------|--------|
| 配置边界 99→60 等 | 本机 / CI  | `python test_config_boundary.py` |
| 菜单点击 + 断言（无重复等） | **仅本机** | 先起番茄钟，再 `pytest tests/test_menu_ui_macuitest.py -v` |
| 菜单冒烟（只点不断言） | **仅本机** | 先起番茄钟，再 `python scripts/automate_menu_smoke.py` |
| 发版前完整检查   | 本机       | 边界测试 + macuitest 菜单测试 + 《发布前检查清单》目视项 |

这样你一个人也不用反复自己点，跑一遍脚本再快速看一眼就行。
