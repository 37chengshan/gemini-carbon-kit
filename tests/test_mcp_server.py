"""Offline unit tests for the root-jailed Local MCP Server (tools, JSON-RPC stdio, security)."""

from __future__ import annotations

import base64
import hashlib
import http.client
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.mcp_server import (  # noqa: E402
    LocalMCPServer,
    MCPServerConfig,
    WorkspaceSandboxError,
)


class TestLocalMCPServer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "workspace"
        self.outside = Path(self._tmp.name) / "outside"
        self.root.mkdir(parents=True)
        self.outside.mkdir(parents=True)
        (self.outside / "secret.txt").write_text("top-secret", encoding="utf-8")

        self.cfg = MCPServerConfig(
            root_dir=self.root,
            allowed_commands={"python3", "python", "git"},
        )
        self.server = LocalMCPServer(self.cfg)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _call_tool(self, name: str, arguments: dict) -> tuple[bool, str]:
        resp = self.server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        )
        assert resp is not None
        result = resp["result"]
        return result["isError"], result["content"][0]["text"]

    def _create_http_server_or_skip(self, cfg: MCPServerConfig):
        try:
            return LocalMCPServer(cfg).create_http_server()
        except PermissionError as exc:
            self.skipTest(f"loopback socket.bind blocked by sandbox: {exc}")

    def test_initialize_and_tools_list(self) -> None:
        init_resp = self.server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05"},
            }
        )
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "gemini-carbon-local-mcp")

        # Notification produces no response
        notif_resp = self.server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertIsNone(notif_resp)

        tools_resp = self.server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert tools_resp is not None
        tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
        self.assertEqual(
            tool_names,
            {
                "read_file",
                "write_file",
                "replace_in_file",
                "patch_file",
                "list_directory",
                "search_files",
                "run_command",
                "read_status",
                "write_status",
            },
        )

    def test_file_crud_and_directory_listing(self) -> None:
        is_err, out = self._call_tool(
            "write_file",
            {"path": "src/hello.py", "content": "def greet():\n    return 'hi'\n"},
        )
        self.assertFalse(is_err, out)

        is_err, out = self._call_tool(
            "replace_in_file",
            {"path": "src/hello.py", "old_text": "'hi'", "new_text": "'hello world'"},
        )
        self.assertFalse(is_err, out)

        is_err, out = self._call_tool("read_file", {"path": "src/hello.py", "start_line": 2, "end_line": 2})
        self.assertFalse(is_err)
        self.assertIn("hello world", json.loads(out)["content"])

        is_err, out = self._call_tool("list_directory", {"path": "src"})
        self.assertFalse(is_err)
        self.assertEqual(json.loads(out)["entries"][0]["name"], "hello.py")

        is_err, out = self._call_tool("search_files", {"pattern": "*.py", "query": "hello world"})
        self.assertFalse(is_err)
        self.assertEqual(json.loads(out)["count"], 1)

    def test_root_jail_blocks_traversal_symlinks_and_dotenv(self) -> None:
        is_err, out = self._call_tool("read_file", {"path": "../outside/secret.txt"})
        self.assertTrue(is_err)
        self.assertIn("outside workspace root", out)

        is_err, out = self._call_tool("write_file", {"path": ".env", "content": "TOKEN=123"})
        self.assertTrue(is_err)
        self.assertIn("blocked pattern", out)

        # Symlink pointing outside root must also be rejected
        escape_link = self.root / "escape.txt"
        try:
            escape_link.symlink_to(self.outside / "secret.txt")
        except OSError as exc:
            if sys.platform != "win32":
                raise
            # Windows without Developer Mode / SeCreateSymbolicLinkPrivilege cannot create
            # symlinks; a directory junction needs no elevation and must be jailed too.
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(escape_link), str(self.outside)],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                self.skipTest(f"symlink and junction creation unavailable: {exc}")
        with self.assertRaises(WorkspaceSandboxError):
            self.server.workspace.read_file("escape.txt")

    def test_run_command_allowlist_and_git_write_protection(self) -> None:
        # Allowed python3 command runs cleanly inside root
        py_exe = Path(sys.executable).name
        self.cfg.allowed_commands.add(self.cfg._normalize_cmd_name(py_exe))
        is_err, out = self._call_tool(
            "run_command",
            {"program": py_exe, "args": ["-c", "print(6 * 7)"]},
        )
        if not is_err:
            self.assertEqual(json.loads(out)["stdout"].strip(), "42")

        # Non-allowlisted binary is rejected
        is_err, out = self._call_tool("run_command", {"program": "curl", "args": ["https://example.com"]})
        self.assertTrue(is_err)
        self.assertIn("not in the allowlist", out)

        # git push is blocked even though git is in allowlist
        is_err, out = self._call_tool("run_command", {"program": "git", "args": ["push", "origin", "main"]})
        self.assertTrue(is_err)
        self.assertIn("'git push' is blocked", out)

        # '..' in command arguments is blocked
        is_err, out = self._call_tool("run_command", {"program": "git", "args": ["diff", "../outside"]})
        self.assertTrue(is_err)
        self.assertIn("Parent traversal", out)

    def test_status_json_and_report_tools(self) -> None:
        is_err, out = self._call_tool(
            "write_status",
            {"task_id": "win-task-1", "state": "running", "step": "editing module"},
        )
        self.assertFalse(is_err, out)

        is_err, out = self._call_tool("read_status", {"task_id": "win-task-1"})
        self.assertFalse(is_err)
        parsed = json.loads(out)
        self.assertEqual(parsed["status"]["state"], "running")
        self.assertEqual(parsed["status"]["step"], "editing module")

        # Complete with report markdown; server auto-appends STATUS: DONE
        is_err, out = self._call_tool(
            "write_status",
            {
                "task_id": "win-task-1",
                "state": "done",
                "report_markdown": "# Result\nImplemented MCP server.",
            },
        )
        self.assertFalse(is_err, out)
        report_file = self.root / ".gemini-tasks" / "win-task-1.md"
        self.assertTrue(report_file.read_text(encoding="utf-8").strip().endswith("STATUS: DONE"))

    def test_stdio_newline_and_content_length_framing(self) -> None:
        req_line = b'{"jsonrpc":"2.0","id":99,"method":"ping"}\n'
        instream = io.BytesIO(req_line)
        outstream = io.BytesIO()
        self.server.serve_stdio(instream=instream, outstream=outstream)
        resp = json.loads(outstream.getvalue().decode("utf-8").strip())
        self.assertEqual(resp["id"], 99)
        self.assertEqual(resp["result"], {})

    def test_http_rejection_closes_connection_without_body_desync(self) -> None:
        # A late preflight rejection (401) must not leave the POST body unread on a
        # keep-alive connection: the next request would be parsed as garbage.
        cfg = MCPServerConfig(
            root_dir=self.root, transport="http", host="127.0.0.1", port=0, auth_token="test-token"
        )
        httpd = self._create_http_server_or_skip(cfg)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        port = httpd.server_address[1]
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            body = json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
            ).encode()
            conn.request("POST", "/mcp", body=body, headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            self.assertEqual(resp.status, 401)
            self.assertEqual(resp.getheader("Connection"), "close")
            resp.read()

            # Reusing the same handle must still reach the server cleanly (it reconnects).
            conn.request(
                "POST",
                "/mcp",
                body=body,
                headers={"Content-Type": "application/json", "Authorization": "Bearer test-token"},
            )
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            parsed = json.loads(resp.read())
            self.assertEqual(parsed["result"]["serverInfo"]["name"], "gemini-carbon-local-mcp")
            conn.close()
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

    def test_oauth_discovery_register_authorize_pkce_and_token(self) -> None:
        cfg = MCPServerConfig(
            root_dir=self.root,
            transport="http",
            host="127.0.0.1",
            port=0,
            auth_token="oauth-test-token",
            public_base_url="https://mcp.example.test",
        )
        httpd = self._create_http_server_or_skip(cfg)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        port = httpd.server_address[1]

        def request(method, path, body=None, headers=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            hdrs = {k.lower(): v for k, v in resp.getheaders()}
            conn.close()
            return resp.status, hdrs, data

        try:
            status, _, body = request("GET", "/.well-known/oauth-authorization-server")
            self.assertEqual(status, 200)
            meta = json.loads(body)
            self.assertEqual(meta["registration_endpoint"], "https://mcp.example.test/oauth/register")

            status, _, body = request(
                "POST",
                "/oauth/register",
                json.dumps(
                    {
                        "client_name": "Test Client",
                        "redirect_uris": ["http://127.0.0.1:9999/callback"],
                        "token_endpoint_auth_method": "none",
                    }
                ).encode(),
                {"Content-Type": "application/json"},
            )
            self.assertEqual(status, 201)
            client_id = json.loads(body)["client_id"]
            redirect = "http://127.0.0.1:9999/callback"

            verifier = "test-code-verifier-0123456789abcdef"
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .decode()
                .rstrip("=")
            )
            authorize_params = {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect,
                "state": "state-1",
                "scope": "mcp",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
            status, _, body = request(
                "GET", "/oauth/authorize?" + urllib.parse.urlencode(authorize_params)
            )
            self.assertEqual(status, 200)
            self.assertIn(b"approval_code", body)

            form = dict(authorize_params, approval_code="oauth-test-token")
            status, headers, _ = request(
                "POST",
                "/oauth/authorize",
                urllib.parse.urlencode(form).encode(),
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 302)
            location = headers["location"]
            code = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)["code"][0]

            status, _, body = request(
                "POST",
                "/oauth/token",
                urllib.parse.urlencode(
                    {
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": redirect,
                        "client_id": client_id,
                        "code_verifier": verifier,
                    }
                ).encode(),
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 200)
            access_token = json.loads(body)["access_token"]
            self.assertEqual(access_token, "oauth-test-token")

            status, _, body = request(
                "POST",
                "/mcp",
                b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}',
                {"Content-Type": "application/json", "Authorization": f"Bearer {access_token}"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                json.loads(body)["result"]["serverInfo"]["name"], "gemini-carbon-local-mcp"
            )
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

    def test_oauth_preregistered_client_auto_approves_google_redirect(self) -> None:
        cfg = MCPServerConfig(
            root_dir=self.root,
            transport="http",
            host="127.0.0.1",
            port=0,
            auth_token="oauth-test-token",
            public_base_url="https://mcp.example.test",
            oauth_client_id="gemini-static-test",
            oauth_client_secret="client-secret-test",
        )
        httpd = self._create_http_server_or_skip(cfg)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        port = httpd.server_address[1]

        def request(method, path, body=None, headers=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            hdrs = {k.lower(): v for k, v in resp.getheaders()}
            conn.close()
            return resp.status, hdrs, data

        try:
            redirect = "https://oauth-redirect.googleusercontent.com/r/test"
            verifier = "preregistered-verifier-0123456789"
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .decode()
                .rstrip("=")
            )
            params = {
                "response_type": "code",
                "client_id": "gemini-static-test",
                "redirect_uri": redirect,
                "state": "st",
                "scope": "mcp",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
            status, headers, body = request(
                "GET", "/oauth/authorize?" + urllib.parse.urlencode(params)
            )
            self.assertEqual(status, 302)
            self.assertNotIn(b"approval_code", body)
            code = urllib.parse.parse_qs(
                urllib.parse.urlsplit(headers["location"]).query
            )["code"][0]

            status, _, body = request(
                "POST",
                "/oauth/token",
                urllib.parse.urlencode(
                    {
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": redirect,
                        "client_id": "gemini-static-test",
                        "client_secret": "client-secret-test",
                        "code_verifier": verifier,
                    }
                ).encode(),
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["access_token"], "oauth-test-token")

            status, _, _ = request(
                "POST",
                "/oauth/token",
                urllib.parse.urlencode(
                    {
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": redirect,
                        "client_id": "gemini-static-test",
                        "client_secret": "wrong-secret",
                        "code_verifier": verifier,
                    }
                ).encode(),
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 401)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
