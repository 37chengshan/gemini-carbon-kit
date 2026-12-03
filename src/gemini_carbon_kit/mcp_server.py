"""Minimal zero-dependency Local MCP Server (stdio JSON-RPC 2.0) for Windows & desktop Gemini.

Because the Windows edition of the Gemini desktop app does not natively expose macOS's
Connected Folders picker, this MCP server exposes a strictly root-jailed toolset:
  - read_file
  - write_file
  - replace_in_file
  - list_directory
  - search_files
  - run_command        (allowlisted executables only, shell=False, argument safety filter)
  - read_status        (read .gemini-tasks/<id>.status.json and optional .md tail)
  - write_status       (write .gemini-tasks/<id>.status.json and optional .md completion report)
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO


DEFAULT_ALLOWED_COMMANDS: tuple[str, ...] = (
    "python",
    "python3",
    "py",
    "pytest",
    "node",
    "npm",
    "npx",
    "pnpm",
    "git",
    "rg",
    "cargo",
    "go",
    "dotnet",
    "tsc",
)

DANGEROUS_GIT_SUBCOMMANDS: tuple[str, ...] = (
    "push",
    "commit",
    "reset",
    "clean",
    "rebase",
)

TASK_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


@dataclass
class MCPServerConfig:
    """Security and workspace settings for the local MCP server."""

    root_dir: Path
    tasks_subdir: str = ".gemini-tasks"
    allowed_commands: set[str] = field(default_factory=lambda: set(DEFAULT_ALLOWED_COMMANDS))
    allow_git_write: bool = False
    max_read_bytes: int = 512_000
    max_output_chars: int = 32_000
    default_timeout_sec: int = 30
    max_timeout_sec: int = 120
    blocked_globs: tuple[str, ...] = (".env", ".env.*", "*.pem", "*.key", "*credentials*")

    def __post_init__(self) -> None:
        self.root_dir = Path(self.root_dir).expanduser().resolve()
        if not self.root_dir.is_dir():
            raise ValueError(f"Workspace root does not exist or is not a directory: {self.root_dir}")
        self.allowed_commands = {self._normalize_cmd_name(c) for c in self.allowed_commands if c}

    @staticmethod
    def _normalize_cmd_name(cmd: str) -> str:
        base = os.path.basename(cmd.strip()).lower()
        for ext in (".exe", ".cmd", ".bat", ".ps1"):
            if base.endswith(ext):
                base = base[: -len(ext)]
                break
        return base


class WorkspaceSandboxError(PermissionError):
    """Raised when a tool call violates root confinement or command allowlist policy."""


class LocalMCPWorkspace:
    """Root-confined workspace operations backing MCP tool calls."""

    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config

    @property
    def root(self) -> Path:
        return self.config.root_dir

    def resolve_path(self, rel_or_abs: str = ".", allow_root: bool = False) -> Path:
        """Resolve a user-supplied path and guarantee it stays inside config.root_dir."""
        raw = (rel_or_abs or ".").strip()
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        resolved = candidate.resolve()

        # Compare normalized paths (handles Windows drive case differences cleanly)
        try:
            inside = resolved.is_relative_to(self.root)
        except ValueError:
            inside = False

        if not inside:
            raise WorkspaceSandboxError(f"Access denied: path '{rel_or_abs}' resolves outside workspace root")
        if resolved == self.root and not allow_root:
            raise WorkspaceSandboxError("Access denied: operation targets workspace root directory itself")

        if resolved != self.root:
            rel_posix = resolved.relative_to(self.root).as_posix()
            name = resolved.name
            for pat in self.config.blocked_globs:
                if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(rel_posix, pat):
                    raise WorkspaceSandboxError(f"Access denied: file matches blocked pattern '{pat}'")

        return resolved

    def _validate_task_id(self, task_id: str) -> str:
        tid = (task_id or "").strip()
        if not TASK_ID_RE.match(tid):
            raise WorkspaceSandboxError(f"Invalid task_id '{task_id}': only [A-Za-z0-9._-] allowed")
        return tid

    def read_file(
        self,
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=False)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        size = target.stat().st_size
        if size > self.config.max_read_bytes:
            raise WorkspaceSandboxError(
                f"File too large ({size} bytes > max {self.config.max_read_bytes} bytes)"
            )
        text = target.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        total_lines = len(lines)
        if start_line is not None or end_line is not None:
            s_idx = max((start_line or 1) - 1, 0)
            e_idx = min(end_line or total_lines, total_lines)
            text = "\n".join(lines[s_idx:e_idx])
        return {
            "path": target.relative_to(self.root).as_posix(),
            "total_lines": total_lines,
            "content": text,
        }

    def write_file(self, path: str, content: str, overwrite: bool = True) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=False)
        if target.exists() and not overwrite:
            raise FileExistsError(f"File already exists and overwrite=False: {path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        # Re-verify parent did not traverse outside via symlink
        if not target.parent.resolve().is_relative_to(self.root):
            raise WorkspaceSandboxError("Parent directory resolves outside workspace root")
        target.write_text(content, encoding="utf-8")
        return {
            "path": target.relative_to(self.root).as_posix(),
            "bytes_written": len(content.encode("utf-8")),
        }

    def replace_in_file(self, path: str, old_text: str, new_text: str, count: int = 1) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=False)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        original = target.read_text(encoding="utf-8")
        occurrences = original.count(old_text)
        if occurrences == 0:
            raise ValueError("old_text was not found in target file")
        if count == 1 and occurrences > 1:
            raise ValueError(
                f"old_text matched {occurrences} locations; provide more context or set count={occurrences}"
            )
        updated = original.replace(old_text, new_text, count if count > 0 else -1)
        target.write_text(updated, encoding="utf-8")
        return {
            "path": target.relative_to(self.root).as_posix(),
            "replacements": min(occurrences, count) if count > 0 else occurrences,
        }

    def list_directory(self, path: str = ".") -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=True)
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")
        entries: list[dict[str, Any]] = []
        for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            entries.append(
                {
                    "name": child.name,
                    "type": "directory" if child.is_dir() else "file",
                    "size": child.stat().st_size if child.is_file() else None,
                }
            )
        rel = "." if target == self.root else target.relative_to(self.root).as_posix()
        return {"directory": rel, "count": len(entries), "entries": entries}

    def search_files(
        self,
        pattern: str = "*",
        query: str | None = None,
        max_results: int = 50,
    ) -> dict[str, Any]:
        matches: list[dict[str, Any]] = []
        skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            for fname in sorted(filenames):
                if not fnmatch.fnmatch(fname, pattern):
                    continue
                fpath = Path(dirpath) / fname
                rel = fpath.relative_to(self.root).as_posix()
                if any(fnmatch.fnmatch(fname, bg) or fnmatch.fnmatch(rel, bg) for bg in self.config.blocked_globs):
                    continue
                if query is None:
                    matches.append({"path": rel})
                else:
                    try:
                        text = fpath.read_text(encoding="utf-8", errors="ignore")
                    except Exception:
                        continue
                    for line_no, line in enumerate(text.splitlines(), start=1):
                        if query.lower() in line.lower():
                            matches.append({"path": rel, "line": line_no, "snippet": line[:200]})
                            if len(matches) >= max_results:
                                break
                if len(matches) >= max_results:
                    return {"count": len(matches), "truncated": True, "matches": matches}
        return {"count": len(matches), "truncated": False, "matches": matches}

    def run_command(
        self,
        program: str,
        args: list[str] | None = None,
        cwd: str = ".",
        timeout_sec: int | None = None,
    ) -> dict[str, Any]:
        if not program or os.path.sep in program or (os.path.altsep and os.path.altsep in program):
            raise WorkspaceSandboxError(
                "Program must be a bare executable name on the allowlist (paths are not allowed)"
            )
        norm = self.config._normalize_cmd_name(program)
        if norm not in self.config.allowed_commands:
            allowed_sorted = ", ".join(sorted(self.config.allowed_commands))
            raise WorkspaceSandboxError(
                f"Command '{program}' is not in the allowlist ({allowed_sorted})"
            )

        argv = [str(x) for x in (args or [])]
        if norm == "git" and not self.config.allow_git_write:
            sub = next((a for a in argv if not a.startswith("-")), "")
            if sub in DANGEROUS_GIT_SUBCOMMANDS:
                raise WorkspaceSandboxError(
                    f"'git {sub}' is blocked by policy (set allow_git_write=True to enable)"
                )

        # Reject path arguments that explicitly escape the workspace root
        for arg in argv:
            if ".." in Path(arg).parts:
                raise WorkspaceSandboxError(f"Parent traversal ('..') is not permitted in command arguments: {arg}")

        workdir = self.resolve_path(cwd, allow_root=True)
        if not workdir.is_dir():
            raise NotADirectoryError(f"Working directory does not exist: {cwd}")

        timeout = min(timeout_sec or self.config.default_timeout_sec, self.config.max_timeout_sec)
        env = dict(os.environ)
        env.setdefault("PYTHONUTF8", "1")

        completed = subprocess.run(
            [program, *argv],
            cwd=str(workdir),
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        cap = self.config.max_output_chars
        return {
            "exit_code": completed.returncode,
            "stdout": completed.stdout[:cap],
            "stderr": completed.stderr[:cap],
            "truncated": len(completed.stdout) > cap or len(completed.stderr) > cap,
        }

    def read_status(self, task_id: str) -> dict[str, Any]:
        tid = self._validate_task_id(task_id)
        tasks_dir = self.resolve_path(self.config.tasks_subdir, allow_root=False)
        sfile = tasks_dir / f"{tid}.status.json"
        rfile = tasks_dir / f"{tid}.md"
        status_data = (
            json.loads(sfile.read_text(encoding="utf-8"))
            if sfile.exists()
            else {"id": tid, "state": "not_found"}
        )
        report_tail = rfile.read_text(encoding="utf-8", errors="replace")[-2000:] if rfile.exists() else None
        return {"status": status_data, "report_exists": rfile.exists(), "report_tail": report_tail}

    def write_status(
        self,
        task_id: str,
        state: str,
        step: str | None = None,
        report_markdown: str | None = None,
    ) -> dict[str, Any]:
        tid = self._validate_task_id(task_id)
        norm_state = state.strip().lower()
        if norm_state not in ("running", "done", "failed"):
            raise ValueError("state must be one of: 'running', 'done', 'failed'")

        tasks_dir = self.resolve_path(self.config.tasks_subdir, allow_root=False)
        tasks_dir.mkdir(parents=True, exist_ok=True)
        sfile = tasks_dir / f"{tid}.status.json"
        rfile = tasks_dir / f"{tid}.md"

        if report_markdown is not None:
            body = report_markdown.rstrip()
            expected_footer = f"STATUS: {'DONE' if norm_state == 'done' else 'FAILED'}"
            if norm_state in ("done", "failed") and not body.endswith(expected_footer):
                body = f"{body}\n\n{expected_footer}\n"
            else:
                body += "\n"
            rfile.write_text(body, encoding="utf-8")

        payload: dict[str, Any] = {
            "id": tid,
            "state": norm_state,
            "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        if step:
            payload["step"] = step
        if norm_state in ("done", "failed") or rfile.exists():
            payload["report"] = rfile.relative_to(self.root).as_posix()

        sfile.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {
            "status_file": sfile.relative_to(self.root).as_posix(),
            "report_file": rfile.relative_to(self.root).as_posix() if rfile.exists() else None,
            "payload": payload,
        }


MCP_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "read_file",
        "description": "Read a UTF-8 text file inside the workspace root, optionally sliced by 1-indexed line numbers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path inside workspace root."},
                "start_line": {"type": "integer", "minimum": 1},
                "end_line": {"type": "integer", "minimum": 1},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Create or overwrite a UTF-8 text file inside the workspace root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path inside workspace root."},
                "content": {"type": "string", "description": "Full text content to write."},
                "overwrite": {"type": "boolean", "default": True},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "replace_in_file",
        "description": "Replace an exact block of text inside an existing file in the workspace root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "count": {"type": "integer", "default": 1},
            },
            "required": ["path", "old_text", "new_text"],
        },
    },
    {
        "name": "list_directory",
        "description": "List files and subdirectories inside a directory within the workspace root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "."},
            },
        },
    },
    {
        "name": "search_files",
        "description": "Find files by glob pattern and optional case-insensitive substring query inside the workspace root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "default": "*"},
                "query": {"type": "string"},
                "max_results": {"type": "integer", "default": 50},
            },
        },
    },
    {
        "name": "run_command",
        "description": "Execute an allowlisted developer CLI command (shell=False) inside the workspace root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "program": {"type": "string", "description": "Allowlisted executable name (e.g. python, pytest, git)."},
                "args": {"type": "array", "items": {"type": "string"}, "default": []},
                "cwd": {"type": "string", "default": "."},
                "timeout_sec": {"type": "integer", "default": 30},
            },
            "required": ["program"],
        },
    },
    {
        "name": "read_status",
        "description": "Read .gemini-tasks/<task_id>.status.json and the tail of <task_id>.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "write_status",
        "description": "Update .gemini-tasks/<task_id>.status.json (running/done/failed) and optionally write <task_id>.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "state": {"type": "string", "enum": ["running", "done", "failed"]},
                "step": {"type": "string"},
                "report_markdown": {"type": "string"},
            },
            "required": ["task_id", "state"],
        },
    },
]


class LocalMCPServer:
    """JSON-RPC 2.0 Model Context Protocol dispatcher over stdio."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config
        self.workspace = LocalMCPWorkspace(config)

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single JSON-RPC 2.0 request or notification."""
        method = msg.get("method", "")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications carry no 'id' and must not receive a response
        if "id" not in msg:
            return None

        if method == "initialize":
            client_proto = params.get("protocolVersion") or self.PROTOCOL_VERSION
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": client_proto,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {
                        "name": "gemini-carbon-local-mcp",
                        "version": "0.1.0",
                    },
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS_SCHEMA}}

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") or {}
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": self._invoke_tool(tool_name, arguments),
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def _invoke_tool(self, name: str | None, args: dict[str, Any]) -> dict[str, Any]:
        dispatch = {
            "read_file": lambda a: self.workspace.read_file(
                a["path"], a.get("start_line"), a.get("end_line")
            ),
            "write_file": lambda a: self.workspace.write_file(
                a["path"], a["content"], a.get("overwrite", True)
            ),
            "replace_in_file": lambda a: self.workspace.replace_in_file(
                a["path"], a["old_text"], a["new_text"], a.get("count", 1)
            ),
            "list_directory": lambda a: self.workspace.list_directory(a.get("path", ".")),
            "search_files": lambda a: self.workspace.search_files(
                a.get("pattern", "*"), a.get("query"), a.get("max_results", 50)
            ),
            "run_command": lambda a: self.workspace.run_command(
                a["program"], a.get("args"), a.get("cwd", "."), a.get("timeout_sec")
            ),
            "read_status": lambda a: self.workspace.read_status(a["task_id"]),
            "write_status": lambda a: self.workspace.write_status(
                a["task_id"], a["state"], a.get("step"), a.get("report_markdown")
            ),
        }
        handler = dispatch.get(name or "")
        if handler is None:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            }
        try:
            output = handler(args)
            return {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False, indent=2)}],
            }
        except Exception as exc:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
            }

    def serve_stdio(
        self,
        instream: BinaryIO | None = None,
        outstream: BinaryIO | None = None,
    ) -> None:
        """Serve MCP over stdio supporting both newline-delimited JSON and Content-Length framing."""
        reader = instream or sys.stdin.buffer
        writer = outstream or sys.stdout.buffer

        while True:
            first_line = reader.readline()
            if not first_line:
                break
            stripped = first_line.strip()
            if not stripped:
                continue

            use_content_length = stripped.lower().startswith(b"content-length:")
            if use_content_length:
                length = int(stripped.split(b":", 1)[1].strip())
                while True:
                    hdr = reader.readline()
                    if not hdr or hdr in (b"\r\n", b"\n"):
                        break
                raw_body = reader.read(length)
            else:
                raw_body = stripped

            try:
                msg = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                self._write_frame(writer, err_resp, use_content_length)
                continue

            resp = self.handle_message(msg)
            if resp is not None:
                self._write_frame(writer, resp, use_content_length)

    @staticmethod
    def _write_frame(writer: BinaryIO, payload: dict[str, Any], content_length_framing: bool) -> None:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if content_length_framing:
            header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
            writer.write(header + encoded)
        else:
            writer.write(encoded + b"\n")
        writer.flush()


def load_mcp_config_from_args(argv: list[str] | None = None) -> MCPServerConfig:
    parser = argparse.ArgumentParser(
        prog="gemini-local-mcp",
        description="Root-jailed local MCP server for Gemini on Windows / desktop.",
    )
    parser.add_argument(
        "--root",
        default=os.environ.get("GEMINI_MCP_ROOT", "."),
        help="Workspace root directory to jail all file and command operations into.",
    )
    parser.add_argument(
        "--config",
        default=os.environ.get("GEMINI_MCP_CONFIG", ""),
        help="Optional JSON config file overriding allowlist and limits.",
    )
    parser.add_argument(
        "--allow-cmds",
        default=os.environ.get("GEMINI_MCP_ALLOW_CMDS", ""),
        help="Comma-separated allowlist of executable names (overrides default allowlist).",
    )
    parser.add_argument(
        "--tasks-subdir",
        default=os.environ.get("GEMINI_MCP_TASKS_SUBDIR", ".gemini-tasks"),
        help="Relative directory inside --root storing <id>.status.json and <id>.md.",
    )
    parser.add_argument(
        "--allow-git-write",
        action="store_true",
        help="Allow git commit/push/reset inside --root (disabled by default).",
    )
    ns = parser.parse_args(argv)

    file_cfg: dict[str, Any] = {}
    if ns.config and Path(ns.config).expanduser().exists():
        file_cfg = json.loads(Path(ns.config).expanduser().read_text(encoding="utf-8"))

    root_val = file_cfg.get("root", ns.root)
    cmds_raw = (
        [c.strip() for c in ns.allow_cmds.split(",") if c.strip()]
        if ns.allow_cmds
        else file_cfg.get("allowed_commands", list(DEFAULT_ALLOWED_COMMANDS))
    )
    return MCPServerConfig(
        root_dir=Path(root_val),
        tasks_subdir=str(file_cfg.get("tasks_subdir", ns.tasks_subdir)),
        allowed_commands=set(cmds_raw),
        allow_git_write=bool(file_cfg.get("allow_git_write", ns.allow_git_write)),
        max_read_bytes=int(file_cfg.get("max_read_bytes", 512_000)),
        max_output_chars=int(file_cfg.get("max_output_chars", 32_000)),
        default_timeout_sec=int(file_cfg.get("default_timeout_sec", 30)),
    )


def main(argv: list[str] | None = None) -> None:
    cfg = load_mcp_config_from_args(argv)
    server = LocalMCPServer(cfg)
    server.serve_stdio()


if __name__ == "__main__":
    main()
