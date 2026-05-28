# CodePilot v0.2.1 Hardening

## 为什么做 v0.2.1

v0.2 完成了所有模块的框架搭建——ReAct Runtime、Skill Registry、Subagent Lite、MCP、Async Engine、Reviewer Loop、Benchmark 2.0、Experiment Runner。181 个测试全部通过，DeepSeek real-smoke 3/3 通过。

但存在 5 个空心问题：

1. **SubAgent 不是真 Agent** — PlannerAgent/CoderAgent/ReviewerAgent 的 `run()` 只是模板字符串拼接，从未调用 LLM
2. **Multi-Agent 是独立 pipeline** — AgentManager 与 ReActRuntime 是两条完全分离的执行路径
3. **没有真实策略对比实验** — Mock experiment 验证了工程链路，但不代表真实 LLM 能力差异
4. **Async checkpoint 未接入主循环** — task submit/status/logs 可用，但 checkpoint 与 ReAct loop 无连接
5. **Skill 匹配只靠关键词** — 没有沉淀成功案例，无法基于历史案例相似度匹配

## v0.2.1 解决了什么

### 1. LLM-powered Subagents

BaseAgent 增加 `run_llm()` 方法和 `llm_client` 支持。三个核心 Agent 全部 LLM 化：

- **PlannerAgent**: 使用 LLM 生成结构化 plan JSON（plan_summary, target_files, risk_level, need_skill, need_review, steps）
- **CoderAgent**: 使用 LLM 生成结构化 patch JSON（patch_intent, target_file, old_string, new_string, requires_test）
- **ReviewerAgent**: 使用 LLM 生成结构化 review JSON（approved, risk_level, issues, required_changes, review_summary）

每个 Agent 都有：
- 独立 system_prompt
- allowed_tools / forbidden_tools 权限边界
- structure'd output schema
- MOCK_LLM=true 确定性 mock response
- MOCK_LLM=false 真实 LLM 调用
- LLM 调用失败时写入 trace 而非崩溃

新增 trace event_type: subagent_llm_request, subagent_llm_response, subagent_llm_error, subagent_plan_generated, subagent_patch_proposed, subagent_review_generated

输出: `runs/<task_id>/subagents/planner_output.json`, `coder_output.json`, `reviewer_output.json`

### 2. Unified StrategyRunner

创建 `codepilot/core/strategy_runner.py` 作为统一执行入口：

```
TaskRunner → StrategyRunner.run(config) → 根据 mode 选择:
  ├── naive → NaiveStrategy (mock fixers)
  ├── react → ReActStrategy (ReActRuntime)
  ├── react-skill → ReActSkillStrategy (Skills + ReActRuntime)
  └── multi-agent → MultiAgentStrategy (AgentManager 内部复用 ReActRuntime)
```

TaskRunner 不再有大量 mode if-else，所有策略通过 StrategyRunner 统一调度。

新增 trace event_type: strategy_selected, strategy_started, strategy_finished, strategy_failed

### 3. Real Experiment Runner

`codepilot/eval/real_experiment.py` — 小规模真实 LLM 策略对比实验。

命令：
```bash
MOCK_LLM=false python -m codepilot.main real-experiment \
  --tasks buggy_string_utils,buggy_config,buggy_json_parser \
  --strategies react,react_skill
```

输出: `runs/real_experiment_report.md`，包含 per-task 对比表、strategy 汇总表、failures 原因、best strategy by task。

与 mock experiment 明确区分：
- Mock experiment: 全量 15 任务 × 4 策略，MOCK_LLM=true
- Real experiment: 小规模 3-5 任务 × 2-3 策略，MOCK_LLM=false

### 4. Async Checkpoint Integration

- 每个 ReAct round 后保存 checkpoint
- 每次 strategy_started 后保存 checkpoint
- 每次 file_edited 后保存 checkpoint
- 每次 test_finished 后保存 checkpoint
- task status 显示: phase, mode, current_round, changed_files, last_event
- task resume 读取 checkpoint 继续执行
- task cancel 在每轮开始前检查 cancellation flag

新增 trace event_type: checkpoint_saved_round, checkpoint_saved_edit, checkpoint_saved_test, checkpoint_resume_started, checkpoint_resume_completed, cancellation_checked

### 5. Skill Case Memory

`codepilot/skills/case_memory.py` 为每个 skill 维护 cases.jsonl。

每条 case: case_id, task, repo_name, failure_summary, changed_files, patch_summary, test_command, success, created_at

SkillMatcher 增加 case similarity score（轻量文本相似度）：
- task token overlap (0.5 权重)
- failure_summary overlap (0.3 权重)
- filename overlap (0.2 权重)

成功任务自动写入对应 skill 的 cases.jsonl。

新增 trace event_type: skill_case_saved, skill_case_matched

## 当前仍不能夸大的地方

1. **SubAgent 仍不是完全自主 Agent** — 没有独立的 tool execution loop，需要外部驱动
2. **Real experiment 仍是小型任务集** — 不是 SWE-bench
3. **Async engine 仍是本地 JSON 队列** — 无分布式，无生产级
4. **Case memory 使用轻量文本相似度** — 无 embedding/向量检索
5. **不是 Claude Code / Cursor 替代品** — 是学习性质的 Agent Harness 框架

## 版本对比

| 特性 | v0.2 | v0.2.1 |
|------|------|--------|
| SubAgent 真正 LLM 化 | 模板字符串 | LLM + structured output |
| 执行入口统一 | TaskRunner if-else | StrategyRunner |
| Multi-Agent 基础 | 独立 AgentManager | 共用 ReActRuntime |
| Real experiment | 无 | real-experiment 命令 |
| Checkpoint 接入 | 仅 task submit | 接入 ReAct loop |
| Skill Case Memory | 仅关键词匹配 | 案例相似度沉淀 |
| 测试数 | 181 | 225 |
