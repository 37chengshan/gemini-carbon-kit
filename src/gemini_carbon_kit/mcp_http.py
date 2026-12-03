"""Zero-dependency HTTP transport (Streamable HTTP + Legacy SSE) for gemini-local-mcp.

Implements both MCP HTTP specifications on a single Python stdlib `ThreadingHTTPServer`:
  1. Streamable HTTP (`2025-03-26` / `2025-06-18` / `2026-07-28`):
       - POST   /mcp   (JSON-RPC request/notification/batch, Mcp-Session-Id header, 200 JSON or 202 empty)
       - GET    /mcp   (Server-to-client SSE notification stream + keepalive comments)
       - DELETE /mcp   (Explicit session termination)
  2. Legacy HTTP+SSE (`2024-11-05` compatibility for MCP SuperAssistant & older bridges):
       - GET    /sse   (Pushes `event: endpoint` with `/messages?session_id=...`, then `event: message`)
       - POST   /messages?session_id=... (Accepts JSON-RPC with 202 Accepted and pushes result via SSE)
  3. Security Middleware Pipeline:
       - Windows `SO_EXCLUSIVEADDRUSE` port-hijack prevention
       - DNS Rebinding `Host` header validation (`421 Misdirected Request`)
       - `Origin` allowlist + CORS + Chrome Private Network Access (`OPTIONS` preflight before auth)
       - Constant-time `hmac.compare_digest` Bearer header / X-MCP-Token / Capability URL / Query token auth
       - Bounded `Content-Length` body reader (`413 Payload Too Large`) and redacted access logs
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import queue
import re
import secrets
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, quote, urlencode, urlsplit

if TYPE_CHECKING:
    from .mcp_server import LocalMCPServer, MCPServerConfig


TOKEN_QUERY_REDACT_RE = re.compile(r"([?&]token=)[^&\s\"']+", re.IGNORECASE)

# Official Gemini Connected Apps redirect URI allowlist.
GOOGLE_REDIRECT_PREFIXES: tuple[str, ...] = (
    "https://oauth-redirect.googleusercontent.com/r/",
    "https://oauth-redirect-sandbox.googleusercontent.com/r/",
    "https://oauth-redirect-test.googleusercontent.com/r/",
    "https://oauth-redirect.googleusercontent.com/a/",
    "https://oauth-redirect-sandbox.googleusercontent.com/a/",
    "https://oauth-redirect-test.googleusercontent.com/a/",
)


@dataclass
class MCPSession:
    """Isolated session state for either Streamable HTTP or Legacy SSE."""

    session_id: str
    kind: str  # 'streamable' | 'legacy_sse'
    protocol_version: str
    created_at: float = field(default_factory=time.monotonic)
    last_seen: float = field(default_factory=time.monotonic)
    closed: bool = False
    subscribers: list[queue.Queue[str | None]] = field(default_factory=list)

    def touch(self) -> None:
        self.last_seen = time.monotonic()


class MCPSessionManager:
    """Thread-safe bounded registry of Streamable HTTP and Legacy SSE sessions."""

    def __init__(self, max_sessions: int = 128, ttl_sec: int = 3600, queue_size: int = 256) -> None:
        self.max_sessions = max(1, max_sessions)
        self.ttl_sec = max(10, ttl_sec)
        self.queue_size = max(16, queue_size)
        self._lock = threading.Lock()
        self._sessions: dict[str, MCPSession] = {}

    def _prune_unlocked(self) -> None:
        now = time.monotonic()
        expired = [
            sid
            for sid, sess in self._sessions.items()
            if sess.closed or (now - sess.last_seen > self.ttl_sec and not sess.subscribers)
        ]
        for sid in expired:
            sess = self._sessions.pop(sid, None)
            if sess is not None:
                sess.closed = True
                for q in sess.subscribers:
                    try:
                        q.put_nowait(None)
                    except queue.Full:
                        pass

    def create(self, kind: str, protocol_version: str) -> MCPSession | None:
        with self._lock:
            self._prune_unlocked()
            if len(self._sessions) >= self.max_sessions:
                return None
            sid = secrets.token_urlsafe(24)
            sess = MCPSession(session_id=sid, kind=kind, protocol_version=protocol_version)
            self._sessions[sid] = sess
            return sess

    def get(self, session_id: str | None, expected_kind: str) -> MCPSession | None:
        if not session_id:
            return None
        with self._lock:
            self._prune_unlocked()
            sess = self._sessions.get(session_id)
            if sess is None or sess.closed or sess.kind != expected_kind:
                return None
            sess.touch()
            return sess

    def subscribe(self, session: MCPSession) -> queue.Queue[str | None]:
        q: queue.Queue[str | None] = queue.Queue(maxsize=self.queue_size)
        with self._lock:
            if session.closed:
                q.put_nowait(None)
                return q
            session.subscribers.append(q)
            session.touch()
        return q

    def unsubscribe(self, session: MCPSession, q: queue.Queue[str | None]) -> None:
        with self._lock:
            if q in session.subscribers:
                session.subscribers.remove(q)
            session.touch()

    def publish(self, session: MCPSession, payload: Any) -> bool:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            if session.closed:
                return False
            session.touch()
            targets = list(session.subscribers)
        if not targets:
            return False
        for q in targets:
            try:
                q.put_nowait(encoded)
            except queue.Full:
                return False
        return True

    def delete(self, session_id: str | None, expected_kind: str | None = None) -> bool:
        if not session_id:
            return False
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess is None or (expected_kind is not None and sess.kind != expected_kind):
                return False
            self._sessions.pop(session_id, None)
            sess.closed = True
            targets = list(sess.subscribers)
            sess.subscribers.clear()
        for q in targets:
            try:
                q.put_nowait(None)
            except queue.Full:
                pass
        return True

    def shutdown_all(self) -> None:
        with self._lock:
            all_sessions = list(self._sessions.values())
            self._sessions.clear()
            for sess in all_sessions:
                sess.closed = True
        for sess in all_sessions:
            for q in sess.subscribers:
                try:
                    q.put_nowait(None)
                except queue.Full:
                    pass


def _extract_host_without_port(host_header: str) -> str:
    raw = (host_header or "").strip().lower()
    if not raw:
        return ""
    if raw.startswith("["):
        end = raw.find("]")
        return raw[: end + 1] if end != -1 else raw
    if ":" in raw:
        return raw.split(":", 1)[0]
    return raw


def host_matches_allowlist(
    host_header: str | None,
    bind_is_loopback: bool,
    extra_patterns: tuple[str, ...],
) -> bool:
    if not host_header:
        return False
    raw = host_header.strip().lower()
    bare = _extract_host_without_port(raw)
    if not bare:
        return False

    if bind_is_loopback and bare in ("127.0.0.1", "localhost", "[::1]", "::1"):
        return True
    if not bind_is_loopback and not extra_patterns:
        # Bound explicitly to a LAN/Tailscale interface; allow unless extra_patterns narrows it
        return True

    for pat in extra_patterns:
        p = pat.strip().lower()
        if not p:
            continue
        if p == "*":
            return True
        if p.endswith(":*"):
            prefix = p[:-2]
            if bare == prefix or raw == prefix:
                return True
        elif p.startswith("*."):
            suffix = p[1:]  # '.trycloudflare.com'
            if bare.endswith(suffix) and len(bare) > len(suffix):
                return True
        elif bare == p or raw == p:
            return True

    return False


def origin_matches_allowlist(origin: str | None, patterns: tuple[str, ...]) -> bool:
    if origin is None:
        return True
    cleaned = origin.strip()
    if not cleaned or cleaned.lower() == "null":
        return False
    low = cleaned.lower()
    for pat in patterns:
        p = pat.strip().lower()
        if not p:
            continue
        if p == "*":
            return True
        if p.endswith(":*"):
            base = p[:-2]
            if low == base or low.startswith(base + ":"):
                return True
        elif p.endswith("://*"):
            scheme_prefix = p[:-1]  # e.g. 'chrome-extension://'
            if low.startswith(scheme_prefix) and len(low) > len(scheme_prefix):
                return True
        elif "*" in p:
            regex = "^" + re.escape(p).replace(r"\*", r"[^/]+") + "$"
            if re.match(regex, low):
                return True
        elif low == p:
            return True
    return False


class MCPHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP/1.1 MCP server with Windows exclusive port binding and graceful SSE shutdown."""

    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def __init__(
        self,
        server_address: tuple[str, int],
        mcp_server: LocalMCPServer,
    ) -> None:
        from .mcp_server import is_loopback_host

        self.mcp_server = mcp_server
        self.mcp_config: MCPServerConfig = mcp_server.config
        self.bind_is_loopback = is_loopback_host(self.mcp_config.host)
        self.sessions = MCPSessionManager(
            max_sessions=self.mcp_config.max_sessions,
            ttl_sec=self.mcp_config.session_ttl_sec,
        )
        self.oauth_clients: dict[str, dict[str, Any]] = {}
        self.oauth_codes: dict[str, dict[str, Any]] = {}
        self.oauth_lock = threading.Lock()
        if self.mcp_config.oauth_client_id and self.mcp_config.oauth_client_secret:
            self.oauth_clients[self.mcp_config.oauth_client_id] = {
                "client_id": self.mcp_config.oauth_client_id,
                "client_secret": self.mcp_config.oauth_client_secret,
                "redirect_uris": [prefix + "*" for prefix in GOOGLE_REDIRECT_PREFIXES],
                "token_endpoint_auth_method": "client_secret_post",
                "client_name": "Gemini pre-registered",
                "preregistered": True,
            }
        self.shutdown_event = threading.Event()
        super().__init__(server_address, MCPHTTPRequestHandler)

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def server_close(self) -> None:
        self.shutdown_event.set()
        self.sessions.shutdown_all()
        super().server_close()


class MCPHTTPRequestHandler(BaseHTTPRequestHandler):
    """Dual-stack Streamable HTTP (`/mcp`) and Legacy SSE (`/sse` + `/messages`) request handler."""

    protocol_version = "HTTP/1.1"
    server: MCPHTTPServer  # type: ignore[assignment]

    def setup(self) -> None:
        super().setup()
        self._head_only = False
        try:
            self.connection.settimeout(30.0)
        except Exception:
            pass

    def log_message(self, fmt: str, *args: Any) -> None:
        msg = fmt % args if args else fmt
        msg = TOKEN_QUERY_REDACT_RE.sub(r"\1***", msg)
        tok = self.server.mcp_config.auth_token
        if tok:
            msg = msg.replace(tok, "***")
        # Suppress noisy healthcheck logs unless error
        if "/health " in msg and " 200 " in msg:
            return
        super().log_message("%s", msg)

    # ------------------------------------------------------------------
    # HTTP method entrypoints
    # ------------------------------------------------------------------

    def do_OPTIONS(self) -> None:
        ctx = self._run_security_preflight(require_auth=False)
        if ctx is None:
            return
        self._send_empty(204, cors_origin=ctx["cors_origin"], pna=ctx["pna"])

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        oauth_route = self._oauth_route(parsed.path)
        if oauth_route in ("resource", "server"):
            ctx = self._run_security_preflight(require_auth=False)
            if ctx is None:
                return
            if oauth_route == "resource":
                self._send_json(200, self._oauth_resource_metadata(), cors_origin=ctx["cors_origin"])
            else:
                self._send_json(200, self._oauth_server_metadata(), cors_origin=ctx["cors_origin"])
            return
        if oauth_route == "authorize":
            self._handle_oauth_authorize_get(parsed)
            return

        norm_path, _ = self._resolve_route_and_path_token(parsed.path)
        if norm_path == "/health":
            ctx = self._run_security_preflight(require_auth=False)
            if ctx is None:
                return
            from .mcp_server import SERVER_NAME, SERVER_VERSION

            self._send_json(
                200,
                {
                    "ok": True,
                    "server": SERVER_NAME,
                    "version": SERVER_VERSION,
                    "transports": ["streamable-http", "sse"],
                },
                cors_origin=ctx["cors_origin"],
            )
            return

        ctx = self._run_security_preflight(require_auth=True)
        if ctx is None:
            return

        cfg = self.server.mcp_config
        if ctx["route"] == cfg.http_path:
            self._handle_streamable_get(ctx)
        elif ctx["route"] == cfg.sse_path:
            self._handle_legacy_sse_get(ctx)
        else:
            self._send_json(404, {"error": f"Not found: {ctx['route']}"}, cors_origin=ctx["cors_origin"])

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        oauth_route = self._oauth_route(parsed.path)
        if oauth_route == "register":
            self._handle_oauth_register()
            return
        if oauth_route == "token":
            self._handle_oauth_token()
            return
        if oauth_route == "authorize":
            self._handle_oauth_authorize_post()
            return

        ctx = self._run_security_preflight(require_auth=True)
        if ctx is None:
            return

        cfg = self.server.mcp_config
        if ctx["route"] == cfg.http_path:
            self._handle_streamable_post(ctx)
        elif ctx["route"] == cfg.messages_path:
            self._handle_legacy_messages_post(ctx)
        else:
            self._send_json(404, {"error": f"Not found: {ctx['route']}"}, cors_origin=ctx["cors_origin"])

    def do_DELETE(self) -> None:
        ctx = self._run_security_preflight(require_auth=True)
        if ctx is None:
            return

        cfg = self.server.mcp_config
        if ctx["route"] == cfg.http_path:
            sid = self.headers.get("Mcp-Session-Id")
            if not sid:
                self._send_json(
                    400,
                    {"error": "Missing Mcp-Session-Id header"},
                    cors_origin=ctx["cors_origin"],
                )
                return
            if not self.server.sessions.delete(sid, expected_kind="streamable"):
                self._send_json(404, {"error": "Unknown or expired session"}, cors_origin=ctx["cors_origin"])
                return
            self._send_empty(204, cors_origin=ctx["cors_origin"])
        else:
            self._send_json(404, {"error": f"Not found: {ctx['route']}"}, cors_origin=ctx["cors_origin"])

    # ------------------------------------------------------------------
    # Standard OAuth 2.0 authorization server (for Gemini Cloud MCP)
    # ------------------------------------------------------------------

    def do_HEAD(self) -> None:
        self._head_only = True
        parsed = urlsplit(self.path)
        norm_path, _ = self._resolve_route_and_path_token(parsed.path)
        if norm_path == "/health":
            ctx = self._run_security_preflight(require_auth=False)
            if ctx is None:
                return
            from .mcp_server import SERVER_NAME, SERVER_VERSION

            self._send_json(
                200,
                {
                    "ok": True,
                    "server": SERVER_NAME,
                    "version": SERVER_VERSION,
                    "transports": ["streamable-http", "sse"],
                },
                cors_origin=ctx["cors_origin"],
            )
            return
        ctx = self._run_security_preflight(require_auth=True)
        if ctx is None:
            return
        cfg = self.server.mcp_config
        if ctx["route"] in (cfg.http_path, cfg.sse_path):
            self._send_raw(200, b"", "application/json", cors_origin=ctx["cors_origin"])
        else:
            self._send_json(404, {"error": f"Not found: {ctx['route']}"}, cors_origin=ctx["cors_origin"])

    def _oauth_route(self, raw_path: str) -> str | None:
        cfg = self.server.mcp_config
        if not (cfg.public_base_url and cfg.auth_token):
            return None
        p = (raw_path or "/").rstrip("/") or "/"
        resource_paths = {
            "/.well-known/oauth-protected-resource",
            "/.well-known/oauth-protected-resource/mcp",
            "/mcp/.well-known/oauth-protected-resource",
        }
        server_paths = {
            "/.well-known/oauth-authorization-server",
            "/.well-known/oauth-authorization-server/mcp",
            "/mcp/.well-known/oauth-authorization-server",
            "/.well-known/openid-configuration",
            "/.well-known/openid-configuration/mcp",
            "/mcp/.well-known/openid-configuration",
        }
        if p in resource_paths:
            return "resource"
        if p in server_paths:
            return "server"
        if p == "/oauth/authorize":
            return "authorize"
        if p == "/oauth/register":
            return "register"
        if p == "/oauth/token":
            return "token"
        return None

    def _oauth_resource_metadata(self) -> dict[str, Any]:
        base = self.server.mcp_config.public_base_url
        return {
            "resource": f"{base}/mcp",
            "authorization_servers": [base],
            "scopes_supported": ["mcp"],
            "bearer_methods_supported": ["header"],
        }

    def _oauth_server_metadata(self) -> dict[str, Any]:
        base = self.server.mcp_config.public_base_url
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/oauth/authorize",
            "token_endpoint": f"{base}/oauth/token",
            "registration_endpoint": f"{base}/oauth/register",
            "scopes_supported": ["mcp"],
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token", "client_credentials"],
            "token_endpoint_auth_methods_supported": [
                "client_secret_post",
                "client_secret_basic",
                "none",
            ],
            "code_challenge_methods_supported": ["S256", "plain"],
        }

    def _send_html(self, status: int, text: str) -> None:
        self._send_raw(
            status,
            text.encode("utf-8"),
            content_type="text/html; charset=utf-8",
            extra_headers={"Cache-Control": "no-store"},
        )

    def _read_form_body(self) -> tuple[dict[str, list[str]], bool]:
        length = int(self.headers.get("Content-Length") or 0)
        if length > self.server.mcp_config.max_request_body_bytes:
            self._send_json(413, {"error": "Request body too large"})
            return {}, False
        raw = self.rfile.read(length)
        return parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True), True

    def _handle_oauth_register(self) -> None:
        ctx = self._run_security_preflight(require_auth=False)
        if ctx is None:
            return
        payload, ok = self._read_json_body(ctx["cors_origin"])
        if not ok:
            return
        redirect_uris = payload.get("redirect_uris") if isinstance(payload, dict) else None
        if not isinstance(redirect_uris, list) or not redirect_uris or not all(
            isinstance(u, str) and u.startswith(("https://", "http://")) for u in redirect_uris
        ):
            self._send_json(400, {"error": "invalid_client_metadata", "error_description": "redirect_uris required"})
            return
        method = str(payload.get("token_endpoint_auth_method") or "client_secret_post")
        client_id = "gemini-" + secrets.token_urlsafe(16)
        client_secret = "" if method == "none" else secrets.token_urlsafe(32)
        record = {
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uris": redirect_uris,
            "token_endpoint_auth_method": method,
            "client_name": str(payload.get("client_name") or "Gemini MCP"),
        }
        with self.server.oauth_lock:
            self.server.oauth_clients[client_id] = record
        sys.stderr.write(
            f"[oauth] registered {client_id} redirect_uris={redirect_uris} "
            f"auth_method={method}\n"
        )
        sys.stderr.flush()
        body = {
            "client_id": client_id,
            "client_id_issued_at": int(time.time()),
            "redirect_uris": redirect_uris,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": method,
            "client_name": record["client_name"],
        }
        if client_secret:
            body["client_secret"] = client_secret
            body["client_secret_expires_at"] = 0
        self._send_json(201, body, cors_origin=ctx["cors_origin"])

    def _oauth_authorize_page(self, params: dict[str, list[str]]) -> str:
        cfg = self.server.mcp_config
        client_id = (params.get("client_id") or [""])[0]
        redirect_uri = (params.get("redirect_uri") or [""])[0]
        client_name = "Gemini"
        with self.server.oauth_lock:
            record = self.server.oauth_clients.get(client_id)
        if record:
            client_name = str(record.get("client_name") or "Gemini")
        hidden = []
        for name in (
            "client_id",
            "redirect_uri",
            "response_type",
            "state",
            "scope",
            "code_challenge",
            "code_challenge_method",
        ):
            value = (params.get(name) or [""])[0]
            hidden.append(
                f'<input type="hidden" name="{name}" value="{html.escape(value, quote=True)}">'
            )
        return f"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>Authorize Gemini MCP</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
</head><body style="font-family:-apple-system,system-ui,sans-serif;max-width:520px;margin:60px auto;padding:0 20px;color:#202124">
<h2>授权 {html.escape(client_name)} 访问 MCP</h2>
<p>客户端 <code>{html.escape(client_id)}</code> 请求访问 <code>{html.escape(cfg.public_base_url)}/mcp</code>。</p>
<p>输入 MCP 的批准码（approval code）以继续。</p>
<form method="post" action="/oauth/authorize">
{''.join(hidden)}
<label>批准码<br><input type="password" name="approval_code" autocomplete="off" required style="width:100%;padding:8px;margin-top:6px"></label>
<p><button type="submit" style="padding:9px 18px;margin-right:10px">批准</button>
<button type="button" onclick="history.back()">取消</button></p>
</form></body></html>"""

    @staticmethod
    def _redirect_allowed(record: dict[str, Any], redirect_uri: str) -> bool:
        for allowed in record.get("redirect_uris", []):
            if allowed.endswith("*"):
                if redirect_uri.startswith(allowed[:-1]):
                    return True
            elif hmac.compare_digest(redirect_uri.encode("utf-8"), allowed.encode("utf-8")):
                return True
        return False

    def _issue_authorization_code(self, record: dict[str, Any], params: dict[str, list[str]]) -> None:
        client_id = str(record["client_id"])
        redirect_uri = (params.get("redirect_uri") or [""])[0]
        code = secrets.token_urlsafe(24)
        expiry = time.monotonic() + 300
        with self.server.oauth_lock:
            self.server.oauth_codes[code] = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "code_challenge": (params.get("code_challenge") or [""])[0],
                "code_challenge_method": (params.get("code_challenge_method") or [""])[0],
                "expiry": expiry,
            }
        query = {"code": code}
        state = (params.get("state") or [""])[0]
        if state:
            query["state"] = state
        sep = "&" if "?" in redirect_uri else "?"
        location = redirect_uri + sep + urlencode(query)
        sys.stderr.write(f"[oauth] issued code for {client_id} -> {redirect_uri}\n")
        sys.stderr.flush()
        self._send_raw(
            302, b"", "text/plain", extra_headers={"Location": location, "Cache-Control": "no-store"}
        )

    def _handle_oauth_authorize_get(self, parsed) -> None:
        ctx = self._run_security_preflight(require_auth=False)
        if ctx is None:
            return
        params = parse_qs(parsed.query, keep_blank_values=True)
        client_id = (params.get("client_id") or [""])[0]
        redirect_uri = (params.get("redirect_uri") or [""])[0]
        response_type = (params.get("response_type") or ["code"])[0]
        with self.server.oauth_lock:
            record = self.server.oauth_clients.get(client_id)
        if not record or not self._redirect_allowed(record, redirect_uri) or response_type != "code":
            self._send_html(400, "<h3>Invalid OAuth request</h3>")
            return
        if record.get("preregistered"):
            # Pre-registered client + official Gemini redirect URI: no user login and no
            # approval code. The client secret is still required at the token endpoint.
            self._issue_authorization_code(record, params)
            return
        self._send_html(200, self._oauth_authorize_page(params))

    def _handle_oauth_authorize_post(self) -> None:
        ctx = self._run_security_preflight(require_auth=False)
        if ctx is None:
            return
        form, ok = self._read_form_body()
        if not ok:
            return
        client_id = (form.get("client_id") or [""])[0]
        redirect_uri = (form.get("redirect_uri") or [""])[0]
        approval = (form.get("approval_code") or [""])[0]
        with self.server.oauth_lock:
            record = self.server.oauth_clients.get(client_id)
        if not record or not self._redirect_allowed(record, redirect_uri):
            self._send_html(400, "<h3>Invalid OAuth client</h3>")
            return
        expected = self.server.mcp_config.auth_token or ""
        if not approval or not hmac.compare_digest(approval.encode("utf-8"), expected.encode("utf-8")):
            self._send_html(401, "<h3>批准码错误</h3>")
            return
        self._issue_authorization_code(record, form)

    def _handle_oauth_token(self) -> None:
        ctx = self._run_security_preflight(require_auth=False)
        if ctx is None:
            return
        form, ok = self._read_form_body()
        if not ok:
            return
        grant_type = (form.get("grant_type") or [""])[0]
        client_id = (form.get("client_id") or [""])[0]
        client_secret = (form.get("client_secret") or [""])[0]
        auth_hdr = self.headers.get("Authorization") or ""
        if auth_hdr.lower().startswith("basic "):
            try:
                decoded = base64.b64decode(auth_hdr[6:].strip()).decode("utf-8")
                client_id, _, client_secret = decoded.partition(":")
            except Exception:
                pass
        with self.server.oauth_lock:
            record = self.server.oauth_clients.get(client_id)
        if not record:
            self._send_json(401, {"error": "invalid_client"})
            return
        method = record.get("token_endpoint_auth_method") or "client_secret_post"
        if method != "none":
            expected = str(record.get("client_secret") or "")
            if not client_secret or not hmac.compare_digest(
                client_secret.encode("utf-8"), expected.encode("utf-8")
            ):
                self._send_json(401, {"error": "invalid_client"})
                return

        if grant_type == "authorization_code":
            code = (form.get("code") or [""])[0]
            with self.server.oauth_lock:
                entry = self.server.oauth_codes.pop(code, None)
            if not entry or entry["expiry"] < time.monotonic() or entry["client_id"] != client_id:
                self._send_json(400, {"error": "invalid_grant"})
                return
            if entry["redirect_uri"] != (form.get("redirect_uri") or [""])[0]:
                self._send_json(400, {"error": "invalid_grant"})
                return
            verifier = (form.get("code_verifier") or [""])[0]
            challenge = entry["code_challenge"]
            if challenge and not self._verify_pkce(verifier, challenge, entry["code_challenge_method"]):
                self._send_json(400, {"error": "invalid_grant"})
                return
        elif grant_type not in ("refresh_token", "client_credentials"):
            self._send_json(400, {"error": "unsupported_grant_type"})
            return

        token = self.server.mcp_config.auth_token or ""
        self._send_json(
            200,
            {
                "access_token": token,
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": "mcp",
                "refresh_token": token,
            },
            cors_origin=ctx["cors_origin"],
        )

    @staticmethod
    def _verify_pkce(verifier: str, challenge: str, method: str) -> bool:
        if not verifier:
            return False
        if method == "plain":
            return hmac.compare_digest(verifier, challenge)
        digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("utf-8")).digest()).decode("ascii").rstrip("=")
        return hmac.compare_digest(digest, challenge)

    # ------------------------------------------------------------------
    # Security & routing helpers
    # ------------------------------------------------------------------

    def _resolve_route_and_path_token(self, raw_path: str) -> tuple[str, str | None]:
        cleaned = raw_path or "/"
        if len(cleaned) > 1:
            cleaned = cleaned.rstrip("/")

        cfg = self.server.mcp_config
        if cfg.allow_path_token and cfg.auth_token:
            for base in (cfg.http_path, cfg.sse_path, cfg.messages_path):
                prefix = base + "/"
                if cleaned.startswith(prefix):
                    remainder = cleaned[len(prefix) :]
                    if remainder and "/" not in remainder:
                        return base, remainder
        return cleaned, None

    def _run_security_preflight(self, require_auth: bool) -> dict[str, Any] | None:
        cfg = self.server.mcp_config
        parsed = urlsplit(self.path)
        route, path_token = self._resolve_route_and_path_token(parsed.path)
        query_params = parse_qs(parsed.query)

        # 1. Host header check (DNS Rebinding protection)
        host_hdr = self.headers.get("Host")
        if not host_matches_allowlist(host_hdr, self.server.bind_is_loopback, cfg.allowed_hosts):
            self._send_json(
                421,
                {"error": "Invalid Host header (DNS rebinding guard)"},
                cors_origin=None,
            )
            return None

        # 2. Origin allowlist check (before Auth so browser OPTIONS preflights work cleanly)
        origin_hdr = self.headers.get("Origin")
        if not origin_matches_allowlist(origin_hdr, cfg.allowed_origins):
            self._send_json(
                403,
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Forbidden Origin"}},
                cors_origin=None,
            )
            return None

        cors_origin = origin_hdr if origin_hdr else None
        pna_req = (self.headers.get("Access-Control-Request-Private-Network") or "").strip().lower() == "true"

        # 3. Token authentication (constant-time hmac.compare_digest)
        used_query_token = False
        if require_auth and cfg.auth_token:
            candidate: str | None = None
            auth_hdr = self.headers.get("Authorization") or ""
            if auth_hdr.lower().startswith("bearer "):
                candidate = auth_hdr[7:].strip()
            elif self.headers.get("X-MCP-Token"):
                candidate = (self.headers.get("X-MCP-Token") or "").strip()
            elif path_token is not None and cfg.allow_path_token:
                candidate = path_token
            elif cfg.allow_query_token and "token" in query_params and query_params["token"]:
                candidate = query_params["token"][0]
                used_query_token = True

            expected_bytes = cfg.auth_token.encode("utf-8")
            actual_bytes = (candidate or "").encode("utf-8")
            if not candidate or not hmac.compare_digest(actual_bytes, expected_bytes):
                challenge = 'Bearer realm="gemini-carbon-local-mcp"'
                if cfg.public_base_url:
                    challenge += (
                        f', resource_metadata="{cfg.public_base_url}'
                        '/.well-known/oauth-protected-resource"'
                    )
                self._send_json(
                    401,
                    {"error": "Unauthorized: valid Bearer or capability token required"},
                    cors_origin=cors_origin,
                    extra_headers={"WWW-Authenticate": challenge},
                )
                return None

        # 4. MCP-Protocol-Version header check (when provided)
        from .mcp_server import SUPPORTED_PROTOCOL_VERSIONS

        proto_hdr = (self.headers.get("MCP-Protocol-Version") or "").strip()
        if proto_hdr and proto_hdr not in SUPPORTED_PROTOCOL_VERSIONS:
            self._send_json(
                400,
                {
                    "error": f"Unsupported MCP-Protocol-Version '{proto_hdr}'",
                    "supported": list(SUPPORTED_PROTOCOL_VERSIONS),
                },
                cors_origin=cors_origin,
            )
            return None

        return {
            "route": route,
            "query": query_params,
            "cors_origin": cors_origin,
            "pna": pna_req,
            "used_query_token": used_query_token,
            "path_token": path_token,
        }

    def _read_json_body(self, cors_origin: str | None) -> tuple[Any, bool]:
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            self._send_json(
                415,
                {"error": "Unsupported Media Type: Content-Type must be application/json"},
                cors_origin=cors_origin,
            )
            return None, False

        if self.headers.get("Transfer-Encoding"):
            self._send_json(
                411,
                {"error": "Content-Length header is required (chunked transfer not supported)"},
                cors_origin=cors_origin,
            )
            return None, False

        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            self._send_json(411, {"error": "Missing Content-Length header"}, cors_origin=cors_origin)
            return None, False

        try:
            length = int(raw_len.strip())
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header"}, cors_origin=cors_origin)
            return None, False

        if length < 0:
            self._send_json(400, {"error": "Negative Content-Length header"}, cors_origin=cors_origin)
            return None, False

        max_bytes = self.server.mcp_config.max_request_body_bytes
        if length > max_bytes:
            self._send_json(
                413,
                {"error": f"Request body too large ({length} bytes > max {max_bytes} bytes)"},
                cors_origin=cors_origin,
            )
            return None, False

        chunks: list[bytes] = []
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                self._send_json(400, {"error": "Unexpected EOF while reading request body"}, cors_origin=cors_origin)
                return None, False
            chunks.append(chunk)
            remaining -= len(chunk)

        raw_body = b"".join(chunks)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            self._send_json(
                400,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                },
                cors_origin=cors_origin,
            )
            return None, False

        return payload, True

    # ------------------------------------------------------------------
    # Streamable HTTP (/mcp)
    # ------------------------------------------------------------------

    def _handle_streamable_post(self, ctx: dict[str, Any]) -> None:
        cors_origin = ctx["cors_origin"]
        payload, ok = self._read_json_body(cors_origin)
        if not ok:
            return

        sid_hdr = self.headers.get("Mcp-Session-Id")
        is_init_only_or_batch = (
            (isinstance(payload, dict) and payload.get("method") == "initialize" and "id" in payload)
            or (
                isinstance(payload, list)
                and any(isinstance(x, dict) and x.get("method") == "initialize" for x in payload)
            )
        )

        active_session: MCPSession | None = None
        if sid_hdr and not is_init_only_or_batch:
            active_session = self.server.sessions.get(sid_hdr, expected_kind="streamable")
            if active_session is None:
                self._send_json(
                    404,
                    {"error": "Unknown or expired Mcp-Session-Id"},
                    cors_origin=cors_origin,
                )
                return

        resp_payload, has_init = self.server.mcp_server.handle_payload(payload)
        extra_headers: dict[str, str] = {}

        if has_init:
            negotiated_proto = self.server.mcp_server.PROTOCOL_VERSION
            if isinstance(resp_payload, dict) and isinstance(resp_payload.get("result"), dict):
                negotiated_proto = str(
                    resp_payload["result"].get("protocolVersion") or negotiated_proto
                )
            new_sess = self.server.sessions.create("streamable", negotiated_proto)
            if new_sess is None:
                self._send_json(
                    503,
                    {"error": "Maximum concurrent MCP sessions reached"},
                    cors_origin=cors_origin,
                )
                return
            extra_headers["Mcp-Session-Id"] = new_sess.session_id
            extra_headers["MCP-Protocol-Version"] = negotiated_proto
        elif active_session is not None:
            extra_headers["Mcp-Session-Id"] = active_session.session_id
            extra_headers["MCP-Protocol-Version"] = active_session.protocol_version

        # Notifications / client responses only -> HTTP 202 Accepted with empty body
        if resp_payload is None:
            self._send_empty(202, cors_origin=cors_origin, extra_headers=extra_headers)
            return

        # Default to standard application/json (fixes MCP SuperAssistant Issue #200);
        # only wrap in SSE if client explicitly refuses JSON and requests text/event-stream only.
        accept_hdr = (self.headers.get("Accept") or "*/*").lower()
        wants_sse_only = (
            "text/event-stream" in accept_hdr
            and "application/json" not in accept_hdr
            and "*/*" not in accept_hdr
        )
        if wants_sse_only:
            events = resp_payload if isinstance(resp_payload, list) else [resp_payload]
            frames = "".join(
                f"event: message\ndata: {json.dumps(ev, ensure_ascii=False, separators=(',', ':'))}\n\n"
                for ev in events
            ).encode("utf-8")
            self._send_raw(
                200,
                frames,
                content_type="text/event-stream; charset=utf-8",
                cors_origin=cors_origin,
                extra_headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", **extra_headers},
            )
            return

        self._send_json(200, resp_payload, cors_origin=cors_origin, extra_headers=extra_headers)

    def _handle_streamable_get(self, ctx: dict[str, Any]) -> None:
        cors_origin = ctx["cors_origin"]
        sid_hdr = self.headers.get("Mcp-Session-Id")
        if not sid_hdr:
            self._send_json(
                400,
                {"error": "Mcp-Session-Id header is required for GET SSE stream"},
                cors_origin=cors_origin,
            )
            return

        session = self.server.sessions.get(sid_hdr, expected_kind="streamable")
        if session is None:
            self._send_json(404, {"error": "Unknown or expired Mcp-Session-Id"}, cors_origin=cors_origin)
            return

        q = self.server.sessions.subscribe(session)
        try:
            self._start_sse_headers(
                cors_origin=cors_origin,
                extra_headers={
                    "Mcp-Session-Id": session.session_id,
                    "MCP-Protocol-Version": session.protocol_version,
                },
            )
            self._write_sse_bytes(b": stream-open\n\n")
            self._pump_sse_queue(session, q)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            pass
        finally:
            self.server.sessions.unsubscribe(session, q)
            self.close_connection = True

    # ------------------------------------------------------------------
    # Legacy SSE (/sse + /messages)
    # ------------------------------------------------------------------

    def _handle_legacy_sse_get(self, ctx: dict[str, Any]) -> None:
        cors_origin = ctx["cors_origin"]
        session = self.server.sessions.create("legacy_sse", "2024-11-05")
        if session is None:
            self._send_json(
                503,
                {"error": "Maximum concurrent MCP SSE sessions reached"},
                cors_origin=cors_origin,
            )
            return

        cfg = self.server.mcp_config
        # Preserve capability path or query token on the advertised /messages endpoint
        # when the client authenticated via URL rather than custom headers.
        msg_base = cfg.messages_path
        if ctx.get("path_token") and cfg.allow_path_token:
            msg_base = f"{cfg.messages_path}/{quote(ctx['path_token'], safe='')}"

        endpoint_uri = f"{msg_base}?session_id={quote(session.session_id, safe='')}"
        if ctx.get("used_query_token") and cfg.auth_token and cfg.allow_query_token:
            endpoint_uri += f"&token={quote(cfg.auth_token, safe='')}"

        q = self.server.sessions.subscribe(session)
        try:
            self._start_sse_headers(cors_origin=cors_origin)
            init_frame = f"event: endpoint\ndata: {endpoint_uri}\n\n".encode("utf-8")
            self._write_sse_bytes(init_frame)
            self._pump_sse_queue(session, q)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            pass
        finally:
            self.server.sessions.delete(session.session_id, expected_kind="legacy_sse")
            self.close_connection = True

    def _handle_legacy_messages_post(self, ctx: dict[str, Any]) -> None:
        cors_origin = ctx["cors_origin"]
        sid_list = ctx["query"].get("session_id")
        sid = sid_list[0] if sid_list else None
        if not sid:
            self._send_json(
                400,
                {"error": "Missing session_id query parameter"},
                cors_origin=cors_origin,
            )
            return

        session = self.server.sessions.get(sid, expected_kind="legacy_sse")
        if session is None:
            self._send_json(
                404,
                {"error": "Unknown or expired SSE session_id"},
                cors_origin=cors_origin,
            )
            return

        payload, ok = self._read_json_body(cors_origin)
        if not ok:
            return

        resp_payload, _ = self.server.mcp_server.handle_payload(payload)
        if resp_payload is not None:
            events = resp_payload if isinstance(resp_payload, list) else [resp_payload]
            for ev in events:
                if not self.server.sessions.publish(session, ev):
                    self._send_json(
                        503,
                        {"error": "SSE session queue full or disconnected"},
                        cors_origin=cors_origin,
                    )
                    return

        self._send_empty(202, cors_origin=cors_origin)

    # ------------------------------------------------------------------
    # Low-level response & SSE writers
    # ------------------------------------------------------------------

    def _write_cors_headers(self, cors_origin: str | None, pna: bool = False) -> None:
        if not cors_origin:
            return
        self.send_header("Access-Control-Allow-Origin", cors_origin)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Authorization, Content-Type, Accept, X-MCP-Token, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID",
        )
        self.send_header("Access-Control-Expose-Headers", "Mcp-Session-Id, MCP-Protocol-Version")
        self.send_header("Access-Control-Max-Age", "600")
        if pna:
            self.send_header("Access-Control-Allow-Private-Network", "true")

    def _send_raw(
        self,
        status: int,
        body: bytes,
        content_type: str,
        cors_origin: str | None = None,
        pna: bool = False,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if status >= 400:
            # Late preflight rejections (auth/host/origin/protocol) return before the
            # request body is read. Keep-alive reuse would parse that leftover body as
            # the next request line, so close the connection instead.
            self.send_header("Connection", "close")
            self.close_connection = True
        self._write_cors_headers(cors_origin, pna=pna)
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body and not self._head_only:
            self.wfile.write(body)
            self.wfile.flush()

    def _send_json(
        self,
        status: int,
        payload: Any,
        cors_origin: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_raw(
            status,
            raw,
            content_type="application/json; charset=utf-8",
            cors_origin=cors_origin,
            extra_headers=extra_headers,
        )

    def _send_empty(
        self,
        status: int,
        cors_origin: str | None = None,
        pna: bool = False,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self._write_cors_headers(cors_origin, pna=pna)
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.flush()

    def _start_sse_headers(
        self,
        cors_origin: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        try:
            self.connection.settimeout(10.0)
        except Exception:
            pass
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self._write_cors_headers(cors_origin)
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.flush()

    def _write_sse_bytes(self, data: bytes) -> None:
        self.wfile.write(data)
        self.wfile.flush()

    def _pump_sse_queue(self, session: MCPSession, q: queue.Queue[str | None]) -> None:
        keepalive = max(0.5, float(self.server.mcp_config.sse_keepalive_sec))
        while not self.server.shutdown_event.is_set() and not session.closed:
            try:
                item = q.get(timeout=keepalive)
            except queue.Empty:
                self._write_sse_bytes(b": keepalive\n\n")
                continue
            if item is None:
                break
            frame = f"event: message\ndata: {item}\n\n".encode("utf-8")
            self._write_sse_bytes(frame)


def create_mcp_http_server(mcp_server: LocalMCPServer) -> MCPHTTPServer:
    """Create a bound MCPHTTPServer instance ready for `serve_forever()`."""
    cfg = mcp_server.config
    return MCPHTTPServer((cfg.host, cfg.port), mcp_server)
