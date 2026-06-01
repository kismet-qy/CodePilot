"""
Repo Scanner - automatically detects project metadata.

Scans a repository to determine:
  - Tech stack (Python/Node/Rust/etc.)
  - Test command (pytest/npm test/cargo test/etc.)
  - Important files (entry points, config files)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def scan_repo(repo_path: Path) -> dict[str, Any]:
    """
    Scan a repository and return metadata.

    Returns dict with keys:
      - tech_stack: list of detected technologies
      - test_command: inferred test command
      - important_files: list of key files found
      - package_files: list of package/config files
    """
    repo = Path(repo_path).resolve()
    result: dict[str, Any] = {
        "tech_stack": [],
        "test_command": None,
        "important_files": [],
        "package_files": [],
    }

    # Check for Python
    if (repo / "setup.py").exists() or (repo / "pyproject.toml").exists():
        result["tech_stack"].append("python")
        result["package_files"].append("pyproject.toml" if (repo / "pyproject.toml").exists() else "setup.py")
        result["test_command"] = "pytest"

        # Check for pytest config
        for cfg in ["pytest.ini", "tox.ini", "setup.cfg"]:
            if (repo / cfg).exists():
                result["important_files"].append(cfg)

        # Check for test directory
        if (repo / "tests").is_dir() or (repo / "test").is_dir():
            result["important_files"].append("tests/" if (repo / "tests").is_dir() else "test/")

    # Check for Node.js
    if (repo / "package.json").exists():
        result["tech_stack"].append("nodejs")
        result["package_files"].append("package.json")
        if not result["test_command"]:
            result["test_command"] = "npm test"

    # Check for Rust
    if (repo / "Cargo.toml").exists():
        result["tech_stack"].append("rust")
        result["package_files"].append("Cargo.toml")
        if not result["test_command"]:
            result["test_command"] = "cargo test"

    # Find source files (exclude venv/dependency dirs)
    from .search_tools import _is_excluded_path
    py_files = [f for f in repo.glob("**/*.py") if not _is_excluded_path(f)]
    if py_files:
        # Look for main entry points
        for f in py_files:
            rel = str(f.relative_to(repo))
            if "main" in f.stem.lower() or "app" in f.stem.lower() or "cli" in f.stem.lower():
                result["important_files"].append(rel)

        # Find test files
        test_files = [f for f in py_files if "test" in f.stem.lower()]
        for f in test_files[:5]:
            rel = str(f.relative_to(repo))
            if rel not in result["important_files"]:
                result["important_files"].append(rel)

    # Check for requirements
    if (repo / "requirements.txt").exists():
        result["package_files"].append("requirements.txt")

    # Check for Makefile
    if (repo / "Makefile").exists():
        result["important_files"].append("Makefile")

    # Check for README
    for readme in ["README.md", "README.rst", "README.txt"]:
        if (repo / readme).exists():
            result["important_files"].append(readme)
            break

    return result
