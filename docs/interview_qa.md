# CodePilot Interview Q&A

---

## 1. 这个项目一句话是什么？

CodePilot 是一个实验型 AI Coding Agent Harness，实现了 ReAct 推理循环、Skill 系统、EditPolicy 和 Multi-Agent 协作，用于研究和对比不同 Agent 策略在代码修复任务上的效果。

---

## 2. 它和 Claude Code / Codex 有什么区别？

这是实验框架，不是产品。Claude Code 有完整的 IDE 集成、流式输出、hook 系统、sandbox 执行、多模态支持。CodePilot 是一个 CLI 工具，专注于验证 Agent 架构决策（ReAct vs Skill vs Multi-Agent）的正确性，benchmark 是自建的 15 个小型任务。

---

## 3. 为什么不是简单 API wrapper？

如果只是 OpenAI API wrapper，不会需要 ReAct Runtime、Skill Registry、EditPolicy、PatchIntent Engine、Function Contract Validation、FailureAnalyzer。这些组件构成了一个完整的 Agent 工程框架——LLM 只是一个组件，核心挑战在于让 LLM 的输出安全地落地为代码变更。

---

## 4. 为什么需要 MOCK_LLM？

两个原因。第一，开发效率：不需要 API key 就能跑通整个 pipeline，每次修改代码可以立即验证。第二，CI 可重复性：确定性 mock 保证每次评测结果一致，可以放入 CI。Mock 模式验证的是 Agent 框架逻辑的正确性，Real 模式验证的是 LLM 策略的实际效果。

---

## 5. MOCK 和 real LLM 有什么区别？

Mock 模式使用 per-repo 硬编码的修复函数（如 `_fix_calculator` 把 `return a * b` 改成 `return a / b`），每个 SubAgent 的 `_mock_response()` 返回确定性输出。Real 模式所有 LLM 调用走 OpenAI 兼容 API，输出不可预测。

---

## 6. ReAct Runtime 解决什么问题？

裸 LLM 调用是一次性的：给 prompt → 拿回复 → 结束。但修 bug 需要多轮交互：读文件 → 分析 → 修改 → 跑测试 → 测试失败 → 看错误 → 再改。ReAct Runtime 把这个过程编码为 Plan → Thought → Action → Observation → Reflection → Verify → 循环，每轮自动验证、失败后自动反思。

---

## 7. Skill Registry 的作用是什么？

把常见修复模式（如 "Python pytest 单文件 debug"、"JSON 解析错误修复"、"缺少 await"）编码为 reusable skill，包含触发器关键词、适用技术栈、工具白名单、执行工作流。当新任务到来时，SkillMatcher 根据 task_prompt 的 token 重叠度匹配最佳 skill，然后 EditPolicy 根据 skill 的建议选择编辑方式。

---

## 8. EditPolicy 是怎么来的？

来自真实 LLM 实验中的失败分析。最初只有 old_string_replace，DeepSeek 经常生成不精确的 old_string 导致编辑失败。于是我引入了 replace_function（AST 替换整个函数体），但对 expression-level bug（单行修改），LLM 倾向过度重写函数，造成函数签名被破坏。最终方案是按 bug 粒度选择：expression-level → minimal edit，function-level → replace_function。

---

## 9. 为什么 old_string_replace 不够？

LLM 需要在 read_file 后记住源码的精确字符（包括缩进和空格），然后在 Action 中一字不差地生成 old_string。DeepSeek 在这方面的表现不稳定——它理解了代码语义，但在字符级精确匹配上容易出错。`robust_edit_file` 做了去除空白符的 flexible 匹配和行级模糊匹配，覆盖了大部分简单情况，但在复杂缩进场景下仍会失败。

---

## 10. 为什么 replace_function 也不是万能？

以 buggy_json_parser 为例，bug 是 `data["name"]` → `data.get("name", "unknown")`（单行改动）。但如果让 LLM 用 replace_function 重写整个函数，DeepSeek 可能把 `parse_user(json_text)` 改成 `parse_user(data)`、删除 `json.loads(data)`、删除 `age` 字段。函数签名被破坏，测试失败。这是 Function Contract Validation 被引入的直接原因。

---

## 11. expression-level bug 和 function-level bug 怎么区分？

目前用关键词 heuristic：expression-level 的 indicators 包括 "replace * with"、"add .lower()"、".get("、"missing await" 等（单行修复），function-level 的 indicators 包括 "restructure"、"rewrite"、"refactor"、"implement" 等（多行逻辑改写）。这是一个规则驱动的分类器，未来可以改成 LLM few-shot 分类。

---

## 12. buggy_json_parser 的真实失败链路是什么？

1. react 模式：LLM 调了 edit_file，但 old_string 没匹配上 → diff 为空 → 失败
2. 早期 react-skill（replace_function）：LLM 重写了 parse_user → 把 `json_text` 参数改成 `data` → 删除了 `json.loads(data)` → 删除了 `age` 字段 → 函数签名被破坏 → 测试失败（import error / AttributeError）
3. 修复后 react-skill（EditPolicy）：EditPolicy 识别为 expression-level bug → 使用 minimal old_string edit → 只改一行 → 成功

---

## 13. 为什么 react-skill 比 react 好？

react-skill 多了三层保护：
- **Skill 匹配**：把任务路由到最相关的 skill，skill 预定义了首选编辑方式
- **EditPolicy**：根据 bug 粒度选择编辑方法，避免 old_string 匹配失败（对 function-level bug）和过度重写（对 expression-level bug）
- **EditorAgent**：在 react-skill 中可选地先生成 PatchIntent，再由工具层执行，比 LLM 直接调 edit_file 多了一层验证

---

## 14. multi-agent 为什么不是最高？

Multi-agent 的成功率 4/5，略低于 react-skill 的 5/5。原因：
- CoderAgent 和 ReviewerAgent 分别调 LLM——多一次 LLM 调用就多一次出错的可能
- ReviewerAgent 在 LLM 返回解析失败时默认 approve（mock fallback 太宽松）
- async 任务的 Reviewer 没有足够的领域知识来检测 "缺少 await"

---

## 15. async 为什么还是 hard case？

三方面原因：
- **LLM 层面**：`await` 只改变语义不改变输出——测试失败信息可能是 "coroutine was never awaited"，但 LLM 需要理解这意味着缺少 `await` 关键字
- **Skill 层面**：async 修复需要特定的 async skill，当前 skill 匹配器对 async 关键词的 token 重叠度不够
- **Reviewer 层面**：Reviewer 在检查 diff 时，一个 `await` 关键字的缺失在 diff 中只有一行差异，很难被 Reviewer 识别为关键缺失

---

## 16. Workspace Isolation 为什么重要？

评估 Agent 的可信度取决于 benchmark 是否被污染。如果 eval 直接在 examples 目录上运行，上一次运行的修复可能残留，导致下一次运行的 baseline 已经被修好了。Workspace isolation 确保每个 task 在独立副本中运行，baseline guard 在每次运行前验证原始 repo 仍然包含预期的 bug。

---

## 17. FailureAnalyzer 有什么用？

在真实 LLM 实验中，每个失败的 task 都会生成大量 trace 数据（trace.jsonl、diff.patch、test_report.md）。手工分析这些数据非常耗时。FailureAnalyzer 自动解析这些文件，将失败归类为 15 种类型之一（如 `edit_attempted_but_no_diff`、`function_signature_changed`、`no_edit_attempted` 等），并提取根因证据。这使得从 "这个任务失败了" 到 "为什么失败——old_string 不匹配，LLM 调了 4 次 edit_file 但每次都差一个缩进" 变得可能。

---

## 18. Trace / final_report 有什么作用？

面试时你可以打开 `runs/real_experiment_report.md`，指着一行说："你看，react 策略在这个任务上失败了，diff 为空。如果你点进去看 trace.jsonl，你会看到 LLM 调了 8 次 edit_file，每次都是 old_string not found。这说明问题不在 Agent 没尝试修改，而在于 edit 没有正确落地。"——这是有证据的分析，不是凭感觉说 "可能是...".

---

## 19. 这个项目不能夸大的地方是什么？

- 不能说是 SWE-bench 级别——benchmark 是自建 15 个小型 Python 任务
- 不能说是生产级系统——没有 sandbox、没有认证、没有 CI 集成
- 不能说是 Claude Code 复刻——没有 IDE 集成、没有多模态、没有 hook 系统
- 不能说 async 已解决——它仍然是 hard case
- 不能说 EditPolicy 是 AI 驱动的——目前是规则驱动

---

## 20. 下一步如果继续做，你会做什么？

优先级排序：
1. **真实 SWE-bench 对比**：在 SWE-bench-lite 上跑一次 react vs react-skill，产出可引用的数据
2. **LLM 驱动的 EditPolicy**：用 few-shot LLM 分类替代 heuristic 规则，提高对新颖 bug 类型的覆盖
3. **Docker sandbox**：工具执行在容器中完成，确保安全隔离
4. **async-specific skill**：为 async/await 修复写专门的 skill，包含 coroutine 检测和 pytest failure pattern 匹配
5. **多语言支持**：JS/TS/Go/Rust 的 repo_scanner + test_runner + skill
