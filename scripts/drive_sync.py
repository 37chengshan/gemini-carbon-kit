#!/usr/bin/env python3
"""Standalone helper CLI for packing local code to Google Drive and applying cloud subagent results."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.cli import gemdrive_main  # noqa: E402

if __name__ == "__main__":
    gemdrive_main()
