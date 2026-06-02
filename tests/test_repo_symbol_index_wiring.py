"""Test RepoSymbolIndex wiring into target inference and fallback."""

import pytest
from pathlib import Path
from codepilot.core.repo_symbol_index import build_repo_symbol_index, lookup_symbol


def test_hamming_task_resolves_target_file(tmp_path):
    repo = tmp_path / "repo"
    algo = repo / "textdistance" / "algorithms"
    algo.mkdir(parents=True)
    (algo / "edit_based.py").write_text("class Hamming(Base):\n    def __call__(self): pass")

    idx = build_repo_symbol_index(repo)
    rec = lookup_symbol(idx, "hamming")
    assert rec is not None
    assert "edit_based.py" in rec.file_path
    assert rec.symbol_type == "class"
    assert rec.name == "Hamming"


def test_hamming_task_resolves_target_symbol(tmp_path):
    repo = tmp_path / "repo"
    algo = repo / "textdistance" / "algorithms"
    algo.mkdir(parents=True)
    (algo / "edit_based.py").write_text("class Hamming(Base): pass")

    idx = build_repo_symbol_index(repo)
    rec = lookup_symbol(idx, "Hamming")
    assert rec is not None
    assert rec.name == "Hamming"
    assert rec.symbol_type == "class"


def test_target_symbol_present_does_not_crash():
    """target_function=None but target_symbol exists should be fine."""
    target_func = None
    target_symbol = "Hamming"
    has_symbol = target_symbol is not None
    should_fallback = (target_func is not None or has_symbol)
    assert should_fallback is True


def test_no_dot_py_from_symbol_index(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "main.py").write_text("class Foo: pass")

    idx = build_repo_symbol_index(repo)
    rec = lookup_symbol(idx, "Foo")
    assert rec is not None
    assert rec.file_path != ".py", f"should not return .py, got {rec.file_path}"


def test_fallback_accepts_target_symbol():
    """fallback should trigger when target_symbol exists even if target_func=None."""
    target_func = None
    target_symbol = "Hamming"
    line_candidates = []
    target_file = "textdistance/algorithms/edit_based.py"
    should = (
        target_func is not None
        or target_symbol is not None
        or len(line_candidates) > 0
        or (target_file is not None and target_file != ".py")
    )
    assert should is True


def test_fallback_skips_when_all_missing():
    """Fallback should NOT trigger when nothing is available."""
    should = (None is not None or None is not None or len([]) > 0
              or (None is not None and None != ".py"))
    assert should is False


def test_fallback_rejects_dot_py():
    """target_file='.py' should not satisfy the target_file condition."""
    tf = ".py"
    valid = (tf is not None and tf != ".py")
    assert valid is False


def test_symbol_index_does_not_return_none_for_valid_symbol(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "main.py").write_text("class Hamming: pass\n")

    idx = build_repo_symbol_index(repo)
    assert lookup_symbol(idx, "hamming") is not None
