"""Cross-platform UI file lock and platform driver dispatcher (macOS Accessibility vs Windows-MCP)."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

from .config import KitConfig


@contextlib.contextmanager
def ui_file_lock(lock_path: str | Path) -> Iterator[None]:
    """Acquire an exclusive cross-platform file lock (fcntl on POSIX, msvcrt on Windows)."""
    target = Path(lock_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a+b") as fh:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            if target.stat().st_size == 0:
                fh.write(b"0")
                fh.flush()
                fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass


def resolve_ui_backend(config: KitConfig | None = None, platform_str: str | None = None) -> str:
    """Resolve the active desktop UI driver backend ('macos' or 'windows')."""
    explicit = ((config.ui_backend if config else "auto") or "auto").strip().lower()
    if explicit in ("macos", "darwin", "ax", "agent-desktop"):
        return "macos"
    if explicit in ("windows", "win32", "nt", "windows-mcp"):
        return "windows"
    if explicit != "auto":
        raise ValueError(
            f"Unsupported ui_backend '{explicit}'; choose from: auto, macos, windows"
        )
    plat = (platform_str or sys.platform).lower()
    if plat.startswith("win") or os.name == "nt":
        return "windows"
    return "macos"


def _driver_module(config: KitConfig):
    backend = resolve_ui_backend(config)
    if backend == "windows":
        from . import ui_windows

        return ui_windows
    from . import ui_macos

    return ui_macos


def snap(config: KitConfig, *extra: str, **kwargs: Any) -> Any:
    return _driver_module(config).snap(config, *extra, **kwargs)


def conversations(snapshot: Any) -> dict[str, tuple[str, str]]:
    if isinstance(snapshot, dict) and "children" in snapshot:
        from . import ui_macos

        return ui_macos.conversations(snapshot)
    from . import ui_windows

    if isinstance(snapshot, ui_windows.WindowsUISnapshot):
        return ui_windows.conversations(snapshot)
    from . import ui_macos

    return ui_macos.conversations(snapshot)


def start_task(
    config: KitConfig,
    folder: str,
    prompt: str,
    task_id: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    return _driver_module(config).start_task(config, folder, prompt, task_id=task_id, **kwargs)


def pump_queue(config: KitConfig, **kwargs: Any) -> list[str]:
    return _driver_module(config).pump_queue(config, **kwargs)


def handle_attention(config: KitConfig, task: dict[str, Any], **kwargs: Any) -> tuple[bool, str]:
    return _driver_module(config).handle_attention(config, task, **kwargs)


def nudge_task(
    config: KitConfig,
    task: dict[str, Any],
    custom_text: str | None = None,
    **kwargs: Any,
) -> bool:
    return _driver_module(config).nudge_task(config, task, custom_text=custom_text, **kwargs)


def watch_ui_approvals_loop(
    config: KitConfig,
    interval_sec: float | None = None,
    **kwargs: Any,
) -> None:
    _driver_module(config).watch_ui_approvals_loop(config, interval_sec=interval_sec, **kwargs)


def relaunch_app(config: KitConfig) -> bool:
    """Attempt to relaunch or refocus the desktop Gemini app on error recovery."""
    backend = resolve_ui_backend(config)
    if backend == "windows":
        from . import ui_windows

        try:
            with ui_windows.open_windows_mcp_client(config) as client:
                ui_windows.focus_or_launch_app(config, client=client)
            return True
        except Exception:
            return False
    if sys.platform == "darwin":
        res = subprocess.run(["open", "-a", config.app_name], capture_output=True)
        return res.returncode == 0
    return False
