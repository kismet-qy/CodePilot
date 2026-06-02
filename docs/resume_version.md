# CodePilot 简历版本

---

## 项目一句话

CodePilot 是一个 AI 编程 Agent 实验平台，实现 ReAct 推理、多策略执行、编辑策略引擎和分层故障诊断，支持自动代码修复和测试验证。

---

## 中文 3 条版（适合简历项目经历）

- 独立设计并实现 **CodePilot**，一个 AI 编程 Agent 实验平台（~12,000 行 Python），支持 4 种执行策略（naive 确定性修复 / ReAct 推理循环 / ReAct+Skill+EditPolicy / 5-Agent 协作流水线），在 5 个任务上完成真实 LLM 策略对比实验
- 核心贡献：设计 **EditPolicy 编辑策略引擎**，支持 5 种编辑方法（old_string、replace_lines、apply_patch、replace_function、whole_file_rewrite）并**按 bug 粒度自动选择**，配套 AST 级函数契约验证（签名/参数/返回值/关键调用保护），将 real LLM 修复成功率从 20% 提升至 100%
- 实现 **分层故障诊断系统**（FailureAnalyzer，25+ 种分类）+ **多层 fallback 机制**（Action Bridge → Edit Application → Semantic Repair），在 2 个真实开源仓库（python-slugify、textdistance）上完成 15+ 次 real LLM 实验和 10+ 层系统性瓶颈的诊断与修复

---

## 中文 5 条版（适合详细简历或项目描述）

- 独立开发 **CodePilot v0.2.5**，一个 AI 编程 Agent 实验平台（12,171 行核心代码，446 个单元测试通过，49 个测试文件），包含 4 种执行策略、8 个内置 Skill、8 个功能子系统
- 设计 **ReAct 推理循环**（Plan → Thought → Action → Observation → Reflection → Verify），Thought 和 Reflection 阶段调用真实 LLM 进行上下文推理，每次代码修改后自动验证，测试通过即提前退出，减少冗余 LLM 调用
- 实现 **EditPolicy + PatchIntent 编辑引擎**：5 种编辑方法（old_string / replace_lines / apply_patch / replace_function / whole_file_rewrite），按 bug 粒度自动选择编辑策略（expression-level bug → 最小编辑；function-level bug → 完整函数替换 + AST 验证）；配套 6 步 AST 级函数契约验证（语法检查、签名保留、参数保护、关键调用保留、返回值键保留、类型匹配）
- 完成 **真实 LLM 多策略对比实验**（deepseek-chat，5 任务 × 3 策略）：react 策略 20%（old_string 匹配失败）、**react-skill 策略 100%**（Skill+EditPolicy 路由到正确编辑方式）、multi-agent 策略 80%；在 2 个真实开源仓库上进行 15+ 次实验，系统性诊断并修复 10+ 层 Agent 系统瓶颈
- 实现 **Action Bridge + Edit Application + Semantic Repair 三层 fallback**：ReAct 无行动时自动生成 PatchIntent → old_string 失败时自动转为 replace_lines/apply_patch → 修复落盘但测试失败时基于失败信息自动二次修复

---

## English 3 bullets

- Built **CodePilot**, an AI Coding Agent Harness (~12K lines Python, 446 tests) supporting 4 execution strategies (naive mock / ReAct loop / ReAct+Skill+EditPolicy / 5-agent pipeline) with real LLM strategy comparison on 5 tasks
- Designed **EditPolicy Engine** that selects from 5 edit methods based on bug granularity, with AST-level function contract validation (signature/parameter/return key preservation), improving real LLM repair success rate from 20% to 100%
- Implemented **multi-layer fallback system** (Action Bridge → Edit Application → Semantic Repair) and **FailureAnalyzer** (25+ categories), diagnosing and fixing 10+ systemic bottlenecks through 15+ real-repo experiments

---

## English 5 bullets

- Independently developed **CodePilot v0.2.5**, an AI Coding Agent experimental platform (~12,000 lines of Python, 446 unit tests, 49 test files) featuring 4 execution strategies, 8 built-in skills, and 8 functional subsystems
- Designed a **ReAct reasoning loop** (Plan→Thought→Action→Observation→Reflection→Verify) where Thought and Reflection phases call real LLMs for context-aware reasoning, with automatic post-edit verification and early exit on test pass to reduce redundant LLM calls
- Built an **EditPolicy + PatchIntent engine** with 5 edit methods (old_string, replace_lines, apply_patch, replace_function, whole_file_rewrite) that automatically selects strategies by bug granularity; expression-level bugs use minimal edits while function-level bugs use full function replacement with 6-step AST contract validation (syntax, signature, parameters, critical calls, return keys, type matching)
- Conducted **real LLM multi-strategy comparison** (deepseek-chat, 5 tasks × 3 strategies): react achieved 20% (old_string matching failures), **react-skill achieved 100%** (Skill+EditPolicy routing to correct edit method), multi-agent achieved 80%; ran 15+ experiments on 2 real-world open-source repos, systematically diagnosing and fixing 10+ layers of Agent system bottlenecks
- Implemented a **3-tier fallback system** (Action Bridge → Edit Application → Semantic Repair): auto-generates PatchIntent when ReAct produces no action, auto-converts to replace_lines/apply_patch when old_string fails, and auto-retries with failure-aware correction when patches land but tests fail

---

## 项目一句话（不同场景）

| 场景 | 一句话 |
|------|--------|
| 海投简历 | AI 编程 Agent 实验平台，4 种策略，5 种编辑方式，446 测试 |
| 面试开场 | 我做了个能自动修代码的 AI Agent——读代码、改代码、跑测试、写报告全自动 |
| 技术面深挖 | 这个项目的核心不是调 API，而是一整套 Agent 工程框架：推理循环、编辑策略引擎、多层 fallback、故障诊断系统 |
| 反问面试官 | 如果你感兴趣，我可以展开讲 EditPolicy 的设计——我是怎么从真实实验的失败数据中推导出"按 bug 粒度选编辑方式"这个结论的 |

---

## 技术关键词

Python, ReAct, LLM Agent, Tool Calling, Skill Registry, EditPolicy, PatchIntent, Multi-Agent, AST Validation, Workspace Isolation, Failure Analysis, MCP, Async Task Queue, pytest, Trace Logging, RepoSymbolIndex

---

## 如果被追问 "这个项目最大的技术难点是什么"

> 最大的难点不是某个具体模块的实现，而是"发现问题 → 诊断根因 → 迭代架构"这个循环。
>
> 举个例子：一开始我发现 old_string 替换经常失败——AI 写的 old_string 和文件里的对不上。我加了 flexible matching 和 repair retry，还是不够。于是我引入了 replace_function——不需要 old_string，AI 直接给完整函数代码。但对那种只需要改一行的 bug，AI 会把整个函数重写，参数名变了，关键代码丢了。我又加了 AST 级的函数契约验证来拦截坏的替换。
>
> 最终我发现：不是 old_string 好还是 replace_function 好，而是不同 bug 应该用不同编辑方式。单行改动用 old_string（改动最小），多行改动用 replace_function（加上 AST 保护）。这个认知经过了 4-5 次实验迭代才形成——它不是从论文里读到的，是从失败数据里挖出来的。
>
> 这个项目最大的价值，就是证明了我在面对复杂系统问题时的诊断和迭代能力。

---

## 如果被追问 "你和调 API 的人有什么区别"

> 调 API 是：把代码发给 ChatGPT，拿到一段"建议你改成 XXX"的文字，然后人工去改。
>
> 我做的是：设计并实现一套完整的系统，让 AI 能自主完成"读文件 → 分析 → 修改 → 验证 → 如果失败就反思重试"的整个闭环，而且每一步都有安全检查和故障记录。
>
> 这中间的工程挑战——怎么精确匹配文件内容、怎么防止 AI 改坏代码、怎么在 AI 不行动时自动接管、怎么从失败中自动诊断根因——才是 Agent 工程的真正难点。调 API 只占了整个系统不到 10% 的代码。
