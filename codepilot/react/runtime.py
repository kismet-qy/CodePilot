"""
ReActRuntime - the Reasoning + Acting execution loop for CodePilot v0.2.

Implements: Plan -> Thought -> Action -> Observation -> Reflection -> Verify -> Final
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from ..llm.client import LLMClient
from ..trace.logger import TraceLogger
from .schemas import ReActStep, ActionRequest, Observation, Reflection
from .state import ReActStateManager
from .parser import ActionParser
from .reflect import Reflector
from ..guard.command_guard import CommandGuard


class ReActRuntime:
    """ReAct-style execution loop for coding tasks."""

    def __init__(
        self,
        llm_client: LLMClient,
        trace_logger: TraceLogger,
        max_rounds: int = 6,
        mock_llm: bool = False,
    ) -> None:
        self.llm = llm_client
        self.trace = trace_logger
        self.max_rounds = max_rounds
        self.mock_llm = mock_llm
        self.parser = ActionParser()
        self.reflector = Reflector()
        self.command_guard = CommandGuard()
        self.state: Optional[ReActStateManager] = None
        self._edit_retry_count = 0

    def run(
        self,
        task_prompt: str,
        repo_path: Path,
        test_command: str,
        task_id: str = "",
        repo_memory: str = "",
        tools: Optional[list[dict[str, Any]]] = None,
    ) -> tuple[str, ReActStateManager]:
        """Run the full ReAct loop."""
        task_id = task_id or f"task_{int(time.time())}"
        self.state = ReActStateManager(
            task_id=task_id,
            repo_path=repo_path,
            task_prompt=task_prompt,
            test_command=test_command,
            mode="react",
        )

        ctx = {"task_id": task_id, "repo_path": str(repo_path)}

        # Phase 1: Plan
        plan = self._do_plan(repo_path, task_prompt, test_command, repo_memory, ctx)
        self.state.set_plan(plan)
        self.trace.log_milestone("react_plan_created", {**ctx, "plan_size": len(plan)})

        # Phase 2: ReAct Loop
        final_response = ""
        while not self.state.is_max_rounds():
            round_num = self.state.increment_round()

            # Thought
            thought = self._do_thought(round_num, ctx)
            self.trace.log_milestone("react_thought", {**ctx, "round": round_num, "thought": thought[:200]})

            # Action (now returns a list of ActionRequests)
            actions = self._do_action(round_num, repo_path, tools, ctx)

            # Enforcement: if no code action by round max-2, force one
            has_code_action = any(
                s.tool_name in ("edit_file", "replace_function", "replace_lines", "apply_patch", "write_file")
                for s in self.state.state.steps
            )
            has_read = any(o.tool_name == "read_file" for o in self.state.state.observations if o.tool_name)
            # Also check steps for read actions
            if not has_read:
                has_read = any(s.tool_name == "read_file" for s in self.state.state.steps)
            if round_num >= self.max_rounds - 2 and not has_code_action and has_read:
                from ..tools.edit_policy import infer_target_function

                # Collect file paths that were read
                read_files = [s for s in self.state.state.steps if s.tool_name == "read_file"]
                target_file = ""
                if read_files:
                    target_file = read_files[-1].tool_args.get("file_path", "")

                target_result = infer_target_function(
                    task_prompt=self.state.state.task_prompt if self.state else "",
                    file_path=str(repo_path / target_file) if target_file else "",
                    skill_name="",
                )
                target_func = target_result.function_name

                self.trace.log_milestone("code_action_forced", {
                    "round": round_num, "max_rounds": self.max_rounds,
                })

                if target_func and target_file:
                    # Build forced action with inferred target
                    forced = ActionRequest(
                        tool_name="replace_function",
                        args={
                            "path": target_file,
                            "function_name": target_func,
                            "new_code": f"# Inferred replacement for {target_func}",
                        },
                        risk_level="medium",
                    )
                    actions = [forced]
                    self.trace.log_milestone("code_action_forced_succeeded", {"round": round_num})
                else:
                    self.trace.log_milestone("code_action_forced_failed", {
                        "round": round_num,
                        "reason": "Could not infer target function",
                    })

            for action in actions:
                if action.tool_name in ("edit_file", "write_file", "replace_function", "replace_lines"):
                    obs = self._execute_edit_with_grounding(action, repo_path, task_prompt, tools, round_num, ctx)
                else:
                    obs = self._do_observation(action, repo_path, task_prompt, ctx)

                self.state.add_step(ReActStep(
                    step_index=round_num, phase="action",
                    reasoning_summary=thought, action_type=action.tool_name,
                    tool_name=action.tool_name, tool_args=action.args,
                ))
                last_step = self.state.state.steps[-1]
                last_step.observation_summary = obs.output_summary
                last_step.success = obs.success
                last_step.error = obs.error

                self.trace.log_milestone("react_action", {
                    **ctx, "round": round_num, "tool_name": action.tool_name,
                    "risk_level": action.risk_level,
                })
                self.trace.log_milestone("react_observation", {
                    **ctx, "round": round_num, "success": obs.success,
                    "summary": obs.output_summary[:200],
                })

                # Track changed files and verify
                if action.tool_name in ("edit_file", "write_file", "apply_patch", "replace_function", "replace_lines"):
                    if obs.success:
                        self._edit_retry_count = 0
                        file_path = action.args.get("file_path", "")
                        if file_path:
                            self.state.add_changed_file(file_path)
                        # Verify
                        test_result = self._do_verify(repo_path, test_command, ctx)
                        self.state.add_test_result(test_result)
                        self.trace.log_milestone("react_verify", {
                            **ctx, "round": round_num,
                            "test_passed": test_result.get("success", False),
                        })
                        if test_result.get("success"):
                            final_response = f"Task completed successfully after round {round_num}."
                            break

            if final_response:
                break

            # Reflection after the round
            reflection = self._do_reflection(
                self.state.state.steps[-1] if self.state.state.steps else
                ReActStep(step_index=round_num, phase="action", reasoning_summary=""),
                ctx,
            )
            self.state.add_reflection(reflection)
            self.trace.log_milestone("react_reflection", {
                **ctx, "round": round_num,
                "next_strategy": reflection.next_strategy[:200],
            })

        # Phase 3: Final
        if not final_response:
            final_response = self._do_final(ctx)

        self.trace.log_milestone("react_final", {
            **ctx,
            "total_rounds": self.state.state.current_round,
            "final_status": self.state.state.final_status,
        })

        return final_response, self.state

    def _do_plan(
        self, repo_path: Path, task_prompt: str, test_command: str,
        repo_memory: str, ctx: dict[str, Any],
    ) -> str:
        """Generate the plan phase."""
        if self.mock_llm:
            return self._mock_plan(repo_path, task_prompt, test_command)
        return self._real_plan(repo_path, task_prompt, test_command, repo_memory)

    def _mock_plan(self, repo_path: Path, task_prompt: str, test_command: str) -> str:
        """Generate a mock plan."""
        files = list(repo_path.glob("**/*.py"))
        file_list = "\n".join(f"  - {f.relative_to(repo_path)}" for f in files)
        return f"""## Plan (ReAct MOCK_LLM mode)

### Repository: {repo_path.name}
### Task: {task_prompt}
### Test: {test_command}

### Files in repository:
{file_list}

### Strategy:
1. Scan the repository to understand current code
2. Identify the bug based on the task description
3. Apply a targeted fix using pattern matching
4. Run tests to verify the fix
5. If tests fail, reflect on the failure and adjust

### Risk Assessment: LOW
This is a mock-mode task with deterministic fixes."""

    def _real_plan(self, repo_path: Path, task_prompt: str, test_command: str, repo_memory: str) -> str:
        """Generate a plan using the real LLM."""
        if not self.llm:
            return self._mock_plan(repo_path, task_prompt, test_command)
        try:
            files = list(repo_path.glob("**/*.py"))
            file_list = "\n".join(f"  - {f.relative_to(repo_path)}" for f in files)
            messages = [{
                "role": "system",
                "content": (
                    "You are CodePilot, an AI coding agent. Your job is to fix bugs in a code repository. "
                    "First, create a step-by-step plan to fix the bug. Then use tools to execute the plan. "
                    "Available tools: read_file, edit_file, write_file, bash, grep, glob, git_diff, repo_scan. "
                    "When you edit a file, provide the exact old_string and new_string. "
                    "After making changes, run the test command to verify."
                ),
            }, {
                "role": "user",
                "content": (
                    f"Repository: {repo_path}\n"
                    f"Task: {task_prompt}\n"
                    f"Test command: {test_command}\n"
                    f"Context: {repo_memory}\n\n"
                    f"Files in repository:\n{file_list}\n\n"
                    f"Create a step-by-step plan in markdown."
                ),
            }]
            response = self.llm.chat(messages)
            return response.get("content", "") or self._mock_plan(repo_path, task_prompt, test_command)
        except Exception:
            return self._mock_plan(repo_path, task_prompt, test_command)

    def _do_thought(self, round_num: int, ctx: dict[str, Any]) -> str:
        """Generate the thought/reasoning summary."""
        if self.mock_llm:
            return (f"[Round {round_num}] Mock mode: analyzing task requirements "
                    f"and determining the appropriate fix strategy based on "
                    f"known bug patterns for {ctx.get('repo_path', 'unknown repo')}.")
        if not self.llm or not self.state:
            return f"[Round {round_num}] Analyzing current state and determining next action."

        # Real mode: call LLM to reason about current state before acting
        try:
            task = self.state.state.task_prompt or ""
            prev_summaries: list[str] = []
            for obs in self.state.state.observations[-5:]:
                status = "OK" if obs.success else "FAILED"
                prev_summaries.append(f"- {obs.tool_name}: {obs.output_summary[:200]} [{status}]")

            prev_block = "\n".join(prev_summaries) if prev_summaries else "(no previous actions)"
            test_status = "No tests run yet"
            if self.state.state.test_results:
                last = self.state.state.test_results[-1]
                test_status = f"{'PASSED' if last.get('success') else 'FAILED'}: {last.get('stderr', '')[:200]}"

            thought_prompt = (
                f"Task: {task}\n\n"
                f"Previous actions and results:\n{prev_block}\n\n"
                f"Test status: {test_status}\n\n"
                f"Briefly analyze the current state. What is the ONE most important action "
                f"to take next? Keep it to 2-3 sentences."
            )

            messages = [
                {"role": "system", "content": (
                    "You are an expert debugger analyzing a coding task. "
                    "Be concise and action-oriented. Identify the immediate next step."
                )},
                {"role": "user", "content": thought_prompt},
            ]
            response = self.llm.chat(messages)
            thought = response.get("content", "")
            if thought and thought.strip():
                self.trace.log_milestone("react_thought_llm", {
                    **ctx, "round": round_num, "thought_size": len(thought),
                })
                return f"[Round {round_num}] {thought.strip()[:500]}"
        except Exception as e:
            self.trace.log_milestone("react_thought_llm_error", {
                **ctx, "round": round_num, "error": str(e)[:200],
            })
        return f"[Round {round_num}] Analyzing current state and determining next action."

    def _do_action(
        self, round_num: int, repo_path: Path,
        tools: Optional[list[dict[str, Any]]], ctx: dict[str, Any],
    ) -> list[ActionRequest]:
        """Determine the next action(s). Returns a list of ActionRequests for this round."""
        if self.mock_llm:
            return [self._mock_action(round_num, repo_path, ctx)]

        # Real mode: call LLM with full context to get next actions
        if self.llm and tools and self.state:
            try:
                plan = self.state.state.plan or ""
                task = self.state.state.task_prompt or ""
                test_cmd = self.state.state.test_command or ""

                prev_rounds = ""
                last_file_content = ""
                for obs in self.state.state.observations[-5:]:
                    status = "OK" if obs.success else "FAILED"
                    summary = obs.output_summary
                    if obs.tool_name == "read_file" and len(summary) > 500:
                        # Show the LAST 1500 chars of file content (where the code logic usually is)
                        last_file_content = summary[-1500:]
                        prev_rounds += f"- {obs.tool_name}: (first 200 chars) {summary[:200]}... [OK]\n"
                    else:
                        prev_rounds += f"- {obs.tool_name}: {summary[:300]} [{status}]\n"

                if not prev_rounds:
                    prev_rounds = "(first round, no previous actions)\n"

                # Include full file content that was read, for edit grounding
                source_block = ""
                if last_file_content:
                    source_block = (
                        f"\n## Latest File Content Read\n"
                        f"```python\n{last_file_content}\n```\n\n"
                    )

                has_read = any(s.tool_name == "read_file" for s in self.state.state.steps)
                has_code_action = any(
                    s.tool_name in ("edit_file", "replace_function", "replace_lines", "apply_patch", "write_file")
                    for s in self.state.state.steps
                )
                edit_push = ""
                # Forced code action when near max_rounds and no action taken
                if round_num >= self.max_rounds - 2 and not has_code_action and has_read:
                    edit_push = (
                        "\n*** CODE ACTION REQUIRED ***\n"
                        "You have NOT made any code changes yet. You MUST output a code-changing action NOW. "
                        "Use replace_function to replace the entire buggy function. "
                        "Provide function_name and new_code. Do NOT explain. Just output the tool call.\n"
                    )
                    self.trace.log_milestone("code_action_forced", {
                        "round": round_num, "max_rounds": self.max_rounds,
                    })
                    self.trace.log_milestone("code_action_forced_prompt_created", {
                        "round": round_num,
                    })
                elif round_num >= 2 and has_read:
                    edit_push = (
                        "\nYou have read the source files. "
                        "Use replace_function or edit_file to fix the bug NOW. "
                        "For Python, prefer replace_function with full function code.\n"
                    )

                user_content = (
                    f"## Task\n{task}\n\n"
                    f"## Plan\n{plan[:2000]}\n\n"
                    f"## Test Command\n{test_cmd}\n\n"
                    f"## Previous Results\n{prev_rounds}\n"
                    f"{source_block}"
                    f"## Round {round_num}\n"
                    f"{edit_push}"
                    f"What is your next action? Call edit_file to fix the bug, "
                    f"then bash to run: {test_cmd}"
                )

                messages = [{
                    "role": "system",
                    "content": (
                        "You are CodePilot, an AI coding agent. "
                        "YOU MUST respond with one or more tool calls. Do NOT output text only. "
                        "EVERY response must be a JSON tool_call — never explain what you plan to do, "
                        "just call the tool. "
                        "For Python files, ALWAYS use replace_function over edit_file: "
                        "provide function_name and new_function_code (the COMPLETE corrected function). "
                        "Never use edit_file for Python unless it is a single-line change. "
                        "If you have already read the source, go straight to replace_function. "
                        "Do NOT re-read files you already have. "
                        "After making changes, run the test command via bash."
                    ),
                }, {
                    "role": "user",
                    "content": user_content,
                }]

                response = self.llm.chat(messages, tools=tools)
                tool_calls = response.get("tool_calls", [])

                if tool_calls:
                    actions = []
                    for tc in tool_calls:
                        actions.append(self.parser.parse_tool_call(tc))
                    return actions

                content = response.get("content", "")
                if content and ("complete" in content.lower() or "done" in content.lower()):
                    return [ActionRequest(tool_name="noop", args={"done": True})]
            except Exception:
                pass
        return [ActionRequest(tool_name="noop", args={})]

    def _mock_action(self, round_num: int, repo_path: Path, ctx: dict[str, Any]) -> ActionRequest:
        """Generate a mock action based on the round."""
        if round_num == 1:
            return ActionRequest(
                tool_name="read_file",
                args={"file_path": "", "reason": "Scan repository structure"},
                risk_level="low",
            )
        elif round_num == 2:
            return ActionRequest(
                tool_name="edit_file",
                args={"file_path": "target.py", "reason": "Apply the bug fix"},
                risk_level="medium",
            )
        else:
            return ActionRequest(
                tool_name="bash",
                args={"command": "pytest", "reason": "Verify the fix"},
                risk_level="low",
            )

    def _do_observation(
        self, action: ActionRequest, repo_path: Path,
        task_prompt: str, ctx: dict[str, Any],
    ) -> Observation:
        """Execute the action and collect observation."""
        try:
            if action.tool_name == "noop":
                return Observation(
                    tool_name=action.tool_name,
                    output_summary="No action taken this round.",
                    success=True,
                )

            if action.tool_name == "read_file":
                return self._exec_read_file(action.args, repo_path)
            elif action.tool_name == "edit_file":
                return self._exec_edit_file(action.args, repo_path, task_prompt)
            elif action.tool_name == "write_file":
                return self._exec_write_file(action.args, repo_path)
            elif action.tool_name == "bash":
                return self._exec_bash(action.args, repo_path)
            elif action.tool_name == "grep":
                return self._exec_grep(action.args, repo_path)
            elif action.tool_name == "glob":
                return self._exec_glob(action.args, repo_path)
            elif action.tool_name == "git_diff":
                return self._exec_git_diff(repo_path)
            elif action.tool_name == "repo_scan":
                return self._exec_repo_scan(repo_path)
            elif action.tool_name == "apply_patch":
                return self._exec_apply_patch(action.args, repo_path)
            elif action.tool_name in ("replace_function", "replace_lines"):
                return self._exec_patch_intent(action, repo_path, ctx)
            else:
                return Observation(
                    tool_name=action.tool_name,
                    output_summary=f"Unknown tool: {action.tool_name}",
                    success=False,
                )
        except Exception as e:
            return Observation(
                tool_name=action.tool_name,
                output_summary=f"Error: {str(e)[:500]}",
                success=False,
                error=str(e)[:500],
            )

    @staticmethod
    def _exec_read_file(args: dict[str, Any], repo_path: Path) -> Observation:
        file_path = args.get("file_path", "")
        full_path = (repo_path / file_path).resolve()
        try:
            full_path.relative_to(repo_path.resolve())
        except ValueError:
            return Observation(tool_name="read_file", output_summary="Path outside repo", success=False)

        if not full_path.exists():
            # Suggest candidate if a unique match exists in a subdirectory
            suggestion = ""
            try:
                basename = Path(file_path).name
                candidates = [
                    str(p.relative_to(repo_path.resolve()))
                    for p in repo_path.resolve().rglob(basename)
                    if p.is_file()
                ]
                from ..tools.search_tools import _is_excluded_path
                candidates = [c for c in candidates if not _is_excluded_path(
                    repo_path.resolve() / Path(c).parent)]
                if len(candidates) == 1 and candidates[0] != file_path:
                    suggestion = f". Did you mean {candidates[0]}?"
                elif len(candidates) > 1:
                    suggestion = f". Possible matches: {', '.join(candidates[:3])}"
            except Exception:
                pass
            return Observation(
                tool_name="read_file",
                output_summary=f"File not found: {file_path}{suggestion}",
                success=False,
            )

        try:
            content = full_path.read_text(encoding="utf-8")
            # Return actual file content (truncated) so the LLM can see the code
            truncated = content[:3000]
            if len(content) > 3000:
                truncated += f"\n\n... ({len(content) - 3000} more chars)"
            return Observation(
                tool_name="read_file",
                output_summary=(
                    f"File: {file_path}\n"
                    f"```python\n{truncated}\n```"
                ),
                success=True,
            )
        except Exception as e:
            return Observation(tool_name="read_file", output_summary=str(e)[:500], success=False, error=str(e))

    def _exec_edit_file(self, args: dict[str, Any], repo_path: Path, task_prompt: str) -> Observation:
        """Execute robust edit_file with 6-level fallback and retry support."""
        from ..tools.edit_tools import robust_edit_file

        file_path = args.get("file_path", "")
        old_string = args.get("old_string", "")
        new_string = args.get("new_string", "")
        function_name = args.get("function_name", "")
        full_new_content = args.get("full_new_content", "")
        allow_fuzzy = args.get("allow_fuzzy", True)
        allow_whole_file = args.get("allow_whole_file_fallback", False)

        # Incrementing retry: second retry enables whole_file_fallback for small files
        retry_count = getattr(self, "_edit_retry_count", 0)
        if retry_count >= 1:
            allow_fuzzy = True
        if retry_count >= 2:
            allow_whole_file = True

        result = robust_edit_file(
            repo_path=repo_path, file_path=file_path,
            old_string=old_string, new_string=new_string,
            function_name=function_name, full_new_content=full_new_content,
            allow_fuzzy=allow_fuzzy, allow_whole_file_fallback=allow_whole_file,
        )

        if result["success"] and result["changed"]:
            self.trace.log_milestone("robust_edit_method_used", {
                "edit_method": result["edit_method"],
                "similarity": result.get("similarity", 1.0),
                "file": file_path,
            })
            return Observation(
                tool_name="edit_file",
                output_summary=f"[{result['edit_method']}] {result['message']}",
                success=True,
            )
        else:
            self.trace.log_milestone("edit_failed", {
                "file": file_path,
                "edit_method": result["edit_method"],
                "message": result["message"][:200],
            })
            return Observation(
                tool_name="edit_file",
                output_summary=result["message"],
                success=False,
                error=result["message"],
            )

    @staticmethod
    def _exec_write_file(args: dict[str, Any], repo_path: Path) -> Observation:
        file_path = args.get("file_path", "")
        content = args.get("content", "")
        full_path = (repo_path / file_path).resolve()
        try:
            full_path.relative_to(repo_path.resolve())
        except ValueError:
            return Observation(tool_name="write_file", output_summary="Path outside repo", success=False)

        try:
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            return Observation(
                tool_name="write_file",
                output_summary=f"Wrote {file_path}: {len(content)} chars",
                success=True,
            )
        except Exception as e:
            return Observation(tool_name="write_file", output_summary=str(e)[:500], success=False, error=str(e))

    @staticmethod
    def _exec_bash(args: dict[str, Any], repo_path: Path) -> Observation:
        command = args.get("command", "")
        try:
            result = subprocess.run(
                command, shell=True, cwd=str(repo_path),
                capture_output=True, text=True, timeout=120,
            )
            output = result.stdout[:500] if result.stdout else ""
            if result.stderr:
                output += "\n[stderr] " + result.stderr[:200]
            return Observation(
                tool_name="bash",
                output_summary=output or f"(exit: {result.returncode})",
                success=result.returncode == 0,
            )
        except subprocess.TimeoutExpired:
            return Observation(tool_name="bash", output_summary="Command timed out", success=False)
        except Exception as e:
            return Observation(tool_name="bash", output_summary=str(e)[:500], success=False, error=str(e))

    @staticmethod
    def _exec_grep(args: dict[str, Any], repo_path: Path) -> Observation:
        pattern = args.get("pattern", "")
        search_path = args.get("path", ".")
        try:
            full_path = (repo_path / search_path) if search_path != "." else repo_path
            if not full_path.exists():
                return Observation(tool_name="grep", output_summary=f"Path not found: {search_path}", success=False)

            import re
            matches = []
            for f in full_path.rglob("*"):
                if f.is_file() and f.suffix in (".py", ".txt", ".md", ".json", ".toml"):
                    try:
                        text = f.read_text(encoding="utf-8")
                        for i, line in enumerate(text.split("\n"), 1):
                            if re.search(pattern, line):
                                matches.append(f"{f.relative_to(repo_path)}:{i}: {line.strip()[:200]}")
                    except Exception:
                        pass
            return Observation(
                tool_name="grep",
                output_summary=f"Found {len(matches)} matches for '{pattern}'",
                success=True,
            )
        except Exception as e:
            return Observation(tool_name="grep", output_summary=str(e)[:500], success=False, error=str(e))

    @staticmethod
    def _exec_glob(args: dict[str, Any], repo_path: Path) -> Observation:
        pattern = args.get("pattern", "**/*")
        matches = sorted(
            str(p.relative_to(repo_path))
            for p in repo_path.glob(pattern) if p.is_file()
        )
        return Observation(
            tool_name="glob",
            output_summary=f"Found {len(matches)} files matching '{pattern}'",
            success=True,
        )

    @staticmethod
    def _exec_git_diff(repo_path: Path) -> Observation:
        try:
            result = subprocess.run(
                ["git", "diff"], cwd=str(repo_path),
                capture_output=True, text=True,
            )
            output = result.stdout or "(no changes)"
            return Observation(
                tool_name="git_diff",
                output_summary=f"Git diff: {len(output)} chars",
                success=True,
            )
        except Exception as e:
            return Observation(tool_name="git_diff", output_summary=str(e)[:500], success=False, error=str(e))

    @staticmethod
    def _exec_repo_scan(repo_path: Path) -> Observation:
        from ..tools.repo_scanner import scan_repo
        info = scan_repo(repo_path)
        return Observation(
            tool_name="repo_scan",
            output_summary=f"Tech: {info.get('tech_stack', [])}, Files: {len(info.get('important_files', []))}",
            success=True,
        )

    def _exec_apply_patch(self, args: dict[str, Any], repo_path: Path) -> Observation:
        """Execute apply_patch tool."""
        from ..tools.edit_tools import apply_patch
        self.trace.log_milestone("patch_apply_started", {"repo": str(repo_path)})
        result = apply_patch(repo_path, args.get("patch_text", ""))
        if result["success"]:
            self.trace.log_milestone("patch_apply_succeeded", {
                "method": result["edit_method"],
                "changed_files": result.get("changed_files", []),
            })
            return Observation(
                tool_name="apply_patch",
                output_summary=f"[{result['edit_method']}] {result['message']}",
                success=True,
            )
        else:
            self.trace.log_milestone("patch_apply_failed", {"message": result["message"][:200]})
            return Observation(
                tool_name="apply_patch",
                output_summary=result["message"],
                success=False,
                error=result["message"],
            )

    def _execute_edit_with_grounding(
        self, action: ActionRequest, repo_path: Path, task_prompt: str,
        tools: Optional[list[dict[str, Any]]], round_num: int, ctx: dict[str, Any],
    ) -> Observation:
        """Execute edit_file with source grounding and rewind retry. v0.2.1"""
        file_path = action.args.get("file_path", "")
        full_path = (repo_path / file_path) if file_path else None

        self.trace.log_milestone("edit_grounding_entered", {
            **ctx, "file_path": str(file_path)[:200],
        })

        # Step 1: Source grounding — re-read target file before edit ---
        if full_path and full_path.exists():
            try:
                latest_content = full_path.read_text(encoding="utf-8")
                grounded = latest_content[:4000]
                self.trace.log_milestone("edit_grounding_read", {
                    **ctx, "file": str(file_path),
                    "content_size": len(latest_content),
                    "grounded_size": len(grounded),
                })
                action.args["_latest_source"] = grounded
            except Exception:
                grounded = ""
                self.trace.log_milestone("edit_grounding_read", {
                    **ctx, "file": str(file_path), "status": "read_failed",
                })
        else:
            self.trace.log_milestone("edit_grounding_read", {
                **ctx, "file": str(file_path),
                "status": "skipped",
                "full_path_exists": str(full_path.exists()) if full_path else "None",
            })
            grounded = ""

        # --- Step 2: First attempt — exact/stripped/whitespace only ---
        action.args["allow_fuzzy"] = False
        action.args["allow_whole_file_fallback"] = False
        obs = self._do_observation(action, repo_path, task_prompt, ctx)

        if obs.success:
            return obs

        # --- Step 3: Rewind retry loop ---
        for retry_level in range(1, 3):
            self.trace.log_milestone("edit_rewind_started", {
                **ctx, "retry_level": retry_level, "file": file_path,
            })

            # Re-read latest source (may have changed from partial edit)
            if full_path and full_path.exists():
                try:
                    latest_content = full_path.read_text(encoding="utf-8")
                    grounded = latest_content[:4000]
                except Exception:
                    grounded = ""

            # Build repair prompt with failure context + fresh source
            failure_reason = obs.error or obs.output_summary
            repair_prompt = (
                f"Your edit_file call FAILED.\n"
                f"File: {file_path}\n"
                f"Failure reason: {failure_reason[:300]}\n\n"
                f"## Latest source in {file_path}:\n```python\n{grounded}\n```\n\n"
                f"IMPORTANT: Copy the EXACT text from the source above as old_string. "
                f"Do NOT guess or rewrite. The old_string must match character-for-character "
                f"including indentation."
            )

            self.trace.log_milestone("edit_repair_prompt_created", {
                **ctx, "retry_level": retry_level,
                "source_size": len(grounded),
                "failure": failure_reason[:150],
            })
            self.trace.log_milestone("edit_grounding_context_injected", {
                **ctx, "retry_level": retry_level,
            })

            # Ask LLM to regenerate the edit with exact source
            if self.llm and tools and not self.mock_llm:
                try:
                    messages = [
                        {"role": "system", "content": (
                            "You are fixing a failed code edit. The old_string you provided "
                            "did not match the file content. Look at the source above and "
                            "generate a CORRECT edit_file call with the EXACT old_string "
                            "from the source. Copy-paste, do not rewrite."
                        )},
                        {"role": "user", "content": repair_prompt},
                    ]
                    response = self.llm.chat(messages, tools=tools)
                    tool_calls = response.get("tool_calls", [])

                    if tool_calls:
                        # Parse the LLM's corrected edit
                        corrected = self.parser.parse_tool_call(tool_calls[0])
                        corrected.args["file_path"] = file_path

                        # Escalate fuzzy permissions
                        if retry_level == 1:
                            corrected.args["allow_fuzzy"] = True
                            corrected.args["allow_whole_file_fallback"] = False
                            self.trace.log_milestone("fuzzy_edit_allowed", {
                                **ctx, "retry_level": retry_level,
                            })
                        else:
                            corrected.args["allow_fuzzy"] = True
                            corrected.args["allow_whole_file_fallback"] = True
                            self.trace.log_milestone("whole_file_fallback_allowed", {
                                **ctx, "retry_level": retry_level,
                            })

                        self.trace.log_milestone("edit_retry_attempted", {
                            **ctx, "retry_level": retry_level,
                            "edit_method_attempted": "retry_with_repair_prompt",
                        })

                        retry_obs = self._do_observation(corrected, repo_path, task_prompt, ctx)

                        if retry_obs.success:
                            self.trace.log_milestone("edit_retry_succeeded", {
                                **ctx, "retry_level": retry_level,
                            })
                            return retry_obs
                except Exception as e:
                    self.trace.log_milestone("edit_retry_failed", {
                        **ctx, "retry_level": retry_level, "error": str(e)[:200],
                    })

            # Fallback: retry with escalated permissions but same old_string
            action.args["allow_fuzzy"] = True
            if retry_level >= 2:
                action.args["allow_whole_file_fallback"] = True
            self.trace.log_milestone("edit_retry_attempted", {
                **ctx, "retry_level": retry_level,
                "edit_method_attempted": "escalated_permissions",
            })
            obs = self._do_observation(action, repo_path, task_prompt, ctx)
            if obs.success:
                self.trace.log_milestone("edit_retry_succeeded", {
                    **ctx, "retry_level": retry_level,
                })
                return obs

        # All retries exhausted
        self.trace.log_milestone("edit_retry_failed", {
            **ctx, "total_retries": 2,
            "file": file_path,
            "failure": obs.error or obs.output_summary,
        })
        return obs

    def _exec_patch_intent(self, action: ActionRequest, repo_path: Path, ctx: dict[str, Any]) -> Observation:
        """Execute replace_function or replace_lines via Patch Intent Engine."""
        from ..tools.patch_intent import PatchIntent, apply_patch_intent

        intent = PatchIntent(
            operation=action.tool_name,
            path=action.args.get("path", action.args.get("file_path", "")),
            function_name=action.args.get("function_name"),
            start_line=action.args.get("start_line"),
            end_line=action.args.get("end_line"),
            new_code=action.args.get("new_code", action.args.get("new_function_code")),
            patch_text=action.args.get("patch_text"),
            old_string=action.args.get("old_string"),
            new_string=action.args.get("new_string"),
        )

        self.trace.log_milestone("patch_intent_generated", {
            **ctx, "operation": intent.operation, "path": intent.path,
            "function_name": intent.function_name or "",
        })

        result = apply_patch_intent(repo_path, intent)

        if result.success:
            self.trace.log_milestone("patch_intent_applied", {
                **ctx, "operation": result.operation,
                "changed_files": result.changed_files,
            })
            return Observation(
                tool_name=action.tool_name,
                output_summary=result.message,
                success=True,
            )
        else:
            self.trace.log_milestone("patch_intent_failed", {
                **ctx, "operation": result.operation,
                "error": result.message[:200],
            })
            return Observation(
                tool_name=action.tool_name,
                output_summary=result.message,
                success=False,
                error=result.error or result.message,
            )

    def _do_reflection(self, last_step: ReActStep, ctx: dict[str, Any]) -> Reflection:
        """Generate a reflection on the last action."""
        if self.mock_llm:
            return self.reflector.reflect_mock(last_step, self.state.state.task_prompt if self.state else "")
        if not self.llm or not self.state:
            return self.reflector.reflect(
                last_step,
                self.state.state.test_results if self.state else [],
                self.state.state.changed_files if self.state else [],
            )

        # Real mode: call LLM to reflect on what happened and suggest next strategy
        try:
            task = self.state.state.task_prompt or ""
            step_desc = (
                f"Action: {last_step.tool_name}\n"
                f"Result: {'SUCCESS' if last_step.success else 'FAILED'}\n"
                f"Details: {last_step.observation_summary[:300]}\n"
            )
            if last_step.error:
                step_desc += f"Error: {last_step.error[:300]}\n"

            test_info = "No test results yet"
            if self.state.state.test_results:
                last_test = self.state.state.test_results[-1]
                test_info = (
                    f"{'PASSED' if last_test.get('success') else 'FAILED'}: "
                    f"{last_test.get('stderr', '')[:300]}"
                )

            changed = ", ".join(self.state.state.changed_files) or "none"
            tools_seen = set(s.tool_name for s in self.state.state.steps if s.tool_name)
            tools_str = ", ".join(tools_seen) if tools_seen else "none"

            reflection_prompt = (
                f"Task: {task}\n\n"
                f"Last step:\n{step_desc}\n"
                f"Test results: {test_info}\n"
                f"Changed files so far: {changed}\n"
                f"Tools used so far: {tools_str}\n\n"
                f"Analyze what happened. Output a JSON with these fields:\n"
                f'{{"what_worked": "...", "what_failed": "...", '
                f'"should_retry": true/false, '
                f'"next_strategy": "What specific action should be taken next"}}'
            )

            messages = [
                {"role": "system", "content": (
                    "You are a code reviewer analyzing a bug-fixing attempt. "
                    "Output valid JSON only. Be specific about what to try next."
                )},
                {"role": "user", "content": reflection_prompt},
            ]
            response = self.llm.chat(messages)
            content = response.get("content", "")

            if content:
                try:
                    import json
                    parsed = json.loads(content)
                except (json.JSONDecodeError, ValueError):
                    # Try to extract JSON from markdown
                    if "```json" in content:
                        block = content.split("```json")[1].split("```")[0]
                        try:
                            parsed = json.loads(block)
                        except (json.JSONDecodeError, ValueError):
                            parsed = {}
                    elif "{" in content and "}" in content:
                        start = content.index("{")
                        end = content.rindex("}") + 1
                        try:
                            parsed = json.loads(content[start:end])
                        except (json.JSONDecodeError, ValueError):
                            parsed = {}
                    else:
                        parsed = {}

                reflection = Reflection(
                    previous_action=last_step.tool_name,
                    what_worked=parsed.get("what_worked", "") or (
                        f"Completed {last_step.tool_name}" if last_step.success else ""
                    ),
                    what_failed=parsed.get("what_failed", "") or (
                        last_step.error[:200] if last_step.error else ""
                    ),
                    next_strategy=parsed.get("next_strategy", "") or (
                        "Retry with corrected approach" if not last_step.success
                        else "Continue to verification"
                    ),
                )
                self.trace.log_milestone("react_reflection_llm", {
                    **ctx, "next_strategy": reflection.next_strategy[:200],
                })
                return reflection
        except Exception as e:
            self.trace.log_milestone("react_reflection_llm_error", {
                **ctx, "error": str(e)[:200],
            })

        return self.reflector.reflect(
            last_step,
            self.state.state.test_results if self.state else [],
            self.state.state.changed_files if self.state else [],
        )

    def _do_verify(self, repo_path: Path, test_command: str, ctx: dict[str, Any]) -> dict[str, Any]:
        """Run the test command and return results."""
        try:
            result = subprocess.run(
                test_command, shell=True, cwd=str(repo_path),
                capture_output=True, text=True, timeout=300,
            )
            return {
                "success": result.returncode == 0,
                "exit_code": result.returncode,
                "stdout": result.stdout[:2000] if result.stdout else "",
                "stderr": (result.stderr or "")[:2000],
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "exit_code": -1, "stdout": "", "stderr": "Test timed out"}
        except Exception as e:
            return {"success": False, "exit_code": -1, "stdout": "", "stderr": str(e)}

    def _do_final(self, ctx: dict[str, Any]) -> str:
        """Finalize the task."""
        if self.state:
            summary = self.state.get_summary()
            if summary.get("test_results"):
                last = summary["test_results"][-1]
                if not last.get("success"):
                    self.state.finalize("failed")
                    return "Task failed after max rounds. See react_steps.jsonl for details."
            self.state.finalize("completed")
        return "ReAct loop complete."
