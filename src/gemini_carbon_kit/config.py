"""Configuration loader for gemini-carbon-kit (no hardcoded personal paths or secrets)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class UILabels:
    """Bilingual (Chinese + English) macOS Accessibility labels for the Gemini desktop app."""

    new_chat: tuple[str, ...] = ("发起新对话", "New chat", "Start new chat")
    folder_button: tuple[str, ...] = ("文件夹", "Folder", "Folders")
    remove_folder: tuple[str, ...] = ("移除", "Remove")
    add_folder_prefix: tuple[str, ...] = ("添加新文件夹", "Add new folder", "Add folder")
    open_panel_title: tuple[str, ...] = ("打开", "Open")
    select_folder_button: tuple[str, ...] = ("选择文件夹", "Select Folder", "Open")
    allow_button: tuple[str, ...] = ("允许", "Allow")
    search_folder_placeholder: tuple[str, ...] = ("搜索文件夹", "Search folders")
    submit_label: str = "submit"
    status_running: tuple[str, ...] = ("进行中", "In progress", "Running")
    status_ready: tuple[str, ...] = ("准备就绪", "Ready")
    approval_prompt_prefixes: tuple[str, ...] = ("要运行", "Run command", "Allow ")


@dataclass
class KitConfig:
    """Runtime configuration for gemtask, gemwatch, and gemdrive."""

    app_name: str = "Gemini"
    model_prefix: str = "Carbon"
    max_running: int = 4
    state_dir: Path = field(default_factory=lambda: Path.home() / ".local" / "state" / "gemtask")
    tasks_subdir: str = ".gemini-tasks"
    tasks_dir_override: Path | None = None
    webhook_file: Path = field(default_factory=lambda: Path.home() / ".config" / "gemwatch" / "webhook")
    webhook_url_env: str = "GEMWATCH_WEBHOOK_URL"
    watch_interval_sec: float = 3.0
    ui_watch_interval_sec: float = 10.0
    full_check_interval_sec: int = 600
    idle_notify_interval_sec: int = 3600
    ready_no_file_grace_sec: int = 120
    dev_env_prefix: str = ""
    orchestrator_name: str = "the orchestrator"
    drive_root_folder: str = "gemini-dev"
    extra_path_dirs: list[str] = field(
        default_factory=lambda: [
            str(Path.home() / ".npm-global" / "bin"),
            "/opt/homebrew/bin",
            "/usr/local/bin",
            "/usr/bin",
            "/bin",
        ]
    )
    ui_labels: UILabels = field(default_factory=UILabels)

    def ensure_dirs(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.queue_dir.mkdir(parents=True, exist_ok=True)

    @property
    def queue_dir(self) -> Path:
        return self.state_dir / "queue"

    @property
    def sent_file(self) -> Path:
        return self.state_dir / "gemwatch-sent.json"

    @property
    def ui_lock_file(self) -> Path:
        return self.state_dir / "ui.lock"

    @property
    def approvals_log_file(self) -> Path:
        return self.state_dir / "approvals.log"

    def resolve_tasks_dir(self, task_folder: str | Path) -> Path:
        if self.tasks_dir_override is not None:
            return self.tasks_dir_override
        return Path(task_folder) / self.tasks_subdir

    def load_webhook_url(self) -> str:
        """Read webhook URL from environment or secret file without ever printing or logging it."""
        env_val = os.environ.get(self.webhook_url_env, "").strip()
        if env_val:
            return env_val
        if self.webhook_file.exists():
            return self.webhook_file.read_text(encoding="utf-8", errors="replace").strip()
        return ""

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize configuration with secrets redacted."""
        raw = asdict(self)
        raw["state_dir"] = str(self.state_dir)
        raw["tasks_dir_override"] = str(self.tasks_dir_override) if self.tasks_dir_override else None
        raw["webhook_file"] = str(self.webhook_file)
        raw["webhook_configured"] = bool(self.load_webhook_url())
        return raw


def default_config_path() -> Path:
    env_cfg = os.environ.get("GEMINI_CARBON_CONFIG", "").strip()
    if env_cfg:
        return Path(env_cfg).expanduser()
    return Path.home() / ".config" / "gemini-carbon-kit" / "config.json"


def _expand_path(value: str | Path | None) -> Path | None:
    if value is None or value == "":
        return None
    return Path(os.path.expandvars(str(value))).expanduser()


def load_config(config_path: str | Path | None = None) -> KitConfig:
    """Load configuration from JSON file and GEMTASK_* environment variables."""
    path = _expand_path(config_path) if config_path else default_config_path()
    data: dict[str, Any] = {}
    if path and path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))

    cfg = KitConfig()
    if "app_name" in data:
        cfg.app_name = str(data["app_name"])
    if "model_prefix" in data:
        cfg.model_prefix = str(data["model_prefix"])
    if "max_running" in data:
        cfg.max_running = int(data["max_running"])
    if "state_dir" in data and data["state_dir"]:
        cfg.state_dir = _expand_path(data["state_dir"]) or cfg.state_dir
    if "tasks_subdir" in data and data["tasks_subdir"]:
        cfg.tasks_subdir = str(data["tasks_subdir"])
    if "tasks_dir_override" in data and data["tasks_dir_override"]:
        cfg.tasks_dir_override = _expand_path(data["tasks_dir_override"])
    if "webhook_file" in data and data["webhook_file"]:
        cfg.webhook_file = _expand_path(data["webhook_file"]) or cfg.webhook_file
    if "watch_interval_sec" in data:
        cfg.watch_interval_sec = float(data["watch_interval_sec"])
    if "ui_watch_interval_sec" in data:
        cfg.ui_watch_interval_sec = float(data["ui_watch_interval_sec"])
    if "full_check_interval_sec" in data:
        cfg.full_check_interval_sec = int(data["full_check_interval_sec"])
    if "idle_notify_interval_sec" in data:
        cfg.idle_notify_interval_sec = int(data["idle_notify_interval_sec"])
    if "dev_env_prefix" in data:
        cfg.dev_env_prefix = str(data["dev_env_prefix"])
    if "orchestrator_name" in data:
        cfg.orchestrator_name = str(data["orchestrator_name"])
    if "drive_root_folder" in data:
        cfg.drive_root_folder = str(data["drive_root_folder"])
    if "extra_path_dirs" in data and isinstance(data["extra_path_dirs"], list):
        cfg.extra_path_dirs = [str(_expand_path(p) or p) for p in data["extra_path_dirs"]]

    # Environment variable overrides
    if os.environ.get("GEMTASK_APP_NAME"):
        cfg.app_name = os.environ["GEMTASK_APP_NAME"]
    if "GEMTASK_MODEL_PREFIX" in os.environ:
        cfg.model_prefix = os.environ["GEMTASK_MODEL_PREFIX"]
    if os.environ.get("GEMTASK_MAX_RUNNING"):
        cfg.max_running = int(os.environ["GEMTASK_MAX_RUNNING"])
    if os.environ.get("GEMTASK_STATE_DIR"):
        cfg.state_dir = _expand_path(os.environ["GEMTASK_STATE_DIR"]) or cfg.state_dir
    if os.environ.get("GEMTASK_TASKS_DIR"):
        cfg.tasks_dir_override = _expand_path(os.environ["GEMTASK_TASKS_DIR"])
    if os.environ.get("GEMTASK_WEBHOOK_FILE"):
        cfg.webhook_file = _expand_path(os.environ["GEMTASK_WEBHOOK_FILE"]) or cfg.webhook_file
    if os.environ.get("GEMTASK_WATCH_INTERVAL"):
        cfg.watch_interval_sec = float(os.environ["GEMTASK_WATCH_INTERVAL"])
    if os.environ.get("GEMTASK_DEV_ENV_PREFIX"):
        cfg.dev_env_prefix = os.environ["GEMTASK_DEV_ENV_PREFIX"]
    if os.environ.get("GEMTASK_DRIVE_ROOT"):
        cfg.drive_root_folder = os.environ["GEMTASK_DRIVE_ROOT"]

    return cfg


def apply_runtime_path(cfg: KitConfig) -> None:
    """Prepend configured tool directories to PATH for background automations."""
    existing = os.environ.get("PATH", "")
    parts = [p for p in cfg.extra_path_dirs if p] + ([existing] if existing else [])
    os.environ["PATH"] = os.pathsep.join(parts)
