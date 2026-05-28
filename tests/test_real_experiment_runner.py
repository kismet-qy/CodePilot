"""Tests for Real Experiment Runner v0.2.1."""
import json
import pytest
from pathlib import Path
import tempfile

from codepilot.eval.real_experiment import (
    run_real_experiment, _get_task_prompt, _build_real_experiment_report,
)

# Full result dict matching the new schema
def _r(task, strategy, **kw):
    defaults = {
        "task": task, "strategy": strategy, "model": "test-model",
        "success": True, "test_passed": True, "duration_ms": 1000,
        "llm_requests": 3, "edit_calls": 1, "write_calls": 0,
        "patch_calls": 1, "changed_files_count": 1, "diff_non_empty": True,
        "test_runs": 2, "final_status": "success", "failure_reason": "",
    }
    defaults.update(kw)
    return defaults

class TestRealExperiment:
    def test_get_task_prompt_known_task(self):
        prompt = _get_task_prompt("buggy_string_utils")
        assert "is_palindrome" in prompt.lower()
        assert "case" in prompt.lower()

    def test_report_includes_strategy_summary(self):
        results = [
            _r("t1", "react", duration_ms=1000, llm_requests=2),
            _r("t1", "react_skill", duration_ms=1500, llm_requests=3),
        ]
        report = _build_real_experiment_report(results, ["t1"], ["react", "react_skill"], "m")
        assert "Strategy Summary" in report
        assert "100.0%" in report or "1/1" in report.replace(" ", "")

    def test_report_includes_failures(self):
        results = [
            _r("t1", "react", success=False, test_passed=False, llm_requests=0,
               edit_calls=0, patch_calls=0, changed_files_count=0, diff_non_empty=False,
               final_status="failed", failure_reason="Test error: assertion failed"),
        ]
        report = _build_real_experiment_report(results, ["t1"], ["react"], "m")
        assert "Failures" in report
        assert "Test error" in report

    def test_report_includes_best_strategy(self):
        results = [
            _r("t1", "react", duration_ms=2000, llm_requests=2),
            _r("t1", "react_skill", duration_ms=1000, llm_requests=3),
        ]
        report = _build_real_experiment_report(results, ["t1"], ["react", "react_skill"], "m")
        assert "Best Strategy By Task" in report
        assert "react_skill" in report

    def test_report_has_all_metric_columns(self):
        results = [_r("t1", "react")]
        report = _build_real_experiment_report(results, ["t1"], ["react"], "m")
        assert "edit_calls" in report
        assert "write_calls" in report
        assert "patch_calls" in report
        assert "changed_files" in report
        assert "diff_non_empty" in report

    def test_get_task_prompt_unknown(self):
        prompt = _get_task_prompt("unknown")
        assert "Fix the bug" in prompt
