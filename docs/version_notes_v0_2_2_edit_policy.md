# CodePilot v0.2.2 Edit Policy Version Notes

## Why this version matters

v0.2.2 is the first version where the edit strategy is driven by *real LLM failure mode analysis* rather than assumptions. Previous versions forced `replace_function` for all Python bugfixes, assuming structured patch methods are always safer. Real experiments with DeepSeek proved otherwise: `replace_function` causes the model to over-rewrite functions, breaking signatures, removing critical calls (e.g., `json.loads`), and dropping return keys.

## Problem found

**Real experiment: buggy_json_parser + react_skill + deepseek-chat**

The bug is a single-line fix:
```python
data["name"] → data.get("name", "unknown")
```

But EditPolicy forced `replace_function`. DeepSeek rewrote the entire `parse_user` function:
- Changed parameter: `json_text: str` → `data`
- Removed: `json.loads(json_text)`
- Removed return key: `age`
- Result: `AttributeError: 'str' object has no attribute 'get'`

Function Contract Validation correctly rejected the bad patch, but without a fallback mechanism, the task failed.

## Solution

Three changes in v0.2.2:

### 1. Expression-level bug detection (`is_expression_level_bug`)

Single-line fixes (operator change, dict access, missing keyword, default arg) are now detected via keyword heuristics and routed differently from function-level rewrites.

### 2. EditPolicy routing

| Bug type | Preferred method | Fallback |
|----------|-----------------|----------|
| Expression-level | `old_string_replace`, `apply_patch` | `replace_function`, `replace_lines` |
| Function-level | `replace_function`, `replace_lines` | `old_string_replace` |
| Structural refactor | `apply_patch`, `replace_function` | `old_string_replace` |

DeepSeek override no longer demotes `old_string_replace` for expression-level bugs.

### 3. Fallback chain in react_skill

`replace_function` validation failure → automatic retry with `old_string_replace` via `editor._mock_patch_intent()` fallback.

### 4. Function Contract Validation (`validate_replacement_function`)

When `replace_function` IS used, validates: signature preservation, critical call preservation, return key preservation. Failed validation triggers automatic fallback.

## Verified result

| Check | Result |
|-------|--------|
| buggy_json_parser + react_skill real experiment | **PASS** |
| changed_files | 1 |
| diff_non_empty | True |
| test_passed | True |
| pytest tests/ | 334 passed |

## Current limitations

- **async / pagination are still hard cases** — deepseek-chat struggles with async semantics and off-by-one boundary conditions
- **Real experiment overall success rate cannot be overstated** — react_skill succeeds on known expression-level bugs but multi-task experiments still show failures on harder cases
- **EditPolicy is rule-driven, not learned** — the expression-level detection uses keyword heuristics, not embedding similarity or historical success data
- **old_string_replace reliability varies by model** — DeepSeek's exact copying is inconsistent; this is why `replace_function` exists as fallback
- **Function Contract Validation does not auto-repair** — it rejects bad patches and falls back; it does not try to fix the LLM's output

## Interview talking point

> "v0.2.2 is a good example of engineering iteration driven by real LLM failure modes. We didn't just add more features — we ran real experiments, found that DeepSeek systematically broke function signatures when forced to rewrite entire functions, and redesigned the edit policy accordingly. Expression-level bugs now go through minimal edit first, with structured replacement as fallback. This is the kind of debugging and refinement that separates a real project from a toy demo."
