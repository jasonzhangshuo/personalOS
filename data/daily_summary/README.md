# 今日执行摘要（JSON）

personalOS 生成的每日摘要，供规划教练（lifecoach）在以下两种场景读取：

1. **每晚 21:00（cron）**：读取**今日**摘要，结合 30 天计划生成**明日**动态时间表，发到飞书规划群并写入 `personalOS/data/tomorrow_plan/YYYY-MM-DD.md`。
2. **Heartbeat（每 60 分钟）**：读取**当日**摘要（同一天），与当日 `tomorrow_plan/YYYY-MM-DD.md` 对比计划与执行偏离度；特别关注字段 **`skip_reason`**（跳过原因）与 `latest_postpone_reason`（临时延后原因）。详见 OpenClaw 项目内 `workspace-lifecoach/HEARTBEAT.md`。

- **文件名**：`YYYY-MM-DD.json`
- **格式**：JSON，含 `schema_version`、`date`、`timezone`、`metrics`（planned_task_count、completed_count、abandoned_count、completion_rate、postpone_count 等）、`tasks` 数组；`tasks` 中含 `skip_reason`、`postpone_count`、`latest_postpone_reason`、`latest_postpone_to_start` 等可追溯字段。
