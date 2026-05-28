# Real LLM Smoke Cases

Three recommended tasks for verifying real LLM connectivity and basic coding capability.

## Prerequisites

```bash
export MOCK_LLM=false
export OPENAI_BASE_URL='https://api.deepseek.com'   # or your OpenAI-compatible endpoint
export OPENAI_API_KEY='your_api_key'
export OPENAI_MODEL='deepseek-chat'                  # or gpt-4o, etc.
```

## Case 1: buggy_string_utils (Level 1 — single file bugfix)

### Command

```bash
MOCK_LLM=false python -m codepilot.main real-smoke \
  --repo ./examples/buggy_string_utils \
  --task 'Fix is_palindrome case sensitivity, ensure pytest passes' \
  --test 'pytest' \
  --mode react
```

### Expected Change

`string_utils.py` line 7: `return s == s[::-1]` → `return s.lower() == s[::-1].lower()`

### Success Criteria

- `test_passed: True` in final_report.md
- `diff.patch` shows the `.lower()` addition
- `trace.jsonl` contains `llm_request` and `llm_response` events
- `final_report.md` shows model name (not "mock")

### Failure Diagnosis

| Symptom | Likely Cause |
|---------|-------------|
| `LLMConfigError: authentication failed` | Wrong API key |
| `LLMConfigError: connection failed` | Wrong base URL |
| Task times out | API rate limit or network issue |
| LLM returns wrong fix | Model quality issue; try a different model |
| Test still fails after fix | LLM didn't understand the task; retry with clearer prompt |

---

## Case 2: buggy_config (Level 1 — single file bugfix)

### Command

```bash
MOCK_LLM=false python -m codepilot.main real-smoke \
  --repo ./examples/buggy_config \
  --task 'Fix get_timeout so it returns default 30 when timeout is missing' \
  --test 'pytest' \
  --mode react
```

### Expected Change

`config_loader.py` line 7: `return config.get("timeout")` → `return config.get("timeout", 30)`

### Success Criteria

- `test_passed: True` in final_report.md
- `diff.patch` shows the default value `30` being added
- LLM correctly identifies the missing default parameter pattern

### Failure Diagnosis

| Symptom | Likely Cause |
|---------|-------------|
| LLM modifies wrong function | Task description too vague; add file name |
| LLM uses `or 30` instead of `.get("timeout", 30)` | Different style but functionally correct; test should still pass |

---

## Case 3: buggy_json_parser (Level 1 — single file bugfix)

### Command

```bash
MOCK_LLM=false python -m codepilot.main real-smoke \
  --repo ./examples/buggy_json_parser \
  --task 'Fix parse_user so missing name returns unknown instead of raising KeyError' \
  --test 'pytest' \
  --mode react
```

### Expected Change

`json_parser.py` line 10: `data["name"]` → `data.get("name", "unknown")`

### Success Criteria

- `test_passed: True` in final_report.md
- `diff.patch` shows the `.get("name", "unknown")` replacement
- No KeyError traceback in test output

### Failure Diagnosis

| Symptom | Likely Cause |
|---------|-------------|
| LLM returns tool call in wrong format | Model doesn't support function calling; use a model that does |
| LLM parses JSON incorrectly | Raw response saved to artifacts/llm_raw_response_*.md |

---

## Output Verification

After each smoke test, check:

```bash
# Check output files
ls runs/smoke_buggy_string_utils/
# Expected: plan.md, react_steps.jsonl, reflection.md, trace.jsonl,
#           test_report.md, diff.patch, final_report.md, artifacts/

# Check real LLM trace events
grep "llm_request\|llm_response\|llm_error" runs/smoke_buggy_string_utils/trace.jsonl

# Check final report model field
grep "Model" runs/smoke_buggy_string_utils/final_report.md
# Should show real model name, NOT "mock"
```
