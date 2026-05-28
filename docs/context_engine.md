# Context Engine

## 架构

CodePilot 的 Context Engine 管理三层上下文:

### Short-term Context
- 当前 ReAct loop 中的 thought/action/observation
- 保留最近5轮

### Working Context
- 文件摘要、测试输出、diff 摘要
- 大内容自动转为 artifacts

### Long-term Context (Memory)
- .codepilot/memory.json
- 历史任务、修复记录

## Artifact Store

当内容超过阈值时，不直接注入 prompt，而是落盘为 artifact:

### 阈值
- 文件内容: > 2000 chars
- 测试日志: > 3000 chars
- diff: > 3000 chars
- LLM 原始响应解析失败时: 自动保存

### Artifact 类型
- `file_content` - 大文件内容
- `test_output` - 测试输出
- `diff` - git diff
- `tool_output` - 工具输出
- `llm_raw_response` - LLM 原始响应
- `context_snapshot` - 上下文快照

### 存储格式
`runs/<task_id>/artifacts/art_<kind>_<hash>.md`

## ContextEngine API

```python
engine = ContextEngine(run_dir)
engine.set_user_goal("Fix login bug")
engine.add_observation("test failed: assertion error")
engine.add_file_summary("auth.py", content)
engine.add_diff_summary(diff_text)
ctx = engine.build_prompt_context()
```

## Compaction Policy

当 observations + summaries 超过 20 条时触发 compact:
1. 保留 user goal 和 plan
2. 保留最近 5 条 observations
3. 保留最近 3 条 file/test/diff summaries
4. 丢弃中间部分

## 输出

`final_report.md` 中的 Context Summary 章节包含:
- artifacts_count
- compact_count
- largest_artifact
- context_strategy
