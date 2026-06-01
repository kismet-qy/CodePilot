# CodePilot 项目演进故事

这是 CodePilot 从零到一的完整叙事——用于面试中 3-5 分钟讲清楚项目的演进逻辑。

---

## 第一阶段：v0.1 — Mock Coding Agent（打地基）

最初的问题是："能不能不依赖任何 LLM，先把 Agent 框架搭出来？"

把整个 pipeline 建好——CLI、TaskRunner、tool schemas、test runner、trace logger、git diff、final report——全部用 `MOCK_LLM=true` 控制。创建了 7 个带 bug 的示例仓库，为每个仓库写了确定性的 mock 修复函数（dispatch table 模式）。Mock benchmark 7/7 通过，37 个测试全绿。

**这个阶段的认知**：先把框架调通，之后接真实 LLM 时才能分清是框架 bug 还是模型问题。

---

## 第二阶段：v0.2 — ReAct + Skills + Multi-Agent（架构扩展）

并行加了 6 个新子系统：

- **ReAct Runtime**：Plan → Thought → Action → Observation → Reflection → Verify
- **Skill Registry**：6 个 skills，trigger 匹配 + 技术栈打分 + 历史追踪
- **Multi-Agent Pipeline**：Planner → Explorer → Coder → Tester → Reviewer，带反馈循环
- **Context Engine**：Artifact store 存大内容，Compactor 提供 4 种压缩策略
- **MCP Integration**：内置 MCP server，6 个工具
- **Async Engine**：任务队列 + worker + checkpoint + cancel

代码从 2000 行涨到 7400 行，测试从 37 涨到 206。

**但 SubAgent 是空壳**——PlannerAgent、CoderAgent、ReviewerAgent 的 `run()` 方法返回的是硬编码模板字符串，根本没调 LLM。

---

## 第三阶段：真实 LLM 暴露 old_string 问题

接上 deepseek-chat，跑第一次 `real-experiment`：

- react: 1/5 (20%)
- react-skill: 还没有竞争力
- multi-agent: 还没有竞争力

**react 的 4 个失败全是一个根因**：`edit_file` 被调了，但 diff.patch 是空的。LLM 生成的 `old_string` 跟源码对不上——缩进不对、空格不对、格式不对。

后来建了 `_execute_edit_with_grounding`：编辑前重新读文件 → 构建修复 prompt（含精确源码）→ 逐级放宽权限重试（exact → fuzzy → whole_file）。有帮助，但没根治——DeepSeek 在字符级精确匹配上就是不稳定。

---

## 第四阶段：replace_function 修了一些问题，又制造了新问题

为了彻底绕开 old_string，引入了 `replace_function`：让 LLM 提供完整的修正后函数体，用 AST 解析定位函数位置并替换整个函数体。不需要 old_string 了。

这个方法对于 function-level 的 bug 很有效。但在 `buggy_json_parser` 上出了新问题：

这个 bug 只需要改一行：`data["name"]` → `data.get("name", "unknown")`。但 LLM 被要求输出完整函数体时，把 `parse_user(json_text)` 改成了 `parse_user(data)`，删掉了 `json.loads(data)` 调用，删掉了 `age` 字段。函数签名被破坏，测试失败。

**同一个 LLM，同一个任务，但换了编辑方法后出现了完全不同的失败模式**：不再是 old_string 不匹配，而是函数过度重写。

---

## 第五阶段：Function Contract Validation（函数契约验证）

建了 `validate_replacement_function()`——在每次 `replace_function` 写入磁盘前执行 6 步 AST 级检查：

1. 原始源码语法检查
2. 新源码语法检查
3. 函数是否被保留（没被误删）
4. 函数类型是否一致（async def 不能变 def）
5. 参数签名是否一致（数量和名称）
6. 关键调用是否保留（json.loads、config.get 等）
7. 返回字典的键是否保留（没有字段被意外删除）

任何一步失败 → 文件回滚 → 返回详细错误信息给 LLM。

---

## 第六阶段：EditPolicy — 不是选一种编辑方法，是选对的方法

第三到第五阶段的教训很明确：**没有哪一种编辑方法是万能的**。正确的方法取决于 bug 的类型：

| Bug 类型 | 最佳方法 | 原因 |
|----------|---------|------|
| Expression-level（单行修复） | old_string + flexible matching | 改动最小，过度重写风险低 |
| Function-level（多行逻辑改动） | replace_function | 不需要 old_string，AST 保护生效 |
| Structural（跨文件、可 diff） | apply_patch | git 级别精度 |
| 小文件（< 8000 字符） | whole_file_rewrite | 文件小所以安全 |

建了 `select_edit_policy()`——一个规则驱动的分类器，检查 task prompt 关键词、文件大小、语言和模型类型，选择首选和 fallback 编辑方法。

---

## 第七阶段：v0.2.2 — LLM 驱动的 SubAgent + 统一 StrategyRunner

补齐了剩下的空心模块：

- **BaseAgent.run_llm()**：统一 LLM 调用，结构化 JSON 输出 + mock fallback
- **PlannerAgent + CoderAgent + ReviewerAgent**：全部调用 `run_llm()`，带结构化 schema
- **StrategyRunner**：4 种策略的统一入口，替换了分散的 if-else
- **EditorAgent**：专用 PatchIntent 生成器，与文件写入分离
- **CaseMemory**：per-skill 案例持久化 + Jaccard 相似度匹配

测试从 206 涨到 334。

---

## 第八阶段：v0.2.3 — 真实 LLM 实验验证了整个架构

跑了最终的真实 LLM 实验：

| 策略 | 通过 | 关键认知 |
|---:|---:|---|
| react | 1/5 (20%) | 裸 ReAct 仍然脆弱——old_string 匹配是瓶颈 |
| **react-skill** | **5/5 (100%)** | Skill → EditPolicy → 正确的编辑方法 → 成功 |
| multi-agent | 4/5 (80%) | 有效，但 buggy_async 仍是 hard case |

**react-skill 的 100% 验证了 EditPolicy 的核心假设**：skill-aware 的编辑方法选择才是决定性因素，不是给所有任务都换成 replace_function。

**buggy_json_parser**——第四阶段里因为 replace_function 过度重写而失败的那个任务——现在 react-skill 下干净地通过了，因为 EditPolicy 正确识别它是 expression-level bug，路由到了 minimal old_string edit。

---

## 第九阶段：v0.2.5 — Real-World Smoke 暴露系统边界

自建 benchmark 上 react-skill 5/5 看起来完美。但在真实开源仓库（python-slugify）上，6 次 attempt 全部失败。这不是坏事——它暴露了自建 examples 完全看不到的 7 层系统性问题：

1. **venv import error** — 真实仓库有依赖，测试命令需要 repo-local venv
2. **Skill coverage gap** — 没有 string/slug skill，被误匹配到 async
3. **Path resolution** — slugify.py vs slugify/slugify.py
4. **Dependency pollution** — .venv-smoke 860+ 文件淹没 glob
5. **Target function inference** — smart_truncate vs slugify 的平局
6. **Context wiring** — infer 缺少 test_code，无法用 AST 定位函数
7. **Scoring tiebreak** — 4-way tie 按字母排序选错

经过 6 轮 staged hardening，验证了前 6 层修复，第 7 层仍待解决。v0.2.5 在此收束——不是证明 CodePilot 能修真实仓库，而是证明 real-world smoke 的诊断价值。

**核心结论**：自建 benchmark 验证 agent 在已知场景下的行为；real-world smoke 验证 agent 在未知仓库上的鲁棒性。两者互补，缺一不可。

---

## 这个故事在面试中意味着什么

这不是一个"我建好了，它跑通了"的项目。这是一个"我建好了、接上了真实 LLM、发现了系统性失败、诊断了根因、迭代了架构、用数据验证了结论"的项目。

EditPolicy 不是从论文里读到然后实现的。它是看着 diff.patch 连续 4 次返回空文件，然后看着 `json_parser.py` 被 LLM 改得面目全非——然后意识到正确的方案不是选一种方法，而是按 bug 选对的方法。
