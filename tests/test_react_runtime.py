"""Tests for ReAct Runtime."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.react.schemas import ReActStep, ActionRequest, Observation, Reflection, ReActState
from codepilot.react.parser import ActionParser
from codepilot.react.reflect import Reflector
from codepilot.react.state import ReActStateManager
from codepilot.react.runtime import ReActRuntime
from codepilot.llm.client import LLMClient
from codepilot.trace.logger import TraceLogger


class TestReActSchemas:
    def test_react_step_creation(self):
        step = ReActStep(step_index=1, phase="action", reasoning_summary="Test")
        assert step.step_index == 1
        assert step.phase == "action"
        assert step.reasoning_summary == "Test"
        assert step.created_at != ""

    def test_action_request(self):
        req = ActionRequest(tool_name="read_file", args={"path": "test.py"}, risk_level="low")
        assert req.tool_name == "read_file"
        assert req.risk_level == "low"
        assert not req.requires_permission

    def test_action_request_high_risk(self):
        req = ActionRequest(tool_name="bash", args={"command": "rm -rf /"}, risk_level="high")
        assert req.requires_permission is False  # permission determined by parse

    def test_observation(self):
        obs = Observation(tool_name="read_file", output_summary="Read 100 lines", success=True)
        assert obs.tool_name == "read_file"
        assert obs.success

    def test_reflection(self):
        refl = Reflection(previous_action="edit_file", what_worked="fix applied", what_failed="", next_strategy="run tests")
        assert refl.previous_action == "edit_file"
        assert refl.what_worked == "fix applied"

    def test_react_state_to_dict(self):
        state = ReActState(task_id="test_1", task_prompt="Fix bug", final_status="pending")
        data = state.to_dict()
        assert data["task_id"] == "test_1"
        assert data["final_status"] == "pending"

    def test_react_state_to_jsonl(self):
        state = ReActState(task_id="test_1")
        state.steps = [ReActStep(step_index=1, phase="action", reasoning_summary="Test")]
        jsonl = state.to_jsonl()
        assert jsonl != ""
        parsed = json.loads(jsonl.strip())
        assert parsed["step_index"] == 1


class TestActionParser:
    def test_parse_tool_call(self):
        parser = ActionParser()
        tc = {
            "function": {
                "name": "read_file",
                "arguments": '{"file_path": "test.py"}',
            }
        }
        req = parser.parse_tool_call(tc)
        assert req.tool_name == "read_file"
        assert req.args["file_path"] == "test.py"
        assert req.risk_level in ("low", "medium")

    def test_parse_bash_high_risk(self):
        parser = ActionParser()
        tc = {
            "function": {
                "name": "bash",
                "arguments": '{"command": "rm -rf /tmp"}',
            }
        }
        req = parser.parse_tool_call(tc)
        assert req.tool_name == "bash"
        assert req.risk_level == "high"

    def test_parse_mock_response(self):
        parser = ActionParser()
        req = parser.parse_mock_response("Mock analysis complete")
        assert req.tool_name == "mock_action"
        assert req.risk_level == "low"


class TestReflector:
    def test_reflect_success(self):
        reflector = Reflector()
        step = ReActStep(step_index=1, phase="action", reasoning_summary="Test",
                        tool_name="edit_file", observation_summary="Fixed", success=True)
        refl = reflector.reflect(step, [], ["test.py"])
        assert "Successfully" in refl.what_worked

    def test_reflect_failure(self):
        reflector = Reflector()
        step = ReActStep(step_index=1, phase="action", reasoning_summary="Test",
                        tool_name="edit_file", error="File not found", success=False)
        refl = reflector.reflect(step, [], [])
        assert refl.what_failed != ""

    def test_reflect_mock(self):
        reflector = Reflector()
        step = ReActStep(step_index=1, phase="action", reasoning_summary="Mock",
                        tool_name="edit_file", success=True)
        refl = reflector.reflect_mock(step, "Fix bug")
        assert "Mock mode" in refl.what_worked

    def test_format_reflection_md(self):
        reflector = Reflector()
        reflections = [
            Reflection(previous_action="edit_file", what_worked="done", next_strategy="test"),
        ]
        md = reflector.format_reflection_md(reflections)
        assert "done" in md
        assert "test" in md


class TestReActStateManager:
    def test_state_manager(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        assert mgr.state.task_id == "task_1"
        assert mgr.state.current_round == 0

    def test_increment_round(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        assert mgr.increment_round() == 1
        assert mgr.increment_round() == 2

    def test_max_rounds(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        mgr.state.max_rounds = 2
        mgr.increment_round()
        assert not mgr.is_max_rounds()
        mgr.increment_round()
        assert mgr.is_max_rounds()

    def test_add_step(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        step = ReActStep(step_index=1, phase="action", reasoning_summary="Test")
        mgr.add_step(step)
        assert len(mgr.state.steps) == 1

    def test_add_observation(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        obs = Observation(tool_name="read_file", output_summary="Done")
        mgr.add_observation(obs)
        assert len(mgr.state.observations) == 1

    def test_add_reflection(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        refl = Reflection(previous_action="edit")
        mgr.add_reflection(refl)
        assert len(mgr.state.reflections) == 1

    def test_get_summary(self):
        mgr = ReActStateManager("task_1", Path("/tmp"), "Fix bug", "pytest")
        summary = mgr.get_summary()
        assert summary["task_id"] == "task_1"
        assert summary["current_round"] == 0
