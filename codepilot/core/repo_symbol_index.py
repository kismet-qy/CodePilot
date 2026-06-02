"""Repo Symbol Index — per-file AST index for symbol→file/line lookup. v0.2.5"""

from __future__ import annotations
import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_EXCLUDED_DIRS = {".git", ".venv", ".venv-smoke", "venv", "env",
                  "__pycache__", ".pytest_cache", "site-packages",
                  "dist", "build", ".tox", ".eggs"}


@dataclass
class SymbolRecord:
    name: str
    symbol_type: str  # "function" / "class" / "method"
    file_path: str
    start_line: int
    end_line: int = 0
    parent_class: str | None = None
    source_preview: str = ""
    qualified_name: str = ""


@dataclass
class RepoSymbolIndex:
    symbols: list[SymbolRecord] = field(default_factory=list)
    by_name: dict[str, list[SymbolRecord]] = field(default_factory=dict)
    by_file: dict[str, list[SymbolRecord]] = field(default_factory=dict)
    warnings_count: int = 0


def _is_excluded(p: Path) -> bool:
    return any(part in _EXCLUDED_DIRS for part in p.parts)


def build_repo_symbol_index(repo_root: Path) -> RepoSymbolIndex:
    idx = RepoSymbolIndex()
    py_files_scanned = 0
    repo = repo_root.resolve()

    for py_file in sorted(repo.glob("**/*.py")):
        if _is_excluded(py_file):
            continue
        py_files_scanned += 1
        rel = str(py_file.relative_to(repo))
        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (SyntaxError, UnicodeDecodeError, Exception):
            idx.warnings_count += 1
            continue

        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.FunctionDef):
                rec = SymbolRecord(
                    name=node.name, symbol_type="function",
                    file_path=rel, start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    source_preview=ast.get_source_segment(source, node) or "",
                    qualified_name=node.name,
                )
                idx.symbols.append(rec)
                idx.by_name.setdefault(node.name.lower(), []).append(rec)
                idx.by_file.setdefault(rel, []).append(rec)

            elif isinstance(node, ast.ClassDef):
                rec = SymbolRecord(
                    name=node.name, symbol_type="class",
                    file_path=rel, start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    source_preview=ast.get_source_segment(source, node) or "",
                    qualified_name=node.name,
                )
                idx.symbols.append(rec)
                idx.by_name.setdefault(node.name.lower(), []).append(rec)
                idx.by_file.setdefault(rel, []).append(rec)

                # Class methods
                for body_node in node.body:
                    if isinstance(body_node, ast.FunctionDef):
                        mrec = SymbolRecord(
                            name=body_node.name, symbol_type="method",
                            file_path=rel, start_line=body_node.lineno,
                            end_line=body_node.end_lineno or body_node.lineno,
                            parent_class=node.name,
                            source_preview=ast.get_source_segment(source, body_node) or "",
                            qualified_name=f"{node.name}.{body_node.name}",
                        )
                        idx.symbols.append(mrec)
                        idx.by_name.setdefault(body_node.name.lower(), []).append(mrec)

    return idx


def lookup_symbol(idx: RepoSymbolIndex, name: str) -> SymbolRecord | None:
    """Look up a symbol by name, preferring source (non-test) files."""
    records = idx.by_name.get(name.lower(), [])
    if not records:
        return None
    # Prefer non-test, non-example source files
    source_recs = [r for r in records
                   if "test" not in r.file_path.lower()
                   and "example" not in r.file_path.lower()
                   and "__init__" not in r.file_path]
    if source_recs:
        return source_recs[0]
    return records[0]


def lookup_symbol_line_range(idx: RepoSymbolIndex, name: str) -> tuple[str, int, int] | None:
    """Get (file_path, start_line, end_line) for a symbol."""
    rec = lookup_symbol(idx, name)
    if rec:
        return (rec.file_path, rec.start_line, rec.end_line)
    return None
