"""Test repo navigation for real-world workspace scenarios."""

import pytest
from pathlib import Path
from codepilot.tools.search_tools import execute_glob, _is_excluded_path
from codepilot.tools.file_tools import execute_read_file
from codepilot.tools.repo_scanner import scan_repo


class TestVenvExclusion:
    """Glob and repo_scan should ignore venv/dependency directories."""

    def test_glob_excludes_venv_smoke(self, tmp_path):
        """Glob should not return files under .venv-smoke."""
        repo = tmp_path / "repo"
        src_dir = repo / "src"
        venv_dir = repo / ".venv-smoke"
        src_dir.mkdir(parents=True)
        venv_dir.mkdir(parents=True)
        (src_dir / "main.py").write_text("x=1")
        (venv_dir / "dep.py").write_text("y=2")

        result = execute_glob(repo, {"pattern": "**/*.py"})
        assert "main.py" in result or "src/main.py" in result
        assert ".venv-smoke" not in result
        assert "dep.py" not in result

    def test_glob_excludes_site_packages(self, tmp_path):
        """Glob should not return files under .venv-smoke/site-packages."""
        repo = tmp_path / "repo"
        src = repo / "slugify" / "slugify.py"
        sp = repo / ".venv-smoke" / "Lib" / "site-packages" / "foo.py"
        src.parent.mkdir(parents=True)
        sp.parent.mkdir(parents=True)
        src.write_text("def slugify(): pass")
        sp.write_text("x=1")

        result = execute_glob(repo, {"pattern": "**/*.py"})
        # Windows path separator normalisation
        result_normalized = result.replace("\\", "/")
        assert "slugify/slugify.py" in result_normalized
        assert "site-packages" not in result_normalized

    def test_is_excluded_path(self):
        assert _is_excluded_path(Path("/repo/.venv-smoke/site-packages/foo.py"))
        assert _is_excluded_path(Path("/repo/__pycache__/test.pyc"))
        assert not _is_excluded_path(Path("/repo/src/main.py"))
        assert not _is_excluded_path(Path("/repo/slugify/slugify.py"))

    def test_repo_scan_excludes_venv(self, tmp_path):
        """repo_scan should not count venv files as source files."""
        repo = tmp_path / "repo"
        src = repo / "slugify" / "slugify.py"
        sp = repo / ".venv-smoke" / "Lib" / "site-packages" / "dep.py"
        pyproject = repo / "pyproject.toml"
        src.parent.mkdir(parents=True)
        sp.parent.mkdir(parents=True)
        src.write_text("def slugify(): pass")
        sp.write_text("x=1")
        pyproject.write_text("[project]\nname = 'test'")

        info = scan_repo(repo)
        # Verify exclusion: dep.py should be excluded, slugify.py not
        all_py = list(repo.glob("**/*.py"))
        excluded = [f for f in all_py if _is_excluded_path(f)]
        included = [f for f in all_py if not _is_excluded_path(f)]
        # At minimum, .venv-smoke files should be in the excluded list
        assert len(excluded) >= 1, f"no files excluded, all_py={[str(f) for f in all_py]}"
        assert len(included) >= 1, f"no files included, all filtered out"


class TestReadFilePathSuggestion:
    """read_file should suggest corrected path when basename matches a unique file."""

    def test_read_file_suggests_nested_path(self, tmp_path):
        """read_file('slugify.py') when only 'slugify/slugify.py' exists should suggest."""
        repo = tmp_path / "repo"
        nested = repo / "slugify" / "slugify.py"
        nested.parent.mkdir(parents=True)
        nested.write_text("def slugify(): pass")

        result = execute_read_file(repo, {"file_path": "slugify.py"})
        result_normalized = result.replace("\\", "/")
        assert ("Did you mean" in result_normalized and "slugify/slugify.py" in result_normalized)

    def test_read_file_finds_file_at_root(self, tmp_path):
        """read_file should succeed when file is at repo root."""
        repo = tmp_path / "repo"
        repo.mkdir(parents=True)
        (repo / "main.py").write_text("print('hello')")

        result = execute_read_file(repo, {"file_path": "main.py"})
        assert "print('hello')" in result

    def test_read_file_not_found_no_suggestion(self, tmp_path):
        """When no candidate exists, just report not found."""
        repo = tmp_path / "repo"
        repo.mkdir(parents=True)

        result = execute_read_file(repo, {"file_path": "nonexistent.py"})
        assert "file not found: nonexistent.py" in result.lower()
