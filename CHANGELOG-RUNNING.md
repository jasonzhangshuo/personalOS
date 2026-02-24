# CHANGELOG-RUNNING

记录项目“实际发生的改动”，按日期追加。

## 2026-02-24

- 合并就绪检查点：核心冒烟通过（日志/配置/边界），治理文档已与当前实现对齐；macOS 相关用例（Timer/rumps/Cocoa）需在目标环境安装依赖后运行。
- 工作区当前未初始化 git，需在合并前执行 `git init` 或从已有远程 clone 后合并代码。

## 2026-02-23

- 今日任务全部完成后的阻碍/明日预览逻辑：当今日任务全部完成时，不再展示可操作任务列表；若尚未有明日规划文件则显示“期待第二天的规划，稍后再展示”阻碍界面并禁用所有任务操作；若已有明日规划文件（如晚间 9 点已生成）则显示“明日规划已就绪，明天再执行”及明日任务预览（只读），仍禁止执行（未到第二天）。
- `schedule_loader` 新增 `tomorrow_date_str()`、`has_tomorrow_plan_file()`；`get_today_schedule_for_api` 新增返回字段 `all_today_done`、`tomorrow_plan_available`、`tomorrow_date`、`tomorrow_tasks_preview`。
- 今日计划桌面窗口与网页端在 `all_today_done` 时统一展示阻碍或明日预览，并禁用开始/已完成/延后/更多/继续完成等操作。
- 修复「今日全部完成」不生效：`all_today_done` 改为「全部终态」（done 或 abandoned），`current_task_at` 不再把已放弃任务当作当前任务，今日有完成+放弃时也会进入明日预览态。
- 修复「到了第二天早上仍无法操作」：新增 `show_tomorrow_preview_only`，仅当今天日期严格小于明日规划日期时为 True；到当天 0 点后为 False，正常展示今日计划并可操作。桌面/网页均改用该字段控制明日预览与禁用。
- 修复 2026-02-24.md 等「明日时间表」子标题下表格不被解析：命中目标日期的 section 后，遇到无日期的子标题（如 ## 明日时间表）不再退出 section，仅当标题含其他 YYYY-MM-DD 时才退出。
- 解析时间列时去掉 `**` 等 Markdown 加粗符，使 `**6:30–7:00**` 能正确解析为时间段。
- 修复锁屏/休眠后计时只记未锁屏时间：改为基于墙钟结束时刻 `_phase_end_at` 计算剩余时间，`_tick` 与唤醒回调（session/wake/screenUnlock）均按当前时间重算，休眠期间会正确扣时，到时自动触发阶段结束。
- 已过期任务可填写过期原因：桌面端任务列表为【已过期】任务增加「原因」按钮，网页端为过期任务增加「原因」按钮，点击后填写原因并写入事件日志（event_type=overdue_reason）；新增 HTTP POST `/schedule/overdue-reason`。
- 支持手动添加当日临时任务（计划外事项）：今日计划窗口增加「＋ 添加临时任务」按钮，可输入任务名称、开始时间、时长，写入 `data/plan_overrides/YYYY-MM-DD.json` 的 `ad_hoc_tasks`，与计划任务一并展示并可开始/完成/延后；`load_schedule_for_date` 合并计划 + 改期 + 临时任务后按时间排序；改期保存时保留已有 `ad_hoc_tasks`。

- 完成 `pomodoro/schedule.py` 拆分与 facade 收口。
- 新增模块：`pomodoro/schedule_loader.py`、`pomodoro/event_store.py`、`pomodoro/daily_summary.py`、`pomodoro/schedule_recommender.py`、`pomodoro/schedule_runtime.py`。
- 保持 `schedule` 对外接口兼容：`get_today_schedule_for_api`、`log_task_event`、`write_daily_summary`。
- 修复 `pomodoro/run_tests.py` 日志测试误报：日志清理从“删除文件”改为“清空文件内容”，避免句柄失效。
- 回归验证通过：`run_tests.py` 7/7；`scripts/test_schedule_window_smoke.py` 通过。
- 今日计划读取入口调整为按日动态 markdown：优先读取 `data/tomorrow_plan/YYYY-MM-DD.md`。
- 新增 markdown 任务表解析能力（`时间/任务/状态`），支持单点时间自动补 30 分钟，支持取消/跳过行过滤。
- 新增休息事件日志：`break_start / break_end`，在专注阶段结束与休息阶段结束时自动写入 `task_events`。
- `daily_summary` 新增休息统计指标：`break_count`、`break_total_minutes`、`avg_break_minutes`、`longest_break_minutes`、`break_in_progress`，并新增任务级 `interruptions_count`。
- 修复“跳过后不可继续”的执行态问题：`abandon` 后若存在后续 `start/resume`，运行时不再持续判定为 `abandoned`。
- `get_today_schedule_for_api` 新增 `resumable_tasks` 返回字段（已中断且有投入时长的任务），用于窗口提供“继续完成”入口。
- 今日计划窗口新增“继续完成上一任务”交互：显示可恢复任务、一键继续并沿用既有 start/complete 事件链路。
- 新增“任务延后”能力：窗口支持填写“新开始时间 + 原因”，写入 `data/plan_overrides/YYYY-MM-DD.json` 并即时影响当日推荐。
- 事件日志新增 `postpone` 事件，记录 `postpone_from_*` 与 `postpone_to_*` 字段，便于追溯改期前后变化。
- `daily_summary` 新增改期追踪字段：`metrics.postpone_count`、任务级 `postpone_count/latest_postpone_reason/latest_postpone_to_start`。
- 今日计划窗口新增“已完成”按钮（原因可选）：可不计时直接写 `complete`（`source=schedule_window_manual_complete`）并即时刷新状态。
- “跳过”从主操作区降级为“更多操作”内入口，保留原有跳过原因填写与日志链路。
- 放开长专注时长：任务与配置上限由 60 分钟提升到 180 分钟，并在菜单/HTTP 选项新增 `90/120`。
- 回归验证通过：`run_tests.py` 7/7、`scripts/test_schedule_window_smoke.py` 通过。
- 修复 HTTP 控制竞态：`/set-focus`、`/set-break`、`/start`、`/pause`、`/reset` 改为“主线程执行完成后再返回”，避免前端立即读取到旧的 25 分钟默认值。
- 优化今日计划网页状态文案：显示“本轮时长”（专注/休息），减少“任务时长 vs 默认番茄时长”混淆。
- 今日计划网页端补齐任务操作：新增“已完成/延后”按钮，并将“开始当前任务”改为调用统一任务链路。
- 新增 HTTP 任务接口：`/schedule/start-current`、`/schedule/complete-current`、`/schedule/postpone-current`，统一写入事件日志与改期覆盖数据。
- 修复网页端任务动作后的时长同步：在“已完成/延后”成功后，若计时器未运行，会自动将当前轮次同步为最新推荐任务时长（避免停留在上一任务 120 分钟）。
- 今日计划 API 新增 `last_action` 字段（最近一次非休息事件），网页端新增“上次动作”记忆锚点，减少中断后遗忘上下文。
- 网页端开始按钮新增“承接态”文案：当刚完成/跳过/延后上一项并切到新推荐任务时，显示“开始下一项：...”，不再与普通初始“开始”混淆。
- 桌面弹窗同步“承接态 + 上次动作”体验：新增“上次动作”提示行，并在承接场景将主按钮文案由“开始”改为“开始下一项”。
- 修复桌面端剩余时长同步漏点：在“未运行 + 专注阶段”且当前任务可执行时，桌面窗口刷新会兜底对齐到当前推荐任务时长；仅当同任务处于暂停可继续时跳过同步。
- 重写 `pomodoro/build_app.sh`：新增标准 `.app` 打包流程（`dist/Pomodoro.app`），运行入口改为调用项目根 `run_pomodoro.sh`，保持与日常启动逻辑一致。
- 打包脚本新增图标注入：支持传入 PNG 路径并自动生成 `pomodoro.icns`（`iconutil`），已成功注入用户提供的启动图标。
- 打包脚本新增 Dock 模式开关：默认生成 `LSUIElement=false`（显示 Dock 图标），可通过第二参数 `hidden` 切换为仅菜单栏模式。
- 修复 `.app` 重复点击无反馈：`Contents/MacOS/run` 现会先执行 `kill_pomodoro.sh` 再启动，避免单实例锁导致的静默退出体感。
- 增强 `.app` 启动可见性：启动脚本新增本地日志 `~/Library/Logs/PomodoroApp.log`、启动前自检与告警；从 `.app` 启动时自动弹出“今日计划”窗口。
- 为菜单栏显示稳定性收敛标题长度：`_update_menu_title` 改为短文案（`⏱/⏸/☕ + 时间`），降低状态项被系统挤掉概率。
- 菜单栏模式打包新增 Bundle ID 区分（`com.personalos.pomodoro.menubar`），规避 Dock/菜单栏模式切换后的 LaunchServices 缓存干扰。
