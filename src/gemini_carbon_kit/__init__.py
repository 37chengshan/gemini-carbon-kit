"""gemini-carbon-kit: Orchestrate Gemini desktop app & cloud subagents as local coding workers."""

__version__ = "0.2.0"

from .config import KitConfig, load_config
from .state import (
    TaskStore,
    approval_ok,
    build_task_footer,
    evaluate_task,
)
from .ui_driver import resolve_ui_backend, ui_file_lock
from .ui_windows import (
    WindowsMCPClient,
    WindowsMCPError,
    WindowsMCPToolMap,
    WindowsUISnapshot,
    parse_windows_snapshot,
    validate_dual_mcp_config,
)

__all__ = [
    "__version__",
    "KitConfig",
    "TaskStore",
    "WindowsMCPClient",
    "WindowsMCPError",
    "WindowsMCPToolMap",
    "WindowsUISnapshot",
    "approval_ok",
    "build_task_footer",
    "evaluate_task",
    "load_config",
    "parse_windows_snapshot",
    "resolve_ui_backend",
    "ui_file_lock",
    "validate_dual_mcp_config",
]
