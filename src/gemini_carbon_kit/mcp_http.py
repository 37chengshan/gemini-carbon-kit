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

import hmac
import json
import os
import queue
import re
import secrets
import socket
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, quote, urlsplit

if TYPE_CHECKING:
    from .mcp_server import LocalMCPServer, MCPServerConfig


TOKEN_QUERY_REDACT_RE = re.compile(r"([?&]token=)[^&\s\"']+", re.IGNORECASE)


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
                self._send_json(
                    401,
                    {"error": "Unauthorized: valid Bearer or capability token required"},
                    cors_origin=cors_origin,
                    extra_headers={"WWW-Authenticate": 'Bearer realm="gemini-carbon-local-mcp"'},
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
        if body:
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
