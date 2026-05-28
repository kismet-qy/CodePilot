"""Tests for MOCK_FIXERS: verify all 7 fixers repair their bugs on temp copies."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from codepilot.core.task_runner import MOCK_FIXERS, _fix_calculator

EXAMPLES_ROOT = Path(__file__).resolve().parent.parent / "examples"


def _copy_repo(repo_name: str) -> Path:
    """Copy an example repo to a temp directory for testing."""
    src = EXAMPLES_ROOT / repo_name
    tmp = Path(tempfile.mkdtemp(prefix=f"test_{repo_name}_"))
    dst = tmp / repo_name
    shutil.copytree(str(src), str(dst))
    return dst


def _run_pytest(repo_path: Path) -> bool:
    """Run pytest in a repo directory, return True if all pass."""
    result = subprocess.run(
        ["python", "-m", "pytest"],
        cwd=str(repo_path),
        capture_output=True,
        text=True,
        timeout=60,
    )
    return result.returncode == 0


def test_fix_calculator() -> None:
    repo = _copy_repo("buggy_calculator")
    # Verify buggy baseline
    content = (repo / "calculator.py").read_text()
    assert "return a * b" in content
    # Apply fix
    fixes = MOCK_FIXERS["buggy_calculator"](repo, "fix divide")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "divide_multiply"
    # Verify fixed
    content = (repo / "calculator.py").read_text()
    assert "return a / b" in content
    # Verify tests pass
    assert _run_pytest(repo)


def test_fix_string_utils() -> None:
    repo = _copy_repo("buggy_string_utils")
    content = (repo / "string_utils.py").read_text()
    assert "return s == s[::-1]" in content
    assert ".lower()" not in content
    fixes = MOCK_FIXERS["buggy_string_utils"](repo, "fix palindrome")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "palindrome_case_insensitive"
    content = (repo / "string_utils.py").read_text()
    assert ".lower()" in content
    assert _run_pytest(repo)


def test_fix_pagination() -> None:
    repo = _copy_repo("buggy_pagination")
    content = (repo / "pagination.py").read_text()
    assert "return items[page:page + page_size]" in content
    fixes = MOCK_FIXERS["buggy_pagination"](repo, "fix pagination")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "pagination_offset"
    content = (repo / "pagination.py").read_text()
    assert "offset = (page - 1) * page_size" in content
    assert _run_pytest(repo)


def test_fix_async() -> None:
    repo = _copy_repo("buggy_async")
    content = (repo / "async_service.py").read_text()
    assert "return _fetch_user_name_from_db(user_id)" in content
    assert "return await" not in content
    fixes = MOCK_FIXERS["buggy_async"](repo, "fix async")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "async_await"
    content = (repo / "async_service.py").read_text()
    assert "return await _fetch_user_name_from_db(user_id)" in content
    assert _run_pytest(repo)


def test_fix_config() -> None:
    repo = _copy_repo("buggy_config")
    content = (repo / "config_loader.py").read_text()
    assert 'config.get("timeout")' in content
    assert 'config.get("timeout", 30)' not in content
    fixes = MOCK_FIXERS["buggy_config"](repo, "fix config")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "config_default_timeout"
    content = (repo / "config_loader.py").read_text()
    assert 'config.get("timeout", 30)' in content
    assert _run_pytest(repo)


def test_fix_json_parser() -> None:
    repo = _copy_repo("buggy_json_parser")
    content = (repo / "json_parser.py").read_text()
    assert 'data["name"]' in content
    assert 'data.get("name", "unknown")' not in content
    fixes = MOCK_FIXERS["buggy_json_parser"](repo, "fix json_parser")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "json_parser_default_name"
    content = (repo / "json_parser.py").read_text()
    assert 'data.get("name", "unknown")' in content
    assert _run_pytest(repo)


def test_fix_order_total() -> None:
    repo = _copy_repo("buggy_order_total")
    content = (repo / "order_total.py").read_text()
    assert "total += line_total" in content
    assert "discount = item.get" not in content
    fixes = MOCK_FIXERS["buggy_order_total"](repo, "fix order_total")
    assert len(fixes) == 1
    assert fixes[0]["fix_type"] == "order_total_discount"
    content = (repo / "order_total.py").read_text()
    assert "discount = item.get" in content
    assert _run_pytest(repo)


def test_unknown_repo_returns_empty() -> None:
    repo = _copy_repo("buggy_calculator")
    fixes = MOCK_FIXERS.get("unknown_repo", lambda p, t: [])(repo, "fix something")
    assert fixes == []
