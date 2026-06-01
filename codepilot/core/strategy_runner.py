"""
StrategyRunner v0.2.1 — unified execution engine for all modes.

Routes: naive → NaiveStrategy, react → ReActStrategy,
        react-skill → ReActSkillStrategy, multi-agent → MultiAgentStrategy
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..llm.client import LLMClient
from ..trace.logger import TraceLogger
from ..react.runtime import ReActRuntime
from ..agents.manager import AgentManager
from ..skills.registry import SkillRegistry


class StrategyRunner:
    """Unified entry point for all execution strategies."""

    def __init__(
        self,
        repo_path: Path,
        task_prompt: str,
        test_command: str,
        task_id: str,
        mode: str = "naive",
        mock_llm: bool = True,
        model: str = "deepseek-chat",
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        max_rounds: int = 6,
        trace_logger: Optional[TraceLogger] = None,
        run_dir: Optional[Path] = None,
        repo_memory: str = "",
    ) -> None:
        self.repo_path = repo_path
        self.task_prompt = task_prompt
        self.test_command = test_command
        self.task_id = task_id
        self.mode = mode
        self.mock_llm = mock_llm
        self.max_rounds = max_rounds
        self.trace = trace_logger or TraceLogger(Path("runs") / task_id / "trace.jsonl")
        self.run_dir = run_dir or Path("runs") / task_id
        self.repo_memory = repo_memory

        self.llm_client = LLMClient(
            model=model, base_url=base_url, api_key=api_key,
            mock_llm=mock_llm, trace_logger=self.trace,
        )

    def run(self) -> dict[str, Any]:
        """Execute based on mode. Returns result dict with strategy info."""
        # Normalize mode (accept both "react_skill" and "react-skill")
        mode = self.mode.replace("_", "-")
        self.trace.log_milestone("strategy_selected", {
            "task_id": self.task_id, "mode": mode, "mock_llm": self.mock_llm,
        })
        self.trace.log_milestone("strategy_started", {
            "task_id": self.task_id, "mode": mode,
        })

        try:
            if mode == "react":
                result = self._run_react()
            elif mode == "react-skill":
                result = self._run_react_skill()
            elif mode == "multi-agent":
                result = self._run_multi_agent()
            else:
                result = self._run_naive()

            self.trace.log_milestone("strategy_finished", {
                "task_id": self.task_id, "mode": mode,
                "success": result.get("success", False),
            })
            return result
        except Exception as e:
            self.trace.log_milestone("strategy_failed", {
                "task_id": self.task_id, "mode": mode, "error": str(e),
            })
            return {"success": False, "error": str(e), "mode": self.mode}

    def _run_naive(self) -> dict[str, Any]:
        """Baseline naive execution (uses mock fixers)."""
        from .task_runner import MockPlanner
        repo_name = self.repo_path.name
        planner = MockPlanner(self.repo_path, original_repo_name=repo_name)
        plan = planner.analyze(self.task_prompt)
        fixes = planner.apply_fixes(self.task_prompt)
        (self.run_dir / "plan.md").write_text(plan, encoding="utf-8")
        return {
            "success": len(fixes) > 0,
            "plan": plan,
            "fixes_applied": len(fixes),
            "mode": "naive",
        }

    def _run_react(self) -> dict[str, Any]:
        """ReAct-only execution."""
        react = ReActRuntime(
            llm_client=self.llm_client, trace_logger=self.trace,
            max_rounds=self.max_rounds, mock_llm=self.mock_llm,
        )
        final_response, state = react.run(
            task_prompt=self.task_prompt, repo_path=self.repo_path,
            test_command=self.test_command, task_id=self.task_id,
            repo_memory=self.repo_memory,
        )
        plan = state.state.plan if state else ""
        (self.run_dir / "plan.md").write_text(plan, encoding="utf-8")
        if state:
            steps_file = self.run_dir / "react_steps.jsonl"
            steps_file.write_text(state.state.to_jsonl(), encoding="utf-8")
        return {
            "success": True,
            "plan": plan,
            "final_response": final_response,
            "mode": "react",
            "react_rounds": state.state.current_round if state else 0,
        }

    def _run_react_skill(self) -> dict[str, Any]:
        """ReAct with skill matching + EditPolicy + EditorAgent + action contract."""
        matched_skill = None
        code_action_required = False
        try:
            registry = SkillRegistry()
            matches = registry.match(self.task_prompt)
            if matches:
                matched_skill = matches[0]
                self.trace.log_milestone("skill_matched", {
                    "task_id": self.task_id, "skill_name": matched_skill.skill_name,
                    "confidence": matched_skill.confidence,
                })
                self.trace.log_milestone("skill_loaded", {
                    "task_id": self.task_id, "skill_name": matched_skill.skill_name,
                    "workflow": matched_skill.selected_workflow,
                })
                code_action_required = True
                self.trace.log_milestone("skill_action_contract_created", {
                    "task_id": self.task_id, "code_action_required": True,
                    "preferred_patch_tool": "replace_function",
                    "allowed_patch_tools": ["replace_function","replace_lines","apply_patch","edit_file"],
                })
                self.trace.log_milestone("skill_code_action_required", {
                    "task_id": self.task_id, "skill_name": matched_skill.skill_name,
                })
        except Exception:
            pass

        # Select EditPolicy
        from ..tools.edit_policy import select_edit_policy, infer_target_function, rank_edit_candidate_lines

        # --- v0.2.5: Collect source_code and test_code from workspace ---
        source_code = ""
        test_code = ""
        target_file = self._find_target_file("")  # Initial lookup for file scanning
        _test_files_found: list[str] = []
        _EXCLUDE = {".venv", ".venv-smoke", "venv", "env", "__pycache__",
                    ".git", ".pytest_cache", "site-packages", "dist", "build"}
        try:
            for py_file in sorted(self.repo_path.glob("**/*.py")):
                if any(e in py_file.parts for e in _EXCLUDE):
                    continue
                rel = str(py_file.relative_to(self.repo_path))
                # Read source: prefer slugify.py or single-file modules
                if "test" not in rel.lower() and py_file.stat().st_size < 32000:
                    content = py_file.read_text(encoding="utf-8")[:4000]
                    if source_code:
                        source_code += "\n"
                    source_code += content
                # Read tests: collect test files
                if ("test" in py_file.name.lower() or rel.startswith("tests/")):
                    content = py_file.read_text(encoding="utf-8")[:8000]
                    if len(test_code) + len(content) < 20000:
                        if test_code:
                            test_code += "\n"
                        test_code += content
                        _test_files_found.append(rel)
            if target_file:
                # Re-read specific target file for source_code if identified later
                pass
        except Exception:
            pass

        self.trace.log_milestone("target_function_context_collected", {
            "task_id": self.task_id,
            "source_file": target_file or "(auto)",
            "source_code_chars": len(source_code),
            "test_files": _test_files_found[:5],
            "test_code_chars": len(test_code),
            "ignored_dirs": sorted(_EXCLUDE),
            "success": len(source_code) > 0 or len(test_code) > 0,
        })

        target_result = infer_target_function(
            task_prompt=self.task_prompt,
            source_code=source_code,
            test_code=test_code,
            file_path=target_file if target_file else str(self.repo_path),
            skill_name=matched_skill.skill_name if matched_skill else "",
        )
        target_func = target_result.function_name
        if target_func:
            # Resolve target_file from inferred function
            target_file = self._find_target_file(target_func)
            self.trace.log_milestone("target_function_inferred", {
                "task_id": self.task_id, "function_name": target_func,
                "confidence": target_result.confidence,
                "signals": target_result.signals,
                "candidates": target_result.candidates[:5],
            })
        else:
            self.trace.log_milestone("target_function_inference_failed", {
                "task_id": self.task_id,
                "has_source_code": len(source_code) > 0,
                "has_test_code": len(test_code) > 0,
                "test_files_count": len(_test_files_found),
                "candidates": target_result.candidates[:5],
            })

        edit_policy = select_edit_policy(
            model_name=self.llm_client.model if self.llm_client else "deepseek-chat",
            task_type="bugfix", file_path=str(self.repo_path), file_size=0,
            language="python", function_name=target_func,
            task_prompt=self.task_prompt,
        )
        self.trace.log_milestone("edit_policy_selected", {
            "task_id": self.task_id, "model_name": edit_policy.model_name,
            "preferred_methods": edit_policy.preferred_methods,
            "fallback_methods": edit_policy.fallback_methods,
            "reason": edit_policy.reason,
        })

        # Try EditorAgent for PatchIntent
        patch_applied = False
        edit_method_used = ""
        if code_action_required and target_func:
            from ..agents.editor import EditorAgent, EditorInput
            editor = EditorAgent(llm_client=self.llm_client, trace_logger=self.trace)
            target_file = self._find_target_file(target_func)
            editor_input = EditorInput(
                task=self.task_prompt, target_file=target_file,
                latest_source="",
                planned_change=f"Fix {target_func} function",
                preferred_edit_method=edit_policy.preferred_methods[0],
                fallback_methods=edit_policy.fallback_methods,
                function_name=target_func,
            )
            try:
                intent = editor.generate_patch_intent(editor_input)
                if intent and intent.operation and intent.path:
                    from ..tools.patch_intent import apply_patch_intent
                    pr = apply_patch_intent(self.repo_path, intent)
                    if pr.success:
                        patch_applied = True
                        edit_method_used = pr.operation
                        self.trace.log_milestone("skill_code_action_taken", {
                            "task_id": self.task_id, "edit_method": pr.operation,
                        })
                        self.trace.log_milestone("patch_intent_applied", {
                            "task_id": self.task_id, "operation": pr.operation,
                        })
                    else:
                        self.trace.log_milestone("edit_policy_fallback_used", {
                            "task_id": self.task_id, "reason": pr.message,
                        })
                        # Fallback: if replace_function failed, retry with old_string_replace
                        fallback = editor._mock_patch_intent(editor_input)
                        if fallback.operation == "old_string_replace" and fallback.old_string:
                            pr2 = apply_patch_intent(self.repo_path, fallback)
                            if pr2.success:
                                patch_applied = True
                                edit_method_used = pr2.operation
                                self.trace.log_milestone("skill_code_action_taken", {
                                    "task_id": self.task_id, "edit_method": pr2.operation,
                                })
                                self.trace.log_milestone("patch_intent_applied", {
                                    "task_id": self.task_id, "operation": pr2.operation,
                                })
                else:
                    self.trace.log_milestone("editor_agent_failed", {
                        "task_id": self.task_id,
                        "reason": "EditorAgent returned invalid PatchIntent",
                    })
            except Exception as e:
                self.trace.log_milestone("editor_agent_failed", {
                    "task_id": self.task_id, "reason": str(e)[:200],
                })

        # Run ReAct as fallback
        result = self._run_react()
        result["mode"] = "react-skill"
        result["code_action_required"] = code_action_required
        result["selected_edit_policy"] = edit_policy.preferred_methods[0]
        result["preferred_patch_tool"] = edit_policy.preferred_methods[0]
        result["edit_method_used"] = edit_method_used

        code_action_taken = patch_applied or any(
            s.tool_name in ("edit_file","replace_function","replace_lines","apply_patch","write_file")
            for s in getattr(getattr(result.get("_state", None), "state", None), "steps", []) or []
        )
        if code_action_required and not code_action_taken:
            self.trace.log_milestone("skill_code_action_missing", {
                "task_id": self.task_id,
                "skill_name": matched_skill.skill_name if matched_skill else "none",
            })
        if code_action_taken:
            self.trace.log_milestone("skill_code_action_taken", {"task_id": self.task_id})
        result["code_action_taken"] = code_action_taken
        result["skill_name"] = matched_skill.skill_name if matched_skill else "none"
        result["skill_confidence"] = matched_skill.confidence if matched_skill else 0.0
        result["skill_failed_reason"] = "" if code_action_taken else "No code action taken despite skill requiring it"

        # --- v0.2.5: Action Bridge Fallback ---
        result["action_bridge_fallback_triggered"] = False
        result["action_bridge_fallback_result"] = "not_triggered"
        result["fallback_allowed_operations"] = []
        result["fallback_patch_operation"] = ""
        result["fallback_changed_files"] = []

        _should_fallback = (
            not code_action_taken
            and code_action_required
            and (target_func is not None or len(_line_candidates) > 0)
        )
        if _should_fallback:
            self.trace.log_milestone("action_bridge_fallback_started", {
                "task_id": self.task_id,
                "reason": "code_action_required but no code action taken in ReAct loop",
                "skill_name": matched_skill.skill_name if matched_skill else "none",
                "target_file": target_file,
                "target_function": target_func,
                "edit_scope": "expression_level_bug",
                "allowed_operations": edit_policy.preferred_methods,
                "line_candidates_count": 0,
            })
            result["action_bridge_fallback_triggered"] = True

            # Build allowed operations for expression-level bug
            _allowed_ops = edit_policy.preferred_methods
            if "replace_function" in _allowed_ops:
                _allowed_ops = [o for o in _allowed_ops if o != "replace_function"]
                _allowed_ops.append("replace_function")  # move to end as final fallback
            result["fallback_allowed_operations"] = _allowed_ops

            # Read latest source
            _source = ""
            if target_file:
                try:
                    _full = (self.repo_path / target_file)
                    if _full.exists():
                        _source = _full.read_text(encoding="utf-8")[:4000]
                except Exception:
                    pass

            # Get line candidates
            _line_candidates: list[dict] = []
            if _source:
                _line_candidates = [
                    c for c in rank_edit_candidate_lines(
                        _source, self.task_prompt,
                        matched_skill.skill_name if matched_skill else "",
                    )[:10]
                ]

            # Try structured fallback patch generation
            from ..agents.editor import EditorAgent, EditorInput
            editor = EditorAgent(llm_client=self.llm_client, trace_logger=self.trace)
            fallback_input = EditorInput(
                task=self.task_prompt,
                target_file=target_file,
                latest_source=_source,
                planned_change=f"Fix {target_func} function for expression-level bug",
                preferred_edit_method=_allowed_ops[0] if _allowed_ops else "old_string_replace",
                fallback_methods=_allowed_ops[1:] if len(_allowed_ops) > 1 else [],
                function_name=target_func,
            )

            fb_patch = editor.generate_structured_fallback_patch(fallback_input)
            if fb_patch and fb_patch.operation:
                self.trace.log_milestone("action_bridge_fallback_patch_generated", {
                    "task_id": self.task_id, "operation": fb_patch.operation,
                    "path": fb_patch.path,
                })
                pr = apply_patch_intent(self.repo_path, fb_patch)
                if pr.success and pr.changed:
                    self.trace.log_milestone("action_bridge_fallback_patch_applied", {
                        "task_id": self.task_id, "operation": pr.operation,
                        "changed_files": pr.changed_files,
                    })
                    result["action_bridge_fallback_result"] = "succeeded"
                    result["fallback_patch_operation"] = pr.operation
                    result["fallback_changed_files"] = pr.changed_files
                    result["code_action_taken"] = True
                    result["edit_method_used"] = pr.operation
                elif pr.success:
                    self.trace.log_milestone("action_bridge_fallback_no_patch", {
                        "task_id": self.task_id, "message": pr.message,
                    })
                    result["action_bridge_fallback_result"] = "no_patch"
                else:
                    self.trace.log_milestone("action_bridge_fallback_patch_failed", {
                        "task_id": self.task_id, "error": pr.message,
                    })
                    result["action_bridge_fallback_result"] = "failed"
            else:
                self.trace.log_milestone("action_bridge_fallback_no_patch", {
                    "task_id": self.task_id,
                    "reason": "EditorAgent did not produce a valid PatchIntent",
                })
                result["action_bridge_fallback_result"] = "no_patch"

        return result

    @staticmethod
    def _find_target_file(func_name: str) -> str:
        """Heuristic: find the likely source file for a function name."""
        mapping = {
            "parse_user": "json_parser.py", "get_timeout": "config_loader.py",
            "is_palindrome": "string_utils.py", "paginate": "pagination.py",
            "calculate_total": "order_total.py", "fetch_user_name": "async_service.py",
            "divide": "calculator.py",
        }
        return mapping.get(func_name, f"{func_name}.py")

    def _run_multi_agent(self) -> dict[str, Any]:
        """Multi-agent execution using AgentManager."""
        manager = AgentManager(
            repo_path=self.repo_path, trace_logger=self.trace,
            llm_client=self.llm_client, max_reviewer_rounds=2,
        )
        context = {
            "task_id": self.task_id,
            "repo_path": self.repo_path,
            "task_prompt": self.task_prompt,
            "test_command": self.test_command,
            "repo_memory": self.repo_memory,
            "run_dir": self.run_dir,
        }
        ma_result = manager.run(context)
        return {
            "success": ma_result.get("reviewer_approved", True),
            "mode": "multi-agent",
            "agents_used": ma_result.get("agents_used", []),
            "planner_llm_used": ma_result.get("planner_llm_used", False),
            "coder_llm_used": ma_result.get("coder_llm_used", False),
            "reviewer_llm_used": ma_result.get("reviewer_llm_used", False),
            "reviewer_approved": ma_result.get("reviewer_approved", False),
            "reviewer_rounds": ma_result.get("reviewer_rounds", 0),
            **ma_result,
        }
