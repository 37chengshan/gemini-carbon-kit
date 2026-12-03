#!/usr/bin/env python3
"""Standalone entrypoint for the root-jailed Gemini Local MCP Server (Windows / macOS / Linux).

Can be invoked directly without `pip install`:
    python mcp/gemini_local_mcp.py --root D:\\projects\\my-app
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
