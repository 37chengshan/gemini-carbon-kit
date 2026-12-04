"""Windows GUI driver for the Gemini desktop app & general desktop workflows via CursorTouch/Windows-MCP.

Integrates upstream `CursorTouch/Windows-MCP` (https://github.com/CursorTouch/Windows-MCP,
MIT License, Python 3.14+, `uvx windows-mcp`) over standard MCP JSON-RPC 2.0 (`stdio` or
`streamable-http`) while preserving `gemini-carbon-kit`'s zero-dependency Python 3.10+ core.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO, Callable, Iterator

from .config import KitConfig
from .state import (
    TaskStore,
    approval_ok,
    build_task_footer,
    evaluate_task,
    running_tasks,
)
from .ui_driver import ui_file_lock


PROTOCOL_VERSION = "2025-03-26"

# Canonical action -> ordered candidate tool names across Windows-MCP v0.7+/v1.x and legacy <v0.7
CANONICAL_TOOL_CANDIDATES: dict[str, tuple[str, ...]] = {
    "snapshot": ("Snapshot", "State-Tool"),
    "screenshot": ("Screenshot", "Screenshot-Tool"),
    "click": ("Click", "Click-Tool"),
    "type": ("Type", "Type-Tool"),
    "shortcut": ("Shortcut", "Shortcut-Tool", "Key-Tool"),
    "app": ("App", "App-Tool", "Launch-Tool", "Resize-Tool"),
    "clipboard": ("Clipboard", "Clipboard-Tool"),
    "scroll": ("Scroll", "Scroll-Tool"),
    "move": ("Move", "Move-Tool", "Drag-Tool"),
    "wait": ("Wait", "Wait-Tool"),
    "wait_for": ("WaitFor", "Wait-For-Tool"),
    "control_status": ("ControlStatus", "Control-Status-Tool"),
}

SECRET_KEY_PATTERNS = re.compile(
    r"(token|secret|password|api[_-]?key|authorization|bearer)",
    re.IGNORECASE,
)

COORD_PAIR_RE = re.compile(r"\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)|\[\s*(-?\d+)\s*,\s*(-?\d+)\s*\]")
SIDEBAR_SUFFIX_RE = re.compile(r"[”\"],\s*([^,，]+)$|”，(\S+)$|\s+[—·|-]\s*([^—·|-]+)$")


class WindowsMCPError(RuntimeError):
    """Raised when Windows-MCP returns a protocol error, human-takeover block, or action failure."""

    def __init__(self, message: str, code: str = "WINDOWS_MCP_ERROR") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class WindowInfo:
    """Normalized window metadata parsed from Windows-MCP Snapshot / State-Tool output."""

    title: str
    app_name: str = ""
    status: str = ""
    handle: str = ""
    is_active: bool = False


@dataclass(frozen=True)
class UIElement:
    """Normalized interactive or informative UIA element from Windows-MCP Snapshot."""

    label: int | None
    name: str
    control_type: str
    app_name: str = ""
    coords: tuple[int, int] | None = None
    automation_id: str = ""
    value: str = ""
    shortcut: str = ""

    @property
    def role_lower(self) -> str:
        return self.control_type.strip().lower()


@dataclass
class WindowsUISnapshot:
    """Parsed desktop UI state returned by CursorTouch/Windows-MCP."""

    raw_text: str
    active_window: WindowInfo | None = None
    open_windows: list[WindowInfo] = field(default_factory=list)
    interactive_elements: list[UIElement] = field(default_factory=list)
    informative_texts: list[str] = field(default_factory=list)

    def find_element(self, pred: Callable[[UIElement], bool]) -> UIElement | None:
        return next((el for el in self.interactive_elements if pred(el)), None)

    def find_all(self, pred: Callable[[UIElement], bool]) -> list[UIElement]:
        return [el for el in self.interactive_elements if pred(el)]


class WindowsMCPToolMap:
    """Resolves canonical GUI actions to exact tool names and parameter schemas advertised by Windows-MCP."""

    def __init__(self, tools_schema: list[dict[str, Any]] | None = None) -> None:
        self._by_lower: dict[str, dict[str, Any]] = {}
        for item in tools_schema or []:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                self._by_lower[item["name"].strip().lower()] = item

    @property
    def has_schema(self) -> bool:
        return bool(self._by_lower)

    def available_names(self) -> list[str]:
        return [spec["name"] for spec in self._by_lower.values()]

    def resolve_name(self, action: str) -> str:
        candidates = CANONICAL_TOOL_CANDIDATES.get(action, (action,))
        if self._by_lower:
            for cand in candidates:
                hit = self._by_lower.get(cand.lower())
                if hit is not None:
                    return str(hit["name"])
        return candidates[0]

    def schema_properties(self, tool_name: str) -> dict[str, Any]:
        spec = self._by_lower.get(tool_name.strip().lower()) or {}
        input_schema = spec.get("inputSchema") if isinstance(spec.get("inputSchema"), dict) else {}
        props = input_schema.get("properties")
        return props if isinstance(props, dict) else {}

    def build_snapshot_args(
        self,
        use_vision: bool = False,
        use_dom: bool = False,
        display: list[int] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        name = self.resolve_name("snapshot")
        props = self.schema_properties(name)
        args: dict[str, Any] = {"use_vision": bool(use_vision)}
        if use_dom or "use_dom" in props:
            args["use_dom"] = bool(use_dom)
        if display is not None and (not props or "display" in props):
            args["display"] = list(display)
        return name, args

    def build_click_args(
        self,
        loc: tuple[int, int] | list[int] | None = None,
        label: int | None = None,
        button: str = "left",
        clicks: int = 1,
    ) -> tuple[str, dict[str, Any]]:
        name = self.resolve_name("click")
        props = self.schema_properties(name)
        args: dict[str, Any] = {"button": button, "clicks": int(clicks)}
        if label is not None and "label" in props and loc is None:
            args["label"] = int(label)
        elif loc is not None:
            args["loc"] = [int(loc[0]), int(loc[1])]
        elif label is not None:
            args["label"] = int(label)
        else:
            raise ValueError("Click requires either loc=(x, y) or label=<int>")
        return name, args

    def build_type_args(
        self,
        text: str,
        loc: tuple[int, int] | list[int] | None = None,
        label: int | None = None,
        clear: bool = False,
        press_enter: bool = False,
        caret_position: str = "idle",
    ) -> tuple[str, dict[str, Any]]:
        name = self.resolve_name("type")
        props = self.schema_properties(name)
        args: dict[str, Any] = {"text": text, "clear": bool(clear)}
        if loc is not None:
            args["loc"] = [int(loc[0]), int(loc[1])]
        elif label is not None and (not props or "label" in props):
            args["label"] = int(label)
        if not props or "press_enter" in props:
            args["press_enter"] = bool(press_enter)
        if caret_position != "idle" and (not props or "caret_position" in props):
            args["caret_position"] = caret_position
        return name, args

    def build_shortcut_args(self, shortcut: str | list[str]) -> tuple[str, dict[str, Any]]:
        name = self.resolve_name("shortcut")
        props = self.schema_properties(name)
        sc_prop = props.get("shortcut") if isinstance(props.get("shortcut"), dict) else {}
        expects_array = sc_prop.get("type") == "array"
        if isinstance(shortcut, list):
            keys = [str(k).strip() for k in shortcut if str(k).strip()]
            val: Any = keys if expects_array else "+".join(keys)
        else:
            raw = shortcut.strip()
            val = [p.strip() for p in raw.split("+") if p.strip()] if expects_array else raw
        if name.lower() == "key-tool" and "key" in props and "shortcut" not in props:
            return name, {"key": val if isinstance(val, str) else "+".join(val)}
        return name, {"shortcut": val}

    def build_app_args(
        self,
        mode: str,
        name: str | None = None,
        window_loc: list[int] | None = None,
        window_size: list[int] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        tool_name = self.resolve_name("app")
        tl = tool_name.lower()
        if tl == "launch-tool":
            return tool_name, {"name": name or ""}
        if tl == "resize-tool":
            r_args: dict[str, Any] = {}
            if name:
                r_args["name"] = name
            if window_loc is not None:
                r_args["loc"] = list(window_loc)
            if window_size is not None:
                r_args["size"] = list(window_size)
            return tool_name, r_args

        args: dict[str, Any] = {"mode": mode}
        if name is not None:
            args["name"] = name
        if window_loc is not None:
            args["window_loc"] = list(window_loc)
        if window_size is not None:
            args["window_size"] = list(window_size)
        return tool_name, args

    def build_clipboard_args(self, mode: str, text: str | None = None) -> tuple[str, dict[str, Any]]:
        tool_name = self.resolve_name("clipboard")
        props = self.schema_properties(tool_name)
        mode_prop = props.get("mode") if isinstance(props.get("mode"), dict) else {}
        enum_vals = [str(x).lower() for x in (mode_prop.get("enum") or [])]

        norm = mode.strip().lower()
        if norm in ("get", "paste"):
            chosen_mode = "paste" if ("paste" in enum_vals and "get" not in enum_vals) else (
                "get" if "get" in enum_vals else ("paste" if tool_name.endswith("-Tool") else "get")
            )
            return tool_name, {"mode": chosen_mode}

        chosen_mode = "copy" if ("copy" in enum_vals and "set" not in enum_vals) else (
            "set" if "set" in enum_vals else ("copy" if tool_name.endswith("-Tool") else "set")
        )
        return tool_name, {"mode": chosen_mode, "text": text or ""}

    def build_wait_args(self, duration: float) -> tuple[str, dict[str, Any]]:
        tool_name = self.resolve_name("wait")
        props = self.schema_properties(tool_name)
        dur_prop = props.get("duration") if isinstance(props.get("duration"), dict) else {}
        val: int | float = (
            max(1, int(round(duration))) if dur_prop.get("type") == "integer" else float(duration)
        )
        return tool_name, {"duration": val}


class WindowsMCPClient:
    """Zero-dependency MCP JSON-RPC 2.0 client for CursorTouch/Windows-MCP (stdio & Streamable HTTP)."""

    def __init__(
        self,
        transport: str = "stdio",
        command: str = "uvx",
        args: list[str] | None = None,
        url: str = "",
        token: str = "",
        timeout_sec: float = 30.0,
        env_overrides: dict[str, str] | None = None,
        urlopen_fn: Callable[..., Any] | None = None,
        stdio_streams: tuple[BinaryIO, BinaryIO] | None = None,
        framing: str = "newline",
    ) -> None:
        self.transport = (transport or "stdio").strip().lower()
        self.command = command
        self.args = list(args) if args is not None else ["windows-mcp", "serve"]
        self.url = url or ("http" + "://127.0.0.1:8000/mcp")
        self._token = token
        self.timeout_sec = float(timeout_sec)
        self.env_overrides = dict(env_overrides or {})
        self._urlopen = urlopen_fn or urllib.request.urlopen
        self._proc: subprocess.Popen[bytes] | None = None
        self._instream: BinaryIO | None = stdio_streams[0] if stdio_streams else None
        self._outstream: BinaryIO | None = stdio_streams[1] if stdio_streams else None
        self._framing = framing
        self._session_id: str | None = None
        self._next_id = 1
        self._lock = threading.Lock()
        self._initialized = False
        self.tool_map = WindowsMCPToolMap()

    def __enter__(self) -> WindowsMCPClient:
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _alloc_id(self) -> int:
        req_id = self._next_id
        self._next_id += 1
        return req_id

    def connect(self) -> None:
        """Start transport (if needed), perform MCP initialize handshake, and cache tools/list."""
        if self._initialized:
            return
        if self.transport == "stdio" and self._instream is None and self._outstream is None:
            env = dict(os.environ)
            env.setdefault("PYTHONUTF8", "1")
            env.setdefault("PYTHONIOENCODING", "utf-8")
            env.setdefault("WINDOWS_MCP_DISABLE_FLASH", "1")
            env.setdefault("WINDOWS_MCP_MERGE_WORD_NODES", "1")
            env.update(self.env_overrides)
            popen_kwargs: dict[str, Any] = {}
            if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
                popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            try:
                self._proc = subprocess.Popen(
                    [self.command, *self.args],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=env,
                    **popen_kwargs,
                )
            except FileNotFoundError as exc:
                raise WindowsMCPError(
                    f"Windows-MCP launcher '{self.command}' not found. "
                    "Run scripts/setup-windows-mcp.ps1 to verify uv / Python 3.14+.",
                    code="LAUNCHER_NOT_FOUND",
                ) from exc
            assert self._proc.stdout is not None and self._proc.stdin is not None
            self._instream = self._proc.stdout
            self._outstream = self._proc.stdin

        elif self.transport not in ("stdio", "streamable-http", "http"):
            raise ValueError(
                f"Unsupported Windows-MCP transport '{self.transport}'; use 'stdio' or 'streamable-http'"
            )

        self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "gemini-carbon-kit", "version": "0.1.0"},
            },
        )
        self.notify("notifications/initialized", {})
        tools_res = self.request("tools/list", {})
        tools_list = tools_res.get("tools") if isinstance(tools_res, dict) else []
        if isinstance(tools_list, list):
            self.tool_map = WindowsMCPToolMap(tools_list)
        self._initialized = True

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        self._initialized = False
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        with self._lock:
            if self.transport == "stdio":
                assert self._outstream is not None
                self._write_stdio_frame(self._outstream, payload)
            else:
                self._post_http(payload, expect_response=False)

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            req_id = self._alloc_id()
            payload: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
                "params": params or {},
            }
            if self.transport == "stdio":
                resp = self._exchange_stdio(payload, req_id)
            else:
                resp = self._post_http(payload, expect_response=True)

        if not isinstance(resp, dict):
            raise WindowsMCPError(f"Invalid JSON-RPC response from Windows-MCP: {resp!r}")
        if "error" in resp and resp["error"] is not None:
            err = resp["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise WindowsMCPError(f"Windows-MCP RPC error in {method}: {msg}", code="RPC_ERROR")
        result = resp.get("result")
        return result if isinstance(result, dict) else {"value": result}

    def _write_stdio_frame(self, writer: BinaryIO, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if self._framing == "content-length":
            writer.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
        else:
            writer.write(raw + b"\n")
        writer.flush()

    def _read_stdio_frame(self, reader: BinaryIO) -> dict[str, Any]:
        while True:
            line = reader.readline()
            if not line:
                stderr_tail = ""
                if self._proc and self._proc.stderr:
                    try:
                        stderr_tail = self._proc.stderr.read(600).decode("utf-8", errors="replace").strip()
                    except Exception:
                        stderr_tail = ""
                extra = f" ({stderr_tail})" if stderr_tail else ""
                raise WindowsMCPError(
                    f"Windows-MCP stdio stream closed unexpectedly{extra}",
                    code="CONNECTION_CLOSED",
                )
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.lower().startswith(b"content-length:"):
                length = int(stripped.split(b":", 1)[1].strip())
                while True:
                    hdr = reader.readline()
                    if not hdr or hdr in (b"\r\n", b"\n"):
                        break
                body = reader.read(length)
                return json.loads(body.decode("utf-8"))
            try:
                return json.loads(stripped.decode("utf-8"))
            except json.JSONDecodeError:
                # Skip non-JSON startup banner lines if emitted by wrapper tools
                continue

    def _exchange_stdio(self, payload: dict[str, Any], expected_id: int) -> dict[str, Any]:
        assert self._outstream is not None and self._instream is not None
        self._write_stdio_frame(self._outstream, payload)
        # Skip server-initiated notifications until matching response id arrives
        for _ in range(64):
            msg = self._read_stdio_frame(self._instream)
            if isinstance(msg, dict) and msg.get("id") == expected_id:
                return msg
        raise WindowsMCPError("Too many unmatched stdio messages waiting for RPC response")

    def _post_http(self, payload: dict[str, Any], expect_response: bool = True) -> dict[str, Any] | None:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id

        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            resp = self._urlopen(req, timeout=self.timeout_sec)
            try:
                status = getattr(resp, "status", 200)
                resp_headers = dict(getattr(resp, "headers", {}) or {})
                body = resp.read()
            finally:
                close_fn = getattr(resp, "close", None)
                if callable(close_fn):
                    close_fn()
        except urllib.error.HTTPError as exc:
            detail = exc.read(400).decode("utf-8", errors="replace")
            raise WindowsMCPError(
                f"Windows-MCP HTTP {exc.code}: {detail}",
                code=f"HTTP_{exc.code}",
            ) from exc
        except Exception as exc:
            raise WindowsMCPError(
                f"Windows-MCP HTTP connection failed ({type(exc).__name__})",
                code="HTTP_CONNECT_ERROR",
            ) from exc

        sid = next((v for k, v in resp_headers.items() if k.lower() == "mcp-session-id"), None)
        if sid:
            self._session_id = sid

        if not expect_response or status == 202 or not body:
            return None

        ctype = next((v for k, v in resp_headers.items() if k.lower() == "content-type"), "")
        if "text/event-stream" in ctype.lower():
            data_lines = [
                ln[5:].lstrip()
                for ln in body.decode("utf-8", errors="replace").splitlines()
                if ln.startswith("data:")
            ]
            if not data_lines:
                raise WindowsMCPError("Empty SSE stream from Windows-MCP HTTP server")
            return json.loads(data_lines[-1])
        return json.loads(body.decode("utf-8"))

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        """Invoke an MCP tool on Windows-MCP and return its extracted text output."""
        if not self._initialized:
            self.connect()
        res = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        is_err = bool(res.get("isError"))
        content = res.get("content") if isinstance(res.get("content"), list) else []
        texts = [
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        joined = "\n".join(t for t in texts if t).strip()
        if not joined and "structuredContent" in res:
            joined = json.dumps(res["structuredContent"], ensure_ascii=False)

        if "CONTROL_DENIED" in joined:
            raise WindowsMCPError(
                f"Desktop control denied by user during {name}: {joined[:240]}",
                code="CONTROL_DENIED",
            )
        if "USER_CONTROL" in joined:
            raise WindowsMCPError(
                f"User took over desktop control during {name}: {joined[:240]}",
                code="USER_CONTROL",
            )
        if is_err:
            raise WindowsMCPError(
                f"Windows-MCP tool '{name}' failed: {joined[:300] or res}",
                code="TOOL_ERROR",
            )
        return joined

    # High-level canonical wrappers across Windows-MCP v0.7+/v1.x and legacy -Tool versions
    def snapshot(
        self,
        use_vision: bool = False,
        use_dom: bool = False,
        display: list[int] | None = None,
    ) -> WindowsUISnapshot:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_snapshot_args(
            use_vision=use_vision,
            use_dom=use_dom,
            display=display,
        )
        raw = self.call_tool(tname, targs)
        return parse_windows_snapshot(raw)

    def click(
        self,
        loc: tuple[int, int] | list[int] | None = None,
        label: int | None = None,
        button: str = "left",
        clicks: int = 1,
    ) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_click_args(
            loc=loc, label=label, button=button, clicks=clicks
        )
        return self.call_tool(tname, targs)

    def type_text(
        self,
        text: str,
        loc: tuple[int, int] | list[int] | None = None,
        label: int | None = None,
        clear: bool = False,
        press_enter: bool = False,
        caret_position: str = "idle",
    ) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_type_args(
            text=text,
            loc=loc,
            label=label,
            clear=clear,
            press_enter=press_enter,
            caret_position=caret_position,
        )
        return self.call_tool(tname, targs)

    def shortcut(self, keys: str | list[str]) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_shortcut_args(keys)
        return self.call_tool(tname, targs)

    def app(
        self,
        mode: str = "launch",
        name: str | None = None,
        window_loc: list[int] | None = None,
        window_size: list[int] | None = None,
    ) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_app_args(
            mode=mode,
            name=name,
            window_loc=window_loc,
            window_size=window_size,
        )
        return self.call_tool(tname, targs)

    def clipboard_get(self) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_clipboard_args("get")
        return self.call_tool(tname, targs)

    def clipboard_set(self, text: str) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_clipboard_args("set", text=text)
        return self.call_tool(tname, targs)

    def wait(self, duration: float) -> str:
        if not self._initialized:
            self.connect()
        tname, targs = self.tool_map.build_wait_args(duration)
        return self.call_tool(tname, targs)


@contextlib.contextmanager
def open_windows_mcp_client(
    config: KitConfig,
    client: WindowsMCPClient | None = None,
) -> Iterator[WindowsMCPClient]:
    """Yield an injected WindowsMCPClient (left open) or create and close one from KitConfig."""
    if client is not None:
        if not client._initialized:
            client.connect()
        yield client
        return

    managed = WindowsMCPClient(
        transport=config.windows_mcp_transport,
        command=config.windows_mcp_command,
        args=config.windows_mcp_args,
        url=config.windows_mcp_url,
        token=config.load_windows_mcp_token(),
        timeout_sec=config.windows_mcp_timeout_sec,
    )
    try:
        managed.connect()
        yield managed
    finally:
        managed.close()


def _extract_coords(text: str) -> tuple[int, int] | None:
    m = COORD_PAIR_RE.search(text)
    if not m:
        return None
    if m.group(1) is not None:
        return int(m.group(1)), int(m.group(2))
    return int(m.group(3)), int(m.group(4))


def _parse_pipe_or_tab_element(line: str) -> UIElement | None:
    """Parse pipe-delimited, tab-delimited, or key=value interactive element rows from Windows-MCP."""
    stripped = line.strip()
    if not stripped or stripped.startswith(("---", "===", "# ", "## ")):
        return None

    # Format A: Label: 12, App: Gemini, ControlType: Button, Name: New chat, Coordinates: (120, 84)
    if "Coordinates:" in stripped or ("Label:" in stripped and "Name:" in stripped):
        kv: dict[str, str] = {}
        field_pat = (
            r"(Label|Id|ID|App|Window|ControlType|Type|Role|Name|Value|AutomationId|Shortcut|Coordinates)"
            r"\s*:\s*(.+?)"
            r"(?=\s*,\s*(?:Label|Id|ID|App|Window|ControlType|Type|Role|Name|Value|AutomationId|Shortcut|Coordinates)\s*:|$)"
        )
        for m in re.finditer(field_pat, stripped):
            val_raw = m.group(2).strip()
            if len(val_raw) >= 2 and val_raw[0] == val_raw[-1] and val_raw[0] in ("'", '"'):
                val_raw = val_raw[1:-1]
            kv[m.group(1).lower()] = val_raw
        coords = _extract_coords(kv.get("coordinates", stripped))
        raw_lbl = kv.get("label") or kv.get("id") or ""
        lbl = int(raw_lbl) if raw_lbl.isdigit() else None
        return UIElement(
            label=lbl,
            name=kv.get("name", ""),
            control_type=kv.get("controltype") or kv.get("type") or kv.get("role") or "Control",
            app_name=kv.get("app") or kv.get("window") or "",
            coords=coords,
            automation_id=kv.get("automationid", ""),
            value=kv.get("value", ""),
            shortcut=kv.get("shortcut", ""),
        )

    # Format B: Markdown / pipe / tab table row: | 4 | Gemini | Button | New chat | (140, 92) | ...
    delim = "|" if "|" in stripped else ("\t" if "\t" in stripped else None)
    if delim is not None:
        cells = [c.strip() for c in stripped.strip("|").split(delim)]
        if len(cells) >= 3:
            first_clean = cells[0].lstrip("#[(").rstrip("])")
            if first_clean.lower() in ("id", "label", "#", "index", "name", "title"):
                return None
            if all(set(c) <= {"-", ":"} for c in cells if c):
                return None
            lbl = int(first_clean) if first_clean.isdigit() else None
            coords = _extract_coords(stripped)
            if lbl is not None or coords is not None:
                # Common column layouts in Windows-MCP:
                #   5+ cols: id | app | control_type | name | coords | [shortcut/automation_id]
                #   4 cols : id | control_type | name | coords
                #   3 cols : control_type | name | coords
                if len(cells) >= 5 and lbl is not None:
                    app_name = cells[1]
                    ctrl = cells[2]
                    el_name = cells[3]
                    extra_aid = cells[5] if len(cells) >= 6 and not _extract_coords(cells[5]) else ""
                elif len(cells) == 4 and lbl is not None:
                    app_name = ""
                    ctrl = cells[1]
                    el_name = cells[2]
                    extra_aid = ""
                else:
                    app_name = ""
                    ctrl = cells[0]
                    el_name = cells[1]
                    extra_aid = ""
                return UIElement(
                    label=lbl,
                    name=el_name.strip("'\""),
                    control_type=ctrl.strip("'\""),
                    app_name=app_name.strip("'\""),
                    coords=coords,
                    automation_id=extra_aid.strip("'\""),
                )

    # Format C: [4] Button "New chat" (140, 92) or 4. [Button] New chat @(140, 92)
    m_inline = re.match(
        r"^(?:\[?(\d+)\]?[.)]?\s+)?\[?([A-Za-z]+Control|[A-Za-z]+)\]?\s+['\"]?(.+?)['\"]?\s*@?\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)\s*$",
        stripped,
    )
    if m_inline:
        return UIElement(
            label=int(m_inline.group(1)) if m_inline.group(1) else None,
            control_type=m_inline.group(2),
            name=m_inline.group(3).strip(),
            coords=(int(m_inline.group(4)), int(m_inline.group(5))),
        )
    return None


def parse_windows_snapshot(raw_text: str) -> WindowsUISnapshot:
    """Parse Windows-MCP Snapshot / State-Tool output (text or JSON) into WindowsUISnapshot."""
    stripped = (raw_text or "").strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
            if isinstance(data, dict):
                active_raw = data.get("active_window") or data.get("active_app")
                active_win = None
                if isinstance(active_raw, dict):
                    active_win = WindowInfo(
                        title=str(active_raw.get("title") or active_raw.get("name") or ""),
                        app_name=str(active_raw.get("app") or active_raw.get("process") or ""),
                        status=str(active_raw.get("status") or ""),
                        handle=str(active_raw.get("handle") or ""),
                        is_active=True,
                    )
                elif isinstance(active_raw, str) and active_raw:
                    active_win = WindowInfo(title=active_raw, is_active=True)

                open_wins: list[WindowInfo] = []
                for w in data.get("open_windows") or data.get("windows") or []:
                    if isinstance(w, dict):
                        open_wins.append(
                            WindowInfo(
                                title=str(w.get("title") or w.get("name") or ""),
                                app_name=str(w.get("app") or w.get("process") or ""),
                                status=str(w.get("status") or ""),
                                handle=str(w.get("handle") or ""),
                            )
                        )
                elems: list[UIElement] = []
                for el in data.get("interactive_elements") or data.get("elements") or []:
                    if isinstance(el, dict):
                        loc = el.get("coords") or el.get("loc")
                        coords = (
                            (int(loc[0]), int(loc[1]))
                            if isinstance(loc, (list, tuple)) and len(loc) >= 2
                            else None
                        )
                        raw_l = el.get("label", el.get("id"))
                        elems.append(
                            UIElement(
                                label=int(raw_l) if isinstance(raw_l, int) or str(raw_l).isdigit() else None,
                                name=str(el.get("name") or ""),
                                control_type=str(el.get("control_type") or el.get("role") or "Control"),
                                app_name=str(el.get("app") or ""),
                                coords=coords,
                                automation_id=str(el.get("automation_id") or ""),
                                value=str(el.get("value") or ""),
                            )
                        )
                texts = [str(x) for x in (data.get("informative_texts") or data.get("texts") or [])]
                return WindowsUISnapshot(
                    raw_text=raw_text,
                    active_window=active_win,
                    open_windows=open_wins,
                    interactive_elements=elems,
                    informative_texts=texts,
                )
        except json.JSONDecodeError:
            pass

    active_window: WindowInfo | None = None
    open_windows: list[WindowInfo] = []
    interactive: list[UIElement] = []
    informative: list[str] = []

    section = ""
    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower().rstrip(":")
        if low in (
            "active window",
            "active app",
            "active application",
            "foreground window",
        ) or low.startswith(("active window:", "active app:", "active application:")):
            section = "active_window"
            if ":" in s and s.split(":", 1)[1].strip():
                val = s.split(":", 1)[1].strip()
                if val.lower() not in ("none", "null", "n/a"):
                    active_window = WindowInfo(title=val, app_name=val, is_active=True)
            continue
        if any(
            low.startswith(h)
            for h in ("opened windows", "open windows", "opened apps", "open apps", "other windows")
        ):
            section = "open_windows"
            continue
        if any(
            low.startswith(h)
            for h in ("interactive elements", "list of interactive elements", "ui elements")
        ):
            section = "interactive"
            continue
        if any(
            low.startswith(h)
            for h in ("informative elements", "textual elements", "list of informative elements")
        ):
            section = "informative"
            continue
        if any(low.startswith(h) for h in ("scrollable elements", "list of scrollable elements")):
            section = "scrollable"
            continue

        if section == "active_window" and active_window is None:
            if s.lower() not in ("none", "null"):
                cells = [c.strip() for c in s.strip("|").split("|")] if "|" in s else [s]
                if cells[0].lower() not in ("name", "title", "---"):
                    active_window = WindowInfo(
                        title=cells[0],
                        app_name=cells[1] if len(cells) > 1 else cells[0],
                        status=cells[2] if len(cells) > 2 else "",
                        is_active=True,
                    )
            continue

        if section == "open_windows":
            if s.lower() in ("none", "no open windows"):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")] if "|" in s else [s.lstrip("-* ")]
            if cells and cells[0].lower() not in ("name", "title") and not set(cells[0]) <= {"-"}:
                open_windows.append(
                    WindowInfo(
                        title=cells[0],
                        app_name=cells[1] if len(cells) > 1 else "",
                        status=cells[2] if len(cells) > 2 else "",
                    )
                )
            continue

        if section == "informative":
            if s.lower() not in ("none",):
                informative.append(s.lstrip("-* "))
            continue

        parsed_el = _parse_pipe_or_tab_element(s)
        if parsed_el is not None:
            if section != "scrollable":
                interactive.append(parsed_el)
        elif section == "interactive" and not s.startswith(("|", "-")):
            informative.append(s)

    return WindowsUISnapshot(
        raw_text=raw_text,
        active_window=active_window,
        open_windows=open_windows,
        interactive_elements=interactive,
        informative_texts=informative,
    )


def _stable_conv_id(title_head: str, automation_id: str = "") -> str:
    if automation_id.startswith("sidebar.conversation."):
        return automation_id.split(".")[-1]
    digest = hashlib.sha1(title_head.encode("utf-8")).hexdigest()[:10]
    return f"win-{digest}"


def conversations(snapshot: WindowsUISnapshot) -> dict[str, tuple[str, str]]:
    """Extract {conv_id: (title, status)} from Windows Gemini sidebar elements."""
    out: dict[str, tuple[str, str]] = {}
    for el in snapshot.interactive_elements:
        aid = el.automation_id.strip()
        name = el.name.strip()
        if not name:
            continue

        is_conv_aid = aid.startswith("sidebar.conversation.")
        m_suffix = SIDEBAR_SUFFIX_RE.search(name)
        suffix = ""
        if m_suffix:
            suffix = (m_suffix.group(1) or m_suffix.group(2) or m_suffix.group(3) or "").strip()

        # Sidebar conversation entries either carry sidebar.conversation.<id> or are
        # ListItem / Button / Hyperlink rows carrying a recognized status or conversation quote
        is_sidebar_row = is_conv_aid or (
            el.role_lower in ("listitem", "treeitem", "hyperlink", "button", "custom")
            and bool(suffix)
            and (
                name.startswith(('"', "“"))
                or any(
                    tok in suffix
                    for tok in (
                        "进行中",
                        "准备就绪",
                        "需要",
                        "确认",
                        "In progress",
                        "Ready",
                        "Running",
                        "Allow",
                        "Attention",
                        "Waiting",
                    )
                )
            )
        )
        if not is_sidebar_row:
            continue

        head = name[: m_suffix.start()].strip(' "“”') if m_suffix else name[:60]
        cid = _stable_conv_id(head or name[:40], aid)
        out[cid] = (name[:60], suffix)
    return out


def focus_or_launch_app(
    config: KitConfig,
    client: WindowsMCPClient,
) -> str:
    """Bring the Windows Gemini app to the foreground via App(switch) or App(launch)."""
    try:
        client.app(mode="switch", name=config.app_name)
        return "switched"
    except WindowsMCPError:
        client.app(mode="launch", name=config.app_name)
        time.sleep(1.5)
        return "launched"


def snap(
    config: KitConfig,
    *_extra: str,
    tries: int = 4,
    client: WindowsMCPClient | None = None,
) -> WindowsUISnapshot:
    """Capture a Windows UIA desktop snapshot via CursorTouch/Windows-MCP."""
    last_err: Exception | None = None
    with open_windows_mcp_client(config, client) as mcp:
        for attempt in range(max(1, tries)):
            try:
                return mcp.snapshot(use_vision=config.windows_mcp_use_vision)
            except WindowsMCPError as exc:
                last_err = exc
                if exc.code in ("CONTROL_DENIED", "USER_CONTROL", "LAUNCHER_NOT_FOUND"):
                    raise
                if attempt + 1 < tries:
                    time.sleep(0.6)
    raise RuntimeError(f"Windows-MCP snapshot failed: {last_err}")


def _click_element(mcp: WindowsMCPClient, el: UIElement, what: str) -> None:
    if el.coords is not None:
        mcp.click(loc=el.coords, button="left", clicks=1)
    elif el.label is not None:
        mcp.click(label=el.label, button="left", clicks=1)
    else:
        raise RuntimeError(f"Element '{what}' ({el.name}) has neither coordinates nor label")


def _find_composer_box(snapshot: WindowsUISnapshot, config: KitConfig) -> UIElement | None:
    labels = config.ui_labels
    edit_roles = {"edit", "document", "textfield", "text", "custom"}
    # Prefer explicit placeholder match first
    by_placeholder = snapshot.find_element(
        lambda e: e.role_lower in edit_roles
        and any(ph.lower() in e.name.lower() for ph in labels.composer_placeholders)
    )
    if by_placeholder is not None:
        return by_placeholder

    # Otherwise pick the primary non-search Edit/Document control
    return snapshot.find_element(
        lambda e: e.role_lower in ("edit", "document", "textfield")
        and not e.automation_id.startswith("sidebar")
        and e.name not in labels.search_folder_placeholder
    )


def _find_send_button(snapshot: WindowsUISnapshot, config: KitConfig) -> UIElement | None:
    labels = config.ui_labels
    targets_lower = {s.lower() for s in labels.send_button_names}
    return snapshot.find_element(
        lambda e: (
            e.automation_id.lower() in targets_lower
            or (
                e.role_lower in ("button", "custom", "splitbutton")
                and e.name.strip().lower() in targets_lower
            )
        )
    )


def _inject_prompt_text(
    config: KitConfig,
    mcp: WindowsMCPClient,
    box: UIElement,
    full_prompt: str,
) -> None:
    """Inject multi-line / CJK prompt into composer safely (clipboard paste or Type tool)."""
    if config.windows_use_clipboard_paste:
        saved_clip: str | None = None
        try:
            saved_clip = mcp.clipboard_get()
        except WindowsMCPError:
            saved_clip = None

        try:
            mcp.clipboard_set(full_prompt)
            _click_element(mcp, box, "composer-box")
            mcp.shortcut("ctrl+v")
            return
        except WindowsMCPError:
            pass
        finally:
            if saved_clip is not None:
                try:
                    mcp.clipboard_set(saved_clip)
                except WindowsMCPError:
                    pass

    mcp.type_text(
        text=full_prompt,
        loc=box.coords,
        label=box.label,
        clear=False,
        press_enter=False,
    )


def pick_folder(
    config: KitConfig,
    folder: str,
    client: WindowsMCPClient | None = None,
) -> str:
    """Attach folder if Windows Gemini exposes a folder selector; otherwise delegate to gemini-local-mcp."""
    labels = config.ui_labels
    base = os.path.basename(folder.rstrip("\\/"))
    with open_windows_mcp_client(config, client) as mcp:
        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        chip = state.find_element(lambda e: e.role_lower == "button" and e.name == base)
        if chip is not None:
            return "kept"
        folder_btn = state.find_element(
            lambda e: e.role_lower in ("button", "menuitem") and e.name in labels.folder_button
        )
        if folder_btn is None:
            # Windows Gemini Desktop currently relies on Dual-MCP (--root via gemini-local-mcp)
            return "mcp-root"
        _click_element(mcp, folder_btn, "folder-selector")
        time.sleep(0.6)
        menu = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        recent = menu.find_element(lambda e: folder in (e.name, e.value) or base == e.name)
        if recent is not None:
            _click_element(mcp, recent, "recent-folder")
            return "recent"
        mcp.shortcut("escape")
        return "mcp-root"


def start_task(
    config: KitConfig,
    folder: str,
    prompt: str,
    task_id: str | None = None,
    client: WindowsMCPClient | None = None,
) -> dict[str, Any]:
    """Start a new Gemini task on Windows via CursorTouch/Windows-MCP. Caller holds ui_file_lock."""
    store = TaskStore(config)
    labels = config.ui_labels
    if not Path(folder).is_dir():
        raise RuntimeError(f"no such folder: {folder}")

    tid = task_id or time.strftime("g%m%d-%H%M%S")
    if store.load(tid):
        raise RuntimeError(f"task id {tid} already exists")

    with open_windows_mcp_client(config, client) as mcp:
        focus_or_launch_app(config, mcp)
        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        convs = conversations(state)
        active = running_tasks(store, convs)
        if len(active) >= config.max_running:
            active_ids = ", ".join(t["id"] for t in active)
            raise RuntimeError(
                f"busy: {len(active)} running ({active_ids}); max {config.max_running}"
            )

        before = set(convs)
        new_btn = state.find_element(
            lambda e: e.role_lower in ("button", "hyperlink", "menuitem", "custom")
            and e.name in labels.new_chat
        )
        if new_btn is not None:
            _click_element(mcp, new_btn, "new-chat")
        else:
            mcp.shortcut("ctrl+shift+o")
        time.sleep(0.6)

        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        task_mode_targets = {n.lower() for n in labels.task_mode_names}
        mode_btn = state.find_element(
            lambda e: e.automation_id.lower() in task_mode_targets
            or (e.role_lower in ("button", "radiobutton", "tabitem") and e.name.lower() in task_mode_targets)
        )
        if mode_btn is not None:
            _click_element(mcp, mode_btn, "task-mode")
            time.sleep(0.4)
            state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)

        if config.model_prefix:
            model_el = state.find_element(lambda e: e.automation_id == "tab_stop_model_selector")
            if model_el is not None and not model_el.name.startswith(config.model_prefix):
                raise RuntimeError(
                    f"selected model does not start with '{config.model_prefix}': {model_el.name}"
                )

        how = pick_folder(config, folder, client=mcp)
        tasks_dir = config.resolve_tasks_dir(folder)
        tasks_dir.mkdir(parents=True, exist_ok=True)
        report_path = tasks_dir / f"{tid}.md"
        status_path = tasks_dir / f"{tid}.status.json"

        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        box = _find_composer_box(state, config)
        if box is None:
            raise RuntimeError("composer input box not found in Windows Gemini window")

        full_prompt = prompt.rstrip() + build_task_footer(
            task_id=tid,
            report_path=report_path,
            status_path=status_path,
            dev_env_prefix=config.dev_env_prefix,
            orchestrator_name=config.orchestrator_name,
            windows_workspace_mcp=(
                config.windows_workspace_mcp_name if how == "mcp-root" else ""
            ),
            workspace_folder=folder,
        )
        _inject_prompt_text(config, mcp, box, full_prompt)
        time.sleep(0.3)

        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        send_btn = _find_send_button(state, config)
        if send_btn is not None:
            _click_element(mcp, send_btn, "send")
        else:
            mcp.shortcut("enter")

        conv = None
        for _ in range(10):
            time.sleep(0.5)
            after_convs = conversations(mcp.snapshot(use_vision=config.windows_mcp_use_vision))
            new_keys = [k for k in after_convs if k not in before]
            if new_keys:
                conv = new_keys[0]
                break

        leave_state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        leave_btn = leave_state.find_element(
            lambda e: e.role_lower in ("button", "hyperlink", "custom")
            and e.name in labels.new_chat
        )
        if leave_btn is not None:
            _click_element(mcp, leave_btn, "leave-to-new-chat")

    record = {
        "id": tid,
        "folder": folder,
        "conv": conv,
        "platform": "windows",
        "driver": "windows-mcp",
        "started": time.time(),
        "folder_pick": how,
        "report_path": str(report_path),
        "status_path": str(status_path),
        "prompt_head": prompt.strip()[:120],
    }
    store.save(record)
    return {
        "ok": True,
        "id": tid,
        "conv": conv,
        "platform": "windows",
        "driver": "windows-mcp",
        "report": str(report_path),
        "folder_pick": how,
    }


def pump_queue(
    config: KitConfig,
    client: WindowsMCPClient | None = None,
) -> list[str]:
    """Dispatch queued tasks on Windows while concurrency slots are available."""
    store = TaskStore(config)
    started: list[str] = []
    with ui_file_lock(config.ui_lock_file):
        with open_windows_mcp_client(config, client) as mcp:
            for qpath, job in store.queued_jobs():
                cur_convs = conversations(mcp.snapshot(use_vision=config.windows_mcp_use_vision))
                if len(running_tasks(store, cur_convs)) >= config.max_running:
                    break
                try:
                    start_task(config, job["folder"], job["prompt"], job["id"], client=mcp)
                    started.append(job["id"])
                    qpath.unlink(missing_ok=True)
                except RuntimeError as exc:
                    job["last_error"] = str(exc)
                    qpath.write_text(
                        json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                    )
                    try:
                        mcp.shortcut("escape")
                    except WindowsMCPError:
                        pass
                    break
    return started


def _find_conversation_element(snapshot: WindowsUISnapshot, task: dict[str, Any]) -> UIElement | None:
    target_conv = str(task.get("conv") or "")
    prompt_head = str(task.get("prompt_head") or "").strip()[:32]
    for el in snapshot.interactive_elements:
        if target_conv and el.automation_id == f"sidebar.conversation.{target_conv}":
            return el
        m_suffix = SIDEBAR_SUFFIX_RE.search(el.name)
        head = el.name[: m_suffix.start()].strip(' "“”') if m_suffix else el.name[:60]
        if target_conv and _stable_conv_id(head or el.name[:40], el.automation_id) == target_conv:
            return el
        if prompt_head and prompt_head in el.name:
            return el
    return None


def handle_attention(
    config: KitConfig,
    task: dict[str, Any],
    client: WindowsMCPClient | None = None,
) -> tuple[bool, str]:
    """Inspect a blocked Windows Gemini conversation and click Allow only if approval_ok() passes."""
    labels = config.ui_labels
    with open_windows_mcp_client(config, client) as mcp:
        focus_or_launch_app(config, mcp)
        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        row = _find_conversation_element(state, task)
        if row is not None:
            _click_element(mcp, row, "conversation-row")
            time.sleep(0.8)
            state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)

        allow = state.find_element(
            lambda e: e.automation_id in ("tab_stop_允许", "tab_stop_Allow")
            or (e.role_lower == "button" and e.name in labels.allow_button)
        )
        note = "no approval card"
        if allow is not None:
            texts = list(state.informative_texts) + [
                e.name for e in state.interactive_elements if e.role_lower in ("text", "statictext")
            ]
            idx = next(
                (
                    k
                    for k, txt in enumerate(texts)
                    if any(txt.startswith(pfx) for pfx in labels.approval_prompt_prefixes)
                ),
                None,
            )
            detail = " ".join(texts[idx : idx + 6]) if idx is not None else " ".join(texts[-12:])
            ok, why = approval_ok(task["folder"], detail)
            config.ensure_dirs()
            with open(config.approvals_log_file, "a", encoding="utf-8") as logf:
                logf.write(
                    f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{task['id']}\t"
                    f"{'APPROVE' if ok else 'HOLD'}\t{why}\t{detail[:400]}\n"
                )
            if ok:
                _click_element(mcp, allow, "allow-button")
                note = "approved: " + detail[:160]
            else:
                note = f"held ({why}): {detail[:300]}"

        back_state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        back_btn = back_state.find_element(
            lambda e: e.role_lower in ("button", "hyperlink", "custom")
            and e.name in labels.new_chat
        )
        if back_btn is not None:
            _click_element(mcp, back_btn, "leave-to-new-chat")
    return note.startswith("approved"), note


def nudge_task(
    config: KitConfig,
    task: dict[str, Any],
    custom_text: str | None = None,
    client: WindowsMCPClient | None = None,
) -> bool:
    """Open an existing Windows Gemini thread and remind it to write its report and status.json."""
    store = TaskStore(config)
    rep = str(store.report_file(task))
    st_path = str(store.status_file(task))
    message = custom_text or (
        f"Please write the full task report now via `write_status` (or `write_file` to `{rep}` "
        "ending with `STATUS: DONE` or `STATUS: FAILED`), and update "
        f"`{st_path}` with `{{\"id\":\"{task['id']}\",\"state\":\"done\",\"report\":\"{rep}\"}}`."
    )

    with open_windows_mcp_client(config, client) as mcp:
        focus_or_launch_app(config, mcp)
        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        row = _find_conversation_element(state, task)
        if row is None:
            raise RuntimeError("conversation row not found in Windows Gemini sidebar")
        _click_element(mcp, row, "conversation-row")
        time.sleep(0.8)

        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        box = _find_composer_box(state, config)
        if box is None:
            raise RuntimeError("composer input box not found")
        _inject_prompt_text(config, mcp, box, message)
        time.sleep(0.3)

        state = mcp.snapshot(use_vision=config.windows_mcp_use_vision)
        send_btn = _find_send_button(state, config)
        if send_btn is not None:
            _click_element(mcp, send_btn, "send-nudge")
        else:
            mcp.shortcut("enter")

    task["nudged"] = time.time()
    store.save(task)
    return True


def watch_ui_approvals_loop(
    config: KitConfig,
    interval_sec: float | None = None,
    client: WindowsMCPClient | None = None,
) -> None:
    """Poll Windows Gemini sidebar via Windows-MCP and auto-approve safe in-folder tool cards."""
    store = TaskStore(config)
    sleep_sec = interval_sec if interval_sec is not None else config.ui_watch_interval_sec
    while True:
        try:
            with open_windows_mcp_client(config, client) as mcp:
                convs = conversations(mcp.snapshot(use_vision=config.windows_mcp_use_vision))
                for task in store.all_tasks():
                    if task.get("acked") or not evaluate_task(task, convs, config)[0].startswith("attention"):
                        continue
                    if time.time() - task.get("held_at", 0) < 300:
                        continue
                    with ui_file_lock(config.ui_lock_file):
                        ok, note = handle_attention(config, task, client=mcp)
                    task.setdefault("notes", []).append(note)
                    task["held_at"] = 0 if ok else time.time()
                    store.save(task)
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), task["id"], note[:200], flush=True)
        except Exception as exc:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "error:", exc, flush=True)
        time.sleep(sleep_sec)


def run_desktop_steps(
    config: KitConfig,
    steps: list[dict[str, Any]],
    client: WindowsMCPClient | None = None,
) -> list[dict[str, Any]]:
    """Execute a sequence of general Windows desktop actions via CursorTouch/Windows-MCP.

    Supported step `action` values:
      - `app`: {"action": "app", "mode": "launch"|"switch"|"resize", "name": "...", "window_loc": [...], "window_size": [...]}
      - `snapshot`: {"action": "snapshot", "use_vision": false, "use_dom": false}
      - `click`: {"action": "click", "loc": [x, y], "label": 3, "button": "left", "clicks": 1}
      - `type`: {"action": "type", "text": "...", "loc": [x, y], "clear": false, "press_enter": false}
      - `shortcut`: {"action": "shortcut", "keys": "ctrl+s"}
      - `wait`: {"action": "wait", "duration": 1.0}
    """
    results: list[dict[str, Any]] = []
    with open_windows_mcp_client(config, client) as mcp:
        for idx, step in enumerate(steps):
            act = str(step.get("action") or "").strip().lower()
            if act == "app":
                out = mcp.app(
                    mode=str(step.get("mode") or "launch"),
                    name=step.get("name"),
                    window_loc=step.get("window_loc"),
                    window_size=step.get("window_size"),
                )
                results.append({"step": idx, "action": act, "output": out})
            elif act == "snapshot":
                snap_obj = mcp.snapshot(
                    use_vision=bool(step.get("use_vision", config.windows_mcp_use_vision)),
                    use_dom=bool(step.get("use_dom", False)),
                )
                results.append(
                    {
                        "step": idx,
                        "action": act,
                        "active_window": snap_obj.active_window.title if snap_obj.active_window else None,
                        "element_count": len(snap_obj.interactive_elements),
                    }
                )
            elif act == "click":
                out = mcp.click(
                    loc=step.get("loc"),
                    label=step.get("label"),
                    button=str(step.get("button") or "left"),
                    clicks=int(step.get("clicks", 1)),
                )
                results.append({"step": idx, "action": act, "output": out})
            elif act == "type":
                out = mcp.type_text(
                    text=str(step.get("text") or ""),
                    loc=step.get("loc"),
                    label=step.get("label"),
                    clear=bool(step.get("clear", False)),
                    press_enter=bool(step.get("press_enter", False)),
                )
                results.append({"step": idx, "action": act, "output": out})
            elif act == "shortcut":
                out = mcp.shortcut(step.get("keys") or step.get("shortcut") or "")
                results.append({"step": idx, "action": act, "output": out})
            elif act == "wait":
                out = mcp.wait(float(step.get("duration", 1.0)))
                results.append({"step": idx, "action": act, "output": out})
            else:
                raise ValueError(f"Unsupported desktop step action at index {idx}: '{act}'")
    return results


def validate_dual_mcp_config(payload: dict[str, Any] | str | Path) -> dict[str, Any]:
    """Validate a Windows Dual-MCP configuration (`gemini-local-mcp` + `CursorTouch/Windows-MCP`).

    Ensures:
      1. Both a `--root`-confined `gemini-local-mcp` entry and a `windows-mcp` entry exist.
      2. No hardcoded secrets, tokens, or API keys appear in `args`, `env`, or `headers`.
      3. `windows-mcp` excludes high-risk host shell/registry tools (`PowerShell`, `Registry`)
         or emits a warning if unrestricted.
    """
    if isinstance(payload, (str, Path)):
        raw_path = Path(payload)
        data = json.loads(raw_path.read_text(encoding="utf-8"))
    elif isinstance(payload, dict):
        data = payload
    else:
        raise ValueError("Expected dict or path to JSON configuration file")

    servers = data.get("mcpServers")
    if not isinstance(servers, dict) or not servers:
        return {"ok": False, "errors": ["Missing or empty 'mcpServers' object"], "warnings": []}

    errors: list[str] = []
    warnings: list[str] = []
    found_local_sandbox = False
    found_windows_gui = False

    for srv_name, spec in servers.items():
        if not isinstance(spec, dict):
            errors.append(f"Server '{srv_name}' must be an object")
            continue

        cmd = str(spec.get("command") or "").strip()
        args = [str(a) for a in (spec.get("args") or [])] if isinstance(spec.get("args"), list) else []
        url = str(spec.get("url") or "").strip()
        env_map = spec.get("env") if isinstance(spec.get("env"), dict) else {}
        hdr_map = spec.get("headers") if isinstance(spec.get("headers"), dict) else {}

        if not cmd and not url:
            errors.append(f"Server '{srv_name}' must define either 'command' (stdio) or 'url' (HTTP)")

        # Check for accidental plaintext secret leakage
        for flag in args:
            if flag in ("--auth-token", "--api-key", "--oauth-client-secret"):
                errors.append(
                    f"Server '{srv_name}' passes plaintext secret flag '{flag}' in args; use --auth-token-file instead"
                )
        for k, v in {**env_map, **hdr_map}.items():
            val_s = str(v).strip()
            if SECRET_KEY_PATTERNS.search(str(k)) and val_s and not val_s.startswith(("${", "$env:")):
                errors.append(
                    f"Server '{srv_name}' contains a hardcoded secret value in '{k}'"
                )

        joined_args = " ".join(args)
        is_local = (
            "gemini_local_mcp" in joined_args
            or "gemini-local-mcp" in cmd
            or "gemini-local-mcp" in joined_args
            or srv_name == "gemini-local-workspace"
        )
        is_win_gui = (
            "windows-mcp" in cmd.lower()
            or any("windows-mcp" in a.lower() for a in args)
            or srv_name.lower() == "windows-mcp"
        )

        if is_local:
            found_local_sandbox = True
            if cmd and "--root" not in args and "--config" not in args and "GEMINI_MCP_ROOT" not in env_map:
                errors.append(
                    f"Sandbox server '{srv_name}' must specify '--root <WORKSPACE_DIR>' for path confinement"
                )

        if is_win_gui:
            found_windows_gui = True
            excl_val = str(env_map.get("WINDOWS_MCP_EXCLUDE_TOOLS") or "")
            if "--exclude-tools" in args:
                idx = args.index("--exclude-tools")
                if idx + 1 < len(args):
                    excl_val += "," + args[idx + 1]
            excl_lower = {x.strip().lower() for x in excl_val.split(",") if x.strip()}
            for risky in ("powershell", "registry"):
                if risky not in excl_lower:
                    warnings.append(
                        f"'{srv_name}' does not exclude '{risky}'; pass --exclude-tools \"PowerShell,Registry\" "
                        "so all shell commands stay inside gemini-local-mcp's --root allowlist"
                    )

    if not found_local_sandbox:
        errors.append("Dual-MCP config is missing a 'gemini-local-mcp' (--root sandbox) server entry")
    if not found_windows_gui:
        errors.append("Dual-MCP config is missing a 'windows-mcp' (CursorTouch/Windows-MCP GUI) server entry")

    return {
        "ok": len(errors) == 0,
        "servers": list(servers.keys()),
        "errors": errors,
        "warnings": warnings,
    }
