# Architecture Inventory

> Last updated: 2026-02-22  
> Scope: `personalOS` current working set  
> Goal: reduce maintenance confusion by labeling file roles

## Classification Rules

- `core`: production runtime path, high-impact changes
- `tool`: operational scripts and helper commands
- `test`: verification and diagnostics only
- `legacy`: historical/low-confidence ownership, keep for compatibility or archive

## Entry Points

- `run_pomodoro.sh` (`core`) - recommended startup entry
- `pomodoro/app.py` (`core`) - main app process entry

## Core

- `pomodoro/app.py`
- `pomodoro/schedule.py`
- `pomodoro/schedule_window.py`
- `pomodoro/config.py`
- `pomodoro/logger.py`
- `pomodoro/app_monitor.py`
- `pomodoro/break_overlay.py`
- `docs/今日计划-执行优先业务规范.md` (single source of business behavior)
- `docs/30day.md` (plan source template)

## Tool

- `pomodoro/scripts/import_30day_plan.py`
- `pomodoro/scripts/show_daily_summary.py`
- `pomodoro/scripts/test_schedule_window_smoke.py`
- `pomodoro/scripts/automate_menu_smoke.py`
- `pomodoro/view_logs.py`

## Test

- `pomodoro/run_tests.py`
- `pomodoro/test_api.py`
- `pomodoro/test_deep_manual.py`
- `pomodoro/test_overlay.py`
- `pomodoro/test_config_boundary.py`
- `pomodoro/tests/test_menu_ui_macuitest.py`
- `pomodoro/tests/pomodoro-deep-test-cases.md`

## Legacy / Needs Decision

- `pomodoro/http_server.py` (not current primary path)
- `pomodoro/ws_server.py` (not current primary path)
- `pomodoro/已实现功能.md` (content is stale vs current behavior)
- `docs/主场景1-实现方案.md` (archived placeholder)
- `docs/今日计划-通知点击打开窗口.md` (archived placeholder)

## Runtime Data Contracts

- Plan input:
  - `~/.pomodoro_today_schedule.json`
  - `data/today_schedule_mock.json` (fallback/demo)
- Event logs (dual-write):
  - `data/task_events.jsonl`
  - `~/.pomodoro_task_events.jsonl`
- Daily summary (dual-write, stable schema):
  - `data/daily_summary/YYYY-MM-DD.json`
  - `~/.pomodoro_daily_summary/YYYY-MM-DD.json`
  - `schema_version`: `personalos.pomodoro.daily-summary.v1`

## Recommended Next Cleanup (Low Risk)

1. Mark each `legacy` file header with explicit status + owner.
2. Replace `pomodoro/已实现功能.md` with a short index that points to live docs.
3. Decide whether `http_server.py`/`ws_server.py` are still required by packaging.
4. Keep `schedule.py` as facade; plan phased split into:
   - `schedule_loader.py`
   - `schedule_recommender.py`
   - `event_store.py`
   - `daily_summary.py`

