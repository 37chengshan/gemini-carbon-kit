"""Task state machine, queue storage, prompt contract builder, and command approval guard."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path, PureWindowsPath
from typing import Any

from .config import KitConfig, UILabels


DENY_COMMAND_RE = re.compile(
    r"git\s+(push|commit|reset\s+--hard|clean|rebase|checkout\s+-f)|"
    r"\bsudo\b|\bssh\b|\bscp\b|\bosascript\b|\blaunchctl\b|\bsecurity\s|"
    r"\bpublish\b|\bgradlew?\b|curl\b.*-X\s*(POST|PUT|DELETE|PATCH)|"
    r"rm\s+-[a-z]*r[a-z]*\s+(/|~|\$HOME)(\s|$)|"
    r">\s*/(etc|usr|System)|\bkill(all)?\b|\bchmod\s+-R\b|\bchown\b|"
    r"\b(Format-Volume|Stop-Computer|Restart-Computer|Invoke-Expression|iex)\b|"
    r"\breg(?:\.exe)?\s+(delete|add|import)\b|"
    r"-(?:enc|encodedcommand)\b",
    re.IGNORECASE,
)

REPORT_STATUS_RE = re.compile(r"STATUS:\s*(DONE|FAILED)")

WINDOWS_ABS_PATH_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]:[\\/][^\s'\"`;|<>]+)")


class TaskStore:
    """File-backed task and queue persistence under config.state_dir."""

    def __init__(self, config: KitConfig) -> None:
        self.config = config
        self.config.ensure_dirs()

    def task_record_path(self, task_id: str) -> Path:
        return self.config.state_dir / f"{task_id}.json"

    def load(self, task_id: str) -> dict[str, Any] | None:
        path = self.task_record_path(task_id)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def save(self, task: dict[str, Any]) -> None:
        self.config.ensure_dirs()
        path = self.task_record_path(task["id"])
        path.write_text(json.dumps(task, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def all_tasks(self) -> list[dict[str, Any]]:
        if not self.config.state_dir.exists():
            return []
        out: list[dict[str, Any]] = []
        for path in sorted(self.config.state_dir.glob("*.json")):
            if path.name == "gemwatch-sent.json":
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "id" in data and "folder" in data:
                    out.append(data)
            except Exception:
                continue
        return out

    def report_file(self, task: dict[str, Any]) -> Path:
        if task.get("report_path"):
            return Path(task["report_path"])
        return self.config.resolve_tasks_dir(task["folder"]) / f"{task['id']}.md"

    def status_file(self, task: dict[str, Any]) -> Path:
        if task.get("status_path"):
            return Path(task["status_path"])
        return self.report_file(task).with_suffix(".status.json")

    def enqueue(self, folder: str | Path, prompt: str, task_id: str | None = None) -> dict[str, Any]:
        resolved_folder = str(Path(folder).expanduser().resolve())
        if not Path(resolved_folder).is_dir():
            raise ValueError(f"no such folder: {resolved_folder}")
        tid = task_id or time.strftime("g%m%d-%H%M%S")
        qpath = self.config.queue_dir / f"{tid}.json"
        if self.load(tid) or qpath.exists():
            raise ValueError(f"task id {tid} already exists")
        job = {
            "id": tid,
            "folder": resolved_folder,
            "prompt": prompt,
            "queued": time.time(),
        }
        qpath.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return job

    def queued_jobs(self) -> list[tuple[Path, dict[str, Any]]]:
        self.config.ensure_dirs()
        jobs: list[tuple[Path, dict[str, Any]]] = []
        for qpath in sorted(self.config.queue_dir.glob("*.json"), key=lambda p: p.stat().st_mtime):
            try:
                jobs.append((qpath, json.loads(qpath.read_text(encoding="utf-8"))))
            except Exception:
                continue
        return jobs

    def ack(self, task_ids: list[str]) -> list[str]:
        acked: list[str] = []
        now = time.time()
        for tid in task_ids:
            task = self.load(tid)
            if task is not None:
                task["acked"] = now
                self.save(task)
                acked.append(tid)
        return acked


def is_active_state(state: str) -> bool:
    return state in ("running", "unknown") or state.startswith("attention")


def evaluate_task(
    task: dict[str, Any],
    convs: dict[str, tuple[str | None, str | None]] | None = None,
    config: KitConfig | None = None,
) -> tuple[str, str | None, str | None]:
    """Evaluate a task's unified state from its .md report, .status.json, and optional UI sidebar map.

    Returns (state, file_status, ui_status):
      - state: 'done' | 'failed' | 'running' | 'ready-no-file' | 'attention:<ui>' | 'unknown'
      - file_status: 'DONE' | 'FAILED' | 'WRITING' | None
      - ui_status: raw sidebar status suffix or None
    """
    cfg = config or KitConfig()
    labels: UILabels = cfg.ui_labels
    store = TaskStore(cfg)
    rfile = store.report_file(task)
    sfile = store.status_file(task)

    file_status: str | None = None
    if rfile.exists():
        matches = REPORT_STATUS_RE.findall(rfile.read_text(encoding="utf-8", errors="replace"))
        file_status = matches[-1] if matches else "WRITING"

    if file_status is None and sfile.exists():
        try:
            payload = json.loads(sfile.read_text(encoding="utf-8", errors="replace"))
            raw_state = str(payload.get("state") or "").lower()
            file_status = {"done": "DONE", "failed": "FAILED"}.get(raw_state, "WRITING")
            if file_status == "WRITING" and payload.get("step"):
                task["step"] = payload.get("step")
        except Exception:
            file_status = "WRITING"

    ui_status: str | None = None
    if convs is not None:
        ui_status = convs.get(task.get("conv") or "", (None, None))[1]

    if file_status in ("DONE", "FAILED"):
        state = file_status.lower()
    elif ui_status in labels.status_ready:
        state = "ready-no-file"
    elif ui_status in labels.status_running or file_status == "WRITING":
        state = "running"
    elif ui_status:
        state = f"attention:{ui_status}"
    else:
        state = "unknown"

    return state, file_status, ui_status


def running_tasks(
    store: TaskStore,
    convs: dict[str, tuple[str | None, str | None]] | None,
) -> list[dict[str, Any]]:
    return [
        t
        for t in store.all_tasks()
        if not t.get("acked") and is_active_state(evaluate_task(t, convs, store.config)[0])
    ]


def _normalize_win_lexical(raw_path: str) -> str:
    """Normalize a Windows path lexically (resolving '.' and '..') for cross-platform checks."""
    parts: list[str] = []
    win = PureWindowsPath(raw_path)
    drive = win.drive.upper()
    for seg in win.parts[1:] if drive else win.parts:
        if seg in ("", ".", "\\", "/"):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            continue
        parts.append(seg.lower())
    return drive.lower() + "/" + "/".join(parts)


def approval_ok(
    folder: str | Path,
    detail: str,
    extra_allowed_prefixes: tuple[str, ...] = ("/tmp/", "/private/tmp/"),
) -> tuple[bool, str]:
    """Verify a pending UI command approval stays inside the task folder and runs no dangerous verbs."""
    if DENY_COMMAND_RE.search(detail):
        return False, "denylisted command"

    for sub, verb in re.findall(r"\bgh\s+(\S+)(?:\s+(\S+))?", detail):
        if sub == "api":
            if re.search(r"(-X|--method)\s*(?!GET)\w+|\s(-f|-F|--field|--raw-field|--input)\s", detail):
                return False, "gh api write"
        elif sub == "search":
            continue
        elif not (
            sub in ("pr", "issue", "repo", "release", "run")
            and verb in ("view", "list", "diff", "checks", "status")
        ):
            return False, f"gh {sub} {verb} not read-only"

    home = str(Path.home())
    folder_str = str(folder)
    is_win_folder = bool(re.match(r"^[A-Za-z]:[\\/]", folder_str))
    resolved_folder = (
        _normalize_win_lexical(folder_str)
        if is_win_folder
        else str(Path(folder).expanduser().resolve()).rstrip("/")
    )
    scan = re.sub(r"\bPATH=\S+", "", detail)

    for raw_path in re.findall(r"(?:/Users/[^\s'\"]+|/home/[^\s'\"]+|~/[^\s'\"]+)", scan):
        full = raw_path.replace("~", home, 1)
        inside_folder = not is_win_folder and (
            full == resolved_folder or full.startswith(resolved_folder + "/")
        )
        inside_extra = any(full.startswith(prefix) for prefix in extra_allowed_prefixes)
        if not (inside_folder or inside_extra):
            return False, f"path outside task folder: {raw_path}"

    win_temp_prefixes = ("c:/windows/temp/",)
    for raw_win in WINDOWS_ABS_PATH_RE.findall(scan):
        # Ignore URL schemes accidentally matched if preceded by punctuation
        norm_win = _normalize_win_lexical(raw_win)
        inside_win_temp = any(
            norm_win == p.rstrip("/") or norm_win.startswith(p) for p in win_temp_prefixes
        ) or "/appdata/local/temp/" in norm_win or norm_win.endswith("/appdata/local/temp")
        if is_win_folder:
            inside_win_folder = (
                norm_win == resolved_folder or norm_win.startswith(resolved_folder + "/")
            )
        else:
            inside_win_folder = False
        if not (inside_win_folder or inside_win_temp):
            return False, f"path outside task folder: {raw_win}"

    return True, "ok"


def build_task_footer(
    task_id: str,
    report_path: str | Path,
    status_path: str | Path,
    dev_env_prefix: str = "",
    orchestrator_name: str = "the orchestrator",
    windows_workspace_mcp: str = "",
    workspace_folder: str | Path | None = None,
) -> str:
    """Build the automation footer appended to dispatched Gemini task prompts."""
    env_hint = (
        f"prefix shell commands with `{dev_env_prefix}` so PATH is configured; "
        if dev_env_prefix
        else ""
    )
    if windows_workspace_mcp:
        ws_note = (
            f"- Windows Dual-MCP Workspace (`{windows_workspace_mcp}`): Target workspace root is "
            f"`{workspace_folder or '.'}`. Use `{windows_workspace_mcp}` tools (`read_file`, "
            "`write_file`, `replace_in_file`, `patch_file`, `list_directory`, `search_files`, "
            "`run_command`, `read_status`, `write_status`) for all repository edits and local unit tests "
            "so CRLF/UTF-8/GBK encodings and `--root` sandbox boundaries stay intact.\n"
            f"- [Step 1 — Before Starting] Call `write_status` (or `write_file` on `{status_path}`) with "
            f'`task_id="{task_id}"`, `state="running"`, `step="initializing"`, and update `step` after '
            "each major milestone.\n"
            f"- [Final Step — Mandatory] Call `write_status` with `task_id=\"{task_id}\"`, "
            f'`state="done"` (or `"failed"`), and full `report_markdown` (saved to `{report_path}` '
            "ending with `STATUS: DONE` or `STATUS: FAILED`).\n"
        )
    else:
        ws_note = (
            "- Zero-Popup Rule: Use only built-in file and search tools (`view_file`, `write_to_file`, "
            "`replace_file_content`, `grep_search`, `google:search`, `google:browse`). When running local "
            f"commands via `run_command`, keep `RequiresNetworkAccess=false` ({env_hint}never run `curl` in "
            "terminal or invoke custom local MCPs unless required). Record any network-dependent follow-ups "
            f"(such as `git push` or installing new packages) under Remaining Items for {orchestrator_name}.\n"
            f"- [Step 1 — Before Starting] Use `write_to_file` to create `{status_path}` with JSON:\n"
            f'  `{{"id":"{task_id}","state":"running","step":"initializing","updated":"<ISO-8601>"}}`\n'
            "  Overwrite `step` after completing each major milestone.\n"
            f"- [Final Step — Mandatory] Write the full completion report via `write_to_file` to `{report_path}`: "
            "lead with conclusions, list modified files, verification steps, and remaining items; end the file "
            "with a standalone line `STATUS: DONE` or `STATUS: FAILED`.\n"
            f"- Immediately after writing the report, overwrite `{status_path}` with:\n"
            f'  `{{"id":"{task_id}","state":"done","report":"{report_path}"}}` (use `"failed"` on failure).\n'
        )
    return (
        "\n\n---\n"
        f"(Automation Contract — Task ID: `{task_id}`)\n"
        "- Work strictly inside the target project folder; do NOT run `git commit` or `git push`, "
        "and do NOT send external messages.\n"
        + ws_note
        + f"- End your chat reply with a standalone final line: `GEMINI_TASK_DONE {task_id}`\n"
    )
