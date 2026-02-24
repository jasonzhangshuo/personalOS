# 番茄钟深度测试用例

## Overview

- **Feature**: 番茄钟（Pomodoro）菜单栏应用 - 已实现功能深度测试
- **Requirements Source**: `pomodoro/已实现功能.md`
- **Test Coverage**: 计时核心、时长配置、提醒、全屏休息、智能提醒、配置持久化、日志与诊断、边界与异常
- **Last Updated**: 2026-02-08

---

## 测试环境准备

```bash
cd ~/personalOS/pomodoro
source .venv/bin/activate

# 清除配置，确保干净测试环境（按需执行）
rm -f ~/.pomodoro_config.json

# 测试模式（1 分钟专注/休息，便于快速验证）
export TEST_MODE=1
```

---

## Test Case Categories

### 1. Functional Tests（功能测试）

覆盖正常用户流程与已实现功能清单中的核心功能。

#### TC-F-001: 应用启动与菜单栏显示
- **Requirement**: 一、基础功能 - 计时核心 / 菜单栏倒计时
- **Priority**: High
- **Preconditions**:
  - 无残留锁文件 `~/.pomodoro_app.lock`（或应用已退出）
  - 可选：已删除 `~/.pomodoro_config.json` 以验证默认配置
- **Test Steps**:
  1. 运行 `python app.py`
  2. 观察菜单栏图标与标题
  3. 点击菜单栏，检查菜单项是否完整
- **Expected Results**:
  - 菜单栏显示 `25:00`（或默认专注时长，如 `TEST_MODE=1` 则为 `01:00`）
  - 菜单包含：开始、暂停、重置、专注时长(15/20/25/30/45/60)、休息时长(3/5/10/15)、全屏休息、智能提醒、退出
  - 无报错弹窗或控制台崩溃
- **Postconditions**: 应用处于「未开始」状态，阶段为 focus

#### TC-F-002: 开始计时并倒计时递减
- **Requirement**: 一、1.1 开始计时
- **Priority**: High
- **Preconditions**: 应用已启动
- **Test Steps**:
  1. 点击「开始」
  2. 观察菜单栏标题每秒变化
  3. 持续观察至少 10 秒（或测试模式下至 00:55 左右）
- **Expected Results**:
  - 倒计时从当前专注时长开始递减（如 25:00 → 24:59 → …）
  - 每秒更新一次，格式为 `MM:SS`
- **Postconditions**: `_running=True`，`_phase=focus`

#### TC-F-003: 暂停计时
- **Requirement**: 一、1.1 暂停计时
- **Priority**: High
- **Preconditions**: 已开始计时
- **Test Steps**:
  1. 点击「暂停」
  2. 等待 5 秒
  3. 再次观察菜单栏
- **Expected Results**:
  - 倒计时停止，数字在 5 秒内不变
- **Postconditions**: `_running=False`，剩余秒数保持不变

#### TC-F-004: 暂停后继续
- **Requirement**: 一、1.1 计时核心
- **Priority**: High
- **Preconditions**: 已暂停
- **Test Steps**:
  1. 点击「开始」
  2. 观察倒计时是否从暂停处继续递减
- **Expected Results**:
  - 从暂停时的剩余时间继续递减，无跳变
- **Postconditions**: `_running=True`

#### TC-F-005: 重置计时
- **Requirement**: 一、1.1 重置计时
- **Priority**: High
- **Preconditions**: 已开始或已暂停
- **Test Steps**:
  1. 点击「重置」
  2. 观察菜单栏
- **Expected Results**:
  - 菜单栏显示当前阶段的完整时长（如 focus 25:00 或 01:00）
  - 计时停止
- **Postconditions**: `_running=False`，`_remaining_seconds` 恢复为当前阶段总秒数

#### TC-F-006: 阶段切换（专注→休息→专注）
- **Requirement**: 一、1.1 阶段切换、自动循环
- **Priority**: High
- **Preconditions**: 测试模式 `TEST_MODE=1`，全屏休息可开可关
- **Test Steps**:
  1. 开启全屏休息时：开始 → 等待专注结束 → 全屏休息出现 → 等待休息结束或点击「结束休息」
  2. 关闭全屏休息时：开始 → 等待专注结束 → 观察是否仅通知并自动进入休息倒计时 → 等待休息结束
  3. 观察是否自动进入下一轮专注
- **Expected Results**:
  - 专注结束：系统通知「专注结束」+ 提示音；若全屏休息开启则出现全屏遮罩，否则直接进入休息倒计时
  - 休息结束：系统通知「休息结束」+ 提示音；自动进入专注阶段并显示专注时长
- **Postconditions**: `_phase=focus`，可再次「开始」

#### TC-F-007: 专注时长选项与持久化
- **Requirement**: 一、1.2 专注时长选项、配置持久化
- **Priority**: High
- **Preconditions**: 应用已启动
- **Test Steps**:
  1. 依次选择「专注 15 分钟」「专注 20 分钟」「专注 25/30/45/60 分钟」
  2. 每次选择后检查菜单栏标题与系统通知
  3. 退出应用后重新启动，检查默认显示
- **Expected Results**:
  - 每次选择后菜单栏显示对应时长（如 45:00）
  - 系统通知「已保存」（若实现）
  - 重启后显示上次选择的专注时长；配置保存在 `~/.pomodoro_config.json`
- **Postconditions**: 配置文件包含 `focus_minutes`

#### TC-F-008: 休息时长选项与持久化
- **Requirement**: 一、1.2 休息时长选项、配置持久化、默认配置
- **Priority**: High
- **Preconditions**: 应用已启动
- **Test Steps**:
  1. 选择「休息 3/5/10/15 分钟」
  2. 触发一次休息阶段（专注结束），观察休息倒计时时长
  3. 退出并重启，再次触发休息，确认时长一致
- **Expected Results**:
  - 休息阶段倒计时与所选时长一致
  - 配置持久化；默认 25 分钟专注、5 分钟休息
- **Postconditions**: 配置文件包含 `break_minutes`

#### TC-F-009: 全屏休息触发与界面
- **Requirement**: 二、全屏休息 - 触发机制、界面特性
- **Priority**: High
- **Preconditions**: 全屏休息已开启，测试模式
- **Test Steps**:
  1. 开始专注，等待 1 分钟结束
  2. 观察是否出现全屏遮罩
  3. 检查标题「休息时间」、提示语「让眼睛和大脑休息一下」、大号倒计时、圆形「结束休息」按钮
- **Expected Results**:
  - 全屏覆盖所有显示器；深色半透明背景；72pt 左右大号倒计时；结束按钮可点击
- **Postconditions**: 全屏窗口显示中

#### TC-F-010: 全屏休息结束（按钮与倒计时结束）
- **Requirement**: 二、2.3 交互逻辑
- **Priority**: High
- **Preconditions**: 全屏休息界面已显示
- **Test Steps**:
  1. 方式 A：点击「结束休息」
  2. 方式 B：不点击，等待休息倒计时结束
  3. 观察菜单栏与是否崩溃
- **Expected Results**:
  - 方式 A：全屏立即关闭，菜单栏显示专注时长（如 25:00），应用不崩溃
  - 方式 B：倒计时结束后全屏自动关闭，自动进入专注阶段
- **Postconditions**: `_in_fullscreen_break=False`，`_phase=focus`

#### TC-F-011: 全屏休息开关关闭时仅通知
- **Requirement**: 二、2.1 触发机制
- **Priority**: Medium
- **Preconditions**: 应用已启动，全屏休息已关闭
- **Test Steps**:
  1. 开始专注，等待专注结束
  2. 观察是否有全屏窗口
- **Expected Results**:
  - 仅系统通知 + 提示音，无全屏遮罩；直接进入休息倒计时（菜单栏显示休息时间）
- **Postconditions**: 无全屏窗口

#### TC-F-012: 智能提醒 - 工作 App 连续使用触发
- **Requirement**: 三、3.1 检测机制、3.3 提醒方式
- **Priority**: High
- **Preconditions**: 智能提醒开启，番茄钟未运行
- **Test Steps**:
  1. 打开白名单内 App（如 VS Code、Cursor、Terminal）
  2. 保持前台 5 分钟（或当前配置的 reminder_threshold）
  3. 观察通知与菜单栏
- **Expected Results**:
  - 系统通知「检测到你在专注工作」；菜单栏闪烁「💡 开始专注?」
- **Postconditions**: 无状态变更（仅提醒）

#### TC-F-013: 智能提醒 - 番茄钟运行时不提醒
- **Requirement**: 三、3.3 智能免打扰
- **Priority**: High
- **Preconditions**: 智能提醒开启，已点击「开始」
- **Test Steps**:
  1. 保持工作 App 前台超过阈值时间
  2. 观察是否有提醒
- **Expected Results**:
  - 无系统通知、无菜单栏闪烁
- **Postconditions**: 无

#### TC-F-014: 智能提醒开关
- **Requirement**: 三、3.4 开关控制
- **Priority**: Medium
- **Preconditions**: 应用已启动
- **Test Steps**:
  1. 关闭「智能提醒」，工作 5 分钟
  2. 再开启「智能提醒」，工作 5 分钟
  3. 检查菜单项勾选状态与是否提醒
- **Expected Results**:
  - 关闭时无提醒；开启后达到阈值有提醒；默认开启
- **Postconditions**: 配置中 `smart_reminder` 与 UI 一致

#### TC-F-015: 日志与诊断 - 日志写入与查看
- **Requirement**: 五、5.1 日志功能、5.2 诊断工具
- **Priority**: Medium
- **Preconditions**: 应用已运行并产生过操作（如开始/暂停）
- **Test Steps**:
  1. 执行 `python view_logs.py app`，检查是否有内容
  2. 执行 `python view_logs.py follow`，在另一终端操作应用，观察是否有新日志
  3. 执行 `python view_logs.py grep "TIMER"`（或其它关键词）
- **Expected Results**:
  - 能读取 `~/.pomodoro_logs/app.log`；follow 能实时输出；grep 能过滤
- **Postconditions**: 无

#### TC-F-016: 运行单元测试
- **Requirement**: 五、5.2 自动化测试
- **Priority**: Medium
- **Preconditions**: 无
- **Test Steps**:
  1. 运行 `python run_tests.py`
  2. 查看输出
- **Expected Results**:
  - 所有已实现的单元测试通过，无未处理异常
- **Postconditions**: 无

---

### 2. Edge Case Tests（边界与边界条件）

#### TC-E-001: 专注时长边界 1 分钟与 99 分钟
- **Requirement**: 一、1.2 时长配置（config 钳位 1–99）
- **Priority**: High
- **Preconditions**: 可手动编辑 `~/.pomodoro_config.json` 或通过代码/API 设置
- **Test Steps**:
  1. 将 `focus_minutes` 设为 1，启动应用，开始计时，观察倒计时是否为 01:00
  2. 将 `focus_minutes` 设为 99，重启应用，观察是否为 99:00
  3. 将 `focus_minutes` 设为 0 或 100，重启应用
- **Expected Results**:
  - 1 与 99 显示正确；0/100 被钳位到 1 或 99（与 config 实现一致）
- **Postconditions**: 配置在有效范围内

#### TC-E-002: 休息时长边界 1 与 15 分钟
- **Requirement**: 一、1.2
- **Priority**: Medium
- **Preconditions**: 同上
- **Test Steps**:
  1. 设置 `break_minutes` 为 1 和 15，分别触发休息阶段验证
  2. 设置 `break_minutes` 为 0 或 20，重启应用
- **Expected Results**:
  - 1/15 分钟休息正确；越界值被钳位（config 为 1–99）
- **Postconditions**: 无

#### TC-E-003: 提醒阈值与冷却边界
- **Requirement**: 三、3.1 连续使用检测、冷却机制
- **Priority**: Medium
- **Preconditions**: 可编辑配置：`reminder_threshold`（1–60）、`reminder_cooldown`（5–120）
- **Test Steps**:
  1. 将 `reminder_threshold` 设为 1，工作 1 分钟后检查是否提醒
  2. 将 `reminder_cooldown` 设为 5，触发一次提醒后 5 分钟内再工作，确认 5 分钟内不重复提醒
  3. 设置越界值（如 threshold=0, cooldown=1）后启动应用
- **Expected Results**:
  - 阈值/冷却在文档范围内生效；越界被钳位到 1–60 和 5–120
- **Postconditions**: 无

#### TC-E-004: 快速连续开始/暂停/重置
- **Requirement**: 一、计时核心（防抖与状态一致）
- **Priority**: High
- **Test Steps**:
  1. 快速连续点击「开始」「暂停」「开始」「暂停」多次（约 10 次）
  2. 再快速「重置」「开始」「暂停」「重置」
  3. 观察是否崩溃、菜单栏是否与状态一致
- **Expected Results**:
  - 无崩溃；最终状态与最后一次操作一致；无重复 timer 或闪烁
- **Postconditions**: 状态一致

#### TC-E-005: 倒计时到 00:00 的瞬间
- **Requirement**: 一、1.1 阶段切换
- **Priority**: High
- **Preconditions**: 测试模式
- **Test Steps**:
  1. 开始计时，等待至 00:01
  2. 再等 2 秒，观察是否触发阶段结束并切换
  3. 观察是否有双次通知或重复全屏
- **Expected Results**:
  - 仅在 00:00 时触发一次；正确进入休息或专注；无重复回调
- **Postconditions**: 进入下一阶段

#### TC-E-006: 多显示器全屏休息只响应一次关闭
- **Requirement**: 二、2.3 多显示器支持（只有一个窗口响应回调）
- **Priority**: High
- **Preconditions**: 连接多个显示器
- **Test Steps**:
  1. 触发全屏休息（每个显示器一个窗口）
  2. 点击任意一个「结束休息」按钮
  3. 观察是否只关闭一次、是否只触发一次回调、是否崩溃
- **Expected Results**:
  - 所有全屏窗口关闭；`on_break_finish` 只执行一次；应用不崩溃
- **Postconditions**: `_break_finish_called=True`，无重复切换

#### TC-E-007: 专注结束时立即点击「开始」的竞态
- **Requirement**: 一、阶段切换与 timer 重启
- **Priority**: Medium
- **Test Steps**:
  1. 测试模式，专注 1 分钟
  2. 专注结束进入休息（无全屏或全屏关闭后），在休息倒计时显示后立即点击「开始」
  3. 观察休息是否正常计时、是否有异常
- **Expected Results**:
  - 休息倒计时正常进行或正确响应「开始」，无崩溃
- **Postconditions**: 状态一致

#### TC-E-008: 配置变更在运行中是否生效
- **Requirement**: 一、1.2 配置
- **Priority**: Low
- **Test Steps**:
  1. 开始专注后，在菜单中修改「专注 45 分钟」或「休息 10 分钟」
  2. 观察当前周期是否立即变化，还是下一周期生效
  3. 重置后再次开始，确认新时长生效
- **Expected Results**:
  - 当前周期可能不变，下一周期或重置后使用新配置；文档/实现一致即可
- **Postconditions**: 配置已保存

#### TC-E-009: 菜单栏闪烁不重复触发
- **Requirement**: 六、已知问题 - 菜单栏闪烁重复触发已修复
- **Priority**: High
- **Test Steps**:
  1. 智能提醒开启，番茄钟未运行
  2. 连续使用工作 App 超过阈值，或多次切换前后台触发多次检测
  3. 观察闪烁是否只按预期次数（如 3 次）结束，无无限循环或重复触发
- **Expected Results**:
  - 闪烁有限次后恢复原标题；无重复触发
- **Postconditions**: 无

#### TC-E-010: 日志轮转与旧日志清理
- **Requirement**: 五、5.1 日志轮转、旧日志清理
- **Priority**: Low
- **Test Steps**:
  1. 若可配置，将单文件大小设小或时间设短，或等待 5MB/7 天
  2. 检查 `~/.pomodoro_logs/` 下是否有轮转文件（如 app.log.1）及 7 天前日志是否被删
- **Expected Results**:
  - 5MB 轮转、保留 5 个备份；7 天前日志被清理（若已实现）
- **Postconditions**: 无

---

### 3. Error Handling Tests（错误处理）

#### TC-ERR-001: 配置文件缺失
- **Requirement**: 一、1.2 配置持久化、默认配置
- **Priority**: High
- **Preconditions**: 删除 `~/.pomodoro_config.json`
- **Test Steps**:
  1. 启动应用
  2. 观察菜单栏与配置项
- **Expected Results**:
  - 应用正常启动；使用默认专注 25、休息 5、全屏休息与智能提醒默认开启
- **Postconditions**: 启动后可能创建新配置文件

#### TC-ERR-002: 配置文件 JSON 格式错误
- **Requirement**: 配置健壮性
- **Priority**: High
- **Test Steps**:
  1. 将 `~/.pomodoro_config.json` 内容改为 `{ invalid json }` 或 `""`
  2. 启动应用
- **Expected Results**:
  - 应用正常启动，使用默认配置；不崩溃
- **Postconditions**: 可选：覆盖为有效 JSON

#### TC-ERR-003: 配置文件部分字段缺失或类型错误
- **Requirement**: config.load() 容错
- **Priority**: High
- **Test Steps**:
  1. 写入 `{}` 或 `{"focus_minutes": "twenty"}` 或仅 `{"focus_minutes": 25}`（缺 break_minutes 等）
  2. 启动应用
- **Expected Results**:
  - 应用启动；缺失字段用默认值；错误类型被忽略或钳位
- **Postconditions**: 无

#### TC-ERR-004: 配置文件只读或目录不可写
- **Requirement**: 配置保存失败处理
- **Priority**: Medium
- **Test Steps**:
  1. 删除配置文件，创建 `~/.pomodoro_config.json` 并 chmod 444；或使 home 只读（若可行）
  2. 启动应用并修改专注时长
  3. 观察是否提示失败或静默降级，应用不崩溃
- **Expected Results**:
  - 保存失败时应用不崩溃；可选：通知用户
- **Postconditions**: 恢复权限

#### TC-ERR-005: 全屏休息关闭时崩溃（历史问题）
- **Requirement**: 六、全屏休息关闭崩溃已修复
- **Priority**: High
- **Test Steps**:
  1. 触发全屏休息
  2. 点击「结束休息」或等待倒计时结束
  3. 多次重复（如 3 次）
- **Expected Results**:
  - 每次关闭均不崩溃
- **Postconditions**: 无

#### TC-ERR-006: Timer 重启问题（历史问题）
- **Requirement**: 六、Timer 重启问题已修复
- **Priority**: High
- **Test Steps**:
  1. 测试模式：专注结束 → 休息（无全屏或全屏关闭后）→ 休息结束
  2. 观察下一轮专注是否自动开始计时（菜单栏数字递减）
  3. 再执行 1–2 轮
- **Expected Results**:
  - 每轮休息结束后专注 timer 正常启动，无卡在 25:00 不动
- **Postconditions**: 无

#### TC-ERR-007: 单实例锁
- **Requirement**: 技术架构 - 单实例
- **Priority**: Medium
- **Test Steps**:
  1. 启动第一个应用实例
  2. 不退出，再次运行 `python app.py`
  3. 观察是否提示已运行或退出，且仅一个实例在菜单栏
- **Expected Results**:
  - 第二个进程退出或提示；仅一个实例运行
- **Postconditions**: 无

#### TC-ERR-008: 日志目录不可写
- **Requirement**: 五、日志系统
- **Priority**: Low
- **Test Steps**:
  1. 将 `~/.pomodoro_logs` 改为只读或删除后创建为文件（导致无法创建目录）
  2. 启动应用并触发若干操作
- **Expected Results**:
  - 应用不崩溃；日志可能写 stderr 或跳过；run_tests 仍可运行
- **Postconditions**: 恢复目录

---

### 4. State Transition Tests（状态转换）

#### TC-ST-001: 状态组合 - 未开始 → 运行中 → 暂停 → 运行中 → 重置
- **Requirement**: 一、1.1 计时核心
- **Priority**: High
- **Test Steps**:
  1. 确认初始为「未开始」，标题为完整时长
  2. 开始 → 确认在运行
  3. 暂停 → 确认停止
  4. 再开始 → 确认继续
  5. 重置 → 确认回到完整时长且停止
- **Expected Results**:
  - 每步菜单栏与内部状态一致；无残留 timer
- **Postconditions**: 未开始、focus 阶段

#### TC-ST-002: 状态组合 - 专注运行中 → 结束 → 休息（无全屏）→ 休息结束 → 专注
- **Requirement**: 一、阶段切换、自动循环
- **Priority**: High
- **Preconditions**: 全屏休息关闭
- **Test Steps**:
  1. 开始专注，等待结束
  2. 观察进入休息倒计时
  3. 等待休息结束
  4. 观察是否自动显示专注时长并可再次开始
- **Expected Results**:
  - focus → break → focus；通知与提示音各一次；timer 在每阶段正确运行
- **Postconditions**: focus，可开始

#### TC-ST-003: 状态组合 - 专注 → 全屏休息 → 结束休息 → 专注
- **Requirement**: 二、2.3 关闭后自动切换到专注阶段
- **Priority**: High
- **Test Steps**:
  1. 全屏休息开启，开始专注，等待结束
  2. 全屏出现后点击「结束休息」
  3. 观察菜单栏是否为专注时长且可点击「开始」
  4. 点击「开始」确认专注计时
- **Expected Results**:
  - 全屏关闭后 `_phase=focus`，标题正确；可正常开始下一轮专注
- **Postconditions**: focus，未运行

#### TC-ST-004: 全屏休息开关切换后的下一周期
- **Requirement**: 二、2.1 菜单栏「全屏休息」开关
- **Priority**: Medium
- **Test Steps**:
  1. 开启全屏休息，完成一轮专注→休息（全屏）→关闭
  2. 关闭全屏休息，再完成一轮专注→休息
  3. 再开启全屏休息，再完成一轮
- **Expected Results**:
  - 开关状态与当轮是否全屏一致；配置持久化
- **Postconditions**: 配置与 UI 一致

#### TC-ST-005: 智能提醒开关与监控启停
- **Requirement**: 三、3.4 开关控制
- **Priority**: Medium
- **Test Steps**:
  1. 关闭智能提醒，确认工作 5 分钟无提醒
  2. 开启智能提醒，确认一段时间后有提醒
  3. 再次关闭，确认无新提醒
  4. 重启应用，确认开关状态与配置一致
- **Expected Results**:
  - 开关与提醒行为一致；重启后状态保持
- **Postconditions**: 无

#### TC-ST-006: 运行中修改专注/休息时长
- **Requirement**: 一、1.2 配置
- **Priority**: Low
- **Test Steps**:
  1. 开始专注
  2. 在菜单中修改「专注 45 分钟」「休息 10 分钟」
  3. 重置后检查显示是否为 45:00
  4. 完成一轮专注与休息，确认休息为 10 分钟
- **Expected Results**:
  - 保存成功；重置或下一周期使用新值
- **Postconditions**: 配置已更新

---

## Test Coverage Matrix

| 已实现功能章节 | 对应测试用例 | 覆盖状态 |
|----------------|-------------|----------|
| 一、1.1 计时核心（开始/暂停/重置/阶段切换/自动循环） | TC-F-002～006, TC-F-006, TC-E-004/005, TC-ERR-006, TC-ST-001/002 | ✓ 完整 |
| 一、1.2 时长配置（专注/休息选项、持久化、默认） | TC-F-007/008, TC-E-001/002/008, TC-ERR-001/002/003, TC-ST-006 | ✓ 完整 |
| 一、1.3 提醒功能（系统通知、提示音、菜单栏倒计时） | TC-F-002, TC-F-006, TC-F-009/010/011 | ✓ 完整 |
| 二、全屏休息（触发、界面、交互、多显示器） | TC-F-009/010/011, TC-E-006, TC-ERR-005, TC-ST-003/004 | ✓ 完整 |
| 三、智能提醒（检测、白名单、冷却、提醒方式、开关） | TC-F-012/013/014, TC-E-003/009, TC-ST-005 | ✓ 完整 |
| 四、技术架构（单实例等） | TC-ERR-007 | ✓ 覆盖 |
| 五、日志与诊断 | TC-F-015/016, TC-E-010, TC-ERR-008 | ✓ 完整 |
| 六、已知问题（闪烁、Timer、多显、崩溃） | TC-E-006/009, TC-ERR-005/006 | ✓ 完整 |

---

## Notes

- **测试模式**：建议大部分需要「等待倒计时结束」的用例在 `TEST_MODE=1` 下执行（专注/休息各 1 分钟），以缩短回归时间。
- **自动化程度**：部分用例（如菜单栏点击、全屏按钮）需人工或 UI 自动化（如 AppleScript/辅助功能）；`run_tests.py` 可用于单元级与部分集成。
- **环境**：macOS 菜单栏与 PyObjC 全屏窗口依赖图形环境，CI 中需带显示或使用 mock。
- **假设**：配置文件路径固定为 `~/.pomodoro_config.json`；日志目录为 `~/.pomodoro_logs/`；工作 App 白名单与文档一致。

---

## 测试通过标准（深度）

| 等级 | 要求 |
|------|------|
| P0（必须通过） | TC-F-001～006, TC-F-009/010, TC-F-012/013, TC-E-004/005/006/009, TC-ERR-001/002/005/006 |
| P1（高） | TC-F-007/008/011/014, TC-E-001/002/003, TC-ERR-003/007, TC-ST-001～005 |
| P2（中） | TC-F-015/016, TC-E-007/010, TC-ERR-004/008, TC-ST-006 |
| P3（低） | TC-E-008 |

文件路径：`pomodoro/tests/pomodoro-deep-test-cases.md`
