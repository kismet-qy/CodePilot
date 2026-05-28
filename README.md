# CodePilot v0.2.1

AI Coding Agent Harness 工程框架 — v0.2.1 Hardening: LLM-powered Subagents + Unified StrategyRunner + Real Experiment.

## v0.2.1 Hardening (最新)

v0.2.1 解决了 v0.2 的 5 个核心空心问题:

1. **LLM-powered Subagents**: PlannerAgent / CoderAgent / ReviewerAgent 真正调用 LLM，输出结构化 JSON。MOCK_LLM=true 保留确定性 fallback。
2. **Unified StrategyRunner**: 所有模式 (naive/react/react-skill/multi-agent) 通过统一入口调度。TaskRunner 不再有 mode if-else。
3. **Real Experiment**: `real-experiment` 命令，小规模真实 LLM 策略对比，输出 real_experiment_report.md。
4. **Checkpoint Integration**: checkpoint 接入 ReAct loop (每轮/每次编辑/每次测试)，resume/cancel 可用。
5. **Skill Case Memory**: 成功任务自动写入 cases.jsonl，SkillMatcher 增加案例相似度打分。

详见 [docs/v0_2_1_hardening.md](docs/v0_2_1_hardening.md)。

## v0.1.2 → v0.2 升级点

| 模块 | v0.1.2 | v0.2 |
|------|--------|------|
| 执行模式 | naive loop | ReAct Runtime (Plan→Thought→Action→Observe→Reflect) |
| 上下文 | 基础 context manager | Context Engine + Artifact Store + Compactor |
| 技能系统 | 无 | Skill Registry + 6 内置 skills + SkillMatcher |
| 多角色 | 无 | 5 个 Subagent (Planner/Explorer/Coder/Tester/Reviewer) |
| MCP | 无 | 内置 MCP server (codepilot-memory) |
| 异步任务 | 无 | JSON 队列 + asyncio worker + checkpoint |
| 代码审查 | 无 | Reviewer Loop + Security Scanner |
| 实验评估 | 单策略 eval | 多策略 experiment (naive/react/skill/multi-agent) |
| Benchmark | 7 个 Level 1 | 15 个 (Level 1-4) |
| 测试 | 37 个 | 181 个 |

## 总体架构

```
codepilot/
├── main.py                 # CLI 入口 (10 个命令)
├── config.py               # 环境变量配置
├── cli/commands.py         # 所有命令实现
├── core/
│   ├── task_runner.py      # 任务编排 (支持 naive/react/react-skill/multi-agent)
│   ├── runtime.py          # 基础 runtime
│   ├── context.py          # Context manager
│   ├── models.py           # 全部数据模型 (TaskConfig, ReActState, SkillDefinition, etc.)
│   └── prompts.py          # Prompt 模板
├── react/                  # [NEW] ReAct Runtime
│   ├── runtime.py          # ReAct 执行循环
│   ├── state.py            # 状态管理
│   ├── schemas.py          # ReActStep, ActionRequest, Observation, Reflection
│   ├── parser.py           # LLM 响应解析
│   └── reflect.py          # 反思生成
├── context/                # [NEW] Context Engine
│   ├── context_engine.py   # 上下文构建
│   ├── artifact_store.py   # Artifact 存储
│   ├── compactor.py        # 上下文压缩
│   └── policies.py         # 阈值策略
├── skills/                 # [NEW] Skill Registry
│   ├── registry.py         # 中央注册
│   ├── loader.py           # 从 .skills/ 加载
│   ├── matcher.py          # 多维打分匹配
│   ├── executor.py         # 工作流执行
│   └── skill_stats.py      # 使用统计
├── agents/                 # [NEW] Subagent Lite
│   ├── manager.py          # Multi-agent 编排
│   ├── base.py             # BaseAgent
│   ├── planner.py          # PlannerAgent (只读+计划)
│   ├── explorer.py         # ExplorerAgent (只读探索)
│   ├── coder.py            # CoderAgent (代码修改)
│   ├── tester.py           # TesterAgent (测试执行)
│   └── reviewer.py         # ReviewerAgent (代码审查)
├── mcp/                    # [NEW] MCP Integration
│   ├── client.py           # MCP 客户端
│   ├── config.py           # MCP 配置加载
│   ├── builtin_server.py   # 内置 MCP server (6 tools)
│   ├── tool_adapter.py     # 工具格式转换
│   └── security.py         # MCP 安全策略
├── async_engine/           # [NEW] Async Task Engine
│   ├── task_queue.py       # JSON 任务队列
│   ├── worker.py           # asyncio worker
│   ├── checkpoint.py       # 任务 checkpoint
│   ├── scheduler.py        # 调度器
│   └── cancellation.py     # 取消管理
├── guard/
│   ├── command_guard.py    # 命令风险分级
│   ├── path_guard.py       # 路径安全
│   ├── risk_policy.py      # 风险策略
│   └── security_scan.py    # [NEW] 静态安全扫描
├── llm/client.py           # LLM 客户端 (含 trace)
├── trace/logger.py         # Trace Logger
├── memory/memory_store.py  # Repo Memory
├── verifier/test_runner.py # 测试执行
├── eval/
│   ├── benchmark_runner.py # Benchmark 评测
│   ├── experiment_runner.py # [NEW] 多策略实验
│   ├── workspace.py        # 工作区隔离
│   ├── baseline_checker.py # Bug baseline 验证
│   └── metrics.py          # 指标计算
.skills/                    # [NEW] 6 个内置 skills
.mcp/                       # [NEW] MCP 配置
examples/                   # 15 个示例 (7 原有 + 8 新增)
benchmarks/tasks.json       # 15 个 benchmark 任务
tests/                      # 181 个单元测试
docs/                       # 10 个文档
```

## ReAct Runtime

Plan → Thought → Action → Observation → Reflection → Verify → Final

- 支持 MOCK_LLM=true (不跳过推理流程)
- 每步写 trace 和 react_steps.jsonl
- 测试失败时自动生成 reflection
- max_rounds 默认 6

## Context Engine

- 大文件 (>2000 chars) / 测试日志 (>3000 chars) / diff (>3000 chars) 自动落盘为 artifact
- Prompt 中只注入 artifact_id + 摘要
- Compaction 时保留 user goal、plan、current state
- 支持 LLM 原始响应解析失败时保存

## Skill Registry

6 个内置 skills: python_pytest_debug, json_parser_fix, async_await_fix, config_default_fix, pagination_bug_fix, order_total_discount_fix

SkillMatcher 多维打分: trigger(+3) + tech_stack(+2) + keyword(+2) + failure_type(+2) + history(+1)

## Subagent Lite

5 个角色, 每个有明确工具权限: Planner (只读), Explorer (只读), Coder (读写), Tester (执行), Reviewer (审查)

Multi-agent 流程: Planner → Explorer → Coder → Tester → Reviewer → (最多 2 轮 reviewer)

## MCP Integration

内置 `codepilot-memory` MCP server, 暴露 6 个工具: memory.search_cases, memory.get_repo_summary, skill.list, skill.get, trace.read, benchmark.list_tasks

## Async Task Engine

本地 JSON 队列 + asyncio worker, 支持 submit/status/cancel/resume/list

## Reviewer Loop

Coder → Tester → Reviewer → 拒绝 → Coder 修复 → 最多 2 轮

SecurityScanner: 扫描 eval/exec/os.system/hardcoded password/api_key/secret/token

## Benchmark / Experiment

15 个任务 (Level 1-4), 4 种策略 (naive/react/react_skill/multi_agent)

## 安装

```bash
cd Codepilot
pip install -r requirements.txt
```

依赖: Python >= 3.10, openai >= 1.0, pyyaml >= 6.0, pytest >= 7.0

## 命令参考

### 诊断
```bash
MOCK_LLM=true python -m codepilot.main doctor
```

### 单任务执行
```bash
MOCK_LLM=true python -m codepilot.main run \
  --repo ./examples/buggy_string_utils \
  --task 'Fix is_palindrome case sensitivity' \
  --test 'pytest' \
  --mode react
```

### Benchmark 评测
```bash
MOCK_LLM=true python -m codepilot.main eval \
  --benchmark ./benchmarks/tasks.json
```

### 多策略实验
```bash
MOCK_LLM=true python -m codepilot.main experiment \
  --benchmark ./benchmarks/tasks.json \
  --strategies naive,react,react_skill,multi_agent
```

### Skill 管理
```bash
python -m codepilot.main skill list
python -m codepilot.main skill show python_pytest_debug
python -m codepilot.main skill stats
```

### MCP 工具
```bash
python -m codepilot.main mcp list
python -m codepilot.main mcp tools
python -m codepilot.main mcp call skill.list
```

### 异步任务
```bash
python -m codepilot.main task submit --repo ./examples/buggy_config --task "..." --test pytest
python -m codepilot.main task status <task_id>
python -m codepilot.main task list
```

### Trace 回放
```bash
python -m codepilot.main trace replay --task-id <task_id>
```

### 真实 LLM 测试
```bash
MOCK_LLM=false python -m codepilot.main real-smoke \
  --repo ./examples/buggy_string_utils \
  --task 'Fix is_palindrome case sensitivity' \
  --test 'pytest' \
  --mode react
```

### 单元测试
```bash
pytest tests/
```

## 输出文件

每个任务在 `runs/<task_id>/` 下生成:
- `plan.md` - 执行计划
- `react_steps.jsonl` - ReAct 步骤
- `reflection.md` - 反思摘要
- `trace.jsonl` - 完整 trace
- `test_report.md` - 测试报告
- `diff.patch` - git diff
- `final_report.md` - 最终报告 (15 个章节)
- `exploration.md` / `review.md` / `review_feedback.json` (multi-agent 模式)
- `checkpoint.json` (异步任务)
- `artifacts/` (大内容)

## final_report.md 章节

Task, Mode, Strategy, Model, Plan Summary, ReAct Summary, Skill Summary, Subagent Summary, MCP Summary, Context Summary, Changed Files, Test Result, Review Summary, Git Diff Summary, Trace Summary, Memory Update, Final Status

## 简历写法

"独立开发了一个 AI Coding Agent Harness 工程框架 (CodePilot), 实现了 ReAct Runtime、Skill Registry、Subagent Lite、MCP Integration、Context Engine/Artifact Store、Async Task Engine 等核心模块。支持 Mock/Real LLM 双模式、多策略 Benchmark 实验、15 个分级任务。181 个单元测试, 100% 通过。"

## 当前限制

详见 [docs/current_limitations.md](docs/current_limitations.md):
- 不是完整 Claude Code
- 不是生产级 Coding Agent
- MCP 是轻量内置 server
- Async 是本地 JSON 队列
- Subagent 是 role-restricted lite
- Benchmark 是自建 15 个小型任务

## Future Work

- 完整 MCP 协议支持 (stdio transport)
- 真实 sandboxed execution (Docker)
- 多语言支持 (JS/TS/Go/Rust)
- 真实分布式 task queue (Redis/Celery)
- Web UI / TUI
- SWE-bench 级别 benchmark

## License

MIT
