#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Local OAuth 2.1 + RFC 9728 / RFC 8414 / RFC 7591 Gateway for Windows-MCP -> Google Gemini Connected Apps.
Zero external dependencies (100% Python 3 standard library).
"""

import argparse
import base64
import hashlib
import hmac
import html
import http.client
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ALLOWED_REDIRECT_PREFIXES = (
    "https://oauth-redirect.googleusercontent.com/",
    "https://oauth-redirect-sandbox.googleusercontent.com/",
    "https://oauth-redirect-test.googleusercontent.com/",
    "http://127.0.0.1:",
    "http://localhost:",
    "http://127.0.0.1/",
    "http://localhost/",
)

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


class GatewayState:
    def __init__(self, state_file: str, static_client_id: str, static_client_secret: str, owner_pin: str):
        self.state_file = state_file
        self.owner_pin = owner_pin
        self.lock = threading.Lock()
        self.auth_codes = {}  # code -> dict
        self.clients = {
            static_client_id: {
                "client_id": static_client_id,
                "client_secret": static_client_secret,
                "redirect_uris": [],
                "token_endpoint_auth_method": "client_secret_post",
            }
        }
        self.access_tokens = {}   # token -> dict
        self.refresh_tokens = {}  # refresh_token -> dict
        self._load()
        # Always ensure static client stays up to date
        self.clients[static_client_id] = {
            "client_id": static_client_id,
            "client_secret": static_client_secret,
            "redirect_uris": [],
            "token_endpoint_auth_method": "client_secret_post",
        }
        self._save()

    def _load(self):
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.clients.update(data.get("clients", {}))
                self.access_tokens.update(data.get("access_tokens", {}))
                self.refresh_tokens.update(data.get("refresh_tokens", {}))
            except Exception:
                pass

    def _save(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.state_file)), exist_ok=True)
        tmp = self.state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "clients": self.clients,
                    "access_tokens": self.access_tokens,
                    "refresh_tokens": self.refresh_tokens,
                },
                f,
                indent=2,
            )
        os.replace(tmp, self.state_file)

    @staticmethod
    def is_allowed_redirect_uri(uri: str) -> bool:
        if not uri or not isinstance(uri, str):
            return False
        return any(uri.startswith(prefix) for prefix in ALLOWED_REDIRECT_PREFIXES)

    def register_client(self, payload: dict) -> dict:
        redirect_uris = payload.get("redirect_uris") or []
        if not isinstance(redirect_uris, list) or not redirect_uris:
            raise ValueError("redirect_uris is required")
        for u in redirect_uris:
            if not self.is_allowed_redirect_uri(u):
                raise ValueError(f"Disallowed redirect_uri: {u}")

        auth_method = payload.get("token_endpoint_auth_method", "client_secret_post")
        client_id = "dcr_" + secrets.token_urlsafe(16)
        client_secret = secrets.token_urlsafe(32)
        now = int(time.time())
        record = {
            "client_id": client_id,
            "client_secret": client_secret,
            "client_id_issued_at": now,
            "client_secret_expires_at": 0,
            "redirect_uris": redirect_uris,
            "grant_types": payload.get("grant_types", ["authorization_code", "refresh_token"]),
            "response_types": payload.get("response_types", ["code"]),
            "client_name": payload.get("client_name", "Gemini Connected App"),
            "token_endpoint_auth_method": auth_method,
        }
        with self.lock:
            self.clients[client_id] = record
            self._save()
        return record

    def create_auth_code(self, client_id: str, redirect_uri: str, scope: str, code_challenge: str, code_challenge_method: str) -> str:
        code = secrets.token_urlsafe(32)
        with self.lock:
            # Prune expired codes
            now = time.time()
            self.auth_codes = {k: v for k, v in self.auth_codes.items() if v["expires_at"] > now}
            self.auth_codes[code] = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "scope": scope or "mcp",
                "code_challenge": code_challenge or "",
                "code_challenge_method": (code_challenge_method or "S256").upper(),
                "expires_at": now + 600,
            }
        return code

    def exchange_code(self, code: str, client_id: str, redirect_uri: str, code_verifier: str) -> dict:
        with self.lock:
            rec = self.auth_codes.pop(code, None)
        if not rec or rec["expires_at"] < time.time():
            raise ValueError("Invalid or expired authorization code")
        if client_id and rec["client_id"] != client_id:
            raise ValueError("client_id mismatch")
        if redirect_uri and rec["redirect_uri"] != redirect_uri:
            raise ValueError("redirect_uri mismatch")

        challenge = rec["code_challenge"]
        if challenge:
            if not code_verifier:
                raise ValueError("code_verifier required")
            method = rec["code_challenge_method"]
            if method == "S256":
                digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
                computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
            elif method == "PLAIN":
                computed = code_verifier
            else:
                raise ValueError("Unsupported code_challenge_method")
            if not hmac.compare_digest(computed, challenge):
                raise ValueError("PKCE verification failed")

        return self._issue_tokens(rec["client_id"], rec["scope"])

    def refresh_access_token(self, refresh_token: str, client_id: str) -> dict:
        with self.lock:
            rec = self.refresh_tokens.get(refresh_token)
        if not rec:
            raise ValueError("Invalid refresh_token")
        if client_id and rec["client_id"] != client_id:
            raise ValueError("client_id mismatch")
        return self._issue_tokens(rec["client_id"], rec.get("scope", "mcp"), existing_refresh=refresh_token)

    def _issue_tokens(self, client_id: str, scope: str, existing_refresh: str = None) -> dict:
        access_token = "wmcp_at_" + secrets.token_urlsafe(32)
        refresh_token = existing_refresh or ("wmcp_rt_" + secrets.token_urlsafe(32))
        now = int(time.time())
        expires_in = 86400 * 30  # 30 days
        with self.lock:
            self.access_tokens[access_token] = {
                "client_id": client_id,
                "scope": scope or "mcp",
                "expires_at": now + expires_in,
            }
            self.refresh_tokens[refresh_token] = {
                "client_id": client_id,
                "scope": scope or "mcp",
                "created_at": now,
            }
            self._save()
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": expires_in,
            "refresh_token": refresh_token,
            "scope": scope or "mcp",
        }

    def verify_bearer(self, token: str) -> bool:
        if not token:
            return False
        with self.lock:
            rec = self.access_tokens.get(token)
            if not rec:
                return False
            if rec.get("expires_at", 0) < time.time():
                self.access_tokens.pop(token, None)
                self._save()
                return False
            return True

    def revoke_token(self, token: str):
        with self.lock:
            removed = False
            if token in self.access_tokens:
                self.access_tokens.pop(token, None)
                removed = True
            if token in self.refresh_tokens:
                self.refresh_tokens.pop(token, None)
                removed = True
            if removed:
                self._save()


def make_handler(config: dict, state: GatewayState):
    class GatewayHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            sys.stderr.write(f"[Gateway] {self.address_string()} - {fmt % args}\n")
            sys.stderr.flush()

        def _public_base(self) -> str:
            if config.get("public_url"):
                return config["public_url"].rstrip("/")
            proto = self.headers.get("X-Forwarded-Proto", "https")
            host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or f"127.0.0.1:{config['port']}"
            return f"{proto}://{host}".rstrip("/")

        def _send_json(self, status: int, data: dict, extra_headers: dict = None):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()

        def _send_html(self, status: int, html_str: str):
            body = html_str.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()

        def _read_body(self) -> bytes:
            if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                chunks = []
                while True:
                    line = self.rfile.readline().strip()
                    if not line:
                        break
                    size = int(line.split(b";")[0], 16)
                    if size == 0:
                        self.rfile.readline()
                        break
                    chunks.append(self.rfile.read(size))
                    self.rfile.read(2)  # CRLF
                return b"".join(chunks)
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length > 0 else b""

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Allow", "GET, POST, DELETE, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/healthz":
                return self._send_json(200, {"ok": True})

            if path == "/.well-known/oauth-protected-resource" or path.startswith("/.well-known/oauth-protected-resource/"):
                base = self._public_base()
                sub = path[len("/.well-known/oauth-protected-resource"):]
                resource_url = f"{base}{sub}" if sub and sub != "/" else f"{base}/mcp"
                return self._send_json(
                    200,
                    {
                        "resource": resource_url,
                        "authorization_servers": [base],
                        "bearer_methods_supported": ["header"],
                        "scopes_supported": ["mcp"],
                    },
                )

            if path in ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration") or \
               path.startswith("/.well-known/oauth-authorization-server/") or \
               path.startswith("/.well-known/openid-configuration/"):
                base = self._public_base()
                return self._send_json(
                    200,
                    {
                        "issuer": base,
                        "authorization_endpoint": f"{base}/oauth/authorize",
                        "token_endpoint": f"{base}/oauth/token",
                        "registration_endpoint": f"{base}/oauth/register",
                        "revocation_endpoint": f"{base}/oauth/revoke",
                        "response_types_supported": ["code"],
                        "grant_types_supported": ["authorization_code", "refresh_token"],
                        "token_endpoint_auth_methods_supported": [
                            "client_secret_post",
                            "client_secret_basic",
                            "none",
                        ],
                        "code_challenge_methods_supported": ["S256", "plain"],
                        "scopes_supported": ["mcp", "openid", "profile", "email"],
                    },
                )

            if path == "/oauth/authorize":
                return self._handle_authorize_get(urllib.parse.parse_qs(parsed.query, keep_blank_values=True))

            if path in ("/mcp", "/mcp/"):
                return self._proxy_mcp("GET")

            return self._send_json(404, {"error": "not_found"})

        def do_DELETE(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/mcp", "/mcp/"):
                return self._proxy_mcp("DELETE")
            return self._send_json(404, {"error": "not_found"})

        def do_HEAD(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/healthz":
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(401 if parsed.path in ("/mcp", "/mcp/") else 404)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/oauth/register":
                return self._handle_register()
            if path == "/oauth/authorize":
                return self._handle_authorize_post()
            if path == "/oauth/token":
                return self._handle_token()
            if path == "/oauth/revoke":
                return self._handle_revoke()
            if path in ("/mcp", "/mcp/"):
                return self._proxy_mcp("POST")

            self._read_body()
            return self._send_json(404, {"error": "not_found"})

        def _handle_register(self):
            try:
                raw = self._read_body()
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                rec = state.register_client(payload)
                return self._send_json(201, rec)
            except Exception as e:
                return self._send_json(400, {"error": "invalid_client_metadata", "error_description": str(e)})

        def _render_consent_page(self, params: dict, error_msg: str = "") -> str:
            hidden_inputs = []
            for k in ("client_id", "redirect_uri", "state", "scope", "code_challenge", "code_challenge_method", "response_type"):
                val = html.escape(params.get(k, ""), quote=True)
                hidden_inputs.append(f'<input type="hidden" name="{k}" value="{val}">')
            err_html = f'<div style="color:#dc2626;background:#fef2f2;padding:10px 12px;border-radius:8px;margin-bottom:14px;font-size:14px;">{html.escape(error_msg)}</div>' if error_msg else ""
            return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>授权 Gemini 连接 Windows-MCP</title>
</head>
<body style="font-family:system-ui,-apple-system,'Microsoft YaHei',sans-serif;background:#0f172a;color:#f8fafc;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;">
  <div style="background:#1e293b;border:1px solid #334155;border-radius:16px;max-width:420px;width:100%;padding:28px;box-shadow:0 20px 40px rgba(0,0,0,0.4);">
    <h2 style="margin:0 0 8px 0;font-size:20px;">允许 Gemini 连接本机 Windows-MCP</h2>
    <p style="color:#94a3b8;font-size:14px;line-height:1.6;margin:0 0 18px 0;">
      请输入 PowerShell 启动窗口中显示的 <strong>6 位本机授权码</strong> 以完成连接绑定。
    </p>
    {err_html}
    <form method="POST" action="/oauth/authorize">
      {"".join(hidden_inputs)}
      <label style="display:block;font-size:13px;color:#cbd5e1;margin-bottom:6px;">6 位本机授权码（Owner PIN）</label>
      <input type="password" name="pin" autofocus required placeholder="输入窗口中显示的授权码"
             style="width:100%;box-sizing:border-box;padding:12px;border-radius:8px;border:1px solid #475569;background:#0f172a;color:#fff;font-size:16px;letter-spacing:2px;margin-bottom:18px;">
      <button type="submit" name="decision" value="allow"
              style="width:100%;padding:12px;border:none;border-radius:8px;background:#3b82f6;color:#fff;font-size:15px;font-weight:600;cursor:pointer;">
        确认授权并连接 Gemini
      </button>
    </form>
  </div>
</body>
</html>"""

        def _handle_authorize_get(self, qs: dict):
            params = {k: (v[0] if v else "") for k, v in qs.items()}
            redirect_uri = params.get("redirect_uri", "")
            if not state.is_allowed_redirect_uri(redirect_uri):
                return self._send_html(400, "<h3>拒绝访问：不受信任的回调地址 (redirect_uri)</h3>")
            return self._send_html(200, self._render_consent_page(params))

        def _handle_authorize_post(self):
            raw = self._read_body().decode("utf-8", errors="replace")
            qs = urllib.parse.parse_qs(raw, keep_blank_values=True)
            params = {k: (v[0] if v else "") for k, v in qs.items()}
            redirect_uri = params.get("redirect_uri", "")
            if not state.is_allowed_redirect_uri(redirect_uri):
                return self._send_html(400, "<h3>拒绝访问：不受信任的回调地址 (redirect_uri)</h3>")

            pin = params.get("pin", "").strip()
            if not hmac.compare_digest(pin, state.owner_pin):
                return self._send_html(200, self._render_consent_page(params, "本机授权码错误，请核对 PowerShell 窗口中显示的 6 位数字。"))

            code = state.create_auth_code(
                client_id=params.get("client_id", ""),
                redirect_uri=redirect_uri,
                scope=params.get("scope", "mcp"),
                code_challenge=params.get("code_challenge", ""),
                code_challenge_method=params.get("code_challenge_method", "S256"),
            )
            sep = "&" if "?" in redirect_uri else "?"
            q = {"code": code}
            if params.get("state"):
                q["state"] = params["state"]
            target = f"{redirect_uri}{sep}{urllib.parse.urlencode(q)}"
            escaped_target = html.escape(target, quote=True)
            js_target = json.dumps(target)
            # Return 200 HTML navigation instead of 302 so browser CSP form-action never blocks cross-origin relay hop
            redirect_page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="0;url={escaped_target}">
<title>正在跳转回 Gemini...</title>
</head>
<body style="font-family:system-ui,sans-serif;background:#0f172a;color:#f8fafc;display:flex;align-items:center;justify-content:center;min-height:100vh;">
  <div>正在完成授权跳转，如未自动跳转请 <a href="{escaped_target}" style="color:#60a5fa;">点击此处继续</a>。</div>
  <script>window.location.replace({js_target});</script>
</body>
</html>"""
            return self._send_html(200, redirect_page)

        def _extract_client_creds(self, form_params: dict):
            client_id = form_params.get("client_id", "")
            client_secret = form_params.get("client_secret", "")
            auth = self.headers.get("Authorization", "")
            if auth.lower().startswith("basic "):
                try:
                    decoded = base64.b64decode(auth[6:].strip()).decode("utf-8")
                    if ":" in decoded:
                        b_id, b_sec = decoded.split(":", 1)
                        client_id = client_id or urllib.parse.unquote(b_id)
                        client_secret = client_secret or urllib.parse.unquote(b_sec)
                except Exception:
                    pass
            return client_id, client_secret

        def _handle_token(self):
            raw = self._read_body().decode("utf-8", errors="replace")
            ctype = self.headers.get("Content-Type", "")
            if "application/json" in ctype:
                try:
                    params = json.loads(raw) if raw else {}
                except Exception:
                    params = {}
            else:
                qs = urllib.parse.parse_qs(raw, keep_blank_values=True)
                params = {k: (v[0] if v else "") for k, v in qs.items()}

            client_id, client_secret = self._extract_client_creds(params)
            if client_id and client_id in state.clients:
                rec = state.clients[client_id]
                expected_secret = rec.get("client_secret", "")
                method = rec.get("token_endpoint_auth_method", "client_secret_post")
                if method != "none" and expected_secret and client_secret:
                    if not hmac.compare_digest(client_secret, expected_secret):
                        return self._send_json(401, {"error": "invalid_client"})

            grant_type = params.get("grant_type", "")
            try:
                if grant_type == "authorization_code":
                    tokens = state.exchange_code(
                        code=params.get("code", ""),
                        client_id=client_id,
                        redirect_uri=params.get("redirect_uri", ""),
                        code_verifier=params.get("code_verifier", ""),
                    )
                    return self._send_json(200, tokens)
                elif grant_type == "refresh_token":
                    tokens = state.refresh_access_token(
                        refresh_token=params.get("refresh_token", ""),
                        client_id=client_id,
                    )
                    return self._send_json(200, tokens)
                else:
                    return self._send_json(400, {"error": "unsupported_grant_type"})
            except Exception as e:
                return self._send_json(400, {"error": "invalid_grant", "error_description": str(e)})

        def _handle_revoke(self):
            raw = self._read_body().decode("utf-8", errors="replace")
            qs = urllib.parse.parse_qs(raw, keep_blank_values=True)
            token = (qs.get("token") or [""])[0]
            if token:
                state.revoke_token(token)
            return self._send_json(200, {"revoked": True})

        def _proxy_mcp(self, method: str):
            body = self._read_body() if method in ("POST", "PUT", "PATCH", "DELETE") else None
            auth = self.headers.get("Authorization", "")
            token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not state.verify_bearer(token):
                base = self._public_base()
                www_auth = f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource/mcp"'
                return self._send_json(
                    401,
                    {"error": "unauthorized", "error_description": "Bearer token required"},
                    extra_headers={"WWW-Authenticate": www_auth},
                )
            parsed = urllib.parse.urlparse(self.path)
            target_path = parsed.path
            if parsed.query:
                target_path = f"{target_path}?{parsed.query}"

            fwd_headers = {}
            for k, v in self.headers.items():
                kl = k.lower()
                if kl in HOP_BY_HOP_HEADERS or kl in ("host", "authorization", "content-length"):
                    continue
                fwd_headers[k] = v
            fwd_headers["Host"] = f"{config['upstream_host']}:{config['upstream_port']}"
            fwd_headers["Authorization"] = f"Bearer {config['upstream_auth_key']}"
            if body is not None:
                fwd_headers["Content-Length"] = str(len(body))

            try:
                conn = http.client.HTTPConnection(config["upstream_host"], config["upstream_port"], timeout=300)
                conn.request(method, target_path, body=body, headers=fwd_headers)
                resp = conn.getresponse()

                # Follow internal trailing-slash 307/308 redirect transparently on upstream
                if resp.status in (307, 308):
                    loc = resp.getheader("Location", "")
                    resp.read()
                    conn.close()
                    if loc:
                        loc_parsed = urllib.parse.urlparse(loc)
                        new_path = loc_parsed.path or "/mcp/"
                        if loc_parsed.query:
                            new_path = f"{new_path}?{loc_parsed.query}"
                        conn = http.client.HTTPConnection(config["upstream_host"], config["upstream_port"], timeout=300)
                        conn.request(method, new_path, body=body, headers=fwd_headers)
                        resp = conn.getresponse()

                self.send_response(resp.status, resp.reason)
                is_chunked_upstream = resp.getheader("Transfer-Encoding", "").lower() == "chunked"
                content_type = resp.getheader("Content-Type", "")
                is_sse = "text/event-stream" in content_type.lower()

                for hk, hv in resp.getheaders():
                    hkl = hk.lower()
                    if hkl in HOP_BY_HOP_HEADERS:
                        continue
                    if is_sse and hkl == "content-length":
                        continue
                    self.send_header(hk, hv)

                if is_sse or is_chunked_upstream:
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("X-Accel-Buffering", "no")
                    # Use Connection: close for streaming when Content-Length is unknown
                    self.close_connection = True
                    self.send_header("Connection", "close")
                    self.end_headers()
                    while True:
                        chunk = resp.read(4096)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
                else:
                    resp_body = resp.read()
                    if not resp.getheader("Content-Length"):
                        self.send_header("Content-Length", str(len(resp_body)))
                    self.end_headers()
                    if resp_body:
                        self.wfile.write(resp_body)
                        self.wfile.flush()
                conn.close()
            except Exception as e:
                return self._send_json(502, {"error": "bad_gateway", "error_description": str(e)})

    return GatewayHandler


def main():
    parser = argparse.ArgumentParser(description="Windows-MCP OAuth 2.1 Gateway for Gemini")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--upstream-host", default="127.0.0.1")
    parser.add_argument("--upstream-port", type=int, default=8765)
    parser.add_argument("--upstream-auth-key", required=True)
    parser.add_argument("--public-url", default="")
    parser.add_argument("--state-file", required=True)
    parser.add_argument("--client-id", default="gemini-windows-mcp")
    parser.add_argument("--client-secret", required=True)
    parser.add_argument("--owner-pin", required=True)
    args = parser.parse_args()

    state = GatewayState(
        state_file=args.state_file,
        static_client_id=args.client_id,
        static_client_secret=args.client_secret,
        owner_pin=args.owner_pin,
    )
    config = {
        "host": args.host,
        "port": args.port,
        "upstream_host": args.upstream_host,
        "upstream_port": args.upstream_port,
        "upstream_auth_key": args.upstream_auth_key,
        "public_url": args.public_url,
    }

    server = ThreadingHTTPServer((args.host, args.port), make_handler(config, state))
    sys.stderr.write(f"[Gateway] Listening on http://{args.host}:{args.port} -> upstream {args.upstream_host}:{args.upstream_port}\n")
    sys.stderr.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
