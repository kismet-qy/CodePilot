# Current Limitations (v0.2)

本文档诚实记录 CodePilot v0.2 的边界。

## 不是完整 Claude Code

CodePilot 是 AI Coding Agent Harness 工程框架，不是 Claude Code 的替代品。缺少:
- 完整的 VSCode/JetBrains IDE 集成
- 多模态 (截图分析)
- 完整的 hook 系统
- 实时 streaming 输出

## 不是生产级 Coding Agent

- Mock 模式依赖 per-repo 硬编码 fixer 函数
- Real LLM 模式依赖外部 API 质量和可用性
- 没有生产级错误恢复策略
- 没有用户交互确认流程 (auto-accept 所有修改)
- 没有 sandboxed execution

## MCP 是轻量内置 Server

- 不是标准 MCP 协议实现
- 不支持外部 MCP servers
- 不支持 stdio/SSE transport
- 仅内置一个 codepilot-memory server

## Async 是本地 JSON 队列

- 无 Redis/RabbitMQ/Kafka 支持
- 无分布式 worker pool
- 无持久化状态机 (checkpoint 仅在 mock 可用)
- 无超时自动取消

## Subagent 是 Role-Restricted Lite

- 不是复杂 agent swarm
- 无 agent 间动态协商
- 严格顺序执行
- 无并行 agent 执行

## Benchmark 是自建小型任务集

- 15 个自建任务，不是 SWE-bench
- 仅支持 Python/pytest
- 无多语言支持
- 无 real-world 大型项目

## Real LLM 路径限制

- 依赖 OPENAI_API_KEY 和 OPENAI_BASE_URL
- Real LLM 调用可能超时或返回错误格式
- LLM 返回格式不确定性导致 parse error
- 成本不可控 (每次调用消耗 tokens)

## 不支持的功能

- 无 streaming 输出
- 无 Web UI
- 无 GitHub/GitLab 集成
- 无 CI/CD pipeline
- 无 multi-repo 操作
