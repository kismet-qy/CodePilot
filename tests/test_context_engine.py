"""Tests for Context Engine and Artifact Store."""
import pytest
from pathlib import Path
import tempfile

from codepilot.context.artifact_store import ArtifactStore
from codepilot.context.context_engine import ContextEngine
from codepilot.context.compactor import Compactor
from codepilot.context.policies import ContextPolicy


class TestArtifactStore:
    def test_save_and_load(self):
        store = ArtifactStore(Path(tempfile.mkdtemp()))
        aid = store.save_artifact("test_output", "hello world")
        assert aid.startswith("art_test_output_")
        content = store.load_artifact(aid)
        assert "hello world" in content

    def test_save_large_content(self):
        store = ArtifactStore(Path(tempfile.mkdtemp()))
        large = "x" * 5000
        aid = store.save_artifact("file_content", large, {"file": "test.py"})
        content = store.load_artifact(aid)
        assert len(content) > 4000

    def test_summarize_artifact(self):
        store = ArtifactStore(Path(tempfile.mkdtemp()))
        aid = store.save_artifact("test", "short content")
        summary = store.summarize_artifact(aid)
        assert "short content" in summary

    def test_summarize_large_artifact(self):
        store = ArtifactStore(Path(tempfile.mkdtemp()))
        large = "x" * 5000
        aid = store.save_artifact("diff", large)
        summary = store.summarize_artifact(aid)
        assert len(summary) <= 600  # truncated

    def test_list_artifacts(self):
        store = ArtifactStore(Path(tempfile.mkdtemp()))
        store.save_artifact("test_output", "output 1")
        store.save_artifact("diff", "diff content")
        artifacts = store.list_artifacts()
        assert len(artifacts) == 2

    def test_get_stats(self):
        store = ArtifactStore(Path(tempfile.mkdtemp()))
        store.save_artifact("test_output", "x" * 100)
        store.save_artifact("diff", "y" * 200)
        stats = store.get_stats()
        assert stats["total_artifacts"] == 2
        assert stats["total_size"] >= 300


class TestContextEngine:
    def test_basic_context(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        engine.set_user_goal("Fix bug")
        engine.set_plan("Step 1: Read, Step 2: Edit")
        ctx = engine.build_prompt_context()
        assert "Fix bug" in ctx
        assert "Step 1" in ctx

    def test_add_observation_small(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        engine.add_observation("small observation")
        ctx = engine.build_prompt_context()
        assert "small observation" in ctx

    def test_add_observation_large(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        large = "x" * 2500  # > 2000 threshold
        engine.add_observation(large)
        ctx = engine.build_prompt_context()
        assert "[Artifact:" in ctx

    def test_add_file_summary_large(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        large = "x" * 2500
        engine.add_file_summary("test.py", large)
        ctx = engine.build_prompt_context()
        assert "[Artifact:" in ctx

    def test_add_test_summary_large(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        large = "x" * 3500
        engine.add_test_summary(large)
        ctx = engine.build_prompt_context()
        assert "[Artifact:" in ctx

    def test_add_diff_summary_large(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        large = "x" * 3500
        engine.add_diff_summary(large)
        ctx = engine.build_prompt_context()
        assert "[Artifact:" in ctx

    def test_add_llm_response_parse_error(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        engine.add_llm_response("raw response", parse_error=True)
        ctx = engine.build_prompt_context()
        assert "[Artifact:" in ctx

    def test_get_context_snapshot(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        engine.add_observation("obs")
        snapshot = engine.get_context_snapshot()
        assert "observations_count" in snapshot
        assert "artifacts_count" in snapshot
        assert snapshot["observations_count"] == 1

    def test_should_compact(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        assert not engine.should_compact()
        for i in range(25):
            engine.add_observation(f"obs {i}")
        assert engine.should_compact()

    def test_compact_preserves_plan(self):
        engine = ContextEngine(Path(tempfile.mkdtemp()))
        engine.set_plan("Important plan")
        for i in range(25):
            engine.add_observation(f"obs {i}")
        engine.compact()
        ctx = engine.build_prompt_context()
        assert "Important plan" in ctx  # plan preserved


class TestCompactor:
    def test_compact_messages(self):
        msgs = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "msg1"},
            {"role": "assistant", "content": "msg2"},
            {"role": "user", "content": "msg3"},
            {"role": "assistant", "content": "msg4"},
            {"role": "user", "content": "msg5"},
            {"role": "assistant", "content": "msg6"},
        ]
        result = Compactor.compact_messages(msgs)
        assert len(result) <= 8  # compacted

    def test_compact_messages_small(self):
        msgs = [{"role": "user", "content": "hi"}]
        result = Compactor.compact_messages(msgs)
        assert len(result) == 1

    def test_compact_tool_outputs(self):
        outputs = [f"output_{i}" for i in range(10)]
        result = Compactor.compact_tool_outputs(outputs, max_outputs=5)
        assert len(result) <= 6

    def test_compact_test_logs(self):
        log = "\n".join([f"line_{i}" for i in range(200)])
        result = Compactor.compact_test_logs(log, max_lines=100)
        assert "compacted" in result.lower()

    def test_compact_file_content(self):
        content = "x" * 5000
        result = Compactor.compact_file_content(content, max_chars=2000)
        assert "compacted" in result.lower()
        assert len(result) < 5000


class TestContextPolicy:
    def test_default_thresholds(self):
        policy = ContextPolicy()
        assert policy.file_content_threshold == 2000
        assert policy.test_output_threshold == 3000
        assert policy.diff_threshold == 3000

    def test_custom_thresholds(self):
        policy = ContextPolicy(file_content_threshold=1000)
        assert policy.file_content_threshold == 1000
