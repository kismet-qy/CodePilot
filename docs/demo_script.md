# CodePilot 5 分钟 Demo 脚本

本 demo 仅使用 MOCK_LLM=true，不需要 API key，零成本，结果确定。

---

## 第 1 步：项目介绍（30 秒）

"CodePilot 是一个实验型 AI Coding Agent Harness。它有 4 种执行策略：naive mock 修复器、ReAct 推理循环、ReAct + Skill + EditPolicy、以及 multi-agent 流水线。我会展示 react-skill 策略修复一个真实 bug，然后带你看证据文件。"

---

## 第 2 步：医生诊断 — 验证所有组件（30 秒）

```bash
MOCK_LLM=true python -m codepilot.main doctor
```

指出：12 项检查通过 — LLM client、tools、command guard、trace logger、test runner、git tools、memory store、repo scanner、eval module、skill registry、react runtime、async engine。

---

## 第 3 步：react-skill 修复 buggy_json_parser（1 分钟）

```bash
MOCK_LLM=true python -m codepilot.main run \
  --repo ./examples/buggy_json_parser \
  --task 'Fix parse_user in json_parser.py: use .get(name, unknown) instead of direct key access' \
  --test 'pytest' \
  --mode react-skill
```

观察输出：
- Status: success
- Test Passed: True
- 输出文件列表

---

## 第 4 步：展示 final_report.md（1 分钟）

```bash
cat runs/<task_id>/final_report.md
```

指出关键章节：
- **Edit Policy Summary**：显示 selected_edit_policy、preferred_methods、actual_edit_methods_used
- **Skill Summary**：显示 matched_skill、code_action_required、code_action_taken
- **Test Result**：显示 Test Passed: True
- **Changed Files**：显示只修改了目标文件

---

## 第 5 步：展示 trace.jsonl — EditPolicy 的实际运作（30 秒）

```bash
cat runs/<task_id>/trace.jsonl | grep -E "edit_policy_selected|skill_code_action|patch_intent_applied"
```

指出关键事件：
- `edit_policy_selected` — EditPolicy 选对了编辑方法
- `skill_code_action_taken` — skill 要求的代码修改已执行
- `patch_intent_applied` — patch 成功写入

---

## 第 6 步：展示 diff.patch（30 秒）

```bash
cat runs/<task_id>/diff.patch
```

展示极小改动：只改了一行，其他什么都没动。

---

## 第 7 步：展示 real_experiment_report.md（30 秒）

```bash
cat runs/real_experiment_report.md
```

指出策略对比表：
- react: 1/5 (20%) — old_string 匹配失败
- **react-skill: 5/5 (100%)** — Skill+EditPolicy 显著提升
- multi-agent: 4/5 (80%) — buggy_async 仍是 hard case

---

## 第 8 步：解释核心经验（30 秒）

"这个项目最重要的发现不是说 react-skill 比 react 好。而是：编辑方式必须匹配 bug 粒度。

- Expression-level bug（单行修复）→ minimal old_string 或 patch edit
- Function-level bug（多行逻辑修改）→ replace_function + AST 验证

如果对所有任务都盲目用 replace_function，LLM 会过度重写、破坏函数签名。如果对所有任务都只用 old_string，DeepSeek 经常匹配不上精确的空格和缩进。"

---

## 第 9 步：说明限制（30 秒）

"让我明确说清楚这个项目不是什么：

- 不是 SWE-bench — benchmark 是自建的 15 个小型 Python 任务
- 不是生产级 — 没有 sandbox、没有 CI 集成
- buggy_async 在所有策略下仍然是 hard case
- EditPolicy 是规则驱动的，不是 LLM 驱动

项目的价值在于它是一个 Agent Harness，用来实验和验证策略设计。"

---

## 可选：真实 LLM Demo

如果面试官想看真实 LLM：

```bash
export MOCK_LLM=false
export OPENAI_BASE_URL='https://api.deepseek.com'
export OPENAI_API_KEY='<your_key>'
export OPENAI_MODEL='deepseek-chat'

python -m codepilot.main real-experiment \
  --tasks buggy_json_parser \
  --strategies react,react_skill
```

预期：react 失败（old_string 不匹配），react-skill 通过。

---

## 命令速查

全部安全（MOCK_LLM=true，不需要 API key）：

```bash
# 诊断检查
MOCK_LLM=true python -m codepilot.main doctor

# 单任务执行
MOCK_LLM=true python -m codepilot.main run \
  --repo ./examples/buggy_json_parser \
  --task 'Fix parse_user KeyError' \
  --test 'pytest' \
  --mode react-skill

# 单元测试
pytest tests/
```
