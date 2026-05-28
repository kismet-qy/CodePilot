# Experiment Design

## Benchmark Levels

| Level | 类型 | 数量 | 描述 |
|-------|------|------|------|
| 1 | 单文件 bugfix | 7 | 单文件单 bug |
| 2 | 多文件 bugfix | 4 | 跨文件 bug |
| 3 | 功能添加 | 2 | 新增参数/配置 |
| 4 | 测试补全 | 2 | 补充测试和处理 |
| **Total** | | **15** | |

## Strategies

| Strategy | 描述 |
|----------|------|
| naive | 确定性 mock 修复 |
| react | ReAct loop (Plan→Thought→Action→Observe→Reflect) |
| react_skill | ReAct + Skill Matcher |
| multi_agent | Planner→Explorer→Coder→Tester→Reviewer |

## Metrics

strategy 对比表:

| strategy | tasks | success_rate | test_pass_rate | avg_duration_ms | avg_system_steps | avg_edit_calls | avg_test_runs | skill_hit_rate | reviewer_pass_rate | avg_reviewer_rounds |

per-task 对比表:

| task_id | level | naive | react | react_skill | multi_agent |

## Experiment Report 示例

`runs/experiment_report.md` 包含:
1. Experiment Configuration
2. Strategy Comparison (指标表格)
3. Per-Task Results (每个task在各策略下的结果)
4. Analysis (各策略优劣势)
5. Current Limitations

## 命令

```bash
MOCK_LLM=true python -m codepilot.main experiment \
  --benchmark ./benchmarks/tasks.json \
  --strategies naive,react,react_skill,multi_agent
```

## 注意

- Benchmark 是自建小型任务集 (15个)，不是 SWE-bench
- 每个 task 使用 isolated workspace
- 不污染 examples/
- 失败任务记录完整原因
