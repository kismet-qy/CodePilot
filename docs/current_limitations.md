# Current Limitations (v0.2.3)

本文档诚实记录 CodePilot v0.2.3 的边界。

---

## Not production-grade

CodePilot 是实验型 AI Coding Agent Harness，不是生产级系统：
- 无 sandboxed execution（Docker 等）
- 无用户交互确认流程（auto-accept 所有修改）
- 无认证/授权层
- 无 CI/CD pipeline 集成
- 无生产级错误恢复策略

---

## Not Claude Code clone

CodePilot 不是 Claude Code 的替代品。缺少：
- IDE 集成（VSCode/JetBrains）
- 多模态支持（截图分析）
- 完整的 hook 系统
- 实时 streaming 输出
- Worktree 隔离
- Background tasks / Cron 调度

---

## Not SWE-bench

Benchmark 是自建 15 个小型 Python 任务（Level 1-4），不是 SWE-bench：
- 任务规模小（20-80 行代码，1-3 个文件）
- 仅支持 Python/pytest
- 无 real-world 大型项目（Django、Flask、numpy 等）
- 无跨语言任务
- Real experiment 仅在 5 个任务上运行了 3 种策略

---

## Async hard case unresolved

`buggy_async`（缺少 `await` 关键字）在所有策略下仍是 hard case：
- react: diff 为空（old_string 不匹配）
- react-skill: 已通过
- multi-agent: Reviewer 未检测到缺少 await

原因：`await` 是语义级修改，只改变执行方式不改变输出；LLM 和 Reviewer 都难以从测试失败信息中推断出需要添加 `await`。

---

## EditPolicy is rule-based

当前 EditPolicy 使用关键词 heuristic 区分 expression-level bug 和 function-level bug：
- `is_expression_level_bug()` 基于关键词匹配（"replace * with"、"add .lower()" 等）
- 不是 LLM few-shot 分类
- 对新颖 bug 类型可能分类错误

---

## Real LLM results may vary

- DeepSeek 真实输出有波动性（同一 prompt 可能得到不同响应）
- 单次 real-experiment 的结果不能作为确定性结论
- 切换到不同模型（GPT-4o、Claude、Qwen）结果可能显著不同
- 当前未做 pass@k 多次运行取平均

---

## MCP is lightweight

- 内置 MCP server（codepilot-memory）是轻量实现，不是标准 MCP 协议
- 不支持 stdio/SSE transport
- 外部 MCP server 支持有限

---

## Async engine is local

- 本地 JSON 文件队列，无 Redis/RabbitMQ/Kafka 支持
- Worker 是单进程 asyncio，无分布式
- Checkpoint 仅在 mock 模式经过验证

---

## Subagents are role-restricted lite

- 不是 complex agent swarm
- 无 agent 间动态协商
- 严格顺序执行（Planner → Explorer → Coder → Tester → Reviewer），无并行
- ExplorerAgent 和 TesterAgent 不调用 LLM（走确定性路径）

---

## Single language

- 仅支持 Python/pytest
- 无 JS/TS/Go/Rust 的 repo_scanner、test_runner、skill

---

## No large repo validation

- 所有 benchmark 任务文件数 ≤ 3
- 未在 >100 文件的项目中测试
- 上下文管理在大仓库中的表现未知
