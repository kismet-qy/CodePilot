# CodePilot Resume Versions

---

## 中文 3 条版

- 独立设计并实现 **CodePilot**，一个实验型 AI Coding Agent Harness，包含 **ReAct Runtime**（Plan→Thought→Action→Observation→Reflection→Verify）、**Skill Registry**（6 个内置 skill + 案例记忆）和 **EditPolicy 引擎**（5 种编辑策略 + AST 级函数契约验证）
- 完成 **3 策略 × 5 任务 真实 LLM 对比实验**：react 1/5（baseline）、**react-skill 5/5（最佳）**、multi-agent 4/5，通过 FailureAnalyzer 诊断 15 种失败原因；关键发现：按 bug 粒度选择编辑方式（expression-level → minimal edit / function-level → replace_function）是提升成功率的决定性因素
- 工程完整度：~10,500 行 Python、**334 个单元测试通过**、15 个 benchmark 任务（4 级难度）、Workspace Isolation + Baseline Guard、JSONL Trace + diff.patch + final_report 完整证据链

---

## 中文 5 条版

- 独立开发 **CodePilot v0.2.3**，一个包含 **4 种执行策略**（naive/react/react-skill/multi-agent）的 AI Coding Agent Harness，核心模块包括 ReAct Runtime、Skill Registry、EditPolicy、PatchIntent Engine、EditorAgent、Context Engine、MCP Adapter、Async Task Engine
- 实现 **EditPolicy + PatchIntent**：5 种编辑方法（replace_function / replace_lines / apply_patch / whole_file_rewrite / old_string_replace），配合 AST 级函数契约验证（签名检查、参数保护、关键调用保留、返回键保留），解决了 LLM 生成 old_string 不精确和 replace_function 过度重写的双重问题
- 完成 **真实 LLM 策略对比实验**（deepseek-chat，5 任务 × 3 策略）：
  - react: 1/5 — old_string 匹配失败是主要瓶颈
  - **react-skill: 5/5** — Skill + EditPolicy 显著提升稳定性
  - multi-agent: 4/5 — buggy_async 仍为 hard case
- 实现 **FailureAnalyzer**：自动解析 trace.jsonl + diff.patch + test_report.md，将失败归类为 15 种类型（edit_attempted_but_no_diff / function_signature_changed / critical_call_removed 等），支持从 "任务失败" 到 "根因诊断" 的完整复盘链路
- 工程实践：~10,500 行核心代码、**334 单元测试通过**、15 benchmark 任务（Level 1-4）、Isolated Workspace + Baseline Guard、JSONL Trace + diff.patch + final_report 证据链

---

## English 3 bullets

- Built **CodePilot**, an experimental AI Coding Agent Harness with **4 execution strategies** (naive/react/react-skill/multi-agent), featuring ReAct Runtime, Skill Registry, EditPolicy Engine, PatchIntent with AST-level function contract validation
- Conducted **real LLM strategy comparison** (5 tasks × 3 strategies): react 1/5 (baseline), **react-skill 5/5 (best)**, multi-agent 4/5. Key finding: selecting edit method by bug granularity (expression-level → minimal edit, function-level → replace_function) is the decisive factor for repair success
- Engineering: ~10.5K lines of Python, **334 unit tests passed**, 15 benchmark tasks across 4 difficulty levels, workspace isolation + baseline guard, JSONL trace + diff.patch + final_report evidence chain

---

## English 5 bullets

- Independently developed **CodePilot v0.2.3**, an AI Coding Agent Harness supporting 4 execution strategies: naive (deterministic mock), react (ReAct reasoning loop), react-skill (ReAct + Skill + EditPolicy), and multi-agent (5-role pipeline with reviewer feedback loop)
- Built **EditPolicy + PatchIntent Engine**: 5 edit methods with AST-level function contract validation (signature check, parameter preservation, critical call retention, return key preservation), discovered through real LLM failure analysis that old_string_replace is fragile and replace_function can over-rewrite
- Completed **real LLM strategy comparison** (deepseek-chat, 5 custom tasks × 3 strategies): react achieves 20%, **react-skill achieves 100%** by routing through Skill → EditPolicy → appropriate edit method, multi-agent achieves 80% with async remaining a hard case
- Implemented **FailureAnalyzer** that auto-classifies task failures into 15 categories (edit_attempted_but_no_diff, function_signature_changed, critical_call_removed, etc.) by parsing trace.jsonl, diff.patch, and test_report.md
- Production-quality engineering: ~10,500 lines of core Python, 334 passing unit tests, 15 benchmark tasks (Level 1-4), workspace isolation with baseline guard, structured JSONL trace + diff.patch + final_report evidence files

---

## 项目一句话介绍

CodePilot 是一个实验型 AI Coding Agent Harness，实现了 ReAct 推理、Skill 匹配、EditPolicy 和多 Agent 协作，在 5 个自建任务上完成真实 LLM 策略对比实验（react-skill 5/5）。

## 技术关键词

Python, ReAct, LLM Agent, Tool Calling, Skill Registry, EditPolicy, PatchIntent, Multi-Agent, MCP, Async Task Queue, pytest, Trace Logging, AST Validation, Workspace Isolation, Failure Analysis

## 可讲核心指标

- **334** 单元测试通过
- **15** 个自建 benchmark 任务（Level 1-4）
- **4** 种执行策略（naive / react / react-skill / multi-agent）
- **real LLM 实验**：react 1/5, react-skill 5/5, multi-agent 4/5
- **Workspace Isolation**：eval 不污染原始 benchmark
- **Trace / diff / final_report** 完整证据链
- 所有指标均为真实运行数据，非虚构
