# Real Experiment Failure Analysis

## 为什么 5-task 实验失败率高

5-task 实验加入了 `buggy_async` 和 `buggy_pagination`，这两个任务对 deepseek-chat 的推理能力要求明显高于前三者：

| Task | Bug 类型 | 难度 |
|------|----------|------|
| buggy_string_utils | 字符串处理 (加 .lower()) | 低 |
| buggy_config | 字典 .get() 缺省值 | 低 |
| buggy_json_parser | 字典 key access → .get() | 中 |
| buggy_async | 异步语义 (缺 await) | 高 |
| buggy_pagination | 边界条件 (offset 计算) | 高 |

## buggy_async 失败原因

```python
# Buggy code
async def fetch_user_name(user_id):
    return _fetch_user_name_from_db(user_id)  # missing await
```

LLM 常见错误：
1. 直接把 `return _fetch_user_name_from_db(user_id)` 改成 `return await _fetch_user_name_from_db(user_id)` — 正确
2. 但有时 LLM 同时修改了 `_fetch_user_name_from_db` 的签名（错误）
3. 或者 LLM 不理解 coroutine 和 await 的关系，改错地方

## buggy_pagination 失败原因

```python
# Buggy code
return items[page:page + page_size]  # should be (page-1)*page_size
```

LLM 常见错误：
1. 写成 `return items[page-1:page-1 + page_size]` — 部分正确但不完整
2. 直接返回 `items[(page-1)*page_size:(page-1)*page_size + page_size]` — 正确但冗长
3. DeepSeek 常混淆 page number 和 offset 的关系

## 当前系统对 async 语义和边界条件推理的限制

1. **ReAct loop 只有 6 轮** — 复杂推理需要更多轮次探索和理解
2. **错误反馈不够精确** — test stderr 可能包含大段 traceback，LLM 难以定位根因
3. **没有 async-specific skill** — 现有的 6 个 skills 中没有针对 async/await 的专项处理
4. **没有 boundary-condition skill** — pagination offset 类的边界条件计算没有专门的 skill

## 后续优化方向

### 更强的 failure summary
- 把 pytest stderr 精简为前 3 个关键错误行
- 提取 `AssertionError: assert X == Y` 中的具体值差异
- 在 prompt 中显式标注 "expected: X, got: Y"

### 更明确的 test feedback injection
- 测试失败后，把错误行的 `assert` 语句和实际结果直接注入下一轮 context
- 格式: `Test failed at line N: expected X, got Y`

### async-specific skill
- 新建 `.skills/async_await_fix` (已有，但缺 case memory)
- 增加 "coroutine was never awaited" 的精确匹配
- 增加案例：正确的 await 用法示例

### pagination-specific examples
- 在 skill 的 examples.json 中加入正确修复和常见错误修复的对比
- 增加 offset 计算的边界测试用例

### reviewer 对边界条件做专项审查
- ReviewerAgent 应能检测 offset 计算中的 off-by-one 错误
- 对 `page`、`page_size`、`offset`、`index` 等变量做专项检查
