"""gemini-carbon-kit: Orchestrate Gemini desktop app & cloud subagents as local coding workers."""

__version__ = "0.1.0"

from .config import KitConfig, load_config
from .state import (
    TaskStore,
    approval_ok,
    build_task_footer,
    evaluate_task,
)

__all__ = [
    "__version__",
    "KitConfig",
    "TaskStore",
    "approval_ok",
    "build_task_footer",
    "evaluate_task",
    "load_config",
]
