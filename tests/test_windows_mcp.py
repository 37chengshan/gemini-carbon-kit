"""Offline unit tests for CursorTouch/Windows-MCP native integration (ui_windows, ui_driver, CLI, combo validation)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_SRC = REPO_ROOT / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.cli import gemtask_main  # noqa: E402
from gemini_carbon_kit.config import KitConfig, load_config  # noqa: E402
from gemini_carbon_kit.state import TaskStore, approval_ok  # noqa: E402
from gemini_carbon_kit.ui_driver import resolve_ui_backend, ui_file_lock  # noqa: E402
from gemini_carbon_kit.ui_windows import (  # noqa: E402
    WindowsMCPClient,
    WindowsMCPError,
    WindowsMCPToolMap,
    conversations,
    handle_attention,
    nudge_task,
    parse_windows_snapshot,
    pump_queue,
    run_desktop_steps,
    start_task,
    validate_dual_mcp_config,
)


MODERN_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "Snapshot",
        "inputSchema": {
            "type": "object",
            "properties": {
                "use_vision": {"type": "boolean"},
                "use_dom": {"type": "boolean"},
                "display": {"type": "array"},
            },
        },
    },
    {
        "name": "Click",
        "inputSchema": {
            "type": "object",
            "properties": {
                "loc": {"type": "array"},
                "label": {"type": "integer"},
                "button": {"type": "string"},
                "clicks": {"type": "integer"},
            },
        },
    },
    {
        "name": "Type",
        "inputSchema": {
            "type": "object",
            "properties": {
                "loc": {"type": "array"},
                "text": {"type": "string"},
                "clear": {"type": "boolean"},
                "press_enter": {"type": "boolean"},
                "caret_position": {"type": "string"},
            },
        },
    },
    {
        "name": "Shortcut",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shortcut": {"type": "string"},
            },
        },
    },
    {
        "name": "App",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["launch", "resize", "switch"]},
                "name": {"type": "string"},
                "window_loc": {"type": "array"},
                "window_size": {"type": "array"},
            },
        },
    },
    {
        "name": "Clipboard",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["get", "set"]},
                "text": {"type": "string"},
            },
        },
    },
    {
        "name": "Wait",
        "inputSchema": {
            "type": "object",
            "properties": {
                "duration": {"type": "number"},
            },
        },
    },
]

LEGACY_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {"name": "State-Tool", "inputSchema": {"type": "object", "properties": {"use_vision": {"type": "boolean"}}}},
    {"name": "Click-Tool", "inputSchema": {"type": "object", "properties": {"loc": {"type": "array"}}}},
    {"name": "Type-Tool", "inputSchema": {"type": "object", "properties": {"loc": {"type": "array"}, "text": {"type": "string"}}}},
    {
        "name": "Shortcut-Tool",
        "inputSchema": {"type": "object", "properties": {"shortcut": {"type": "array"}}},
    },
    {"name": "App-Tool", "inputSchema": {"type": "object", "properties": {"mode": {"type": "string"}, "name": {"type": "string"}}}},
    {
        "name": "Clipboard-Tool",
        "inputSchema": {"type": "object", "properties": {"mode": {"type": "string", "enum": ["copy", "paste"]}}},
    },
    {"name": "Wait-Tool", "inputSchema": {"type": "object", "properties": {"duration": {"type": "integer"}}}},
]


SAMPLE_SNAPSHOT_INITIAL = """\
Active Window:
| Name | App | Status |
| --- | --- | --- |
| Gemini | Gemini.exe | Normal |

Opened Windows:
| Name | App | Status |
| --- | --- | --- |
| PowerShell 7 | pwsh.exe | Minimized |

Interactive Elements:
| Label | App | ControlType | Name | Coordinates | AutomationId |
| --- | --- | --- | --- | --- | --- |
| 1 | Gemini | Button | 发起新对话 | (118, 86) | new_chat_btn |
| 2 | Gemini | Button | 任务 | (412, 620) | chat-input-mode-assign |
| 3 | Gemini | Button | Carbon 2.5 | (530, 620) | tab_stop_model_selector |
| 4 | Gemini | Edit | 问问 Gemini | (620, 680) | composer_input |
| 5 | Gemini | Button | 发送 | (980, 680) | send_button |
| 6 | Gemini | ListItem | “旧任务排查”，进行中 | (120, 210) | sidebar.conversation.c-existing |
"""

SAMPLE_SNAPSHOT_AFTER_SEND = """\
Active Window:
Gemini

Interactive Elements:
| Label | App | ControlType | Name | Coordinates | AutomationId |
| --- | --- | --- | --- | --- | --- |
| 1 | Gemini | Button | 发起新对话 | (118, 86) | new_chat_btn |
| 4 | Gemini | Edit | 问问 Gemini | (620, 680) | composer_input |
| 5 | Gemini | Button | 发送 | (980, 680) | send_button |
| 7 | Gemini | ListItem | “实现双 MCP 集成”，进行中 | (120, 170) | sidebar.conversation.c-win-new |
| 6 | Gemini | ListItem | “旧任务排查”，进行中 | (120, 210) | sidebar.conversation.c-existing |
"""


class FakeWindowsMCPTransport:
    """In-memory mock of CursorTouch/Windows-MCP supporting stdio & HTTP call recording."""

    def __init__(
        self,
        tools_schema: list[dict[str, Any]] = MODERN_TOOLS_SCHEMA,
        snapshots: list[str] | None = None,
    ) -> None:
        self.tools_schema = tools_schema
        self.snapshots = list(snapshots or [SAMPLE_SNAPSHOT_INITIAL])
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.clipboard_value = "prior-user-clipboard"
        self.custom_tool_error: tuple[str, str] | None = None

    def dispatch_rpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        if "id" not in msg:
            return None
        req_id = msg["id"]
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "Windows-MCP", "version": "0.8.5"},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.tools_schema}}
        if method == "tools/call":
            params = msg.get("params") or {}
            name = str(params.get("name") or "")
            args = dict(params.get("arguments") or {})
            self.calls.append((name, args))

            if self.custom_tool_error and self.custom_tool_error[0] == name:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": self.custom_tool_error[1]}],
                    },
                }

            if name in ("Snapshot", "State-Tool"):
                snap_txt = self.snapshots.pop(0) if len(self.snapshots) > 1 else self.snapshots[0]
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"isError": False, "content": [{"type": "text", "text": snap_txt}]},
                }
            if name in ("Clipboard", "Clipboard-Tool"):
                mode = args.get("mode")
                if mode in ("get", "paste"):
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"isError": False, "content": [{"type": "text", "text": self.clipboard_value}]},
                    }
                self.clipboard_value = str(args.get("text") or "")
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"isError": False, "content": [{"type": "text", "text": "Clipboard updated"}]},
                }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"isError": False, "content": [{"type": "text", "text": f"OK:{name}"}]},
            }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown {method}"}}

    def make_http_client(self, sse: bool = False) -> WindowsMCPClient:
        fake = self

        class FakeHTTPResp:
            def __init__(self, body_bytes: bytes, status: int = 200, content_type: str = "application/json") -> None:
                self._body = body_bytes
                self.status = status
                self.headers = {"Content-Type": content_type, "Mcp-Session-Id": "win-sess-42"}

            def read(self) -> bytes:
                return self._body

            def close(self) -> None:
                pass

        def urlopen_fn(req: urllib.request.Request, timeout: float = 30.0):
            del timeout
            payload = json.loads(req.data.decode("utf-8"))
            out = fake.dispatch_rpc(payload)
            if out is None:
                return FakeHTTPResp(b"", status=202)
            encoded = json.dumps(out, ensure_ascii=False)
            if sse:
                sse_body = f"event: message\ndata: {encoded}\n\n".encode("utf-8")
                return FakeHTTPResp(sse_body, status=200, content_type="text/event-stream")
            return FakeHTTPResp(encoded.encode("utf-8"), status=200)

        import urllib.request

        return WindowsMCPClient(
            transport="streamable-http",
            url="http" + "://127.0.0.1:8000/mcp",
            urlopen_fn=urlopen_fn,
        )


class _DuplexLoopbackPipe:
    """Synchronous request->response stdio stream pair backed by FakeWindowsMCPTransport."""

    def __init__(self, fake: FakeWindowsMCPTransport, content_length: bool = False) -> None:
        self.fake = fake
        self.content_length = content_length
        self._rx = io.BytesIO()

    def write(self, data: bytes) -> int:
        text = data.decode("utf-8")
        if text.lower().startswith("content-length:"):
            body = text.split("\r\n\r\n", 1)[1]
            msg = json.loads(body)
        else:
            msg = json.loads(text.strip())
        resp = self.fake.dispatch_rpc(msg)
        if resp is not None:
            raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            cur_pos = self._rx.tell()
            rem = self._rx.read()
            self._rx = io.BytesIO()
            if rem:
                self._rx.write(rem)
            if self.content_length:
                self._rx.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
            else:
                self._rx.write(raw + b"\n")
            self._rx.seek(0)
            del cur_pos
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self._rx.readline()

    def read(self, n: int = -1) -> bytes:
        return self._rx.read(n)


class TestWindowsMCPIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.state_dir = self.base / "state"
        self.project_dir = self.base / "win-repo"
        self.project_dir.mkdir(parents=True)
        self.cfg = KitConfig(
            state_dir=self.state_dir,
            ui_backend="windows",
            max_running=4,
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_tool_map_supports_modern_and_legacy_windows_mcp_schemas(self) -> None:
        modern = WindowsMCPToolMap(MODERN_TOOLS_SCHEMA)
        self.assertEqual(modern.resolve_name("snapshot"), "Snapshot")
        self.assertEqual(modern.resolve_name("click"), "Click")
        self.assertEqual(modern.build_shortcut_args("ctrl+v"), ("Shortcut", {"shortcut": "ctrl+v"}))
        self.assertEqual(
            modern.build_clipboard_args("get"),
            ("Clipboard", {"mode": "get"}),
        )

        legacy = WindowsMCPToolMap(LEGACY_TOOLS_SCHEMA)
        self.assertEqual(legacy.resolve_name("snapshot"), "State-Tool")
        self.assertEqual(legacy.resolve_name("click"), "Click-Tool")
        self.assertEqual(legacy.resolve_name("app"), "App-Tool")
        # Legacy Shortcut-Tool expects an array of keys
        self.assertEqual(
            legacy.build_shortcut_args("ctrl+shift+o"),
            ("Shortcut-Tool", {"shortcut": ["ctrl", "shift", "o"]}),
        )
        self.assertEqual(
            legacy.build_clipboard_args("set", "hello"),
            ("Clipboard-Tool", {"mode": "copy", "text": "hello"}),
        )

    def test_stdio_newline_and_content_length_and_sse_http_transports(self) -> None:
        fake_stdio = FakeWindowsMCPTransport()
        pipe = _DuplexLoopbackPipe(fake_stdio, content_length=False)
        with WindowsMCPClient(transport="stdio", stdio_streams=(pipe, pipe)) as client:  # type: ignore[arg-type]
            snap_obj = client.snapshot()
            self.assertEqual(snap_obj.active_window.title if snap_obj.active_window else "", "Gemini")
            self.assertEqual(len(snap_obj.interactive_elements), 6)

        fake_cl = FakeWindowsMCPTransport(tools_schema=LEGACY_TOOLS_SCHEMA)
        pipe_cl = _DuplexLoopbackPipe(fake_cl, content_length=True)
        with WindowsMCPClient(
            transport="stdio",
            stdio_streams=(pipe_cl, pipe_cl),  # type: ignore[arg-type]
            framing="content-length",
        ) as client_cl:
            client_cl.shortcut("ctrl+v")
            self.assertIn(("Shortcut-Tool", {"shortcut": ["ctrl", "v"]}), fake_cl.calls)

        fake_http = FakeWindowsMCPTransport()
        with fake_http.make_http_client(sse=True) as http_client:
            http_client.click(loc=(100, 200))
            self.assertIn(("Click", {"button": "left", "clicks": 1, "loc": [100, 200]}), fake_http.calls)

    def test_human_takeover_control_denied_raises_typed_error(self) -> None:
        fake = FakeWindowsMCPTransport()
        fake.custom_tool_error = ("Click", "CONTROL_DENIED: User denied desktop control")
        with fake.make_http_client() as client:
            with self.assertRaises(WindowsMCPError) as ctx:
                client.click(loc=(50, 50))
            self.assertEqual(ctx.exception.code, "CONTROL_DENIED")

    def test_snapshot_parser_and_sidebar_conversations(self) -> None:
        snap_obj = parse_windows_snapshot(SAMPLE_SNAPSHOT_AFTER_SEND)
        convs = conversations(snap_obj)
        self.assertEqual(convs["c-win-new"][1], "进行中")
        self.assertEqual(convs["c-existing"][1], "进行中")

        # Also test Label/Coordinates key-value format
        kv_snap = parse_windows_snapshot(
            "Active Window: Gemini\n"
            "Interactive Elements:\n"
            "Label: 9, App: Gemini, ControlType: ListItem, Name: \"Parser fix\", Ready, Coordinates: (120, 240)\n"
        )
        kv_convs = conversations(kv_snap)
        self.assertEqual(len(kv_convs), 1)
        only_status = next(iter(kv_convs.values()))[1]
        self.assertEqual(only_status, "Ready")

    def test_start_task_restores_clipboard_and_persists_windows_task_record(self) -> None:
        fake = FakeWindowsMCPTransport(
            snapshots=[
                SAMPLE_SNAPSHOT_INITIAL,  # initial snap
                SAMPLE_SNAPSHOT_INITIAL,  # post new-chat snap
                SAMPLE_SNAPSHOT_INITIAL,  # post task-mode snap
                SAMPLE_SNAPSHOT_INITIAL,  # pick_folder snap
                SAMPLE_SNAPSHOT_INITIAL,  # find composer snap
                SAMPLE_SNAPSHOT_INITIAL,  # find send snap
                SAMPLE_SNAPSHOT_AFTER_SEND,  # poll new conversation
                SAMPLE_SNAPSHOT_AFTER_SEND,  # leave-to-new-chat snap
            ]
        )
        with fake.make_http_client() as client:
            # Patch time.sleep locally via fast run: snapshots immediately return new conv on first check
            out = start_task(
                self.cfg,
                str(self.project_dir),
                "Implement Windows UIA adapter",
                task_id="win-t1",
                client=client,
            )

        self.assertTrue(out["ok"])
        self.assertEqual(out["id"], "win-t1")
        self.assertEqual(out["conv"], "c-win-new")
        self.assertEqual(out["platform"], "windows")
        self.assertEqual(out["driver"], "windows-mcp")
        self.assertEqual(out["folder_pick"], "mcp-root")

        # Original clipboard must be restored after pasting prompt
        self.assertEqual(fake.clipboard_value, "prior-user-clipboard")

        # Prompt pasted via Clipboard must include the Dual-MCP workspace contract
        set_calls = [
            args["text"]
            for name, args in fake.calls
            if name == "Clipboard" and args.get("mode") == "set"
        ]
        self.assertTrue(any("gemini-local-workspace" in txt for txt in set_calls))
        self.assertTrue(any("GEMINI_TASK_DONE win-t1" in txt for txt in set_calls))

        store = TaskStore(self.cfg)
        saved = store.load("win-t1")
        assert saved is not None
        self.assertEqual(saved["conv"], "c-win-new")

    def test_pump_queue_handle_attention_and_nudge_on_windows(self) -> None:
        store = TaskStore(self.cfg)
        store.enqueue(self.project_dir, "Queued Windows task", task_id="win-q1")

        fake_q = FakeWindowsMCPTransport(
            snapshots=[
                SAMPLE_SNAPSHOT_INITIAL,  # pump_queue slot check
                SAMPLE_SNAPSHOT_INITIAL,
                SAMPLE_SNAPSHOT_INITIAL,
                SAMPLE_SNAPSHOT_INITIAL,
                SAMPLE_SNAPSHOT_INITIAL,
                SAMPLE_SNAPSHOT_INITIAL,
                SAMPLE_SNAPSHOT_INITIAL,
                SAMPLE_SNAPSHOT_AFTER_SEND,
                SAMPLE_SNAPSHOT_AFTER_SEND,
            ]
        )
        with fake_q.make_http_client() as client_q:
            dispatched = pump_queue(self.cfg, client=client_q)
        self.assertEqual(dispatched, ["win-q1"])
        self.assertEqual(store.queued_jobs(), [])

        # Test handle_attention: safe in-folder command gets approved
        win_task = {
            "id": "win-att-ok",
            "folder": "D:\\workspace\\my-project",
            "conv": "c-att",
            "started": time.time(),
        }
        store.save(win_task)
        att_snap_safe = """\
Active Window: Gemini
Interactive Elements:
| Label | App | ControlType | Name | Coordinates | AutomationId |
| --- | --- | --- | --- | --- | --- |
| 1 | Gemini | Button | 发起新对话 | (118, 86) | new_chat_btn |
| 8 | Gemini | ListItem | “Check tests”，需要确认 | (120, 170) | sidebar.conversation.c-att |
| 9 | Gemini | Button | 允许 | (720, 540) | tab_stop_允许 |
Informative Elements:
- 要运行 pytest D:\\workspace\\my-project\\tests -q
"""
        fake_att_ok = FakeWindowsMCPTransport(snapshots=[att_snap_safe, att_snap_safe, att_snap_safe])
        with fake_att_ok.make_http_client() as client_att:
            approved, note = handle_attention(self.cfg, win_task, client=client_att)
        self.assertTrue(approved, note)
        self.assertIn("approved:", note)

        # Test handle_attention: path outside Windows task folder is HELD (never clicked!)
        att_snap_bad = att_snap_safe.replace(
            "D:\\workspace\\my-project\\tests",
            "C:\\Users\\other\\Desktop\\secrets.txt",
        )
        fake_att_bad = FakeWindowsMCPTransport(snapshots=[att_snap_bad, att_snap_bad, att_snap_bad])
        with fake_att_bad.make_http_client() as client_bad:
            approved_bad, note_bad = handle_attention(self.cfg, win_task, client=client_bad)
        self.assertFalse(approved_bad)
        self.assertIn("held (path outside task folder", note_bad)

        # Test nudge_task
        nudge_snap = SAMPLE_SNAPSHOT_AFTER_SEND
        nudge_record = {
            "id": "win-nudge-1",
            "folder": str(self.project_dir),
            "conv": "c-win-new",
            "started": time.time(),
        }
        store.save(nudge_record)
        fake_nudge = FakeWindowsMCPTransport(snapshots=[nudge_snap, nudge_snap, nudge_snap])
        with fake_nudge.make_http_client() as client_nudge:
            nudged = nudge_task(self.cfg, nudge_record, client=client_nudge)
        self.assertTrue(nudged)

    def test_windows_approval_ok_guardrails(self) -> None:
        win_folder = "D:\\workspace\\my-project"
        self.assertEqual(approval_ok(win_folder, "pytest D:\\workspace\\my-project\\tests")[0], True)
        self.assertEqual(
            approval_ok(win_folder, "python C:\\Users\\me\\AppData\\Local\\Temp\\check.py")[0],
            True,
        )
        self.assertEqual(
            approval_ok(win_folder, "type D:\\workspace\\other-repo\\config.json")[0],
            False,
        )
        self.assertEqual(
            approval_ok(win_folder, "powershell -EncodedCommand ZWNobyBoag==")[0],
            False,
        )
        self.assertEqual(
            approval_ok(win_folder, "reg delete HKCU\\Software\\Test /f")[0],
            False,
        )

    def test_run_desktop_steps_and_ui_driver_resolution(self) -> None:
        fake = FakeWindowsMCPTransport()
        with fake.make_http_client() as client:
            res = run_desktop_steps(
                self.cfg,
                [
                    {"action": "app", "mode": "launch", "name": "Notepad"},
                    {"action": "snapshot"},
                    {"action": "type", "loc": [300, 300], "text": "Hello Windows-MCP"},
                    {"action": "shortcut", "keys": "ctrl+s"},
                    {"action": "wait", "duration": 0.5},
                ],
                client=client,
            )
        self.assertEqual(len(res), 5)
        self.assertEqual(res[1]["active_window"], "Gemini")

        # Verify platform resolution and file lock
        self.assertEqual(resolve_ui_backend(KitConfig(ui_backend="auto"), platform_str="win32"), "windows")
        self.assertEqual(resolve_ui_backend(KitConfig(ui_backend="auto"), platform_str="darwin"), "macos")
        self.assertEqual(resolve_ui_backend(KitConfig(ui_backend="windows"), platform_str="darwin"), "windows")

        lock_path = self.base / "locks" / "ui.lock"
        with ui_file_lock(lock_path):
            self.assertTrue(lock_path.exists())

    def test_validate_dual_mcp_combo_example_and_secret_redaction(self) -> None:
        combo_path = REPO_ROOT / "examples" / "windows-mcp-combo.json"
        self.assertTrue(combo_path.is_file())
        report = validate_dual_mcp_config(combo_path)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertIn("gemini-local-workspace", report["servers"])
        self.assertIn("windows-mcp", report["servers"])

        # Missing --root or hardcoded token must fail validation
        bad_report = validate_dual_mcp_config(
            {
                "mcpServers": {
                    "gemini-local-workspace": {
                        "command": "python",
                        "args": ["mcp/gemini_local_mcp.py", "--auth-token", "plain-secret"],
                    },
                    "windows-mcp": {
                        "command": "uvx",
                        "args": ["windows-mcp", "serve"],
                        "env": {"API_KEY": "leaked-key"},
                    },
                }
            }
        )
        self.assertFalse(bad_report["ok"])
        self.assertGreaterEqual(len(bad_report["errors"]), 3)
        self.assertGreaterEqual(len(bad_report["warnings"]), 2)

        # CLI `gemtask validate-mcp` & `gemtask config` redaction
        token_file = self.base / "win-mcp.token"
        token_file.write_text("super-secret-win-token-999\n", encoding="utf-8")
        cfg_json = self.base / "kit-config.json"
        cfg_json.write_text(
            json.dumps(
                {
                    "ui_backend": "windows",
                    "windows_mcp_token_file": str(token_file),
                }
            ),
            encoding="utf-8",
        )
        loaded = load_config(cfg_json)
        pub = loaded.to_public_dict()
        self.assertTrue(pub["windows_mcp_token_configured"])
        self.assertNotIn("super-secret-win-token-999", json.dumps(pub))

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            gemtask_main(["--state-dir", str(self.state_dir), "validate-mcp", str(combo_path)])
        cli_out = json.loads(buf.getvalue())
        self.assertTrue(cli_out["ok"])


if __name__ == "__main__":
    unittest.main()
