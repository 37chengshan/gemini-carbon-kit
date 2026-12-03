#!/usr/bin/env python3
"""Bridge MCP stdio (Content-Length or newline framing) to a Streamable HTTP MCP endpoint.

Used by Gemini desktop App's "local MCP" connector when the actual server lives on
another machine and is reachable only over localhost (for example through a
`winbridge port forward`). Zero third-party dependencies; Python 3.10+.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO

TIMEOUT_SEC = 90


def read_message(stream: BinaryIO) -> tuple[Any | None, str | None]:
    line = stream.readline()
    if not line:
        return None, None
    stripped = line.strip()
    if not stripped:
        return read_message(stream)
    if stripped.lower().startswith(b"content-length:"):
        length = int(stripped.split(b":", 1)[1].strip())
        while True:
            header = stream.readline()
            if not header or header in (b"\r\n", b"\n"):
                break
        return json.loads(stream.read(length)), "content-length"
    return json.loads(stripped), "newline"


def write_message(stream: BinaryIO, payload: Any, framing: str) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if framing == "content-length":
        stream.write(b"Content-Length: %d\r\n\r\n" % len(raw) + raw)
    else:
        stream.write(raw + b"\n")
    stream.flush()


def response_id(payload: Any) -> Any:
    if isinstance(payload, dict):
        return payload.get("id")
    return None


class HTTPMCPClient:
    def __init__(self, url: str, token: str | None) -> None:
        self.url = url
        self.token = token
        self.session_id: str | None = None

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        return headers

    def _post(self, payload: Any) -> tuple[int, dict[str, str], bytes]:
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SEC) as response:
                session = next(
                    (v for k, v in response.headers.items() if k.lower() == "mcp-session-id"),
                    None,
                )
                if session:
                    self.session_id = session
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def initialize(self) -> dict[str, Any]:
        status, _headers, body = self._post(
            {
                "jsonrpc": "2.0",
                "id": 0,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "gemini-stdio-bridge", "version": "0.1.0"},
                },
            }
        )
        if status != 200:
            raise RuntimeError(f"initialize failed: HTTP {status}: {body[:300]!r}")
        return json.loads(body)

    def call(self, payload: Any) -> tuple[Any | None, int]:
        status, headers, body = self._post(payload)
        if status == 202 or not body:
            return None, status
        content_type = next(
            (v for k, v in headers.items() if k.lower() == "content-type"), ""
        )
        if "text/event-stream" in content_type:
            data_lines = [
                line[6:]
                for line in body.decode("utf-8", "replace").splitlines()
                if line.startswith("data: ")
            ]
            if not data_lines:
                return None, status
            body = data_lines[-1].encode("utf-8")
        try:
            return json.loads(body), status
        except json.JSONDecodeError:
            return (
                {
                    "jsonrpc": "2.0",
                    "id": response_id(payload),
                    "error": {"code": -32603, "message": f"HTTP {status}: invalid JSON response"},
                },
                status,
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="MCP stdio to Streamable HTTP bridge")
    parser.add_argument("--url", required=True, help="Streamable HTTP MCP endpoint, e.g. http://127.0.0.1:18765/mcp")
    parser.add_argument("--token-file", default="", help="File containing the Bearer token")
    args = parser.parse_args()

    token = None
    if args.token_file:
        token = Path(args.token_file).expanduser().read_text(encoding="utf-8-sig").strip()
        if not token:
            raise SystemExit("Token file is empty")

    client = HTTPMCPClient(args.url, token)
    client.initialize()

    instream = sys.stdin.buffer
    outstream = sys.stdout.buffer

    while True:
        payload, framing = read_message(instream)
        if payload is None and framing is None:
            break
        assert framing is not None
        is_notification = isinstance(payload, dict) and "id" not in payload
        try:
            response, _status = client.call(payload)
            if response is None:
                if is_notification:
                    continue
                response = {
                    "jsonrpc": "2.0",
                    "id": response_id(payload),
                    "error": {"code": -32603, "message": "Empty response from MCP endpoint"},
                }
        except Exception as exc:  # noqa: BLE001
            if is_notification:
                continue
            response = {
                "jsonrpc": "2.0",
                "id": response_id(payload),
                "error": {"code": -32603, "message": f"Bridge error: {type(exc).__name__}"},
            }
        write_message(outstream, response, framing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
