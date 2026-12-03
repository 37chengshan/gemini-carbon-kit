"""Offline unit tests for KitConfig, TaskStore, evaluate_task, approval_ok, and poll_status_once."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from gemini_carbon_kit.config import KitConfig, load_config  # noqa: E402
from gemini_carbon_kit.state import (  # noqa: E402
    TaskStore,
    approval_ok,
    build_task_footer,
    evaluate_task,
)
from gemini_carbon_kit.watcher import poll_status_once  # noqa: E402


class TestStateMachineAndConfig(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.state_dir = self.base / "state"
        self.project_dir = self.base / "repo"
        self.project_dir.mkdir(parents=True)
        self.webhook_file = self.base / "webhook.txt"
        self.cfg = KitConfig(
            state_dir=self.state_dir,
            webhook_file=self.webhook_file,
            max_running=4,
        )
        self.store = TaskStore(self.cfg)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_config_loads_json_and_redacts_secret(self) -> None:
        self.webhook_file.write_text("https://example.invalid/hooks/secret-token-123\n", encoding="utf-8")
        cfg_file = self.base / "config.json"
        cfg_file.write_text(
            json.dumps(
                {
                    "max_running": 2,
                    "state_dir": str(self.state_dir),
                    "webhook_file": str(self.webhook_file),
                    "watch_interval_sec": 1.5,
                }
            ),
            encoding="utf-8",
        )
        loaded = load_config(cfg_file)
        self.assertEqual(loaded.max_running, 2)
        self.assertEqual(loaded.watch_interval_sec, 1.5)
        pub = loaded.to_public_dict()
        self.assertTrue(pub["webhook_configured"])
        self.assertNotIn("secret-token-123", json.dumps(pub))

    def test_enqueue_save_and_ack_lifecycle(self) -> None:
        job = self.store.enqueue(self.project_dir, "Fix parser edge case", task_id="t-01")
        self.assertEqual(job["id"], "t-01")
        self.assertEqual(len(self.store.queued_jobs()), 1)

        with self.assertRaises(ValueError):
            self.store.enqueue(self.project_dir, "Duplicate", task_id="t-01")

        record = {
            "id": "t-02",
            "folder": str(self.project_dir),
            "conv": "c1",
            "started": time.time(),
        }
        self.store.save(record)
        self.assertEqual(len(self.store.all_tasks()), 1)

        acked = self.store.ack(["t-02"])
        self.assertEqual(acked, ["t-02"])
        self.assertIn("acked", self.store.load("t-02") or {})

    def test_evaluate_task_transitions(self) -> None:
        task = {
            "id": "job-a",
            "folder": str(self.project_dir),
            "conv": "conv-9",
            "started": time.time(),
        }
        self.store.save(task)

        # 1. Unknown when neither files nor UI exist
        st, fs, ui = evaluate_task(task, convs={}, config=self.cfg)
        self.assertEqual((st, fs, ui), ("unknown", None, None))

        # 2. Running with step from .status.json
        sfile = self.store.status_file(task)
        sfile.parent.mkdir(parents=True, exist_ok=True)
        sfile.write_text(
            json.dumps({"id": "job-a", "state": "running", "step": "running unit tests"}),
            encoding="utf-8",
        )
        st, fs, _ = evaluate_task(task, convs={"conv-9": ("Job A", "进行中")}, config=self.cfg)
        self.assertEqual(st, "running")
        self.assertEqual(fs, "WRITING")
        self.assertEqual(task.get("step"), "running unit tests")

        # 3. Attention when sidebar shows approval state and no file exists yet
        sfile.unlink()
        st, _, ui = evaluate_task(task, convs={"conv-9": ("Job A", "需要确认")}, config=self.cfg)
        self.assertEqual(st, "attention:需要确认")

        # 4. Ready-no-file when UI says Ready / 准备就绪 without report
        st, _, _ = evaluate_task(task, convs={"conv-9": ("Job A", "Ready")}, config=self.cfg)
        self.assertEqual(st, "ready-no-file")

        # 5. Done when report ends with STATUS: DONE
        rfile = self.store.report_file(task)
        rfile.write_text("# Summary\nAll tests passed.\n\nSTATUS: DONE\n", encoding="utf-8")
        st, fs, _ = evaluate_task(task, convs={"conv-9": ("Job A", "准备就绪")}, config=self.cfg)
        self.assertEqual((st, fs), ("done", "DONE"))

        # 6. Failed via status.json when report is absent
        rfile.unlink()
        sfile.write_text(json.dumps({"id": "job-a", "state": "failed"}), encoding="utf-8")
        st, fs, _ = evaluate_task(task, convs={}, config=self.cfg)
        self.assertEqual((st, fs), ("failed", "FAILED"))

    def test_approval_ok_guardrails(self) -> None:
        folder = str(self.project_dir.resolve())
        ok, _ = approval_ok(folder, f"pytest {folder}/tests -q")
        self.assertTrue(ok)

        ok, _ = approval_ok(folder, "gh pr view 42")
        self.assertTrue(ok)

        ok, why = approval_ok(folder, "git push origin main")
        self.assertFalse(ok)
        self.assertEqual(why, "denylisted command")

        ok, why = approval_ok(folder, "gh api repos/org/repo/issues -X POST -f title=hi")
        self.assertFalse(ok)
        self.assertEqual(why, "gh api write")

        ok, why = approval_ok(folder, "cat /Users/otheruser/secrets.txt")
        self.assertFalse(ok)
        self.assertIn("path outside task folder", why)

    def test_watcher_poll_once_deduplicates_and_skips_acked(self) -> None:
        self.webhook_file.write_text("https://example.invalid/webhook\n", encoding="utf-8")
        t1 = {"id": "w-1", "folder": str(self.project_dir), "started": time.time()}
        t2 = {"id": "w-2", "folder": str(self.project_dir), "started": time.time(), "acked": time.time()}
        self.store.save(t1)
        self.store.save(t2)

        for tid in ("w-1", "w-2"):
            sf = self.store.status_file({"id": tid, "folder": str(self.project_dir)})
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text(json.dumps({"id": tid, "state": "done"}), encoding="utf-8")

        delivered: list[dict] = []

        class DummyResp:
            def close(self) -> None:
                pass

        def fake_sender(req, timeout):
            delivered.append(json.loads(req.data.decode("utf-8")))
            return DummyResp()

        first = poll_status_once(self.cfg, urlopen_fn=fake_sender)
        self.assertEqual(len(first), 1)
        self.assertTrue(first[0]["notified"])
        self.assertEqual(delivered[0]["id"], "w-1")
        self.assertEqual(delivered[0]["state"], "done")

        # Second poll should not re-notify w-1
        second = poll_status_once(self.cfg, urlopen_fn=fake_sender)
        self.assertEqual(second, [])
        self.assertEqual(len(delivered), 1)

    def test_build_task_footer_contains_contract(self) -> None:
        footer = build_task_footer("demo-1", "/tmp/demo-1.md", "/tmp/demo-1.status.json")
        self.assertIn("STATUS: DONE", footer)
        self.assertIn("GEMINI_TASK_DONE demo-1", footer)
        self.assertIn("RequiresNetworkAccess=false", footer)


if __name__ == "__main__":
    unittest.main()
