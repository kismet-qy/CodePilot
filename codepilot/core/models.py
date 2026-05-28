"""
Data models for CodePilot tasks, configuration, and v0.2 extensions.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class TaskStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EventType(str, Enum):
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    LLM_CALL = "llm_call"
    LLM_RESPONSE = "llm_response"
    PERMISSION_CHECK = "permission_check"
    ERROR = "error"
    MILESTONE = "milestone"


@dataclass
class TaskConfig:
    """Configuration for a single task run."""

    repo_path: Path
    task_prompt: str
    test_command: str
    task_id: str = field(default_factory=lambda: f"task_{uuid.uuid4().hex[:12]}")
    model: str = "deepseek-chat"
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    mock_llm: bool = False
    max_rounds: int = 6
    run_dir: Optional[Path] = None
    workspace_path: Optional[Path] = None
    original_repo_name: str = ""
    mode: str = "naive"
    enable_reviewer: bool = False
    reviewer_rounds: int = 2

    def __post_init__(self) -> None:
        if isinstance(self.repo_path, str):
            self.repo_path = Path(self.repo_path)
        if self.run_dir is None:
            self.run_dir = Path("runs") / self.task_id
        if isinstance(self.run_dir, str):
            self.run_dir = Path(self.run_dir)


@dataclass
class TaskResult:
    """Result of a completed task with extended metrics."""

    task_id: str
    status: TaskStatus
    repo_path: Path
    task_prompt: str
    test_command: str

    # Output artifacts
    plan: Optional[str] = None
    trace_file: Optional[Path] = None
    diff_file: Optional[Path] = None
    test_report_file: Optional[Path] = None
    final_report_file: Optional[Path] = None
    workspace_path: Optional[Path] = None
    react_steps_file: Optional[Path] = None
    reflection_file: Optional[Path] = None
    review_file: Optional[Path] = None
    review_feedback_file: Optional[Path] = None
    exploration_file: Optional[Path] = None
    checkpoint_file: Optional[Path] = None

    # Baseline
    baseline_ok: bool = True

    # Core result
    exit_code: int = -1
    duration_ms: int = 0
    test_passed: bool = False
    error_message: Optional[str] = None

    # Extended metrics
    system_steps: int = 0
    edit_calls: int = 0
    test_runs: int = 0
    agent_tool_calls: int = 0
    retries: int = 0
    diff_generated: bool = False
    mode: str = "naive"
    strategy: str = "naive"

    # Skill metrics
    skill_matched: Optional[str] = None
    skill_confidence: float = 0.0
    skill_success: bool = False
    code_action_required: bool = False
    code_action_taken: bool = False
    skill_failed_reason: str = ""

    # Edit policy metrics
    selected_edit_policy: str = ""
    preferred_methods: str = ""
    preferred_patch_tool: str = ""
    edit_method_used: str = ""
    edit_policy_reason: str = ""
    fallback_methods: str = ""

    # Reviewer metrics
    reviewer_enabled: bool = False
    reviewer_approved: bool = False
    reviewer_rounds: int = 0
    reviewer_risk_level: str = "low"

    # Subagent metrics
    agents_used: list[str] = field(default_factory=list)
    planner_steps: int = 0
    explored_files: list[str] = field(default_factory=list)
    coder_edits: int = 0
    review_reject_reasons: list[str] = field(default_factory=list)

    # MCP metrics
    mcp_enabled: bool = False
    mcp_servers_loaded: list[str] = field(default_factory=list)
    mcp_tools_used: list[str] = field(default_factory=list)
    mcp_errors: int = 0

    # Context metrics
    artifacts_count: int = 0
    compact_count: int = 0
    largest_artifact: str = ""

    # Legacy
    tool_call_count: int = 0

    # Timestamps
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None


@dataclass
class BenchmarkTask:
    """A single task definition in a benchmark."""

    id: str
    repo: str
    task: str
    test: str
    level: int = 1
    category: str = "bugfix"
    expected_success: bool = True
    expected_changed_files: list[str] = field(default_factory=list)
    allowed_files: list[str] = field(default_factory=list)


@dataclass
class EvalResult:
    """Aggregate evaluation result for a benchmark run with extended metrics."""

    total_tasks: int = 0
    baseline_passed_tasks: int = 0
    success_tasks: int = 0
    success_rate: float = 0.0
    test_pass_rate: float = 0.0
    avg_duration_ms: float = 0.0
    avg_system_steps: float = 0.0
    avg_edit_calls: float = 0.0
    avg_test_runs: float = 0.0
    avg_agent_tool_calls: float = 0.0
    avg_retries: float = 0.0
    avg_tool_calls: float = 0.0
    skill_hit_rate: float = 0.0
    skill_success_rate: float = 0.0
    avg_skill_confidence: float = 0.0
    reviewer_pass_rate: float = 0.0
    avg_reviewer_rounds: float = 0.0
    per_task: list[TaskResult] = field(default_factory=list)


# ============================================================
# ReAct Runtime models
# ============================================================

@dataclass
class ReActStep:
    """A single step in the ReAct loop."""
    step_index: int
    phase: str  # plan, thought, action, observation, reflection, verify
    reasoning_summary: str
    action_type: str = ""
    tool_name: str = ""
    tool_args: dict[str, Any] = field(default_factory=dict)
    observation_summary: str = ""
    success: bool = False
    error: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ActionRequest:
    """An action the agent wants to perform."""
    tool_name: str
    args: dict[str, Any] = field(default_factory=dict)
    risk_level: str = "low"
    requires_permission: bool = False


@dataclass
class Observation:
    """Observation from a tool execution."""
    tool_name: str
    output_summary: str
    artifact_id: str = ""
    success: bool = True
    error: str = ""


@dataclass
class Reflection:
    """Reflection on previous action results."""
    previous_action: str = ""
    what_worked: str = ""
    what_failed: str = ""
    next_strategy: str = ""


@dataclass
class ReActState:
    """Full state of a ReAct task execution."""
    task_id: str = ""
    repo_path: str = ""
    task_prompt: str = ""
    test_command: str = ""
    mode: str = "react"
    current_round: int = 0
    max_rounds: int = 6
    plan: str = ""
    steps: list[ReActStep] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    reflections: list[Reflection] = field(default_factory=list)
    changed_files: list[str] = field(default_factory=list)
    test_results: list[dict[str, Any]] = field(default_factory=list)
    final_status: str = "pending"


# ============================================================
# Skill models
# ============================================================

@dataclass
class SkillMatchResult:
    """Result from matching a task against available skills."""
    skill_name: str
    score: int
    confidence: float
    matched_triggers: list[str] = field(default_factory=list)
    selected_workflow: list[str] = field(default_factory=list)


@dataclass
class SkillDefinition:
    """A skill definition loaded from .skills directory."""
    name: str
    description: str
    triggers: list[str] = field(default_factory=list)
    tech_stack: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    workflow: list[str] = field(default_factory=list)
    constraints: dict[str, Any] = field(default_factory=dict)
    examples: list[dict[str, Any]] = field(default_factory=list)
    history_success_rate: float = 0.0
    history_usage_count: int = 0


# ============================================================
# Subagent models
# ============================================================

@dataclass
class SubagentAction:
    """An action validated for a subagent."""
    tool_name: str
    allowed: bool
    reason: str = ""


@dataclass
class ReviewFeedback:
    """Reviewer output for a code change."""
    approved: bool = False
    risk_level: str = "low"
    issues: list[str] = field(default_factory=list)
    required_changes: list[str] = field(default_factory=list)
    review_round: int = 1


# ============================================================
# Async task models
# ============================================================

@dataclass
class TaskQueueEntry:
    """An entry in the async task queue."""
    task_id: str
    repo: str
    task_prompt: str
    test_command: str
    status: str = "pending"  # pending, running, paused, completed, failed, cancelled
    mode: str = "react"
    submitted_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


@dataclass
class Checkpoint:
    """A task checkpoint for resume support."""
    task_id: str
    phase: str = ""
    round: int = 0
    mode: str = ""
    current_plan: str = ""
    changed_files: list[str] = field(default_factory=list)
    last_observation: str = ""
    context_snapshot: str = ""
    workspace_path: str = ""
