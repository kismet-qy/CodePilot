# EditPolicy Ablation

## Goal

这个 ablation 的目的不是刷成功率和刷榜，而是分析**代码编辑方式选择对真实 LLM 修复稳定性的影响**。

我们通过 `buggy_json_parser` 这条任务，系统性地对比了三种编辑策略在同一个 bug 上的表现，记录了每种策略的失败模式和改进方向。

## Case Study: buggy_json_parser

**Bug 描述**：

`json_parser.py` 中的 `parse_user` 函数用 `data["name"]` 直接访问字典键。当 JSON 数据中没有 `"name"` 字段时，抛出 `KeyError`。

**正确修复**：

```python
# 修改前
data["name"]

# 修改后
data.get("name", "unknown")
```

这是一个 **expression-level bug**——只涉及单行代码的表达式修改，不涉及函数逻辑重构。

**实际影响的测试**：

`test_json_parser.py` 中的 `test_parse_user_with_default_name` 期望 `parse_user` 在缺少 `name` 时返回 `"unknown"` 而不是抛出异常。

---

## Stage 1: old_string_replace Only

### 策略

让 LLM 通过 `edit_file` 工具，用精确的 `old_string` / `new_string` 对来进行字符串替换。

### 优点

最小编辑范围——只改一行代码，不触及函数的其他部分。理论上不会破坏函数签名、参数列表或返回值结构。

### 问题

真实 LLM（DeepSeek）在生成 `old_string` 时，经常无法与源码精确匹配：

- 源码：`    data["name"]`（4 个空格的缩进）
- LLM 输出：`data["name"]`（没有缩进）
- → `old_string not found` → edit 失败 → diff 为空

即使 `robust_edit_file` 做了去除末尾空白符的 flexible 匹配和行级模糊匹配，在缩进差异较大的情况下仍然会失败。

### 失败模式

- **`old_string_mismatch`**：old_string 与文件内容不匹配
- **`edit_attempted_but_no_diff`**：LLM 调用了 `edit_file`，但 diff.patch 为空（编辑未实际落盘）

### 在真实 LLM 实验中的表现

在 `react` 策略（默认使用 `edit_file`）下，`buggy_json_parser` 属于 4/5 失败案例之一。`FailureAnalyzer` 归类为 `edit_attempted_but_no_diff`。LLM 多次调用了 `edit_file`，但每次 `old_string` 都没有精确匹配上源码。

---

## Stage 2: Forced replace_function

### 策略

为了绕开 `old_string` 的精确匹配问题，强制使用 `replace_function`——让 LLM 输出完整的函数体，通过 AST 定位函数位置并整体替换。不需要 `old_string`。

### 优点

完全绕开了 `old_string` 匹配问题。LLM 只需要提供正确的函数逻辑，不需要关注缩进、空格等字符级细节。

### 问题

对于 expression-level bug（只需改一行），`replace_function` **过于重型**。

LLM 被要求输出整个函数体，可能：

- 修改函数名（`parse_user(json_text)` → `parse_user(data)`）
- 删除关键调用（`json.loads(data)` 被移除）
- 删除返回字典的字段（`age` 字段消失）
- 改变函数签名（参数名变化）

**真实案例**：在早期 react-skill 测试中，DeepSeek 将 `buggy_json_parser` 的 `parse_user` 函数重写为：

```python
def parse_user(data):          # 参数名变了
    return {
        "name": data.get("name", "unknown"),
        # age 字段被删除了
    }
```

原始函数是：

```python
def parse_user(json_text):
    data = json.loads(json_text)   # 关键调用
    return {"name": data["name"], "age": data.get("age", 0)}
```

测试失败，报错 `ImportError` 和 `AttributeError`。

### 失败模式

- **`overbroad_replace_function`**：replace_function 修改了超出 bug 范围的内容
- **`function_signature_changed`**：函数参数名或数量被改变
- **`critical_call_removed`**：关键调用（如 `json.loads`）被删除
- **`return_keys_removed`**：返回字典的字段被删除

---

## Stage 3: Function Contract Validation

### 策略

在 `replace_function` 写入磁盘之前，增加 AST 级函数契约验证。

### 检查项

`validate_replacement_function()` 在写入前执行 6 步验证：

1. **原始源码语法正确**：原始文件必须能通过 `ast.parse`
2. **新源码语法正确**：替换后文件必须能通过 `ast.parse`
3. **函数未被误删**：目标函数名在新源码中仍然存在
4. **函数类型一致**：`async def` 不能变成 `def`
5. **参数签名一致**：参数数量和名称不能改变
6. **关键调用保留**：`json.loads`、`config.get` 等调用不能消失
7. **返回字典键保留**：如果原函数返回 `dict`，键不能减少

任何一步失败 → 文件回滚 → 返回详细错误信息。

### 作用

有效**拦截**了 Stage 2 中的过度重写——当 LLM 生成的 `replace_function` 会破坏函数签名时，文件不会写入，LLM 会收到明确的错误信息。

### 局限

只能**拦截**坏 patch，不能**自动生成**正确 patch。当 function contract validation 拒绝了一个过度的 `replace_function` 后，LLM 仍然需要生成新的修改——如果 LLM 每次都过度重写，validation 会拦截每次尝试，循环会耗尽。

---

## Stage 4: Adaptive EditPolicy

### 策略

核心洞察：**不是 old_string_replace 或 replace_function 哪一方绝对更好，而是编辑方式的粒度应匹配 bug 的粒度**。

`select_edit_policy()` 按以下逻辑分类：

| Bug 类型 | 特点 | 首选编辑方式 | 原因 |
|----------|------|------------|------|
| Expression-level | 单行修复（改一个运算符、加默认值、改一个函数调用） | old_string_replace / apply_patch / replace_lines | 改动最小，过度重写风险最低 |
| Function-level | 多行逻辑修改、函数重构 | replace_function | 不需要 old_string，AST 验证保护 |
| 结构性重构 | 跨文件、可 diff | apply_patch | git 级精确 |
| 小文件（< 8000 字符） | 整体可控 | whole_file_rewrite | 文件小所以安全 |

`is_expression_level_bug()` 通过关键词 heuristic 分类：

- Expression indicators: "replace * with", "add .lower()", ".get(", "missing await", "fix", "KeyError"
- Function indicators: "restructure", "rewrite", "refactor", "implement", "add feature"

### 对 buggy_json_parser 的影响

EditPolicy 正确识别 `buggy_json_parser` 为 **expression-level bug**（关键词：`.get(`、`KeyError`、`fix`），路由到 minimal `old_string_replace` 作为首选。

同时保留了 `replace_function` 作为 fallback——如果 `old_string` 匹配仍然失败，function contract validation 保护下的 `replace_function` 会在 backstop 位置。

---

## Result

在随后的真实 LLM 实验中（`real-experiment`），`buggy_json_parser` + `react-skill` **成功**：

- `test_passed=True`
- `changed_files=1`（仅 `json_parser.py`）
- `diff_non_empty=True`
- EditPolicy 选择 `old_string_replace` 作为首选方法

具体数据记录在 `runs/real_experiment_report.md`、对应 task 的 `final_report.md` 和 `trace.jsonl` 中。

---

## Key Lesson

`old_string_replace` 和 `replace_function` 都不是绝对最优。

| 方法 | 适用场景 | 不适用场景 |
|------|---------|-----------|
| old_string_replace | Expression-level bug（单行） | LLM 无法生成精确 old_string 时 |
| replace_function | Function-level bug（多行） | Expression-level bug（过度重写风险） |

CodePilot 的核心改进是将编辑方式选择从**固定规则**（"所有任务都用 X"）升级为 **bug-scope-aware EditPolicy**（"看任务类型选方法"）。

---

## Interview Talking Point

面试可以这样说：

> "这个 ablation 来自真实 LLM 实验中反复出现的失败模式。一开始我只用 old_string_replace——4/5 任务都因为 old_string 不匹配而失败。于是我尝试了 replace_function 来绕开 old_string——但对 expression-level bug，LLM 会过度重写函数，把参数名改了、删了关键调用。
>
> 我意识到问题不是选 old_string 还是选 replace_function——而是编辑方式的粒度应该匹配 bug 的粒度。Expression-level bug 用 minimal edit，function-level bug 用 replace_function 加 AST 验证。
>
> 这体现了我做项目的方法论：不是从论文里读到一个方案然后实现，而是在真实实验中发现问题、诊断根因、迭代架构、用数据验证。EditPolicy 不是我的第一版设计——是我的第四版。"

---

## Evidence Files

相关证据文件：

- `runs/real_experiment_report.md` — react vs react-skill vs multi-agent 的策略对比
- `runs/*/final_report.md` — 单任务 EditPolicy 选择记录
- `runs/*/trace.jsonl` — old_string mismatch / function_signature_changed 事件
- `runs/*/diff.patch` — edit 失败时 diff 为空的记录
- `docs/edit_policy.md` — EditPolicy 设计文档
- `docs/version_notes_v0_2_2_edit_policy.md` — EditPolicy 演进笔记

---

## Ablation Summary Table

| Stage | Edit Strategy | buggy_json_parser Result | Primary Failure Mode |
|-------|-------------|------------------------|---------------------|
| 1 | old_string_replace only | FAIL | old_string mismatch → diff empty |
| 2 | forced replace_function | FAIL (over-rewrite) | function_signature_changed / critical_call_removed |
| 3 | + Function Contract Validation | FAIL (blocked, no correct patch) | validation rejects bad patch but can't generate correct one |
| 4 | Adaptive EditPolicy (expression-level → minimal edit) | PASS | — |

这个表格可以直接用在面试和简历中。
