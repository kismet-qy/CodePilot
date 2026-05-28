# ReAct Runtime

## 为什么需要 ReAct

传统的 naive tool-calling loop 是: LLM调用 → 工具执行 → 结果反馈 → 继续。这种模式缺少结构化的推理和反思，容易在失败后盲目重试。

ReAct (Reasoning + Acting) 在每个动作前后加入:
- **Thought**: 推理当前状态，决定下一步
- **Action**: 执行具体工具调用
- **Observation**: 收集工具执行结果
- **Reflection**: 反思执行结果，调整策略

## ReActStep Schema

```
{
  "step_index": 1,
  "phase": "action|thought|observation|reflection|verify",
  "reasoning_summary": "可展示的推理摘要",
  "action_type": "read_file|edit_file|bash|...",
  "tool_name": "具体工具名",
  "tool_args": {},
  "observation_summary": "工具输出摘要",
  "success": true|false,
  "error": "错误信息",
  "created_at": "ISO timestamp"
}
```

## 执行流程

1. **Plan** - 分析任务，生成执行计划
2. **Thought** - 每轮开始时的推理摘要
3. **Action** - 解析并执行工具调用
4. **Observation** - 收集工具输出
5. **Reflection** - 评估上一步结果，决定下一步策略
6. **Verify** - (仅对代码修改) 运行测试验证
7. **Repeat 或 Final** - 达到 max_rounds (默认6) 或测试通过

## 和 naive loop 的区别

| 特性 | naive | ReAct |
|------|-------|-------|
| 推理记录 | 无 | reasoning_summary |
| 失败反思 | 无 | Reflection |
| 测试驱动 | 最后验证 | 每步验证 |
| 状态持久 | 无 | ReActState |
| 可追溯 | 基础trace | react_steps.jsonl |
| 输出 | plan/diff/report | + reflection.md |

## MOCK_LLM 模式

在 MOCK_LLM=true 时，ReActRuntime 不会跳过推理流程:
- 仍生成 plan、thought、action、observation、reflection
- 使用确定性 mock 响应
- react_steps.jsonl 和 reflection.md 正常生成
- 验证流程正常执行

## 文件输出

- `runs/<task_id>/plan.md` - 执行计划
- `runs/<task_id>/react_steps.jsonl` - 每步详细记录
- `runs/<task_id>/reflection.md` - 反思摘要
- `runs/<task_id>/trace.jsonl` - 包含 react_* event_type
