# Subagent Design

## 5 个 Subagent

### PlannerAgent
- 职责: 理解任务、生成计划、决定是否用 skill/reviewer
- 工具: repo_scan, memory_search, skill_match, read_file, grep, glob
- 禁止: edit_file, write_file, bash

### ExplorerAgent
- 职责: 只读探索代码、定位相关文件
- 工具: read_file, grep, glob, repo_scan
- 禁止: edit_file, write_file, bash

### CoderAgent
- 职责: 根据计划修改代码、生成最小 diff
- 工具: read_file, edit_file, write_file, grep
- 禁止: bash

### TesterAgent
- 职责: 运行测试、总结失败原因
- 工具: bash, test_runner, read_file
- 禁止: edit_file, write_file

### ReviewerAgent
- 职责: 审查 diff、检查任务对齐、安全扫描
- 工具: git_diff, read_file, security_scan
- 禁止: edit_file, write_file, bash

## Multi-Agent 流程

```
Task
  → PlannerAgent 生成 plan
  → ExplorerAgent 定位文件
  → CoderAgent 修改代码
  → TesterAgent 运行测试
  → ReviewerAgent 审查 diff
  → 如果 reviewer 不通过
      → CoderAgent 根据 feedback 二次修复
  → 最多 reviewer_rounds=2
  → Final
```

## Reviewer 输出

`review_feedback.json`:
```json
{
  "approved": true,
  "risk_level": "low",
  "issues": [],
  "required_changes": [],
  "review_round": 1
}
```

## 输出文件

- `runs/<task_id>/exploration.md`
- `runs/<task_id>/review.md`
- `runs/<task_id>/review_feedback.json`

## 注意

Subagent 是 **role-restricted lite**，不是复杂的 agent swarm:
- 没有 agent 间通信协议
- 没有动态 agent 生成
- 严格顺序执行 (Planner → Explorer → Coder → Tester → Reviewer)
- 每个 agent 有明确的工具权限边界
