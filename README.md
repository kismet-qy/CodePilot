# CodePilot v0.2.3

CodePilot 是一个实验型 AI Coding Agent Harness，用于本地代码仓库的自动修复任务。

## 项目定位

- **是**：实验型 AI Coding Agent Harness，用于研究和对比不同 Agent 策略在代码修复任务上的效果
- **不是**：Claude Code 复刻
- **不是**：生产级系统
- **不是**：SWE-bench 级别的通用代码修复工具

## 核心功能

- **ReAct Runtime**：Plan → Thought → Action → Observation → Reflection → Verify 完整推理循环
- **Skill Registry**：6 个内置 skills，支持触发器匹配、技术栈匹配、案例相似度打分
- **Skill-aware EditPolicy**：按 bug 粒度自动选择 old_string_replace / replace_function / replace_lines / apply_patch / whole_file_rewrite
- **PatchIntent / EditorAgent**：LLM 用高层意图表达修改，工具层做精确文件操作和 AST 验证
- **Workspace Isolation**：eval 在独立副本中运行，baseline guard 防止原始 benchmark 被污染
- **Trace / Report**：JSONL trace + diff.patch + test_report.md + final_report.md 完整证据链
- **Multi-agent mode**：Planner → Explorer → Coder → Tester → Reviewer 5 角色协作 + 最多 2 轮反馈重试
- **MCP Adapter**：内置 MCP server（6 个工具），支持外部 MCP 配置
- **Async Task Engine**：本地 JSON 任务队列 + asyncio worker + checkpoint/resume/cancel
- **FailureAnalyzer**：15 种失败原因自动分类，从 trace 中诊断根因

## 架构

```
CLI (main.py)
  → TaskRunner
    → StrategyRunner (naive / react / react-skill / multi-agent)
      → react: ReActRuntime (Thought→Action→Observation→Reflection→Verify)
      → react-skill: ReActRuntime + SkillMatcher + EditPolicy + EditorAgent
      → multi-agent: AgentManager (Planner→Explorer→Coder→Tester→Reviewer)
        → SkillMatcher → EditPolicy → PatchIntent Engine → Tools
        → TestRunner → Trace / Report
```

## 执行策略

| 策略 | 说明 | 适用场景 |
|------|------|---------|
| `naive` | 确定性 mock 修复器，零 LLM 调用 | CI 回归、Harness 验证 |
| `react` | ReAct 循环 + 裸 tool calling | 策略对比的 baseline |
| `react-skill` | ReAct + Skill 匹配 + EditPolicy | 已知 bug 模式，成功率最高 |
| `multi-agent` | 5 Agent 流水线 + Reviewer 反馈 | 复杂多文件任务 |

## 真实 LLM 评测

以下数据来自 `real-experiment` 命令，在 5 个自建任务上使用 deepseek-chat：

| 策略 | 通过 / 总数 | 结果 |
|---:|---:|---|
| react | 1/5 | baseline — old_string 匹配失败是主要瓶颈 |
| react-skill | 5/5 | 最佳 — Skill + EditPolicy 绕开 old_string 问题 |
| multi-agent | 4/5 | 较强，但 buggy_async 仍是 hard case |

这些结果是基于小型自建 benchmark，不应被理解为 SWE-bench 性能。

## EditPolicy 的核心经验

通过真实 LLM 失败分析发现：

1. **old_string_replace 很脆弱** — DeepSeek 经常无法生成精确匹配源码的字符串
2. **replace_function 可能过度重写** — LLM 可能改变函数签名、删除关键调用、丢失返回值字段
3. **解决方案**：按 bug 粒度选择编辑方式
   - Expression-level bug（单行修复）→ minimal old_string/patch edit
   - Function-level bug（多行逻辑修改）→ replace_function + AST 验证
   - 结构性重构 → apply_patch

详见 [docs/edit_policy.md](docs/edit_policy.md)。

## 命令参考

### 安全命令（不需要 API key）

```bash
# 诊断检查
MOCK_LLM=true python -m codepilot.main doctor

# 单任务执行（mock 模式）
MOCK_LLM=true python -m codepilot.main run \
  --repo ./examples/buggy_json_parser \
  --task 'Fix parse_user KeyError' \
  --test 'pytest' \
  --mode react-skill

# 单元测试
pytest tests/

# Mock benchmark 评测
MOCK_LLM=true python -m codepilot.main eval \
  --benchmark ./benchmarks/tasks.json

# Mock 多策略实验
MOCK_LLM=true python -m codepilot.main experiment \
  --benchmark ./benchmarks/tasks.json \
  --strategies naive,react,react_skill,multi_agent
```

### 真实 LLM 命令（可选，需要 API key）

```bash
export MOCK_LLM=false
export OPENAI_API_KEY="your_key"
export OPENAI_BASE_URL="https://api.deepseek.com"
export OPENAI_MODEL="deepseek-chat"

# 真实 LLM 单任务
python -m codepilot.main run \
  --repo ./examples/buggy_string_utils \
  --task 'Fix is_palindrome case sensitivity' \
  --test 'pytest' \
  --mode react-skill

# 真实 LLM 策略对比
python -m codepilot.main real-experiment \
  --tasks buggy_json_parser \
  --strategies react,react_skill
```

## 输出文件

每个任务在 `runs/<task_id>/` 下生成：

- `final_report.md` — 15 个章节的完整报告
- `trace.jsonl` — 结构化 trace（step_index, event_type, tool_name, risk_level, success, latency）
- `diff.patch` — git diff 补丁
- `test_report.md` — pytest 输出
- `plan.md` — 执行计划
- `react_steps.jsonl` — ReAct 每轮步骤
- `reflection.md` — 反思摘要
- `review.md` / `review_feedback.json` —（multi-agent 模式）
- `artifacts/` — 大型内容磁盘卸载

## 当前限制

- Benchmark 是自建 15 个小型任务，不是 SWE-bench
- buggy_async 在所有策略下仍是 hard case
- EditPolicy 当前是规则驱动（关键词 heuristic），不是 LLM 驱动
- 无大型仓库验证（所有任务 ≤ 3 个文件）
- 真实 LLM 结果有波动性（同 prompt 可能得到不同响应）
- 仅支持 Python/pytest，无多语言支持
- 不是生产级系统

详见 [docs/current_limitations.md](docs/current_limitations.md)。

## 下一步工作

- LLM 驱动的 EditPolicy（用 few-shot 分类替代硬编码规则）
- async-specific skill + pytest failure pattern 匹配
- 多语言支持（JS/TS/Go/Rust）
- Docker sandbox 工具执行
- SWE-bench 集成
- Web UI / TUI

## License

MIT
