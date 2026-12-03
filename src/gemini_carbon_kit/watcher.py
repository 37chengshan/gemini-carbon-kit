"""3-second status.json file watcher and webhook dispatcher."""

from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Callable

from .config import KitConfig
from .state import TaskStore


UrlOpenFunc = Callable[[urllib.request.Request, float], Any]


def _default_sender(req: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(req, timeout=timeout)


def load_sent_ids(config: KitConfig) -> set[str]:
    if not config.sent_file.exists():
        return set()
    try:
        data = json.loads(config.sent_file.read_text(encoding="utf-8"))
        return set(str(x) for x in data) if isinstance(data, list) else set()
    except Exception:
        return set()


def save_sent_ids(config: KitConfig, sent: set[str]) -> None:
    config.ensure_dirs()
    config.sent_file.write_text(json.dumps(sorted(sent), indent=2) + "\n", encoding="utf-8")


def poll_status_once(
    config: KitConfig,
    urlopen_fn: UrlOpenFunc = _default_sender,
    timeout_sec: float = 15.0,
) -> list[dict[str, Any]]:
    """Scan tracked un-acked tasks once and dispatch webhook event on done/failed."""
    store = TaskStore(config)
    sent = load_sent_ids(config)
    target = config.load_webhook_url()
    events: list[dict[str, Any]] = []

    for task in store.all_tasks():
        tid = task["id"]
        if task.get("acked") or tid in sent:
            continue

        sfile = store.status_file(task)
        if not sfile.exists():
            continue

        try:
            payload = json.loads(sfile.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue

        st = str(payload.get("state") or "").lower()
        if st not in ("done", "failed"):
            continue

        report_path = str(payload.get("report") or store.report_file(task))
        if not target:
            events.append({"id": tid, "state": st, "notified": False, "reason": "no_webhook_configured"})
            continue

        if not target.startswith(("https://", "http://")):
            events.append({"id": tid, "state": st, "notified": False, "reason": "invalid_scheme"})
            continue

        data_bytes = json.dumps(
            {
                "id": tid,
                "state": st,
                "report": report_path,
                "updated": payload.get("updated") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(
            target,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
        )
        try:
            resp = urlopen_fn(req, timeout_sec)
            close_fn = getattr(resp, "close", None)
            if callable(close_fn):
                close_fn()
            sent.add(tid)
            save_sent_ids(config, sent)
            events.append({"id": tid, "state": st, "notified": True, "report": report_path})
        except Exception as exc:
            events.append({"id": tid, "state": st, "notified": False, "error": type(exc).__name__})

    return events


def watch_status_loop(
    config: KitConfig,
    interval_sec: float | None = None,
    urlopen_fn: UrlOpenFunc = _default_sender,
) -> None:
    """Poll status files every interval_sec (default 3s) and notify orchestrator."""
    sleep_sec = interval_sec if interval_sec is not None else config.watch_interval_sec
    while True:
        events = poll_status_once(config, urlopen_fn=urlopen_fn)
        for ev in events:
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            if ev.get("notified"):
                print(f"{ts} notified {ev['id']} {ev['state']}", flush=True)
            elif ev.get("error"):
                print(f"{ts} notify_failed {ev['id']} {ev['error']}", flush=True)
        time.sleep(sleep_sec)
