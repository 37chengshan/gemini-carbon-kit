"""Unified CLI entrypoints: `gemtask`, `gemwatch`, and `gemdrive`."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .config import KitConfig, apply_runtime_path, load_config
from .drive_sync import apply_result, inspect_staging, pack_snapshot
from .state import TaskStore, evaluate_task, running_tasks
from .ui_driver import (
    conversations,
    handle_attention,
    nudge_task,
    pump_queue,
    relaunch_app,
    resolve_ui_backend,
    snap,
    start_task,
    ui_file_lock,
    watch_ui_approvals_loop,
)
from .ui_windows import validate_dual_mcp_config
from .watcher import poll_status_once, watch_status_loop


def _build_config_from_ns(ns: argparse.Namespace) -> KitConfig:
    cfg = load_config(getattr(ns, "config", None))
    if getattr(ns, "state_dir", None):
        cfg.state_dir = Path(ns.state_dir).expanduser().resolve()
    if getattr(ns, "max_running", None) is not None:
        cfg.max_running = int(ns.max_running)
    if getattr(ns, "webhook_file", None):
        cfg.webhook_file = Path(ns.webhook_file).expanduser().resolve()
    if getattr(ns, "ui_backend", None):
        cfg.ui_backend = str(ns.ui_backend).strip().lower()
    apply_runtime_path(cfg)
    cfg.ensure_dirs()
    return cfg


def _cmd_start(cfg: KitConfig, ns: argparse.Namespace) -> None:
    folder = str(Path(ns.folder).expanduser().resolve())
    prompt = ns.prompt if ns.prompt else Path(ns.prompt_file).expanduser().read_text(encoding="utf-8")
    with ui_file_lock(cfg.ui_lock_file):
        out = start_task(cfg, folder, prompt, ns.id)
    print(json.dumps(out, ensure_ascii=False))


def _cmd_status(cfg: KitConfig, ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    convs = conversations(snap(cfg)) if not getattr(ns, "no_ui", False) else None
    task_id = getattr(ns, "id", None)
    tasks = [store.load(task_id)] if task_id else store.all_tasks()
    for task in tasks:
        if not task:
            sys.exit(f"unknown task id: {task_id}")
        state, _fs, ui = evaluate_task(task, convs, cfg)
        mins = (time.time() - task.get("started", time.time())) / 60
        step_str = f"\tstep={task['step']}" if task.get("step") and state == "running" else ""
        print(f"{task['id']}\t{state}\t{mins:.0f}m\tui={ui or '-'}\t{task['folder']}{step_str}")


def _cmd_wait(cfg: KitConfig, ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    task = store.load(ns.id) or sys.exit(f"unknown task id: {ns.id}")
    deadline = time.time() + ns.timeout
    attention_streak = 0
    state = "unknown"

    while time.time() < deadline:
        try:
            convs = conversations(snap(cfg))
        except RuntimeError:
            convs = None
        state, _fs, ui = evaluate_task(task, convs, cfg)
        elapsed = time.time() - task.get("started", time.time())
        if state in ("done", "failed") or (state == "ready-no-file" and elapsed > 60):
            rfile = store.report_file(task)
            print(f"[{task['id']}] {state} after {elapsed / 60:.1f} min")
            if rfile.exists():
                print(rfile.read_text(encoding="utf-8", errors="replace")[-6000:])
            sys.exit(0 if state == "done" else 1)

        attention_streak = attention_streak + 1 if state.startswith("attention") else 0
        if attention_streak >= 3:
            print(f"[{task['id']}] needs attention in {cfg.app_name}: {ui}")
            sys.exit(4)
        time.sleep(ns.interval)

    print(f"[{task['id']}] timeout, last state={state}")
    sys.exit(2)


def _cmd_enqueue(cfg: KitConfig, ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    prompt = ns.prompt if ns.prompt else Path(ns.prompt_file).expanduser().read_text(encoding="utf-8")
    try:
        job = store.enqueue(ns.folder, prompt, ns.id)
    except ValueError as exc:
        sys.exit(str(exc))
    print(f"queued {job['id']} ({len(store.queued_jobs())} in queue)")


def _cmd_check(cfg: KitConfig, _ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    started = pump_queue(cfg)
    convs = conversations(snap(cfg))
    approved: list[str] = []

    with ui_file_lock(cfg.ui_lock_file):
        for task in store.all_tasks():
            if not task.get("acked") and evaluate_task(task, convs, cfg)[0].startswith("attention"):
                ok, note = handle_attention(cfg, task)
                task.setdefault("notes", []).append(note)
                store.save(task)
                if ok:
                    approved.append(task["id"])

    if approved:
        time.sleep(3.0)
        convs = conversations(snap(cfg))
    for tid in approved:
        print(f"APPROVED {tid}")

    finished: list[tuple[dict, str]] = []
    for task in store.all_tasks():
        if task.get("acked"):
            continue
        st = evaluate_task(task, convs, cfg)[0]
        elapsed = time.time() - task.get("started", time.time())
        if (
            st in ("done", "failed")
            or st.startswith("attention")
            or (st == "ready-no-file" and elapsed > cfg.ready_no_file_grace_sec)
        ):
            finished.append((task, st))

    active = running_tasks(store, convs)
    queued_count = len(store.queued_jobs())
    for task, st in finished:
        print(f"FINISHED {task['id']}\t{st}\t{store.report_file(task)}")
    for tid in started:
        print(f"STARTED {tid}")
    print(f"running={len(active)} queued={queued_count} free={max(cfg.max_running - len(active), 0)}")

    idle_flag = cfg.state_dir / "idle-notified"
    is_idle = queued_count == 0 and len(active) < cfg.max_running
    if not is_idle:
        idle_flag.unlink(missing_ok=True)
    wake_idle = is_idle and (
        not idle_flag.exists() or time.time() - idle_flag.stat().st_mtime > cfg.idle_notify_interval_sec
    )
    if wake_idle:
        idle_flag.touch()
        print(f"IDLE: queue empty, {cfg.app_name} has free slots")
    sys.exit(0 if (finished or wake_idle) else 1)


def _cmd_events(cfg: KitConfig, ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    hits: list[str] = []
    for task in store.all_tasks():
        if task.get("acked"):
            continue
        sfile = store.status_file(task)
        try:
            st = str(json.loads(sfile.read_text(encoding="utf-8")).get("state") or "").lower()
        except Exception:
            st = ""
        if st in ("done", "failed"):
            hits.append(f"FINISHED {task['id']}\t{st}\t{store.report_file(task)}")

    if hits:
        print("\n".join(hits))
        sys.exit(0)

    if getattr(ns, "files_only", False):
        sys.exit(1)

    stamp = cfg.state_dir / "last-full-check"
    if stamp.exists() and time.time() - stamp.stat().st_mtime < cfg.full_check_interval_sec:
        sys.exit(1)
    stamp.touch()
    _cmd_check(cfg, ns)


def _cmd_ack(cfg: KitConfig, ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    acked = store.ack(ns.ids)
    print("acked", " ".join(acked))


def _cmd_nudge(cfg: KitConfig, ns: argparse.Namespace) -> None:
    store = TaskStore(cfg)
    with ui_file_lock(cfg.ui_lock_file):
        for tid in ns.ids:
            task = store.load(tid) or sys.exit(f"unknown task id: {tid}")
            print(tid, nudge_task(cfg, task, getattr(ns, "message", None)))


def _cmd_watch(cfg: KitConfig, ns: argparse.Namespace) -> None:
    if ns.mode == "files":
        if ns.once:
            print(json.dumps(poll_status_once(cfg), ensure_ascii=False, indent=2))
            return
        watch_status_loop(cfg, interval_sec=ns.interval)
    else:
        watch_ui_approvals_loop(cfg, interval_sec=ns.interval)


def _cmd_config(cfg: KitConfig, _ns: argparse.Namespace) -> None:
    pub = cfg.to_public_dict()
    pub["resolved_ui_backend"] = resolve_ui_backend(cfg)
    print(json.dumps(pub, ensure_ascii=False, indent=2))


def _cmd_validate_mcp(cfg: KitConfig, ns: argparse.Namespace) -> None:
    del cfg
    report = validate_dual_mcp_config(ns.mcp_config)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report.get("ok"):
        sys.exit(1)


def build_gemtask_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gemtask",
        description="Dispatch, queue, inspect, and watch coding tasks in the Gemini desktop app (macOS & Windows).",
    )
    p.add_argument("--config", help="Path to config.json")
    p.add_argument("--state-dir", help="Override state directory")
    p.add_argument("--max-running", type=int, help="Override max concurrent tasks")
    p.add_argument("--webhook-file", help="Override webhook secret file path")
    p.add_argument(
        "--ui-backend",
        choices=("auto", "macos", "windows"),
        help="Desktop UI driver backend (default: auto -> macOS agent-desktop on Darwin, Windows-MCP on Windows)",
    )

    sub = p.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("start", help="Immediately dispatch a task to the Gemini desktop app")
    st.add_argument("--folder", required=True)
    grp = st.add_mutually_exclusive_group(required=True)
    grp.add_argument("--prompt")
    grp.add_argument("--prompt-file")
    st.add_argument("--id")

    enq = sub.add_parser("enqueue", help="Add a task to the local queue for slot-based dispatch")
    enq.add_argument("--folder", required=True)
    egrp = enq.add_mutually_exclusive_group(required=True)
    egrp.add_argument("--prompt")
    egrp.add_argument("--prompt-file")
    enq.add_argument("--id")

    ss = sub.add_parser("status", help="Show status of one or all tracked tasks")
    ss.add_argument("id", nargs="?")
    ss.add_argument("--no-ui", action="store_true", help="Evaluate from local files only without UI snapshot")

    ls = sub.add_parser("list", help="Alias for `gemtask status` across all tasks")
    ls.add_argument("--no-ui", action="store_true")

    wt = sub.add_parser("wait", help="Block until a task reaches done/failed or times out")
    wt.add_argument("id")
    wt.add_argument("--timeout", type=int, default=3600)
    wt.add_argument("--interval", type=int, default=30)

    sub.add_parser("check", help="Pump queue, inspect sidebar/files, exit 0 when orchestrator action is needed")

    ev = sub.add_parser("events", help="Fast file-only status.json precheck with periodic UI fallback")
    ev.add_argument("--files-only", action="store_true", help="Never fall back to UI snapshot")

    nd = sub.add_parser("nudge", help="Remind a task thread to write its report and status.json")
    nd.add_argument("ids", nargs="+")
    nd.add_argument("--message", help="Custom nudge prompt")

    ak = sub.add_parser("ack", help="Acknowledge completed tasks so watchers stop reporting them")
    ak.add_argument("ids", nargs="+")

    wc = sub.add_parser("watch", help="Watch status.json files (webhook) or UI approval cards")
    wc.add_argument("--mode", choices=("files", "ui"), default="files")
    wc.add_argument("--interval", type=float, default=None)
    wc.add_argument("--once", action="store_true", help="Run a single file-watch pass and exit")

    sub.add_parser("config", help="Print active configuration (secrets redacted)")

    vm = sub.add_parser(
        "validate-mcp",
        help="Validate a Windows Dual-MCP JSON file (gemini-local-mcp + CursorTouch/Windows-MCP)",
    )
    vm.add_argument("mcp_config", help="Path to mcpServers JSON file (e.g. examples/windows-mcp-combo.json)")
    return p


def gemtask_main(argv: list[str] | None = None) -> None:
    parser = build_gemtask_parser()
    ns = parser.parse_args(argv)
    cfg = _build_config_from_ns(ns)

    try:
        handlers = {
            "start": _cmd_start,
            "enqueue": _cmd_enqueue,
            "status": _cmd_status,
            "list": _cmd_status,
            "wait": _cmd_wait,
            "check": _cmd_check,
            "events": _cmd_events,
            "nudge": _cmd_nudge,
            "ack": _cmd_ack,
            "watch": _cmd_watch,
            "config": _cmd_config,
            "validate-mcp": _cmd_validate_mcp,
        }
        handlers[ns.cmd](cfg, ns)
    except RuntimeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        if ns.cmd in ("check", "events") and relaunch_app(cfg):
            flag = cfg.state_dir / "error-notified"
            if not flag.exists() or time.time() - flag.stat().st_mtime > cfg.idle_notify_interval_sec:
                flag.touch()
                print(f"ERROR: gemtask {ns.cmd} failed ({cfg.app_name} relaunched); check app window")
                sys.exit(0)
        sys.exit(3)


def gemwatch_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="gemwatch",
        description="Watch <id>.status.json every 3s and notify webhook on done/failed.",
    )
    parser.add_argument("--config", help="Path to config.json")
    parser.add_argument("--state-dir", help="Override state directory")
    parser.add_argument("--webhook-file", help="Override webhook URL file path")
    parser.add_argument("--interval", type=float, default=None, help="Polling interval in seconds (default 3.0)")
    parser.add_argument("--once", action="store_true", help="Run a single poll pass and print JSON events")
    ns = parser.parse_args(argv)

    cfg = _build_config_from_ns(ns)
    if ns.once:
        print(json.dumps(poll_status_once(cfg), ensure_ascii=False, indent=2))
        return
    watch_status_loop(cfg, interval_sec=ns.interval)


def gemdrive_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="gemdrive",
        description="Pack local repositories for Drive/gemini-dev/<project>/ and apply cloud subagent results.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    pk = sub.add_parser("pack", help="Create snapshot manifest, readable context.md, and bundle.tar.gz")
    pk.add_argument("--project-dir", default=".")
    pk.add_argument("--staging-dir", required=True)
    pk.add_argument("--project-name")
    pk.add_argument("--snapshot-id")

    ap = sub.add_parser("apply", help="Verify base SHA-256 hashes and apply <subtask>.result.json")
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--result", required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")

    st = sub.add_parser("status", help="Inspect snapshots and outbox results in staging directory")
    st.add_argument("--staging-dir", required=True)

    ns = parser.parse_args(argv)
    if ns.cmd == "pack":
        out = pack_snapshot(ns.project_dir, ns.staging_dir, ns.project_name, ns.snapshot_id)
    elif ns.cmd == "apply":
        out = apply_result(ns.project_dir, ns.result, ns.manifest, dry_run=ns.dry_run, force=ns.force)
        if not out.get("ok"):
            print(json.dumps(out, ensure_ascii=False, indent=2))
            sys.exit(1)
    else:
        out = inspect_staging(ns.staging_dir)
    print(json.dumps(out, ensure_ascii=False, indent=2))
