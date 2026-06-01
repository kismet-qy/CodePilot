# Real-World Smoke Evaluation

## Motivation

CodePilot 当前的自建 benchmark（15 个 `examples/` 任务）定位为 **controllable failure-mode benchmark**——用于验证 Agent Harness 链路完整性、观察特定失败模式、以及做 strategy comparison 和 EditPolicy ablation。

**Real-world smoke** 的目标不是做一个新 benchmark，而是用最小成本验证：**CodePilot 在非自建 examples 的仓库上，能否完成 issue-to-patch 的最小闭环？**

## Why not SWE-bench now

SWE-bench 工程成本高、与当前项目定位不匹配。CodePilot 不声称 SWE-bench 能力。

## Prepared Smoke Tasks

两个 synthetic bug on real-world open-source repo：

| task_id | repo | bug type | buggy line | baseline |
|---|---|---|---|---|
| real_smoke_python_slugify_separator_strip | [python-slugify](https://github.com/un33k/python-slugify) | 字符串：缺少 separator strip | slugify.py:174 | 17 fails ✅ |
| real_smoke_textdistance_hamming_unequal | [textdistance](https://github.com/life4/textdistance) | 算法边界：zip truncation | edit_based.py:62 | 6 fails ✅ |

- **来源**：真实开源 Python 仓库
- **Bug 类型**：synthetic bug injected（人工注入，非 GitHub real issue）
- **不是** SWE-bench / 正式 benchmark

运行命令：`MOCK_LLM=false python -m codepilot.main run --repo <path> --task "<desc>" --test "<cmd>" --mode react-skill`

---

## python-slugify Smoke: 6 Attempts

### Result Summary

**Final**: `test_passed=False`, `end-to-end failed`, `diagnostic value high`.

v0.2.5 经过 6 次 attempt 完成了 staged hardening，验证了真实仓库上的 6/7 层系统性问题。python-slugify 没有 end-to-end pass，但暴露了自建 benchmark 完全看不到的工程瓶颈。

### Attempt Log

| A# | 修复层 | 结果 | 新暴露 |
|----|--------|------|--------|
| A1 | — | infra_contaminated | L1: venv import error |
| A2 | L1 | skill_mismatch | L2+L3+L4 |
| A3 | L2+L3+L4 | target_func=smart_truncate | L5 |
| A4 | L5 | LLM noop, target=slugify ✅ | L6 |
| A5 | L6 (fallback code) | target_func=None | L6 (context not wired) |
| A6 | L6 (context wiring) | **前 6 层通过的 ✅** | **L7: scoring tiebreak** |

### Layer Details

| 层级 | 问题 | 修复 | 状态 |
|------|------|------|------|
| L1 | test venv import error | repo-local venv in test command | ✅ |
| L2 | 无 string skill, 误匹配 async | `string_normalization_fix` + anti-match | ✅ |
| L3 | slugify.py vs slugify/slugify.py | read_file "Did you mean?" suggestion | ✅ |
| L4 | .venv-smoke 860+ files | glob/repo_scan exclude venv/site-packages | ✅ |
| L5 | smart_truncate vs slugify | multi-signal target inference + helper penalty | ✅ |
| L6 | infer lacks test_code | auto-collect test/source from workspace | ✅ |
| L7 | 4-way scoring tiebreak | file_stem tiebreaker (next) | ⬜ |

### v0.2.5 在此停止

不再追 attempt 7。CodePilot 成功验证了 real-world smoke 的工程价值——16 个文件（排除 venv）在陌生仓库上的 7 层系统性瓶颈，不是通过本地 toy examples 能发现的。

---

## Interpretation

- python-slugify 是 **real-world repo synthetic bug**，不是 GitHub real issue，不是 SWE-bench
- A1-A6 全部使用 react-skill 策略，每个仅运行一次
- 结果是 **end-to-end failed**，但 **diagnostic value high**
- 剩余边界：target function scoring tiebreak + public API ranking
- textdistance smoke：尚未执行，保持 pending

Real-world smoke 只提升任务来源的真实性，不代表大规模泛化、多语言支持、生产级稳定性或 SWE-bench 级别评测。
