#!/usr/bin/env python3
"""CLI entrypoint wrapper for `gemwatch` (3-second status.json file watcher + webhook notifier)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parent / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.cli import gemwatch_main  # noqa: E402

if __name__ == "__main__":
    gemwatch_main()
