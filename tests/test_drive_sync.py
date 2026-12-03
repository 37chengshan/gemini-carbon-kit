"""Offline unit tests for Google Drive sync helper (`pack_snapshot` and `apply_result`)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.drive_sync import apply_result, pack_snapshot, sha256_bytes  # noqa: E402


class TestDriveSync(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.repo = self.base / "sample-repo"
        self.stage = self.base / "drive-stage"
        self.repo.mkdir(parents=True)
        (self.repo / "src").mkdir()
        (self.repo / "src" / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (self.repo / ".env").write_text("API_KEY=do-not-pack\n", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pack_excludes_secrets_and_apply_verifies_sha256(self) -> None:
        packed = pack_snapshot(self.repo, self.stage, project_name="sample-repo", snapshot_id="snap-test")
        self.assertEqual(packed["file_count"], 1)

        manifest = json.loads(Path(packed["manifest_path"]).read_text(encoding="utf-8"))
        paths = [f["path"] for f in manifest["files"]]
        self.assertEqual(paths, ["src/calc.py"])
        base_sha = manifest["files"][0]["sha256"]

        context_md = Path(packed["context_md_path"]).read_text(encoding="utf-8")
        self.assertNotIn("do-not-pack", context_md)
        self.assertIn("def add(a, b):", context_md)

        # Simulate cloud subagent writing outbox/sub-1.result.json
        result_path = Path(packed["outbox_dir"]) / "sub-1.result.json"
        result_payload = {
            "protocol": "gemini-carbon-drive-sync/v1",
            "subtask_id": "sub-1",
            "snapshot_id": "snap-test",
            "status": "done",
            "summary": "Added multiply function",
            "changes": [
                {
                    "action": "write",
                    "path": "src/calc.py",
                    "base_sha256": base_sha,
                    "content": "def add(a, b):\n    return a + b\n\ndef mul(a, b):\n    return a * b\n",
                },
                {
                    "action": "write",
                    "path": "tests/test_calc.py",
                    "base_sha256": None,
                    "content": "from src.calc import mul\nassert mul(2, 3) == 6\n",
                },
            ],
        }
        result_path.write_text(json.dumps(result_payload), encoding="utf-8")

        # Dry run leaves disk untouched
        dry = apply_result(self.repo, result_path, packed["manifest_path"], dry_run=True)
        self.assertTrue(dry["ok"])
        self.assertFalse((self.repo / "tests" / "test_calc.py").exists())

        # Real apply updates calc.py and creates test_calc.py
        applied = apply_result(self.repo, result_path, packed["manifest_path"], dry_run=False)
        self.assertTrue(applied["ok"])
        self.assertIn("def mul", (self.repo / "src" / "calc.py").read_text(encoding="utf-8"))
        self.assertTrue((self.repo / "tests" / "test_calc.py").exists())

        # Re-applying stale base_sha256 now detects conflict cleanly
        conflict = apply_result(self.repo, result_path, packed["manifest_path"], dry_run=False)
        self.assertFalse(conflict["ok"])
        self.assertEqual(conflict["conflicts"][0]["path"], "src/calc.py")

    def test_apply_blocks_path_traversal(self) -> None:
        bad_result = self.base / "bad.result.json"
        bad_result.write_text(
            json.dumps(
                {
                    "subtask_id": "evil",
                    "changes": [{"action": "write", "path": "../pwned.txt", "content": "nope"}],
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            apply_result(self.repo, bad_result)


if __name__ == "__main__":
    unittest.main()
