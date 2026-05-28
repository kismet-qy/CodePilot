"""
Prompt templates for CodePilot.

Adapted from CoreCoder under the MIT License.
Refactored for CodePilot's task-based runtime.
"""

from __future__ import annotations

from pathlib import Path


def build_task_system_prompt(
    repo_path: Path,
    task_prompt: str,
    test_command: str,
    repo_memory: str = "",
) -> str:
    """Build the system prompt for a coding task."""
    prompt = f"""You are CodePilot, an AI coding agent. Your job is to complete a specific coding task.

## Working Directory
{repo_path}

## Task
{task_prompt}

## Test Command
{test_command}

## Instructions
1. First, understand the codebase by reading relevant files.
2. Plan your changes before editing.
3. Make the necessary code changes.
4. Run the test command to verify your changes.
5. If tests fail, fix the issues and re-run.
6. Be thorough but efficient - focus on the task at hand.
"""

    if repo_memory:
        prompt += f"\n## Repository Context\n{repo_memory}\n"

    return prompt


def build_planner_prompt(task_prompt: str, repo_path: Path) -> str:
    """Build a prompt specifically for the planning phase."""
    return f"""You are planning a coding task. Do NOT make any changes yet.

Task: {task_prompt}
Repository: {repo_path}

First, explore the repository to understand:
1. What files exist
2. What the current code does
3. What tests exist

Then, create a plan with:
1. What files need to be changed
2. What specific changes are needed
3. How to verify the fix works

Return your plan in markdown format."""
