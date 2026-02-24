# 今日执行日志（可选文字补充）

规划教练每晚 21:00 主要读取 **`../daily_summary/YYYY-MM-DD.json`**（JSON 格式的今日执行摘要）生成明日计划。

本目录可用于**可选**的文字补充（如放假/补班说明、未在 JSON 中的备注），文件名 `YYYY-MM-DD.md`。若不需要可留空。

生成的明日计划会发到飞书「规划教练」群并写入 `personalOS/data/tomorrow_plan/YYYY-MM-DD.md`。
