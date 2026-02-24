# data 目录说明

本目录存放番茄钟/今日计划相关的**运行时数据**与**计划文件**，供应用读取、写入，也可被其他项目读取做分析。

| 文件/目录 | 作用 |
|-----------|------|
| **task_events.jsonl** | 执行事件流水（原始日志）。每行一条 JSON，记录 start/pause/resume/complete/abandon/postpone、break_start/break_end。由本应用写入（含窗口手动完成：`source=schedule_window_manual_complete`），也支持 **openclaw 规划教练**回写线下完成状态（如 `source=lifecoach_sync`），供 daily_summary 汇总及后续分析。 |
| **plan_overrides/** | 当天临时改期记录（如将任务延后到 15:00 并填写原因）。文件名 `YYYY-MM-DD.json`，读取计划时会自动叠加到 `tomorrow_plan` 结果上。 |
| **today_schedule_mock.json** | 兜底用演示计划。当没有当日 `tomorrow_plan/YYYY-MM-DD.md` 且无 `~/.pomodoro_today_schedule.json` 时，应用会读此文件显示示例任务。日常以 tomorrow_plan 为准。 |
| **tomorrow_plan/** | 按日期的动态计划（推荐入口）。文件名为 `YYYY-MM-DD.md`，应用按当天日期读取，支持表格（时间/任务/状态）。 |
| **daily_summary/** | 按天汇总的标准化日志（`YYYY-MM-DD.json`）。含任务状态、完成率、休息统计、skip_reason 等，供跨项目稳定读取。详见 `daily_summary/README.md`。 |
| **daily_execution_log/** | 见 `daily_execution_log/README.md`。 |

JSON/JSONL 标准不支持注释，故在 README 中统一说明；`today_schedule_mock.json` 内用 `_comment` 键标明用途。
