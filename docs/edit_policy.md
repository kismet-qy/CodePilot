# Edit Policy

## 为什么 old_string_replace 不能作为默认策略

真实 LLM（尤其是 DeepSeek）在生成精确 `old_string` 时经常出错：空格不一致、引号差异、上下文不完整。结果：`edit_file` 报告成功（找到了匹配）但实际是 no-op，或者直接找不到 old_string → changed_files=0 → diff_non_empty=False → 任务失败。

参考 Aider、Cline、Claude Code 等工具的设计：
- Aider：多种 edit format，不同模型适合不同编辑方式
- Cline：diff/edit apply 是核心子系统
- Codex：模型输出结构化 patch intent，工具负责 apply
- Claude/OpenHands：old_string exact match 很脆弱，只能作为 fallback

## EditPolicy 如何选择编辑方式

`select_edit_policy()` 根据 model / task / file 选择：

| 条件 | 首选 | 备选 |
|------|------|------|
| Python 函数级 bugfix + 已知函数名 | replace_function, replace_lines, apply_patch | old_string_replace |
| 小文件 (<8000 chars) | replace_function, whole_file_rewrite, apply_patch | old_string_replace |
| 多文件任务 | apply_patch, replace_function, replace_lines | old_string_replace |
| DeepSeek 模型 | 永远不首选 old_string_replace | old_string 仅作最后的 fallback |

## DeepSeek 下为什么优先 replace_function / apply_patch

DeepSeek 在精确复制源码字符串时不稳定。`replace_function` 只要求模型输出完整的函数体、函数名和文件路径，工具层通过 AST 定位和替换——不需要模型逐字符匹配源码。

## old_string_replace 何时作为 fallback

- 变化极短（单行，<20 chars）
- 所有 structured patch method 都失败
- MOCK_LLM 模式（确定性修复）
- 用户明确要求 edit_file

## EditorAgent Lite 的职责

EditorAgent 将"理解需求"和"生成可落盘修改"分离：
- 输入：task, target_file, latest_source, preferred_edit_method
- 输出：PatchIntent（不直接写文件）
- MOCK_LLM=true 时返回 deterministic output
- LLM 失败时返回 structured error，不崩溃

## Skill Action Contract 如何防止只读不修

bugfix 类型 skill 设置 `code_action_required=True`：
- 任务不能只 read_file 后结束
- max_rounds-2 时仍未产生 code action → 触发 `code_action_forced` 强制要求
- 最终仍无 code action → failure_category = `skill_action_missing`

## CodePilot 编辑链路

```
LLM expresses intent → EditPolicy selects method
  ├── replace_function (AST-based, preferred for Python)
  ├── replace_lines (line-range based)
  ├── apply_patch (git apply / difflib)
  ├── whole_file_rewrite (small files only)
  └── old_string fallback (last resort)
```
