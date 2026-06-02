"""Test RepoSymbolIndex for multi-file repo symbol localization."""

import pytest
from pathlib import Path
from codepilot.core.repo_symbol_index import (
    build_repo_symbol_index, lookup_symbol, RepoSymbolIndex, SymbolRecord,
)


EDIT_BASED_SRC = """
class Hamming(Base):
    def __call__(self, *sequences):
        return sum(not self.test_func(*es) for es in zip(*sequences))

class Levenshtein(Base):
    def __init__(self, qval=1):
        self.qval = qval
"""


def test_index_class_hamming(tmp_path):
    repo = tmp_path / "repo"
    algo = repo / "textdistance" / "algorithms"
    algo.mkdir(parents=True)
    (algo / "edit_based.py").write_text(EDIT_BASED_SRC)
    (repo / "test.py").write_text("from textdistance import Hamming")

    idx = build_repo_symbol_index(repo)
    rec = lookup_symbol(idx, "Hamming")
    assert rec is not None
    assert rec.name == "Hamming"
    assert rec.symbol_type == "class"
    assert "edit_based.py" in rec.file_path


def test_index_levenshtein(tmp_path):
    repo = tmp_path / "repo"
    algo = repo / "textdistance" / "algorithms"
    algo.mkdir(parents=True)
    (algo / "edit_based.py").write_text(EDIT_BASED_SRC)

    idx = build_repo_symbol_index(repo)
    rec = lookup_symbol(idx, "Levenshtein")
    assert rec is not None
    assert rec.symbol_type == "class"


def test_ignores_venv(tmp_path):
    repo = tmp_path / "repo"
    src = repo / "mylib.py"
    sp = repo / ".venv-smoke" / "Lib" / "site-packages" / "third.py"
    src.parent.mkdir(parents=True)
    sp.parent.mkdir(parents=True)
    src.write_text("def my_func(): pass")
    sp.write_text("def third_party(): pass")

    idx = build_repo_symbol_index(repo)
    names = {s.name for s in idx.symbols}
    assert "my_func" in names
    assert "third_party" not in names


def test_case_insensitive_lookup(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "main.py").write_text("class Hamming: pass")

    idx = build_repo_symbol_index(repo)
    assert lookup_symbol(idx, "hamming") is not None
    assert lookup_symbol(idx, "HAMMING") is not None


def test_prefers_source_over_test(tmp_path):
    repo = tmp_path / "repo"
    src = repo / "textdistance" / "algorithms"
    tests_dir = repo / "tests"
    src.mkdir(parents=True)
    tests_dir.mkdir(parents=True)
    (src / "edit_based.py").write_text("class Hamming:\n    def __call__(self): pass")
    (tests_dir / "test_hamming.py").write_text("from textdistance import Hamming")

    idx = build_repo_symbol_index(repo)
    rec = lookup_symbol(idx, "hamming")
    assert rec is not None
    assert "test" not in rec.file_path.lower()


def test_parse_failure_does_not_crash(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "good.py").write_text("def foo(): pass")
    (repo / "bad.py").write_text("def broken(:")

    idx = build_repo_symbol_index(repo)
    assert idx.warnings_count >= 1
    assert lookup_symbol(idx, "foo") is not None
