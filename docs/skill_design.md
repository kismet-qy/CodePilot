# Skill Design

## Skill 文件结构

每个 skill 包含三个文件:

```
.skills/<skill_name>/
  SKILL.md       - 可读描述
  workflow.yaml  - 结构化工作流定义
  examples.json  - 历史案例
```

## workflow.yaml 格式

```yaml
name: python_pytest_debug
description: 修复 Python pytest 失败任务
triggers:
  - pytest failed
  - assertion error
tech_stack:
  - python
tools:
  - read_file
  - grep
  - edit_file
  - bash
workflow:
  - run_target_tests
  - summarize_failure
  - locate_related_file
  - patch_code
  - rerun_tests
constraints:
  max_test_runs: 3
  max_edit_files: 3
```

## Skill Matcher 打分机制

| 匹配条件 | 权重 |
|----------|------|
| trigger 命中 | +3 |
| tech_stack 匹配 | +2 |
| 关键词匹配 | +2 |
| 测试失败类型匹配 | +2 |
| 历史成功率高 (>80%) | +1 |

## 内置 Skills (6个)

1. **python_pytest_debug** - pytest 失败调试
2. **json_parser_fix** - JSON KeyError 修复
3. **async_await_fix** - 缺失 await 修复
4. **config_default_fix** - 配置默认值修复
5. **pagination_bug_fix** - 分页 offset 修复
6. **order_total_discount_fix** - 订单折扣计算修复

## CLI 命令

```bash
# 列出所有 skills
python -m codepilot.main skill list

# 查看单个 skill
python -m codepilot.main skill show python_pytest_debug

# 统计
python -m codepilot.main skill stats

# react-skill 模式
python -m codepilot.main run --mode react-skill ...
```
