# Pomodoro（Flow 式初级番茄钟）

Mac 菜单栏番茄钟，参考 [Flow](https://flowapp.info/) 的形态与交互。

## 功能（初级版）

- 菜单栏显示倒计时（如 `25:00`）
- 点击菜单栏：开始 / 暂停 / 重置 / 专注时长 / 休息时长 / 退出
- **设置**：直接从菜单选专注时长（15/20/25/30/45/60 分钟）和休息时长（3/5/10/15 分钟）
- 到时提醒（通知 + 系统提示音）
- **全屏休息**（Phase 1）：专注结束时自动显示全屏休息界面，覆盖所有屏幕，显示倒计时和激励语

## 环境与运行

- **系统**：macOS
- **Python**：3.8+

```bash
cd pomodoro
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

（若系统 Python 受 PEP 668 限制，用 venv 安装依赖后再运行。）

**测试模式**（专注/休息各 1 分钟，便于测到时提醒）：
```bash
TEST_MODE=1 python app.py
```

## 若出现两个图标或退不掉

先试菜单栏里点 **Pomodoro → 退出**。若无效或出现多个 25:00，在终端**强制结束所有本应用进程**：

```bash
pkill -9 -f "python.*app.py"
```

再重新运行一次 `python app.py` 即可。

**查看日志**（排查错误或实时跟踪）：
```bash
cd pomodoro
python view_logs.py error   # 查看错误
python view_logs.py follow  # 实时跟踪日志
```

## 打包为 .app

在项目目录下（已激活 venv）：

```bash
pip install py2app
python setup.py py2app -A
```

**`-A`（alias 模式）**：生成的 `dist/Pomodoro.app` 会调用本机 Python，体积小、构建稳定。双击即可运行（仅菜单栏，不占 Dock）。配置仍保存在 `~/.pomodoro_config.json`。

若需要**完全独立**的 .app（不依赖已安装的 Python），可试 `python setup.py py2app`（无 `-A`）；若报错先删掉 `build`、`dist` 再重试。

## 全屏休息功能

专注时间结束后，自动显示全屏休息界面：
- 覆盖所有连接的显示器
- 深色半透明背景
- 大号倒计时显示
- 显示休息提示语
- 点击「结束休息」按钮可提前结束

**开关控制**：在菜单栏中点击「全屏休息」可开启/关闭此功能

**测试全屏休息**（10秒快速测试）：
```bash
TEST_MODE=1 python app.py
```

## 智能提醒功能（Phase 2）

自动检测工作类 App 使用，提醒开启番茄钟：
- 监控 VS Code、Cursor、Terminal、Chrome 等工作 App
- 连续使用 **5分钟** 后，菜单栏闪烁提醒
- 同时显示系统通知
- **30分钟** 冷却期，避免过度打扰
- 如果番茄钟已在运行，不会提醒

**支持的工作 App**：
Xcode、VS Code、Cursor、Terminal、iTerm2、Chrome、Safari、Arc、Notion、Figma、Slack、Zoom 等

**开关控制**：菜单栏点击「智能提醒」可开启/关闭

**工作原理**：
```
打开 VS Code 写代码
        ↓
  连续使用 5 分钟
        ↓
菜单栏闪烁 "💡 开始专注?"
系统通知：检测到你在专注工作
```

## 手机控制

**方式 1：启动时加 `--http` 参数**

```bash
python app.py --http 8766
```

启动后，菜单栏会显示 `WS: 8766`。

**手机访问**：

1. 获取电脑局域网 IP：
   ```bash
   ifconfig | grep "inet " | grep -v 127.0.0.1
   ```
   例如：`192.168.1.100`

2. 手机浏览器打开：
   ```
   http://192.168.1.100:8766/
   ```

3. 手机上会显示大号计时器，可以点「开始/暂停/重置」，也可以改专注/休息时长。

**注意**：
- 电脑和手机必须在同一个 WiFi 下
- 如果电脑有防火墙，可能会弹窗请求「允许网络连接」，要点「允许」
- HTTP 服务器默认监听 `0.0.0.0:8766`，即所有网卡

## 今日计划窗口回归测试

用于防止“关闭窗口后崩溃”问题回归，执行自动冒烟：

```bash
cd pomodoro
source .venv/bin/activate
python scripts/test_schedule_window_smoke.py
```

预期输出包含：
- `SMOKE step1: open`
- `SMOKE step2: close`
- `SMOKE step3: reopen`
- `SMOKE step4: close`

若命令正常退出（exit code 0）且无 `Segmentation fault` / `trace trap`，表示该回归项通过。

## 今日计划数据入口（动态）

当前默认按北京时间按日读取：

- `data/tomorrow_plan/YYYY-MM-DD.md`

读取优先级：

1. `POMODORO_SCHEDULE_PATH`（环境变量显式指定）
2. `data/tomorrow_plan/YYYY-MM-DD.md`（推荐长期入口）
3. `~/.pomodoro_today_schedule.json`（兼容旧入口）
4. `data/today_schedule_mock.json`（兜底演示）

说明：

- Markdown 计划支持表格格式（`时间` / `任务` / 可选 `状态`）。
- `状态` 含“取消/❌/跳过”的行会自动忽略。
- 单点时间（如 `18:00`）默认按 30 分钟任务处理。

## 项目说明

- 当前业务规范：`docs/今日计划-执行优先业务规范.md`
- 文档导航入口：`docs/README.md`
- 历史文档归档：`archive/`
