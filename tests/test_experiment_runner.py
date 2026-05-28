"""Tests for Experiment Runner."""
import pytest
from pathlib import Path
import tempfile
import json

from codepilot.eval.experiment_runner import (
    run_experiment, build_strategy_table, build_experiment_report,
)
from codepilot.core.models import BenchmarkTask


class TestExperimentRunner:
    def test_run_experiment_mock(self):
        """Test experiment runner in mock mode with a small benchmark."""
        import tempfile

        # Create minimal benchmark
        bench_file = Path(tempfile.mkdtemp()) / "tasks.json"
        bench_file.write_text(json.dumps([
            {"id": "test_task", "repo": "./examples/buggy_string_utils",
             "task": "Fix is_palindrome", "test": "pytest", "level": 1, "category": "bugfix",
             "expected_success": True}
        ]))

        result = run_experiment(
            benchmark_file=bench_file,
            strategies=["naive", "react"],
            mock_llm=True,
        )

        assert "strategy_results" in result
        assert "strategy_table" in result
        assert len(result["strategy_table"]) == 2  # 2 strategies

    def test_build_strategy_table(self):
        strategy_results = {
            "naive": [{"test_passed": True, "duration_ms": 100, "system_steps": 5,
                       "edit_calls": 1, "test_runs": 1}],
            "react": [{"test_passed": True, "duration_ms": 150, "system_steps": 8,
                       "edit_calls": 1, "test_runs": 2}],
        }
        table = build_strategy_table(strategy_results, ["naive", "react"])
        assert len(table) == 2
        assert table[0]["strategy"] == "naive"
        assert table[0]["success_rate"] == 1.0

    def test_build_strategy_table_failures(self):
        strategy_results = {
            "naive": [
                {"test_passed": True, "duration_ms": 100, "system_steps": 5, "edit_calls": 1, "test_runs": 1},
                {"test_passed": False, "duration_ms": 50, "system_steps": 3, "edit_calls": 0, "test_runs": 1},
            ],
        }
        table = build_strategy_table(strategy_results, ["naive"])
        assert table[0]["success_rate"] == 0.5

    def test_build_experiment_report(self):
        strategies = ["naive", "react"]
        strategy_table = [
            {"strategy": "naive", "tasks": 7, "success_rate": 1.0, "test_pass_rate": 1.0,
             "avg_duration_ms": 10, "avg_system_steps": 5, "avg_edit_calls": 1, "avg_test_runs": 1},
            {"strategy": "react", "tasks": 7, "success_rate": 1.0, "test_pass_rate": 1.0,
             "avg_duration_ms": 15, "avg_system_steps": 8, "avg_edit_calls": 1, "avg_test_runs": 2},
        ]
        per_task = [
            {"task_id": "task_1", "level": 1, "naive": "PASS", "react": "PASS"},
        ]
        tasks = [BenchmarkTask(id="task_1", level=1, repo="./repo", task="Fix", test="pytest")]

        report = build_experiment_report(strategies, strategy_table, per_task, tasks)
        assert "CodePilot Experiment Report" in report
        assert "naive" in report
        assert "react" in report
        assert "Per-Task Results" in report
