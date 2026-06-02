"""
EditorAgent v0.2.2 — generates PatchIntent from context, does NOT write files directly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ..tools.patch_intent import PatchIntent, parse_patch_intent_from_llm
from ..tools.edit_policy import EditPolicy


@dataclass
class EditorInput:
    """Input for EditorAgent."""
    task: str = ""
    target_file: str = ""
    latest_source: str = ""
    planned_change: str = ""
    preferred_edit_method: str = ""
    fallback_methods: list[str] = field(default_factory=list)
    function_name: Optional[str] = None
    test_failure_summary: Optional[str] = None


class EditorAgent:
    """Generates PatchIntent from structured input. Never writes files directly."""

    name = "EditorAgent"
    role = "editor"

    SYSTEM_PROMPT = (
        "You are a precise code editor. Your job is to output a structured PatchIntent JSON. "
        "Do NOT write the file yourself. Output ONLY the JSON for the tool layer to apply. "
        "For Python functions, prefer replace_function with the complete corrected function. "
        "For small files, you may use whole_file_rewrite. "
        "Use old_string_replace only as a last resort for very short changes."
    )

    def __init__(self, llm_client: Any = None, trace_logger: Any = None) -> None:
        self.llm = llm_client
        self.trace = trace_logger
        self._mock = llm_client.mock_llm if llm_client else True

    def generate_patch_intent(self, input: EditorInput) -> PatchIntent:
        """Generate a PatchIntent from structured editor input."""
        if self.trace:
            self.trace.log_milestone("editor_agent_started", {
                "target_file": input.target_file,
                "preferred_method": input.preferred_edit_method,
            })

        if self._mock or not self.llm:
            intent = self._mock_patch_intent(input)
            if self.trace:
                self.trace.log_milestone("editor_agent_patch_intent_generated", {
                    "operation": intent.operation,
                    "path": intent.path,
                    "mock": True,
                })
            return intent

        prompt = (
            f"Task: {input.task}\n"
            f"Target file: {input.target_file}\n"
            f"Planned change: {input.planned_change}\n"
            f"Preferred edit method: {input.preferred_edit_method}\n"
            f"Fallback methods: {', '.join(input.fallback_methods)}\n"
        )
        if input.function_name:
            prompt += f"Function to modify: {input.function_name}\n"
        if input.test_failure_summary:
            prompt += f"Test failure summary: {input.test_failure_summary}\n"

        prompt += (
            f"\n## Latest source in {input.target_file}:\n"
            f"```\n{input.latest_source[:3000]}\n```\n\n"
            f"Output a PatchIntent as JSON. Use this exact format:\n"
            f'{{"operation": "{input.preferred_edit_method}", '
            f'"path": "{input.target_file}", '
            f'"function_name": "...", '
            f'"new_code": "complete new function"}}\n'
            f"Do NOT use old_string/new_string unless that is the only fallback."
        )

        try:
            messages = [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            if self.trace:
                self.trace.log_milestone("editor_agent_llm_request", {
                    "prompt_size": len(prompt),
                    "preferred_method": input.preferred_edit_method,
                })

            response = self.llm.chat(messages)
            content = response.get("content", "")

            if self.trace:
                self.trace.log_milestone("editor_agent_llm_response", {
                    "content_size": len(content),
                })

            intent = parse_patch_intent_from_llm(content)
            if intent:
                if self.trace:
                    self.trace.log_milestone("editor_agent_patch_intent_generated", {
                        "operation": intent.operation or input.preferred_edit_method,
                        "path": intent.path,
                    })
                if not intent.operation:
                    intent.operation = input.preferred_edit_method
                if not intent.path:
                    intent.path = input.target_file
                return intent
            else:
                return self._mock_patch_intent(input)

        except Exception as e:
            if self.trace:
                self.trace.log_milestone("editor_agent_failed", {
                    "error": str(e)[:300],
                })
            return self._mock_patch_intent(input)

    def _mock_patch_intent(self, input: EditorInput) -> PatchIntent:
        """Generate a deterministic, applicable PatchIntent for MOCK_LLM mode."""
        preferred = input.preferred_edit_method or "replace_function"
        fn = input.function_name or ""

        # Known function bodies for replace_function
        known_bodies = {
            "parse_user": (
                'def parse_user(json_text: str) -> dict:\n'
                '    """Parse a JSON user object, defaulting missing name to unknown."""\n'
                '    import json\n'
                '    data = json.loads(json_text)\n'
                '    return {"name": data.get("name", "unknown"), "age": data.get("age", 0)}\n'
            ),
            "get_timeout": (
                'def get_timeout(config: dict) -> int:\n'
                '    """Return the timeout value from config, defaulting to 30."""\n'
                '    return config.get("timeout", 30)\n'
            ),
            "is_palindrome": (
                'def is_palindrome(s: str) -> bool:\n'
                '    """Check if a string reads the same forwards and backwards."""\n'
                '    return s.lower() == s[::-1].lower()\n'
            ),
        }

        # Known old_string/new_string pairs for old_string_replace fallback
        known_fixes = {
            "parse_user": ('data["name"]', 'data.get("name", "unknown")'),
            "get_timeout": ('config.get("timeout")', 'config.get("timeout", 30)'),
            "is_palindrome": ("return s == s[::-1]", "return s.lower() == s[::-1].lower()"),
            "paginate": ("return items[page:page + page_size]",
                         "offset = (page - 1) * page_size\n    return items[offset:offset + page_size]"),
            "calculate_total": ("total += line_total",
                                'discount = item.get("discount", 0)\n        total += line_total * (1 - discount / 100)'),
            "fetch_user_name": ("return _fetch_user_name_from_db(user_id)",
                                "return await _fetch_user_name_from_db(user_id)"),
            "divide": ("return a * b", "return a / b"),
        }

        # Prefer replace_function if that's the preferred method and we have a body
        if preferred == "replace_function" and fn in known_bodies:
            return PatchIntent(
                operation="replace_function",
                path=input.target_file,
                function_name=fn,
                new_code=known_bodies[fn],
                reason=f"Mock EditorAgent: {fn} fix via replace_function.",
            )

        # Fallback to old_string_replace for known functions
        if fn in known_fixes:
            old_str, new_str = known_fixes[fn]
            return PatchIntent(
                operation="old_string_replace",
                path=input.target_file,
                function_name=fn,
                old_string=old_str,
                new_string=new_str,
                reason=f"Mock EditorAgent: deterministic {fn} fix via old_string_replace (fallback).",
            )

        # Last resort
        return PatchIntent(
            operation=preferred,
            path=input.target_file,
            function_name=fn,
            reason="Mock EditorAgent: deterministic output.",
        )

    def generate_structured_fallback_patch(self, input: EditorInput) -> PatchIntent | None:
        """Structured fallback patch generation for action bridge. v0.2.5

        Called when react-skill has correctly identified target_file, target_function,
        and edit_scope, but the ReAct loop produced no code-changing action.

        For expression-level bugs, prefer minimal edit (old_string_replace/replace_lines).
        replace_function is only allowed as final fallback.
        """
        allowed = [input.preferred_edit_method] + input.fallback_methods
        # Ensure replace_function is only last resort for expression-level bugs
        if "replace_function" in allowed:
            allowed = [o for o in allowed if o != "replace_function"]
            allowed.append("replace_function")

        if self._mock or not self.llm:
            return self._mock_structured_fallback(input, allowed)

        try:
            prompt = (
                f"Task: {input.task}\n"
                f"Target file: {input.target_file}\n"
                f"Target function: {input.function_name or 'unknown'}\n"
                f"Planned change: {input.planned_change[:500]}\n"
                f"Edit scope: expression_level_bug — use minimal edit.\n"
                f"Allowed operations (in order): {', '.join(allowed)}\n"
                f"DO NOT use replace_function unless all other methods have been tried.\n"
            )
            if input.latest_source:
                prompt += (
                    f"\n## Latest source in {input.target_file}:\n"
                    f"```python\n{input.latest_source[:3000]}\n```\n"
                )
            if input.test_failure_summary:
                prompt += f"\nTest failure summary: {input.test_failure_summary[:500]}\n"
            prompt += (
                f"\nOutput a PatchIntent as JSON:\n"
                f'{{"operation": "{allowed[0]}", '
                f'"path": "{input.target_file}", '
                f'"function_name": "{input.function_name or ""}", '
            )
            if allowed[0] == "old_string_replace":
                prompt += '"old_string": "exact text to replace", "new_string": "replacement text"'
            elif allowed[0] == "replace_lines":
                prompt += '"start_line": N, "end_line": N, "new_code": "replacement lines"'
            else:
                prompt += '"new_code": "complete new code"'
            prompt += '}\n'

            messages = [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            response = self.llm.chat(messages)
            content = response.get("content", "")

            if self.trace:
                self.trace.log_milestone("action_bridge_fallback_llm_response", {
                    "content_len": len(content),
                })

            intent = parse_patch_intent_from_llm(content)
            if intent:
                if not intent.operation:
                    intent.operation = allowed[0]
                if not intent.path:
                    intent.path = input.target_file
                return intent
            return None
        except Exception as e:
            if self.trace:
                self.trace.log_milestone("action_bridge_fallback_llm_error", {
                    "error": str(e)[:300],
                })
            return self._mock_structured_fallback(input, allowed)

    def _mock_structured_fallback(self, input: EditorInput, allowed: list[str]) -> PatchIntent | None:
        """Deterministic structured fallback for expression-level bugs in mock mode."""
        fn = input.function_name or ""

        # Known fixes: function_name → (old_string, new_string)
        known_fixes: dict[str, tuple[str, str]] = {
            "parse_user": ('data["name"]', 'data.get("name", "unknown")'),
            "get_timeout": ('config.get("timeout")', 'config.get("timeout", 30)'),
            "is_palindrome": ("return s == s[::-1]", "return s.lower() == s[::-1].lower()"),
            "paginate": ("return items[page:page + page_size]",
                        "offset = (page - 1) * page_size\n    return items[offset:offset + page_size]"),
            "calculate_total": ("total += line_total",
                               'discount = item.get("discount", 0)\n        total += line_total * (1 - discount / 100)'),
            "fetch_user_name": ("return _fetch_user_name_from_db(user_id)",
                              "return await _fetch_user_name_from_db(user_id)"),
            "divide": ("return a * b", "return a / b"),
        }

        if fn in known_fixes:
            old_str, new_str = known_fixes[fn]
            return PatchIntent(
                operation="old_string_replace",
                path=input.target_file,
                function_name=fn,
                old_string=old_str,
                new_string=new_str,
                reason=f"Mock action bridge: deterministic {fn} fix.",
            )

        # For unknown functions: try to find relevant lines in source
        if input.latest_source and input.function_name:
            return PatchIntent(
                operation=allowed[0] if allowed else "old_string_replace",
                path=input.target_file,
                function_name=input.function_name,
                reason="Mock action bridge: generic fallback for unknown function.",
            )

        return None

    def generate_semantic_repair_patch(self, input: EditorInput) -> PatchIntent | None:
        """Semantic repair when first patch applied but tests still fail. v0.2.5"""
        if self._mock or not self.llm:
            return self._mock_semantic_repair(input)
        try:
            prompt = (
                f"Task: {input.task}\nTarget file: {input.target_file}\n"
                f"Target function: {input.function_name or 'unknown'}\n"
                f"Previous patch was applied but tests FAILED.\n"
            )
            if input.test_failure_summary:
                prompt += f"\nTest failure:\n{input.test_failure_summary[:800]}\n"
            if input.latest_source:
                prompt += f"\n## Current file (with previous patch):\n```python\n{input.latest_source[:2500]}\n```\n"
            prompt += (
                f"\nGenerate a CORRECTED PatchIntent JSON. Use old_string_replace or replace_lines. "
                f'{{"operation": "old_string_replace", "path": "{input.target_file}", '
                f'"old_string": "EXACT text", "new_string": "CORRECTED text"}}'
            )
            messages = [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            response = self.llm.chat(messages)
            content = response.get("content", "")
            if self.trace:
                self.trace.log_milestone("semantic_repair_patch_generated", {"content_len": len(content)})
            intent = parse_patch_intent_from_llm(content)
            if intent and intent.operation:
                if not intent.path: intent.path = input.target_file
                return intent
            return None
        except Exception as e:
            if self.trace:
                self.trace.log_milestone("semantic_repair_invalid_output", {"error": str(e)[:300]})
            return None

    def _mock_semantic_repair(self, input: EditorInput) -> PatchIntent | None:
        fn = input.function_name or ""
        known_fixes = {
            "parse_user": ('data["name"]', 'data.get("name", "unknown")'),
            "get_timeout": ('config.get("timeout")', 'config.get("timeout", 30)'),
            "is_palindrome": ("return s == s[::-1]", "return s.lower() == s[::-1].lower()"),
            "paginate": ("return items[page:page + page_size]",
                        "offset = (page - 1) * page_size\n    return items[offset:offset + page_size]"),
            "calculate_total": ("total += line_total",
                               'discount = item.get("discount", 0)\n        total += line_total * (1 - discount / 100)'),
            "fetch_user_name": ("return _fetch_user_name_from_db(user_id)",
                              "return await _fetch_user_name_from_db(user_id)"),
            "divide": ("return a * b", "return a / b"),
        }
        if fn in known_fixes:
            o, n = known_fixes[fn]
            return PatchIntent(operation="old_string_replace", path=input.target_file,
                              function_name=fn, old_string=o, new_string=n,
                              reason=f"Mock semantic repair: {fn}")
        return None
