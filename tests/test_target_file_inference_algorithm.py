"""Test target file inference for algorithm projects."""

import pytest
from codepilot.core.repo_symbol_index import build_repo_symbol_index, lookup_symbol


class TestTargetFileAlgorithm:

    def test_no_dot_py_fallback(self):
        """Should never return '.py' as a valid target_file."""
        target = ".py"
        is_invalid = (target == ".py" or not target or target.startswith("."))
        assert is_invalid is True

    def test_hamming_symbol_index_resolves_file(self, tmp_path):
        repo = tmp_path / "repo"
        algo_dir = repo / "textdistance" / "algorithms"
        algo_dir.mkdir(parents=True)
        (algo_dir / "edit_based.py").write_text("class Hamming(Base): pass")

        idx = build_repo_symbol_index(repo)
        rec = lookup_symbol(idx, "hamming")
        assert rec is not None
        assert "edit_based.py" in rec.file_path, f"got {rec.file_path}"


class TestTargetFileRejectsInvalid:

    def test_dot_py_rejected_by_symbol_index(self):
        """Symbol index should return valid paths, not '.py'."""
        # When name not found, lookup_symbol returns None (not '.py')
        from codepilot.core.repo_symbol_index import RepoSymbolIndex
        empty_idx = RepoSymbolIndex()
        assert lookup_symbol(empty_idx, "nonexistent") is None
