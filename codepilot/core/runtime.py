"""
Runtime - the agent execution loop for CodePilot.

Manages the core Plan-Act loop: read repo, plan changes,
execute tool calls, and iterate until the task is complete.

Adapted from CoreCoder under the MIT License.
Refactored for CodePilot's task-based runtime.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..llm.client import LLMClient
from .context import ContextManager
from .prompts import build_task_system_prompt


class Runtime:
    """
    Agent execution runtime for a coding task.

    Implements a Plan-Act loop:
      1. Build system prompt from task config
      2. Call LLM with available tools
      3. Execute tool calls
      4. Feed results back to LLM
      5. Repeat until task complete or max rounds reached
    """

    def __init__(
        self,
        llm_client: LLMClient,
        context_manager: Optional[ContextManager] = None,
        max_rounds: int = 50,
    ) -> None:
        self.llm = llm_client
        self.context = context_manager or ContextManager()
        self.max_rounds = max_rounds
        self.tool_call_count = 0

    def run(
        self,
        task_prompt: str,
        repo_path: Path,
        test_command: str,
        repo_memory: str = "",
        tools: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """
        Run the agent loop for a coding task.

        Returns the final assistant response text.
        """
        # Build and set system prompt
        system_prompt = build_task_system_prompt(
            repo_path=repo_path,
            task_prompt=task_prompt,
            test_command=test_command,
            repo_memory=repo_memory,
        )
        self.context.add_message("system", system_prompt)

        # Add initial user message
        self.context.add_message(
            "user",
            f"Please complete the following task: {task_prompt}\n\n"
            f"Working directory: {repo_path}\n"
            f"Test command: {test_command}",
        )

        final_response = ""

        for _ in range(self.max_rounds):
            response = self.llm.chat(
                messages=self.context.get_messages(),
                tools=tools,
            )

            # Check for tool calls
            tool_calls = response.get("tool_calls", [])
            if tool_calls:
                self.context.add_message(
                    role=response["role"],
                    content=response.get("content") or "",
                    tool_calls=tool_calls,
                )

                for tc in tool_calls:
                    self.tool_call_count += 1
                    func_name = tc["function"]["name"]
                    result = self._execute_tool(func_name, tc, repo_path)
                    self.context.add_tool_result(
                        tool_call_id=tc["id"],
                        name=func_name,
                        content=result,
                    )
            else:
                # No tool calls - agent is done
                final_response = response.get("content", "")
                self.context.add_message("assistant", final_response)
                break

            # Compact context if needed
            if self.context.is_near_limit():
                self.context.compact()

        return final_response

    def _execute_tool(
        self,
        tool_name: str,
        tool_call: dict[str, Any],
        repo_path: Path,
    ) -> str:
        """Execute a tool call and return the result string."""
        try:
            import json

            args_str = tool_call["function"].get("arguments", "{}")
            args = json.loads(args_str) if isinstance(args_str, str) else args_str

            if tool_name == "read_file":
                return self._tool_read_file(args, repo_path)
            elif tool_name == "write_file":
                return self._tool_write_file(args, repo_path)
            elif tool_name == "edit_file":
                return self._tool_edit_file(args, repo_path)
            elif tool_name == "bash":
                return self._tool_bash(args, repo_path)
            elif tool_name == "grep":
                return self._tool_grep(args, repo_path)
            elif tool_name == "glob":
                return self._tool_glob(args, repo_path)
            elif tool_name == "git_diff":
                return self._tool_git_diff(repo_path)
            elif tool_name == "repo_scan":
                return self._tool_repo_scan(repo_path)
            else:
                return f"Unknown tool: {tool_name}"
        except Exception as e:
            return f"Tool execution error: {e}"

    # --- Tool implementations ---

    @staticmethod
    def _tool_read_file(args: dict[str, Any], repo_path: Path) -> str:
        file_path = args.get("file_path", "")
        full_path = (repo_path / file_path).resolve()
        try:
            full_path.relative_to(repo_path.resolve())
        except ValueError:
            return f"Error: path '{file_path}' is outside repository"

        if not full_path.exists():
            return f"Error: file not found: {file_path}"

        try:
            content = full_path.read_text(encoding="utf-8")
            offset = args.get("offset", 0)
            limit = args.get("limit")
            lines = content.split("\n")
            if limit:
                lines = lines[offset:offset + limit]
            elif offset:
                lines = lines[offset:]
            return "\n".join(lines)
        except Exception as e:
            return f"Error reading file: {e}"

    @staticmethod
    def _tool_write_file(args: dict[str, Any], repo_path: Path) -> str:
        file_path = args.get("file_path", "")
        content = args.get("content", "")
        full_path = (repo_path / file_path).resolve()
        try:
            full_path.relative_to(repo_path.resolve())
        except ValueError:
            return f"Error: path '{file_path}' is outside repository"

        try:
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            return f"File written: {file_path} ({len(content)} chars)"
        except Exception as e:
            return f"Error writing file: {e}"

    @staticmethod
    def _tool_edit_file(args: dict[str, Any], repo_path: Path) -> str:
        file_path = args.get("file_path", "")
        old_string = args.get("old_string", "")
        new_string = args.get("new_string", "")
        full_path = (repo_path / file_path).resolve()
        try:
            full_path.relative_to(repo_path.resolve())
        except ValueError:
            return f"Error: path '{file_path}' is outside repository"

        try:
            content = full_path.read_text(encoding="utf-8")
            if old_string not in content:
                return f"Error: old_string not found in {file_path}"
            new_content = content.replace(old_string, new_string, 1)
            full_path.write_text(new_content, encoding="utf-8")
            return f"File edited: {file_path}"
        except Exception as e:
            return f"Error editing file: {e}"

    @staticmethod
    def _tool_bash(args: dict[str, Any], repo_path: Path) -> str:
        import subprocess

        command = args.get("command", "")
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=120,
            )
            output = result.stdout
            if result.stderr:
                output += "\n[stderr]\n" + result.stderr
            return output or f"(exit code: {result.returncode})"
        except subprocess.TimeoutExpired:
            return "Error: command timed out (120s)"
        except Exception as e:
            return f"Error running command: {e}"

    @staticmethod
    def _tool_grep(args: dict[str, Any], repo_path: Path) -> str:
        import subprocess

        pattern = args.get("pattern", "")
        path = args.get("path", ".")
        try:
            result = subprocess.run(
                ["grep", "-rn", pattern, path],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=30,
            )
            return result.stdout or "(no matches)"
        except FileNotFoundError:
            # Fallback to Python-based search
            try:
                import re
                search_path = repo_path / path if path != "." else repo_path
                if not search_path.exists():
                    return f"Error: path not found: {path}"
                matches = []
                for f in search_path.rglob("*"):
                    if f.is_file() and f.suffix in (".py", ".txt", ".md", ".json", ".toml", ".yaml", ".yml", ".cfg", ".ini"):
                        try:
                            text = f.read_text(encoding="utf-8")
                            for i, line in enumerate(text.split("\n"), 1):
                                if re.search(pattern, line):
                                    matches.append(f"{f.relative_to(repo_path)}:{i}: {line.strip()[:200]}")
                        except Exception:
                            pass
                return "\n".join(matches[:50]) or "(no matches)"
            except Exception as e:
                return f"Error searching: {e}"

    @staticmethod
    def _tool_glob(args: dict[str, Any], repo_path: Path) -> str:
        pattern = args.get("pattern", "**/*")
        matches = sorted(
            str(p.relative_to(repo_path))
            for p in repo_path.glob(pattern)
            if p.is_file()
        )
        return "\n".join(matches[:100]) or "(no matches)"

    @staticmethod
    def _tool_git_diff(repo_path: Path) -> str:
        import subprocess
        result = subprocess.run(
            ["git", "diff"],
            cwd=str(repo_path),
            capture_output=True,
            text=True,
        )
        return result.stdout or "(no changes)"

    @staticmethod
    def _tool_repo_scan(repo_path: Path) -> str:
        from ..tools.repo_scanner import scan_repo

        info = scan_repo(repo_path)
        lines = [
            f"Tech Stack: {', '.join(info.get('tech_stack', [])) or 'unknown'}",
            f"Test Command: {info.get('test_command', 'unknown')}",
            f"Important Files: {', '.join(info.get('important_files', [])[:10]) or 'none'}",
            f"Package Files: {', '.join(info.get('package_files', [])) or 'none'}",
        ]
        return "\n".join(lines)
