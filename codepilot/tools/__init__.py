"""
Tools layer: file_tools, edit_tools, search_tools, shell_tools, git_tools, and repo_scanner.

These tools are used by the CodePilot Runtime to interact with the filesystem,
search code, execute commands, and track changes.
"""

from .file_tools import get_schemas as _file_schemas
from .edit_tools import get_schemas as _edit_schemas
from .search_tools import get_schemas as _search_schemas
from .shell_tools import get_schemas as _shell_schemas


def get_all_tools() -> list[dict]:
    """Get the full tool list for LLM function calling."""
    tools: list[dict] = []
    tools.extend(_file_schemas())
    tools.extend(_edit_schemas())
    tools.extend(_search_schemas())
    tools.extend(_shell_schemas())
    return tools
