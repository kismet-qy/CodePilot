"""Tests for eval workspace isolation."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from codepilot.eval.workspace import prepare_eval_workspace


def test_prepare_workspace_copies_repo() -> None:
    examples_root = Path(__file__).resolve().parent.parent / "examples"
    source = examples_root / "buggy_calculator"

    with tempfile.TemporaryDirectory() as tmp:
        runs_dir = Path(tmp) / "runs"
        workspace = prepare_eval_workspace("test_task", source, runs_dir)

        assert workspace.exists()
        assert (workspace / "calculator.py").exists()
        assert (workspace / "test_calculator.py").exists()


def test_workspace_modification_does_not_affect_examples() -> None:
    examples_root = Path(__file__).resolve().parent.parent / "examples"
    source = examples_root / "buggy_calculator"

    # Read original content
    original_content = (source / "calculator.py").read_text()

    with tempfile.TemporaryDirectory() as tmp:
        runs_dir = Path(tmp) / "runs"
        workspace = prepare_eval_workspace("test_task", source, runs_dir)

        # Modify the workspace copy
        (workspace / "calculator.py").write_text("modified content")

        # Original example must be unchanged
        current_content = (source / "calculator.py").read_text()
        assert current_content == original_content


def test_prepare_workspace_cleans_old_workspace() -> None:
    examples_root = Path(__file__).resolve().parent.parent / "examples"
    source = examples_root / "buggy_calculator"

    with tempfile.TemporaryDirectory() as tmp:
        runs_dir = Path(tmp) / "runs"
        ws1 = prepare_eval_workspace("test_task", source, runs_dir)
        (ws1 / "extra_file.txt").write_text("stale data")
        assert (ws1 / "extra_file.txt").exists()

        # Prepare again — should remove old workspace
        ws2 = prepare_eval_workspace("test_task", source, runs_dir)
        assert not (ws2 / "extra_file.txt").exists()
