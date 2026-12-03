"""Zero-dependency Local MCP Server (stdio, Streamable HTTP, and Legacy SSE) for Windows & desktop Gemini.

Bridges Gemini Web, Gemini for Windows/macOS desktop apps, browser extensions,
and Gemini CLI to a strictly root-jailed (`--root`) local workspace using only
the Python 3.10+ standard library.
"""

from __future__ import annotations

import argparse
import fnmatch
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

from .mcp_codec import (
    DecodedText,
    WINDOWS_BATCH_META_RE,
    WINDOWS_DRIVE_RE,
    apply_unified_diff,
    decode_text_bytes,
    encode_text_bytes,
    is_reparse_or_symlink,
    normalize_encoding_name,
    render_unified_diff_preview,
    replace_block_normalized,
    strip_win32_extended_prefix,
    validate_lexical_path,
)


SERVER_NAME = "gemini-carbon-local-mcp"
SERVER_VERSION = "0.2.0"

SUPPORTED_PROTOCOL_VERSIONS: tuple[str, ...] = (
    "2026-07-28",
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)

DEFAULT_ALLOWED_COMMANDS: tuple[str, ...] = (
    "python",
    "python3",
    "py",
    "pytest",
    "uv",
    "ruff",
    "mypy",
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

DEFAULT_BLOCKED_GLOBS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "*credentials*",
)


def _default_allowed_origins() -> tuple[str, ...]:
    s_tls = "https" + "://"
    s_plain = "http" + "://"
    s_ext = "-extension" + "://"
    return (
        s_tls + "gemini.google.com",
        s_tls + "aistudio.google.com",
        s_plain + "localhost:*",
        s_plain + "127.0.0.1:*",
        s_plain + "[::1]:*",
        s_tls + "localhost:*",
        s_tls + "127.0.0.1:*",
        "chrome" + s_ext + "*",
        "moz" + s_ext + "*",
    )


DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = _default_allowed_origins()

TASK_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


class WorkspaceSandboxError(PermissionError):
    """Raised when a tool call violates root confinement, encoding safety, or command policy."""


def is_loopback_host(host: str) -> bool:
    """Return True if host binds strictly to a local loopback interface."""
    cleaned = (host or "").strip().lower()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    if cleaned == "localhost":
        return True
    try:
        return ipaddress.ip_address(cleaned).is_loopback
    except ValueError:
        return False


@dataclass
class MCPServerConfig:
    """Security, transport, authentication, and workspace settings for the local MCP server."""

    root_dir: Path
    tasks_subdir: str = ".gemini-tasks"
    allowed_commands: set[str] = field(default_factory=lambda: set(DEFAULT_ALLOWED_COMMANDS))
    allow_git_write: bool = False
    max_read_bytes: int = 512_000
    max_output_chars: int = 32_000
    default_timeout_sec: int = 30
    max_timeout_sec: int = 120
    blocked_globs: tuple[str, ...] = DEFAULT_BLOCKED_GLOBS

    # Transport & network security settings
    transport: str = "stdio"  # 'stdio' | 'http' | 'streamable-http' | 'sse'
    host: str = "127.0.0.1"
    port: int = 8765
    http_path: str = "/mcp"
    sse_path: str = "/sse"
    messages_path: str = "/messages"
    auth_token: str | None = None
    public_base_url: str = ""
    oauth_client_id: str = ""
    oauth_client_secret: str = ""
    allow_query_token: bool = True
    allow_path_token: bool = True
    allow_unauthenticated_remote: bool = False
    allowed_origins: tuple[str, ...] = DEFAULT_ALLOWED_ORIGINS
    allowed_hosts: tuple[str, ...] = ()
    max_request_body_bytes: int = 10 * 1024 * 1024
    max_sessions: int = 128
    session_ttl_sec: int = 3600
    sse_keepalive_sec: float = 15.0

    def __post_init__(self) -> None:
        resolved_root = strip_win32_extended_prefix(Path(self.root_dir).expanduser().resolve())
        if not resolved_root.is_dir():
            raise ValueError(f"Workspace root does not exist or is not a directory: {resolved_root}")
        self.root_dir = resolved_root
        self.allowed_commands = {self._normalize_cmd_name(c) for c in self.allowed_commands if c}
        self.transport = (self.transport or "stdio").strip().lower()
        if self.transport not in ("stdio", "http", "streamable-http", "sse"):
            raise ValueError(
                f"Unsupported transport '{self.transport}'; choose from: stdio, http, streamable-http, sse"
            )

        self.http_path = self._normalize_route_path(self.http_path, "/mcp")
        self.sse_path = self._normalize_route_path(self.sse_path, "/sse")
        self.messages_path = self._normalize_route_path(self.messages_path, "/messages")

        if self.auth_token is not None:
            tok = self.auth_token.strip()
            self.auth_token = tok if tok else None

        if self.public_base_url:
            base = self.public_base_url.strip().rstrip("/")
            if not base.startswith(("https://", "http://")):
                raise ValueError("public_base_url must start with http:// or https://")
            self.public_base_url = base

        if (
            self.transport != "stdio"
            and not is_loopback_host(self.host)
            and not self.auth_token
            and not self.allow_unauthenticated_remote
        ):
            raise ValueError(
                f"Refusing to bind '{self.host}' without --auth-token. "
                "Set --auth-token / GEMINI_MCP_AUTH_TOKEN (or pass --allow-unauthenticated-remote to override)."
            )

    @staticmethod
    def _normalize_route_path(raw: str, default: str) -> str:
        cleaned = (raw or default).strip()
        if not cleaned.startswith("/"):
            cleaned = "/" + cleaned
        if len(cleaned) > 1:
            cleaned = cleaned.rstrip("/")
        return cleaned

    @staticmethod
    def _normalize_cmd_name(cmd: str) -> str:
        base = os.path.basename(cmd.strip().replace(chr(92), "/")).lower()
        for ext in (".exe", ".cmd", ".bat", ".ps1", ".com"):
            if base.endswith(ext):
                base = base[: -len(ext)]
                break
        return base


class LocalMCPWorkspace:
    """Root-confined workspace operations with Windows path & text-encoding hardening."""

    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config
        self._locks_guard = threading.Lock()
        self._file_locks: dict[Path, threading.Lock] = {}

    @property
    def root(self) -> Path:
        return self.config.root_dir

    def _lock_for(self, resolved_path: Path) -> threading.Lock:
        with self._locks_guard:
            lock = self._file_locks.get(resolved_path)
            if lock is None:
                lock = threading.Lock()
                self._file_locks[resolved_path] = lock
            return lock

    def _matches_blocked_glob(self, name: str, rel_posix: str) -> str | None:
        name_l = name.lower()
        rel_l = rel_posix.lower()
        parts_l = [p.lower() for p in rel_posix.split("/") if p]
        for pat in self.config.blocked_globs:
            pat_l = pat.lower()
            if fnmatch.fnmatchcase(name_l, pat_l) or fnmatch.fnmatchcase(rel_l, pat_l):
                return pat
            if any(fnmatch.fnmatchcase(seg, pat_l) for seg in parts_l):
                return pat
        return None

    def resolve_path(self, rel_or_abs: str = ".", allow_root: bool = False) -> Path:
        """Resolve a user-supplied path and guarantee it stays strictly inside config.root_dir."""
        raw_input = rel_or_abs if rel_or_abs is not None else "."
        if raw_input == "" or not raw_input.strip():
            raw_input = "."
        else:
            raw_input = raw_input.lstrip()

        normalized = validate_lexical_path(raw_input, self.root, WorkspaceSandboxError)
        candidate = Path(normalized)
        if not candidate.is_absolute():
            candidate = self.root / candidate

        resolved = strip_win32_extended_prefix(candidate.resolve())

        try:
            inside = resolved.is_relative_to(self.root)
        except ValueError:
            inside = False

        if not inside:
            raise WorkspaceSandboxError(
                f"Access denied: path '{rel_or_abs}' resolves outside workspace root"
            )
        if resolved == self.root and not allow_root:
            raise WorkspaceSandboxError(
                "Access denied: operation targets workspace root directory itself"
            )

        cur = candidate
        try:
            while cur != self.root and len(cur.parts) >= len(self.root.parts):
                if cur.exists() and is_reparse_or_symlink(cur):
                    real_cur = strip_win32_extended_prefix(cur.resolve())
                    if not real_cur.is_relative_to(self.root):
                        raise WorkspaceSandboxError(
                            f"Access denied: symlink or junction '{cur.name}' escapes workspace root"
                        )
                if cur.parent == cur:
                    break
                cur = cur.parent
        except WorkspaceSandboxError:
            raise
        except OSError:
            pass

        if resolved != self.root:
            rel_posix = resolved.relative_to(self.root).as_posix()
            matched_pat = self._matches_blocked_glob(resolved.name, rel_posix)
            if matched_pat:
                raise WorkspaceSandboxError(
                    f"Access denied: file matches blocked pattern '{matched_pat}'"
                )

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
        encoding: str | None = None,
    ) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=False)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        size = target.stat().st_size
        if size > self.config.max_read_bytes:
            raise WorkspaceSandboxError(
                f"File too large ({size} bytes > max {self.config.max_read_bytes} bytes)"
            )
        raw = target.read_bytes()
        decoded = decode_text_bytes(
            raw, explicit_encoding=encoding, error_cls=WorkspaceSandboxError
        )
        lines = decoded.text.split("\n")
        logical_lines = lines[:-1] if (lines and lines[-1] == "") else lines
        total_lines = len(logical_lines)

        out_text = decoded.text
        if start_line is not None or end_line is not None:
            s_idx = max((start_line or 1) - 1, 0)
            e_idx = min(end_line or total_lines, total_lines)
            out_text = "\n".join(logical_lines[s_idx:e_idx])

        return {
            "path": target.relative_to(self.root).as_posix(),
            "total_lines": total_lines,
            "encoding": decoded.encoding,
            "line_ending": decoded.line_ending,
            "content": out_text,
        }

    def write_file(
        self,
        path: str,
        content: str,
        overwrite: bool = True,
        encoding: str | None = None,
        line_ending: str | None = None,
    ) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=False)
        lock = self._lock_for(target)
        with lock:
            exists = target.exists()
            if exists and not overwrite:
                raise FileExistsError(f"File already exists and overwrite=False: {path}")

            existing_meta: DecodedText | None = None
            if exists and target.is_file():
                try:
                    existing_meta = decode_text_bytes(
                        target.read_bytes(), error_cls=WorkspaceSandboxError
                    )
                except WorkspaceSandboxError:
                    existing_meta = None

            chosen_enc = normalize_encoding_name(encoding)
            if chosen_enc is None:
                chosen_enc = existing_meta.encoding if existing_meta is not None else "utf-8"

            le_mode = (line_ending or "auto").strip().lower()
            if le_mode == "crlf":
                chosen_nl = "\r\n"
            elif le_mode == "lf":
                chosen_nl = "\n"
            elif le_mode in ("auto", "preserve"):
                if "\r\n" in content:
                    chosen_nl = "\r\n"
                elif existing_meta is not None and existing_meta.dominant_newline == "\r\n":
                    chosen_nl = "\r\n"
                else:
                    chosen_nl = "\n"
            else:
                raise ValueError("line_ending must be one of: 'auto', 'preserve', 'lf', 'crlf'")

            target.parent.mkdir(parents=True, exist_ok=True)
            real_parent = strip_win32_extended_prefix(target.parent.resolve())
            if not real_parent.is_relative_to(self.root):
                raise WorkspaceSandboxError("Parent directory resolves outside workspace root")

            raw_out = encode_text_bytes(content, encoding=chosen_enc, newline=chosen_nl)
            target.write_bytes(raw_out)

        return {
            "path": target.relative_to(self.root).as_posix(),
            "bytes_written": len(raw_out),
            "encoding": chosen_enc,
            "line_ending": "crlf" if chosen_nl == "\r\n" else "lf",
        }

    def replace_in_file(
        self,
        path: str,
        old_text: str,
        new_text: str,
        count: int = 1,
        encoding: str | None = None,
    ) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=False)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        lock = self._lock_for(target)
        with lock:
            decoded = decode_text_bytes(
                target.read_bytes(),
                explicit_encoding=encoding,
                error_cls=WorkspaceSandboxError,
            )
            updated_lf, replaced = replace_block_normalized(
                decoded.text, old_text, new_text, count=count
            )
            raw_out = encode_text_bytes(
                updated_lf, encoding=decoded.encoding, newline=decoded.dominant_newline
            )
            target.write_bytes(raw_out)

        return {
            "path": target.relative_to(self.root).as_posix(),
            "replacements": replaced,
            "encoding": decoded.encoding,
            "line_ending": "crlf" if decoded.dominant_newline == "\r\n" else "lf",
        }

    def patch_file(
        self,
        path: str,
        edits: list[dict[str, Any]] | None = None,
        unified_diff: str | None = None,
        dry_run: bool = False,
        encoding: str | None = None,
    ) -> dict[str, Any]:
        """Apply multi-hunk structured edits or a unified diff atomically while preserving encoding & CRLF."""
        if bool(edits) == bool(unified_diff):
            raise ValueError("Provide exactly one of 'edits' (non-empty list) or 'unified_diff' (string)")

        target = self.resolve_path(path, allow_root=False)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        lock = self._lock_for(target)
        with lock:
            decoded = decode_text_bytes(
                target.read_bytes(),
                explicit_encoding=encoding,
                error_cls=WorkspaceSandboxError,
            )
            original_lf = decoded.text
            updated_lf = original_lf
            applied_hunks = 0

            if edits is not None:
                for idx, item in enumerate(edits):
                    if not isinstance(item, dict) or "old_text" not in item or "new_text" not in item:
                        raise ValueError(
                            f"edits[{idx}] must be an object with 'old_text' and 'new_text'"
                        )
                    try:
                        updated_lf, count_done = replace_block_normalized(
                            updated_lf,
                            str(item["old_text"]),
                            str(item["new_text"]),
                            count=int(item.get("count", 1)),
                        )
                    except ValueError as exc:
                        raise ValueError(f"edits[{idx}] failed: {exc}") from exc
                    applied_hunks += count_done
            else:
                assert unified_diff is not None
                updated_lf, applied_hunks = apply_unified_diff(original_lf, unified_diff)

            rel_posix = target.relative_to(self.root).as_posix()
            diff_preview = render_unified_diff_preview(original_lf, updated_lf, rel_posix)

            if not dry_run:
                raw_out = encode_text_bytes(
                    updated_lf, encoding=decoded.encoding, newline=decoded.dominant_newline
                )
                target.write_bytes(raw_out)

        return {
            "path": rel_posix,
            "applied_hunks": applied_hunks,
            "dry_run": dry_run,
            "encoding": decoded.encoding,
            "line_ending": "crlf" if decoded.dominant_newline == "\r\n" else "lf",
            "diff": diff_preview,
        }

    def list_directory(
        self,
        path: str = ".",
        recursive: bool = False,
        max_entries: int = 200,
    ) -> dict[str, Any]:
        target = self.resolve_path(path, allow_root=True)
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")

        cap = max(1, min(int(max_entries), 1000))
        entries: list[dict[str, Any]] = []
        truncated = False
        skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}

        if not recursive:
            for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if is_reparse_or_symlink(child):
                    try:
                        real_child = strip_win32_extended_prefix(child.resolve())
                        if not real_child.is_relative_to(self.root):
                            continue
                    except OSError:
                        continue
                rel_child = child.relative_to(self.root).as_posix()
                if self._matches_blocked_glob(child.name, rel_child):
                    continue
                if len(entries) >= cap:
                    truncated = True
                    break
                is_dir = child.is_dir()
                entries.append(
                    {
                        "name": child.name,
                        "type": "directory" if is_dir else "file",
                        "size": child.stat().st_size if (not is_dir and child.is_file()) else None,
                    }
                )
        else:
            for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
                kept_dirs: list[str] = []
                for d in sorted(dirnames):
                    if d in skip_dirs:
                        continue
                    dpath = Path(dirpath) / d
                    if is_reparse_or_symlink(dpath):
                        try:
                            real_d = strip_win32_extended_prefix(dpath.resolve())
                            if not real_d.is_relative_to(self.root):
                                continue
                        except OSError:
                            continue
                    rel_d = dpath.relative_to(target).as_posix()
                    rel_root_d = dpath.relative_to(self.root).as_posix()
                    if self._matches_blocked_glob(d, rel_root_d):
                        continue
                    kept_dirs.append(d)
                    if len(entries) < cap:
                        entries.append({"name": rel_d, "type": "directory", "size": None})
                    else:
                        truncated = True
                dirnames[:] = kept_dirs
                for fname in sorted(filenames):
                    fpath = Path(dirpath) / fname
                    if is_reparse_or_symlink(fpath):
                        try:
                            real_f = strip_win32_extended_prefix(fpath.resolve())
                            if not real_f.is_relative_to(self.root):
                                continue
                        except OSError:
                            continue
                    rel_root_f = fpath.relative_to(self.root).as_posix()
                    if self._matches_blocked_glob(fname, rel_root_f):
                        continue
                    if len(entries) >= cap:
                        truncated = True
                        break
                    entries.append(
                        {
                            "name": fpath.relative_to(target).as_posix(),
                            "type": "file",
                            "size": fpath.stat().st_size if fpath.is_file() else None,
                        }
                    )
                if truncated:
                    break

        rel = "." if target == self.root else target.relative_to(self.root).as_posix()
        return {"directory": rel, "count": len(entries), "truncated": truncated, "entries": entries}

    def search_files(
        self,
        pattern: str = "*",
        query: str | None = None,
        max_results: int = 50,
        path: str = ".",
        is_regex: bool = False,
    ) -> dict[str, Any]:
        search_root = self.resolve_path(path, allow_root=True)
        if not search_root.is_dir():
            raise NotADirectoryError(f"Search path is not a directory: {path}")

        compiled_re = re.compile(query, re.IGNORECASE) if (query is not None and is_regex) else None
        query_lower = query.lower() if (query is not None and not is_regex) else None
        cap = max(1, min(int(max_results), 500))

        matches: list[dict[str, Any]] = []
        skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}

        for dirpath, dirnames, filenames in os.walk(search_root, followlinks=False):
            safe_dirs: list[str] = []
            for d in sorted(dirnames):
                if d in skip_dirs:
                    continue
                dpath = Path(dirpath) / d
                if is_reparse_or_symlink(dpath):
                    try:
                        real_d = strip_win32_extended_prefix(dpath.resolve())
                        if not real_d.is_relative_to(self.root):
                            continue
                    except OSError:
                        continue
                safe_dirs.append(d)
            dirnames[:] = safe_dirs

            for fname in sorted(filenames):
                if not fnmatch.fnmatchcase(fname.lower(), pattern.lower()) and not fnmatch.fnmatch(fname, pattern):
                    continue
                fpath = Path(dirpath) / fname
                try:
                    real_f = strip_win32_extended_prefix(fpath.resolve())
                    if not real_f.is_relative_to(self.root):
                        continue
                except OSError:
                    continue

                rel = fpath.relative_to(self.root).as_posix()
                if self._matches_blocked_glob(fname, rel):
                    continue
                if self._matches_blocked_glob(real_f.name, real_f.relative_to(self.root).as_posix()):
                    continue

                if query is None:
                    matches.append({"path": rel})
                else:
                    try:
                        if real_f.stat().st_size > self.config.max_read_bytes:
                            continue
                        decoded = decode_text_bytes(
                            real_f.read_bytes(), error_cls=WorkspaceSandboxError
                        )
                    except Exception:
                        continue
                    for line_no, line in enumerate(decoded.text.splitlines(), start=1):
                        hit = (
                            bool(compiled_re.search(line))
                            if compiled_re is not None
                            else (query_lower in line.lower())  # type: ignore[operator]
                        )
                        if hit:
                            matches.append({"path": rel, "line": line_no, "snippet": line[:200]})
                            if len(matches) >= cap:
                                break
                if len(matches) >= cap:
                    return {"count": len(matches), "truncated": True, "matches": matches}
        return {"count": len(matches), "truncated": False, "matches": matches}

    def _validate_command_arg(self, arg: str) -> None:
        """Guard CLI arguments against parent traversal, network shares, outside absolute paths, and blocked globs."""
        candidates = [arg]
        if "=" in arg:
            candidates.append(arg.split("=", 1)[1])

        bslash = chr(92)
        for item in candidates:
            if not item:
                continue
            norm_slash = item.replace(bslash, "/")
            if ".." in [seg for seg in norm_slash.split("/") if seg]:
                raise WorkspaceSandboxError(
                    f"Parent traversal ('..') is not permitted in command arguments: {arg}"
                )
            if item.startswith("//") or (
                item.startswith(bslash) and len(item) > 1 and item[1] in (bslash, "?")
            ):
                raise WorkspaceSandboxError(
                    f"Network share and device paths are not permitted in command arguments: {arg}"
                )
            m_drive = WINDOWS_DRIVE_RE.match(item)
            if m_drive:
                drive_letter, rest = m_drive.group(1), m_drive.group(2)
                if not rest.startswith(("/", bslash)):
                    raise WorkspaceSandboxError(
                        f"Drive-relative path is not permitted in command arguments: {arg}"
                    )
                if os.name != "nt" or drive_letter.upper() != self.root.drive.rstrip(":").upper():
                    raise WorkspaceSandboxError(
                        f"Argument path '{arg}' resolves outside workspace root"
                    )
                resolved_arg = strip_win32_extended_prefix(Path(item).resolve())
                if not resolved_arg.is_relative_to(self.root):
                    raise WorkspaceSandboxError(
                        f"Argument path '{arg}' resolves outside workspace root"
                    )
            elif item.startswith("/") and len(item) > 1 and not item.startswith("//"):
                if os.name != "nt":
                    resolved_arg = Path(item).resolve()
                    if not resolved_arg.is_relative_to(self.root):
                        raise WorkspaceSandboxError(
                            f"Absolute path argument '{arg}' resolves outside workspace root"
                        )

            base_name = norm_slash.rsplit("/", 1)[-1]
            if base_name and self._matches_blocked_glob(base_name, norm_slash.lstrip("/")):
                raise WorkspaceSandboxError(
                    f"Command argument '{arg}' references a blocked file pattern"
                )

    def _resolve_safe_executable(self, program: str) -> str:
        """Resolve an allowlisted command via system PATH while excluding workspace directory hijacking."""
        raw_path = os.environ.get("PATH", "")
        safe_dirs: list[str] = []
        for entry in raw_path.split(os.pathsep):
            stripped = entry.strip().strip('"')
            if not stripped or stripped == ".":
                continue
            try:
                resolved_dir = strip_win32_extended_prefix(Path(stripped).resolve())
                if resolved_dir == self.root or resolved_dir.is_relative_to(self.root):
                    continue
            except OSError:
                pass
            safe_dirs.append(stripped)
        safe_path = os.pathsep.join(safe_dirs)
        found = shutil.which(program, path=safe_path) or shutil.which(program)
        if not found:
            raise FileNotFoundError(f"Executable '{program}' not found on system PATH")
        return found

    @staticmethod
    def _decode_process_stream(raw: bytes | None) -> str:
        if not raw:
            return ""
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return raw.decode("gb18030")
            except UnicodeDecodeError:
                return raw.decode("utf-8", errors="replace")

    def run_command(
        self,
        program: str,
        args: list[str] | None = None,
        cwd: str = ".",
        timeout_sec: int | None = None,
    ) -> dict[str, Any]:
        if not program or "/" in program or chr(92) in program:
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

        for arg in argv:
            self._validate_command_arg(arg)

        workdir = self.resolve_path(cwd, allow_root=True)
        if not workdir.is_dir():
            raise NotADirectoryError(f"Working directory does not exist: {cwd}")

        resolved_exec = self._resolve_safe_executable(program)
        if resolved_exec.lower().endswith((".cmd", ".bat")):
            for arg in argv:
                if WINDOWS_BATCH_META_RE.search(arg):
                    raise WorkspaceSandboxError(
                        f"Unsafe batch metacharacters rejected for Windows .cmd/.bat command: {arg!r}"
                    )

        timeout = min(timeout_sec or self.config.default_timeout_sec, self.config.max_timeout_sec)
        env = dict(os.environ)
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")

        run_kwargs: dict[str, Any] = {}
        if os.name == "nt" and hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
            run_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        completed = subprocess.run(
            [resolved_exec, *argv],
            cwd=str(workdir),
            env=env,
            shell=False,
            input=b"",
            capture_output=True,
            timeout=timeout,
            **run_kwargs,
        )
        stdout_str = self._decode_process_stream(completed.stdout)
        stderr_str = self._decode_process_stream(completed.stderr)
        cap = self.config.max_output_chars
        return {
            "exit_code": completed.returncode,
            "stdout": stdout_str[:cap],
            "stderr": stderr_str[:cap],
            "truncated": len(stdout_str) > cap or len(stderr_str) > cap,
        }

    def read_status(self, task_id: str) -> dict[str, Any]:
        tid = self._validate_task_id(task_id)
        tasks_dir = self.resolve_path(self.config.tasks_subdir, allow_root=False)
        sfile = tasks_dir / f"{tid}.status.json"
        rfile = tasks_dir / f"{tid}.md"
        status_data = (
            json.loads(decode_text_bytes(sfile.read_bytes(), error_cls=WorkspaceSandboxError).text)
            if sfile.exists()
            else {"id": tid, "state": "not_found"}
        )
        report_tail = (
            decode_text_bytes(rfile.read_bytes(), error_cls=WorkspaceSandboxError).text[-2000:]
            if rfile.exists()
            else None
        )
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
            body = report_markdown.replace("\r\n", "\n").rstrip()
            expected_footer = f"STATUS: {'DONE' if norm_state == 'done' else 'FAILED'}"
            if norm_state in ("done", "failed") and not body.endswith(expected_footer):
                body = f"{body}\n\n{expected_footer}\n"
            else:
                body += "\n"
            rfile.write_bytes(body.encode("utf-8"))

        payload: dict[str, Any] = {
            "id": tid,
            "state": norm_state,
            "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        if step:
            payload["step"] = step
        if norm_state in ("done", "failed") or rfile.exists():
            payload["report"] = rfile.relative_to(self.root).as_posix()

        sfile.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return {
            "status_file": sfile.relative_to(self.root).as_posix(),
            "report_file": rfile.relative_to(self.root).as_posix() if rfile.exists() else None,
            "payload": payload,
        }


MCP_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "read_file",
        "description": (
            "Read a text file inside the workspace root (auto-detects UTF-8, UTF-8 BOM, GBK/GB18030, and UTF-16), "
            "optionally sliced by 1-indexed inclusive line numbers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path inside workspace root."},
                "start_line": {"type": "integer", "minimum": 1},
                "end_line": {"type": "integer", "minimum": 1},
                "encoding": {
                    "type": "string",
                    "description": "Optional encoding override: auto, utf-8, utf-8-sig, gbk, gb18030, utf-16-le.",
                },
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": (
            "Create or overwrite a text file inside the workspace root while preserving existing "
            "CRLF/LF line endings and character encoding (UTF-8, UTF-8 BOM, GBK/GB18030) unless overridden."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path inside workspace root."},
                "content": {"type": "string", "description": "Full text content to write."},
                "overwrite": {"type": "boolean", "default": True},
                "encoding": {
                    "type": "string",
                    "description": "Optional target encoding: auto, utf-8, utf-8-sig, gbk, gb18030.",
                },
                "line_ending": {
                    "type": "string",
                    "enum": ["auto", "preserve", "lf", "crlf"],
                    "description": "Line-ending style: auto/preserve (default), lf, or crlf.",
                },
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "replace_in_file",
        "description": (
            "Replace an exact block of text inside an existing file in the workspace root. "
            "Automatically matches LF old_text against CRLF files and preserves original CRLF/LF and encoding."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "count": {"type": "integer", "default": 1},
                "encoding": {"type": "string"},
            },
            "required": ["path", "old_text", "new_text"],
        },
    },
    {
        "name": "patch_file",
        "description": (
            "Apply multiple search/replace edits or a unified diff ('@@ -a,b +c,d @@') atomically to an existing file, "
            "preserving original Windows CRLF/LF line endings and UTF-8/BOM/GBK encoding."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path inside workspace root."},
                "edits": {
                    "type": "array",
                    "description": "Ordered list of {old_text, new_text, count} replacements applied atomically.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "old_text": {"type": "string"},
                            "new_text": {"type": "string"},
                            "count": {"type": "integer", "default": 1},
                        },
                        "required": ["old_text", "new_text"],
                    },
                },
                "unified_diff": {
                    "type": "string",
                    "description": "Standard unified diff text containing one or more @@ hunks.",
                },
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "description": "If true, return unified diff preview without modifying the file on disk.",
                },
                "encoding": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "list_directory",
        "description": "List files and subdirectories inside a directory within the workspace root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "."},
                "recursive": {"type": "boolean", "default": False},
                "max_entries": {"type": "integer", "default": 200},
            },
        },
    },
    {
        "name": "search_files",
        "description": (
            "Find files by glob pattern and optional substring or regex query inside the workspace root "
            "(supports UTF-8 and GBK/GB18030 files)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "default": "*"},
                "query": {"type": "string"},
                "path": {"type": "string", "default": "."},
                "is_regex": {"type": "boolean", "default": False},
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
                "program": {
                    "type": "string",
                    "description": "Allowlisted executable name (e.g. python, pytest, git, node, npm).",
                },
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
    """JSON-RPC 2.0 Model Context Protocol dispatcher over stdio, Streamable HTTP, and SSE."""

    PROTOCOL_VERSION = "2025-03-26"

    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config
        self.workspace = LocalMCPWorkspace(config)

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single JSON-RPC 2.0 request or notification."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            req_id = msg.get("id") if isinstance(msg, dict) else None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0 request"},
            }

        method = msg.get("method")
        if not isinstance(method, str) or "id" not in msg:
            return None

        req_id = msg.get("id")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        if method == "initialize":
            requested = str(params.get("protocolVersion") or "").strip()
            negotiated = (
                requested if requested in SUPPORTED_PROTOCOL_VERSIONS else self.PROTOCOL_VERSION
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": negotiated,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {
                        "name": SERVER_NAME,
                        "version": SERVER_VERSION,
                    },
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS_SCHEMA}}

        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}

        if method == "resources/templates/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}

        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}

        if method == "logging/setLevel":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Invalid params: 'arguments' must be an object"},
                }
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

    def handle_payload(self, payload: Any) -> tuple[dict[str, Any] | list[dict[str, Any]] | None, bool]:
        """Handle either a single JSON-RPC object or a non-empty JSON-RPC batch array."""
        if isinstance(payload, dict):
            is_init = payload.get("method") == "initialize" and "id" in payload
            return self.handle_message(payload), is_init

        if isinstance(payload, list):
            if not payload:
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Invalid Request: empty batch"},
                    },
                    False,
                )
            responses: list[dict[str, Any]] = []
            has_init = False
            for item in payload:
                if isinstance(item, dict) and item.get("method") == "initialize" and "id" in item:
                    has_init = True
                resp = self.handle_message(item)
                if resp is not None:
                    responses.append(resp)
            return (responses if responses else None), has_init

        return (
            {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: expected JSON object or array"},
            },
            False,
        )

    def _invoke_tool(self, name: str | None, args: dict[str, Any]) -> dict[str, Any]:
        dispatch = {
            "read_file": lambda a: self.workspace.read_file(
                a["path"],
                a.get("start_line"),
                a.get("end_line"),
                a.get("encoding"),
            ),
            "write_file": lambda a: self.workspace.write_file(
                a["path"],
                a["content"],
                a.get("overwrite", True),
                a.get("encoding"),
                a.get("line_ending"),
            ),
            "replace_in_file": lambda a: self.workspace.replace_in_file(
                a["path"],
                a["old_text"],
                a["new_text"],
                a.get("count", 1),
                a.get("encoding"),
            ),
            "patch_file": lambda a: self.workspace.patch_file(
                a["path"],
                a.get("edits"),
                a.get("unified_diff"),
                a.get("dry_run", False),
                a.get("encoding"),
            ),
            "list_directory": lambda a: self.workspace.list_directory(
                a.get("path", "."),
                a.get("recursive", False),
                a.get("max_entries", 200),
            ),
            "search_files": lambda a: self.workspace.search_files(
                a.get("pattern", "*"),
                a.get("query"),
                a.get("max_results", 50),
                a.get("path", "."),
                a.get("is_regex", False),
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

            resp, _ = self.handle_payload(msg)
            if resp is not None:
                self._write_frame(writer, resp, use_content_length)

    def create_http_server(self):
        """Instantiate a dual-stack ThreadingHTTPServer bound to (config.host, config.port)."""
        from .mcp_http import create_mcp_http_server

        return create_mcp_http_server(self)

    def serve_http(self) -> None:
        """Serve Streamable HTTP (/mcp) and Legacy SSE (/sse + /messages) until interrupted."""
        httpd = self.create_http_server()
        host, port = httpd.server_address[:2]
        auth_mode = "token-enabled" if self.config.auth_token else "local-no-auth"
        sys.stderr.write(
            f"[{SERVER_NAME}] Serving {self.config.transport} on {host}:{port} "
            f"(mcp={self.config.http_path}, sse={self.config.sse_path}, auth={auth_mode}, root={self.config.root_dir})\n"
        )
        sys.stderr.flush()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()

    @staticmethod
    def _write_frame(writer: BinaryIO, payload: Any, content_length_framing: bool) -> None:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if content_length_framing:
            header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
            writer.write(header + encoded)
        else:
            writer.write(encoded + b"\n")
        writer.flush()


def _split_csv(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def build_mcp_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gemini-local-mcp",
        description="Zero-dependency root-jailed MCP server (stdio / Streamable HTTP / SSE) for Windows & desktop Gemini.",
    )
    parser.add_argument(
        "--root",
        default=os.environ.get("GEMINI_MCP_ROOT", "."),
        help="Workspace root directory to jail all file and command operations into.",
    )
    parser.add_argument(
        "--config",
        default=os.environ.get("GEMINI_MCP_CONFIG", ""),
        help="Optional JSON config file overriding allowlist, transport, and limits.",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http", "streamable-http", "sse"),
        default=None,
        help="Transport protocol: stdio (default), http (Streamable HTTP + SSE), streamable-http, or sse.",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Bind address for HTTP/SSE server (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="TCP port for HTTP/SSE server (default: 8765).",
    )
    parser.add_argument(
        "--http-path",
        default=None,
        help="Streamable HTTP endpoint path (default: /mcp).",
    )
    parser.add_argument(
        "--sse-path",
        default=None,
        help="Legacy SSE stream endpoint path (default: /sse).",
    )
    parser.add_argument(
        "--messages-path",
        default=None,
        help="Legacy SSE POST message endpoint path (default: /messages).",
    )
    parser.add_argument(
        "--auth-token",
        default=None,
        help="Bearer / capability token required on HTTP/SSE requests (or set GEMINI_MCP_AUTH_TOKEN).",
    )
    parser.add_argument(
        "--auth-token-file",
        default=os.environ.get("GEMINI_MCP_AUTH_TOKEN_FILE", ""),
        help="Read auth token from a local file (recommended to avoid command-line exposure).",
    )
    parser.add_argument(
        "--public-base-url",
        default=os.environ.get("GEMINI_MCP_PUBLIC_BASE_URL", ""),
        help="Public HTTPS base URL for OAuth discovery (e.g. https://mcp.example.com). Enables OAuth endpoints.",
    )
    parser.add_argument(
        "--oauth-client-id",
        default=os.environ.get("GEMINI_MCP_OAUTH_CLIENT_ID", ""),
        help="Pre-registered OAuth client ID for Gemini advanced settings (skip DCR).",
    )
    parser.add_argument(
        "--oauth-client-secret",
        default=os.environ.get("GEMINI_MCP_OAUTH_CLIENT_SECRET", ""),
        help="Pre-registered OAuth client secret for Gemini advanced settings.",
    )
    parser.add_argument(
        "--generate-token",
        action="store_true",
        help="Print a fresh 256-bit cryptographically secure token to stdout and exit.",
    )
    parser.add_argument(
        "--disable-query-token",
        action="store_true",
        help="Disallow ?token=<token> query-string authentication (headers/path only).",
    )
    parser.add_argument(
        "--disable-path-token",
        action="store_true",
        help="Disallow /mcp/<token> capability URL path authentication.",
    )
    parser.add_argument(
        "--allow-unauthenticated-remote",
        action="store_true",
        help="Allow binding non-loopback --host without --auth-token (NOT recommended).",
    )
    parser.add_argument(
        "--allow-origins",
        default=os.environ.get("GEMINI_MCP_ALLOW_ORIGINS", ""),
        help="Comma-separated allowed Origin patterns.",
    )
    parser.add_argument(
        "--allow-hosts",
        default=os.environ.get("GEMINI_MCP_ALLOW_HOSTS", ""),
        help="Comma-separated extra Host header patterns for reverse proxies/tunnels (e.g. *.trycloudflare.com,*.ts.net).",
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
    return parser


def load_mcp_config_from_args(argv: list[str] | None = None) -> MCPServerConfig:
    parser = build_mcp_arg_parser()
    ns = parser.parse_args(argv)

    file_cfg: dict[str, Any] = {}
    if ns.config and Path(ns.config).expanduser().exists():
        file_cfg = json.loads(Path(ns.config).expanduser().read_text(encoding="utf-8"))

    root_val = file_cfg.get("root", ns.root)
    cmds_raw = (
        _split_csv(ns.allow_cmds)
        if ns.allow_cmds
        else file_cfg.get("allowed_commands", list(DEFAULT_ALLOWED_COMMANDS))
    )

    transport = (
        ns.transport
        or os.environ.get("GEMINI_MCP_TRANSPORT")
        or file_cfg.get("transport")
        or "stdio"
    )
    host = ns.host or os.environ.get("GEMINI_MCP_HOST") or file_cfg.get("host") or "127.0.0.1"
    port = int(
        ns.port
        if ns.port is not None
        else (os.environ.get("GEMINI_MCP_PORT") or file_cfg.get("port") or 8765)
    )
    http_path = ns.http_path or file_cfg.get("http_path") or "/mcp"
    sse_path = ns.sse_path or file_cfg.get("sse_path") or "/sse"
    messages_path = ns.messages_path or file_cfg.get("messages_path") or "/messages"

    auth_token: str | None = ns.auth_token
    if auth_token is None and ns.auth_token_file:
        tpath = Path(ns.auth_token_file).expanduser()
        if not tpath.is_file():
            raise FileNotFoundError(f"Auth token file not found: {tpath}")
        auth_token = tpath.read_text(encoding="utf-8-sig").strip()
    if auth_token is None:
        auth_token = os.environ.get("GEMINI_MCP_AUTH_TOKEN") or file_cfg.get("auth_token")

    origins = (
        tuple(_split_csv(ns.allow_origins))
        if ns.allow_origins
        else tuple(file_cfg.get("allowed_origins", DEFAULT_ALLOWED_ORIGINS))
    )
    extra_hosts = (
        tuple(_split_csv(ns.allow_hosts))
        if ns.allow_hosts
        else tuple(_split_csv(file_cfg.get("allowed_hosts")))
    )

    return MCPServerConfig(
        root_dir=Path(root_val),
        tasks_subdir=str(file_cfg.get("tasks_subdir", ns.tasks_subdir)),
        allowed_commands=set(cmds_raw),
        allow_git_write=bool(file_cfg.get("allow_git_write", ns.allow_git_write)),
        max_read_bytes=int(file_cfg.get("max_read_bytes", 512_000)),
        max_output_chars=int(file_cfg.get("max_output_chars", 32_000)),
        default_timeout_sec=int(file_cfg.get("max_timeout_sec", 30))
        if "default_timeout_sec" not in file_cfg
        else int(file_cfg.get("default_timeout_sec", 30)),
        max_timeout_sec=int(file_cfg.get("max_timeout_sec", 120)),
        transport=str(transport),
        host=str(host),
        port=port,
        http_path=str(http_path),
        sse_path=str(sse_path),
        messages_path=str(messages_path),
        auth_token=auth_token,
        public_base_url=str(ns.public_base_url or file_cfg.get("public_base_url", "")),
        oauth_client_id=str(ns.oauth_client_id or file_cfg.get("oauth_client_id", "")),
        oauth_client_secret=str(
            ns.oauth_client_secret or file_cfg.get("oauth_client_secret", "")
        ),
        allow_query_token=not bool(ns.disable_query_token or file_cfg.get("disable_query_token", False)),
        allow_path_token=not bool(ns.disable_path_token or file_cfg.get("disable_path_token", False)),
        allow_unauthenticated_remote=bool(
            ns.allow_unauthenticated_remote or file_cfg.get("allow_unauthenticated_remote", False)
        ),
        allowed_origins=origins,
        allowed_hosts=extra_hosts,
    )


def main(argv: list[str] | None = None) -> None:
    parser = build_mcp_arg_parser()
    ns = parser.parse_args(argv)
    if ns.generate_token:
        print(secrets.token_urlsafe(32))
        return
    cfg = load_mcp_config_from_args(argv)
    server = LocalMCPServer(cfg)
    if cfg.transport == "stdio":
        server.serve_stdio()
    else:
        server.serve_http()


if __name__ == "__main__":
    main()
