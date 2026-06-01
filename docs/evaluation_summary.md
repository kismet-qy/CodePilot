# CodePilot Evaluation Summary

## 1. Evaluation Goals

CodePilot 的评测目标不是证明模型本身最强，而是验证以下工程假设：

- **ReAct baseline 是否稳定**：裸 ReAct 循环在没有 Skill 引导的情况下，能否完成基本的 bug fix 任务
- **Skill-aware workflow 是否提升成功率**：引入 Skill 匹配和 EditPolicy 后，修复成功率是否显著高于裸 ReAct
- **EditPolicy 是否能减少错误编辑方式**：通过按 bug 粒度选择编辑方法，能否避免 old_string 匹配失败和函数过度重写
- **Workspace Isolation 是否保证 benchmark 不被污染**：isolated workspace + baseline guard 能否保证评测可重复
- **Trace / Report 是否支持失败复盘**：trace.jsonl、diff.patch、test_report.md 是否足以定位每一条失败的具体原因

## 2. Unit Test Validation

```bash
pytest tests/  # 334 passed
```

最新本地运行结果：**334 个测试通过**。

覆盖模块：

| 模块 | 测试文件 | 覆盖内容 |
|------|---------|---------|
| ReAct Runtime | test_react_runtime.py, test_react_skill_action_contract.py, test_react_skill_editor_integration.py | ReAct 循环、action contract、EditorAgent 集成 |
| Skill Registry | test_skill_registry.py, test_skill_case_memory.py | 技能加载、匹配打分、案例记忆 |
| EditPolicy | test_edit_policy.py, test_edit_policy_metrics.py, test_expression_level_bug.py | 策略选择、expression-level 检测、模型差异化 |
| PatchIntent | test_patch_intent_engine.py, test_robust_edit_engine.py, test_replace_function_validation.py, test_function_contract_validation.py | 5 种编辑方法、AST 验证、函数签名保护 |
| EditorAgent | test_editor_agent.py, test_llm_powered_subagents.py | PatchIntent 生成、LLM 集成 |
| Workspace Isolation | test_eval_workspace.py, test_run_workspace_isolation.py | 工作区复制、baseline guard |
| FailureAnalyzer | test_final_report_edit_policy.py | 失败分类、trace 解析 |
| MCP Adapter | test_mcp_adapter.py | 内置 MCP server、工具调用 |
| Async Engine | test_async_engine.py, test_checkpoint_integration.py | 任务队列、checkpoint |
| Subagents | test_subagents.py, test_reviewer.py, test_strategy_runner.py | Agent 编排、Reviewer 审查、策略路由 |
| 其他 | test_command_guard.py, test_path_guard.py, test_memory_store.py, test_mock_fixers.py, test_trace_logger.py, test_context_engine.py, test_experiment_runner.py, test_real_experiment_runner.py | 安全守卫、记忆、trace、上下文、实验框架 |

## 3. Mock Benchmark

MOCK_LLM 模式的目的：

- **验证 Agent Harness 工程链路完整性**：确保 StrategyRunner、ReAct、Multi-Agent、Trace、Report 等组件在无 LLM 依赖的情况下正确串联
- **保证测试稳定可重复**：确定性修复不依赖外部 API，每次运行结果一致，适合 CI 和回归验证
- **不代表真实模型智能能力**：Mock 修复器是硬编码的 per-repo 字符串替换，不反映 LLM 的泛化能力

Mock benchmark 覆盖：

- **15 个 benchmark 任务**，4 个难度级别（Level 1-4）
- **Isolated workspace**：eval 运行时不直接修改 `examples/` 原始 repo，每个 task 在 `runs/eval_workspaces/<task_id>/repo/` 下运行独立副本
- **Baseline guard**：每个 eval task 运行前验证原始 examples repo 仍然包含预期的 bug。如果 baseline 已被污染，fail fast 并提示用户恢复原始代码
- **完整产出**：每个任务生成 trace.jsonl、diff.patch、test_report.md、final_report.md

## 4. Real LLM Strategy Comparison

以下数据来自 `real-experiment` 命令，使用 deepseek-chat 模型，在 5 个自建任务上对比 3 种策略。

| strategy | tasks | passed | success_rate | interpretation |
|---:|---:|---:|---:|---|
| react | 5 | 1 | 20% | 裸 ReAct 不稳定，LLM 容易卡在 old_string 匹配和工具选择 |
| react-skill | 5 | 5 | 100% | Skill + EditPolicy 显著提升修复稳定性，replace_function 避开 old_string 问题 |
| multi-agent | 5 | 4 | 80% | 多角色协作有效（CoderAgent + ReviewerAgent + 反馈循环），但 buggy_async 仍是 hard case |

**重要说明**：

- 这是 **5 个自建小型任务**，不是 SWE-bench，不是生产级评估
- 结果来自已有 `runs/real_experiment_report.md`，未重新跑实验
- 当前使用模型：deepseek-chat（通过 OpenAI 兼容 API）
- 5 个任务均为 Python 单文件或双文件 bugfix，任务规模从 20 行到 80 行不等
- 该数据仅说明在 CodePilot 自建 benchmark 上的策略相对表现，不能外推到通用场景

## 5. EditPolicy Ablation / Failure-Driven Iteration

这是 CodePilot 评测中最有说服力的演进故事。

### 问题发现

**阶段一：old_string_replace 不稳定**

DeepSeek 生成 old_string 经常无法精确匹配源码缩进和空格，导致 4/5 react 任务失败（diff 为空）。

**阶段二：引入 replace_function**

为绕过 old_string 问题，引入 `replace_function`（AST 级函数体替换，只要求 LLM 提供完整函数体）。但对 `buggy_json_parser`（expression-level bug：`data["name"]` → `data.get("name", "unknown")`），DeepSeek 把 `parse_user(json_text)` 改成了 `parse_user(data)`，删除了 `json.loads(data)` 调用，删除了 `age` 字段的提取——函数签名完全被破坏，测试不通过。

**阶段三：EditPolicy**

引入 `select_edit_policy()` 按 bug 粒度选择编辑方式：

- **expression-level bug**（单行修复：`*` 改成 `/`、`.get()` 加默认值、字符串替换）→ old_string_replace / apply_patch / replace_lines 优先
- **function-level bug**（函数逻辑重构、多行改动）→ replace_function 优先
- **结构性重构** → apply_patch 优先

### 验证结果

buggy_json_parser + react-skill（使用 EditPolicy）：

- `test_passed=True`
- `changed_files=1`（仅修改了 `json_parser.py`）
- `diff_non_empty=True`
- EditPolicy 正确识别为 expression-level bug → minimal old_string edit
- 函数签名、参数、返回值键全部保留

### 结论

不是 old_string_replace 或 replace_function 谁绝对更好，而是**要根据 bug 粒度选择编辑方式**。这一发现来自真实 LLM 实验中暴露的失败，而非理论分析。

## 6. Failure Analysis

### react 策略失败原因

| 失败任务 | 症状 | 根因 |
|---------|------|------|
| buggy_config | LLM 多次调 edit_file，diff 为空 | old_string 与源码不匹配 |
| buggy_json_parser | 同上 | 同上 |
| buggy_async | LLM 调了 edit_file（2 次），但 diff 为空 | old_string 不匹配 + missing await 语义复杂 |
| buggy_pagination | LLM 调了 edit_file（3 次），但 diff 为空 | old_string 不匹配 + 修复需要多行改写 |

共同特征：**LLM 调用了 edit_file 但 old_string 没有精确匹配上源码**。`_execute_edit_with_grounding` 的 edit grounding / re-read / repair prompt / retry 流程已经跑满 2 轮，但 DeepSeek 在精确字符串匹配上仍然不够稳定。

### async hard case

`buggy_async` 是所有策略中最难处理的任务：

- 涉及 `await` / coroutine 语义，需要 LLM 理解异步 Python
- 修复只有一行：`return _fetch_user_name_from_db(user_id)` → `return await _fetch_user_name_from_db(user_id)`
- 但 LLM 通过 read_file 看到函数体后，需要在 Action 阶段不仅判断出 bug，还要生成精确的 old_string/new_string
- Multi-agent 模式下，CoderAgent 单独调 LLM 生成补丁，但 ReviewerAgent 未能检测到缺少 await 的问题（LLM 在审查阶段也未能识别）
- 需要更强的 async-specific skill 或更精确的 pytest failure message 来引导修复

### pagination：当前已通过（react-skill + multi-agent）

在 react-skill 和 multi-agent 策略下，pagination 任务已通过。该任务涉及 offset 计算从 `page` 改为 `(page - 1) * page_size`，属于边界条件推理任务，Skill 匹配器正确地将它路由到 pagination_bug_fix skill，EditPolicy 选择了 replace_function 避免 old_string 问题。

## 7. Workspace Isolation and Baseline Guard

CodePilot 的评测可信度建立在以下机制上：

- **`examples/` 目录作为原始 benchmark baseline**：所有 15 个示例仓库保持原始 buggy 状态，从不直接修改
- **run 时复制到 `runs/run_workspaces/`**：单任务执行在独立副本中完成
- **eval/experiment 使用 `runs/eval_workspaces/`**：多策略实验在更细粒度的 isolated workspace 中运行
- **Baseline guard**：`baseline_checker.py` 在每次 eval 运行前验证原始 repo 仍然包含预期 bug patterns（required_bug 存在 + unexpected_fix 不存在）。如果检测到 baseline 已被意外修复，fail fast 并提示用户恢复原始代码

这是保证测评结果**可重复、可信赖**的重要设计。

## 8. Evidence Files

项目中可展示的证据文件类型：

- `runs/real_experiment_report.md` — 真实 LLM 策略对比报告（3 策略 × 5 任务 = 15 组合）
- `runs/*/final_report.md` — 单任务完整报告（15 个章节，含 Task/Mode/Plan/EditPolicy/Skill/Test/Trace Summary）
- `runs/*/trace.jsonl` — JSONL 格式的结构化 trace（每一步的 step_index/event_type/tool_name/risk_level/success/latency）
- `runs/*/diff.patch` — git diff 补丁文件
- `runs/*/test_report.md` — pytest 测试结果报告
- `runs/*/react_steps.jsonl` — ReAct 每轮步骤记录
- `runs/*/reflection.md` — 反思摘要
- `docs/edit_policy.md` — EditPolicy 设计文档
- `docs/version_notes_v0_2_2_edit_policy.md` — EditPolicy 演进笔记
- `docs/real_experiment_failure_analysis.md` — 真实实验失败分析

## 9. Current Limitations

- Benchmark 是自建 15 个小型任务集，不是 SWE-bench
- Real experiment 仅在 5 个任务上运行了 3 种策略
- 不是生产级 Coding Agent
- 不是 Claude Code 复刻
- buggy_async 在所有策略下仍是 hard case
- EditPolicy 当前主要是规则驱动（关键词 + heuristic），不是 LLM 驱动的策略选择
- DeepSeek 真实输出有波动性，单次运行结果不能作为确定性结论
- 不支持多语言（仅 Python/pytest）
- 无大型仓库验证（所有任务文件数 ≤ 3）

## 10. Final Evaluation Judgment

CodePilot 已达到**中上难度面试项目水平**，原因：

1. **不只是 API wrapper**：ReAct Runtime、Skill Registry、EditPolicy、PatchIntent、EditorAgent、FailureAnalyzer 构成了完整的 Agent 工程框架
2. **有真实 LLM 实验**：3 策略 × 5 任务 = 15 组合的真实 API 对比实验，有数据支撑的结论
3. **有策略对比**：react 20% vs react-skill 100% vs multi-agent 80%，清晰展示了 Skill + EditPolicy 的提升效果
4. **有 failure-driven iteration**：从 old_string 不稳定 → replace_function 过度重写 → EditPolicy 按 bug 粒度选择，形成完整的工程演进故事
5. **有 workspace isolation**：eval 不污染原始 benchmark，baseline guard 保证可重复性
6. **有 trace / report / diff 证据链**：每个失败都可追溯到具体步骤和原因
7. **有明确限制说明**：不自夸为 SWE-bench 级别或生产级系统

---

## Evaluation Pack

CodePilot 的评测体系按以下 5 层组织：

### 1. Unit Tests

**定位**：工程正确性验证。

334 个单元测试覆盖 ReAct Runtime、Skill Registry、EditPolicy、PatchIntent、EditorAgent、Workspace Isolation、FailureAnalyzer、MCP Adapter、Async Engine、Subagents 等核心模块。每次代码变更后运行 `pytest tests/` 确保没有回归。

### 2. Mock Benchmark

**定位**：Harness 链路稳定性验证。

15 个自建 benchmark 任务（Level 1-4），在 MOCK_LLM=true 模式下运行。验证 Agent 框架的完整执行链路（TaskRunner → StrategyRunner → 工具层 → TestRunner → Trace/Report）在无 LLM 依赖时正确串联。每次运行结果确定、可重复。

当前 `examples/` 下的所有任务定位为 **controllable failure-mode benchmark**——用于观察 old_string mismatch、replace_function over-rewrite、skill_action_missing、function_contract_violation 等特定失败模式，以及做 strategy comparison 和 EditPolicy ablation。不代表真实大型仓库能力。

### 3. Real LLM Strategy Comparison

**定位**：策略相对效果验证。

使用真实 LLM（deepseek-chat），在 5 个任务上对比 3 种策略（react / react-skill / multi-agent），共 15 个组合。核心结论：react 20%、react-skill 100%、multi-agent 80%。数据来源：`runs/real_experiment_report.md`。

### 4. EditPolicy Ablation

**定位**：Failure-driven iteration 的技术复盘。

以 `buggy_json_parser` 为案例，对比 old_string_replace only → forced replace_function → + Function Contract Validation → Adaptive EditPolicy 四个阶段的失败模式和最终解决方案。详见 [docs/edit_policy_ablation.md](edit_policy_ablation.md)。

核心结论：编辑方式的粒度应匹配 bug 的粒度。Expression-level bug 用 minimal edit，function-level bug 用 replace_function + AST 验证。

### 5. Real-World Smoke

**定位**：任务来源真实性验证（planned / pending）。

计划选择 2 个真实开源小型 Python 仓库，用 react-skill 策略各运行一次。目标不是追求 pass rate，而是验证 CodePilot 在非自建 examples 的仓库上能否完成最小 issue-to-patch 闭环。成功和失败都记录。详见 [docs/real_world_smoke.md](real_world_smoke.md)。

**不是 SWE-bench，不声称 SWE-bench 成绩。**

### 评测分层总览

| 层级 | 定位 | 规模 | 状态 |
|------|------|------|------|
| Unit Tests | 工程正确性 | 334 tests | ✅ 已实现，持续通过 |
| Mock Benchmark | Harness 链路稳定性 | 15 tasks, 4 levels | ✅ 已实现 |
| Real LLM Comparison | 策略相对效果 | 5 tasks × 3 strategies | ✅ 已完成 |
| EditPolicy Ablation | Failure-driven iteration | 1 case study, 4 stages | ✅ 已文档化 |
| Real-World Smoke | 任务来源真实性 | 1 task, 6 attempts | ✅ Completed (end-to-end failed, diagnostic value high) |

### v0.2.5 Real-World Smoke Finding

python-slugify synthetic bug 经过 6 次 attempt，未达到 end-to-end pass，但完成了 staged hardening：

- **self-built benchmark**：用于可控的 failure-mode evaluation（15 tasks, 4 levels）
- **real-world smoke**：用于暴露真实 repo 的集成问题（venv、skill coverage、path resolution、dependency pollution、target function inference、context wiring、scoring tiebreak）——这些问题在自建 examples 上完全不可见
- python-slugify 最终 test_passed=False，但验证了 6/7 层系统修复，剩余边界是 target function scoring tiebreak
- 结论：real-world smoke 成功完成了它的诊断目的，证明自建 benchmark 不足以保证真实仓库上的稳定性
