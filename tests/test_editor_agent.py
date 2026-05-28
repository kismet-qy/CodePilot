"""Tests for EditorAgent v0.2.2."""
import pytest
from pathlib import Path
import tempfile

from codepilot.agents.editor import EditorAgent, EditorInput
from codepilot.llm.client import LLMClient
from codepilot.tools.patch_intent import PatchIntent


class TestEditorAgent:
    def test_mock_output_is_patch_intent(self):
        agent = EditorAgent()
        input = EditorInput(
            task="Fix bug", target_file="test.py",
            latest_source="def foo():\n    return 1",
            planned_change="def foo():\n    return 2",
            preferred_edit_method="replace_function",
            function_name="foo",
        )
        result = agent.generate_patch_intent(input)
        assert isinstance(result, PatchIntent)
        assert result.operation == "replace_function"
        assert result.function_name == "foo"

    def test_mock_output_has_path(self):
        agent = EditorAgent()
        input = EditorInput(
            task="Fix", target_file="src/main.py",
            latest_source="code", planned_change="new code",
            preferred_edit_method="apply_patch",
        )
        result = agent.generate_patch_intent(input)
        assert result.path == "src/main.py"

    def test_accepts_llm_client(self):
        llm = LLMClient(mock_llm=True)
        agent = EditorAgent(llm_client=llm)
        assert agent._mock is True

    def test_generate_with_real_client_uses_mock_fallback(self):
        # Without API, should fallback to mock
        agent = EditorAgent()
        input = EditorInput(
            task="Test", target_file="x.py",
            latest_source="code", planned_change="fix",
            preferred_edit_method="replace_function",
        )
        result = agent.generate_patch_intent(input)
        assert isinstance(result, PatchIntent)
        assert result.operation != ""
