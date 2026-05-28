# Async Task Engine

## 架构

基于本地 JSON 队列 + asyncio worker，不引入 FastAPI/Redis/Celery。

## Task Queue

`runs/task_queue.json`:
```json
{
  "tasks": [
    {
      "task_id": "task_abc123",
      "repo": "./examples/buggy_config",
      "task_prompt": "修复 timeout 默认值",
      "test_command": "pytest",
      "mode": "react",
      "status": "pending",
      "submitted_at": "2026-05-27T10:00:00Z"
    }
  ]
}
```

任务状态: pending → running → completed / failed / cancelled

## Checkpoint

`runs/<task_id>/checkpoint.json`:
```json
{
  "task_id": "...",
  "phase": "testing",
  "round": 3,
  "mode": "react-skill",
  "current_plan": "...",
  "changed_files": ["config_loader.py"],
  "last_observation": "...",
  "workspace_path": "..."
}
```

## Concurrency

- max_concurrency 默认 3
- 使用 asyncio.Semaphore 控制
- 适合本地开发，不是生产级并发

## CLI 命令

```bash
python -m codepilot.main task submit --repo ./examples/buggy_config --task "..." --test pytest
python -m codepilot.main task status <task_id>
python -m codepilot.main task logs <task_id>
python -m codepilot.main task resume <task_id>
python -m codepilot.main task cancel <task_id>
python -m codepilot.main task list

# eval 支持并发
python -m codepilot.main eval --benchmark ./benchmarks/tasks.json --concurrency 3
```

## 限制

- 本地 JSON 队列，无分布式支持
- 无持久化 worker pool
- checkpoint 仅在 mock 模式可用
- 无超时自动取消
