# Interview Notes

## 项目一句话介绍

CodePilot 是一个从零构建的 AI Coding Agent Harness 工程框架，实现了 ReAct Runtime、Skill Registry、Subagent Lite、MCP Integration、Async Task Engine 等中上难度的 Agent 基础设施。

## 为什么不是简单 wrapper

- 不是 LangChain/LlamaIndex 的一层薄封装
- 自己实现了完整的 agent loop (ReAct Runtime)
- 自己实现了 skill matching、subagent 权限管理、MCP tool adapter
- 每次 LLM 调用、tool call、reflection 都有 trace
- Mock/Real 双模式保证可测试性

## 创新点

1. **ReAct Runtime**: 不是简单的 tool-calling loop，而是加入了 structured reasoning + reflection
2. **Skill Registry**: 基于触发词/技术栈/历史成功率的多维匹配
3. **Subagent Lite**: 5 个角色，每个有明确的工具权限边界 (不是 agent swarm)
4. **Context Engine**: 自动将大内容落盘为 artifact，只注入摘要到 prompt
5. **Mock/Real 双模式**: MOCK_LLM=true 保证所有功能可测试；MOCK_LLM=false 接入真实 LLM

## 不足 (诚实表述)

1. 不是完整的 Claude Code 替代品
2. 不是生产级 Coding Agent
3. MCP 是轻量内置 server，不是标准 MCP 协议实现
4. Async 是本地 JSON 队列，不是分布式系统
5. Subagent 是顺序执行的 role-restricted lite
6. Benchmark 是自建 15 个小型任务，不是 SWE-bench
7. Real LLM 路径依赖外部 API 质量和可用性

## 面试可能被问的问题

### Q: 这个项目和 Claude Code / Cursor 的区别？
A: 这些是成熟产品，CodePilot 是学习性质的 Agent 工程框架。重点在于理解 agent loop、context management、skill matching、subagent coordination 这些底层机制。

### Q: 为什么不用 LangChain？
A: LangChain 封装了很多细节，我选择自己实现以深入理解: ReAct loop、context compaction、tool permission model、trace logging 等核心机制。

### Q: 如何处理 LLM 调用失败？
A: 失败时不直接崩溃，生成 failed final_report.md 并记录 Failure Reason。trace.jsonl 记录完整错误信息。MOCK_LLM 模式保证核心逻辑可测试。

### Q: 如何扩展新的 skill？
A: 在 .skills/ 下创建新目录，添加 SKILL.md + workflow.yaml + examples.json。SkillRegistry 自动加载。SkillMatcher 基于多维打分自动匹配。

### Q: 如何处理多文件修改任务？
A: 通过 ReAct loop 的 reflection 机制，每步测试验证，失败后调整策略。Multi-agent 模式通过 Reviewer 审查 diff 范围。

## 回答要点

- 强调 "理解底层机制" 而非 "调包"
- 展示 Mock/Real 双模式分离设计和可测试性
- 通过 trace 和 final_report 展示可观测性
- 通过 benchmark + experiment 展示可量化评估
