"""macOS Accessibility driver for the Gemini desktop app (via agent-desktop and osascript)."""

from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Iterator

from .config import KitConfig
from .state import (
    TaskStore,
    approval_ok,
    build_task_footer,
    evaluate_task,
    running_tasks,
)


def ad(*args: str) -> dict[str, Any]:
    """Invoke agent-desktop CLI and parse its JSON response."""
    res = subprocess.run(["agent-desktop", *args], capture_output=True, text=True)
    try:
        return json.loads(res.stdout)
    except Exception:
        return {"ok": False, "raw": (res.stdout + res.stderr)[:400]}


def list_windows(config: KitConfig) -> list[dict[str, Any]]:
    data = ad("list-windows", "--app", config.app_name)
    return data.get("data", []) if data.get("ok") else []


def main_window_id(config: KitConfig) -> str | None:
    return next((w["id"] for w in list_windows(config) if w.get("title") == config.app_name), None)


def snap(config: KitConfig, *extra: str, tries: int = 8) -> dict[str, Any]:
    last: dict[str, Any] = {}
    for _ in range(tries):
        target = ["--app", config.app_name] if extra else ["--window-id", main_window_id(config) or ""]
        last = ad("snapshot", *target, "-i", "--compact", *extra)
        if last.get("ok"):
            return last["data"]["tree"]
        time.sleep(0.8)
    raise RuntimeError(f"snapshot failed: {last.get('error', last)}")


def walk(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def nid(node: dict[str, Any]) -> str:
    return (node.get("native_id") or {}).get("value", "")


def find_node(tree: dict[str, Any], pred: Callable[[dict[str, Any]], bool]) -> dict[str, Any] | None:
    return next((n for n in walk(tree) if pred(n)), None)


def click(node: dict[str, Any], what: str) -> None:
    resp = ad("click", node["ref_id"])
    err_code = (resp.get("error") or {}).get("code")
    if not resp.get("ok") and err_code not in ("APP_UNRESPONSIVE", "TIMEOUT", "ACTION_FAILED"):
        raise RuntimeError(f"click {what} failed: {resp.get('error', resp)}")


def conversations(tree: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Extract {conv_id: (title, status)} from the Gemini sidebar tree."""
    out: dict[str, tuple[str, str]] = {}
    for node in walk(tree):
        val = nid(node)
        if val.startswith("sidebar.conversation."):
            name = (node.get("name") or "").strip()
            # Match trailing Chinese or English status suffix (e.g. '”，进行中' or '", In progress')
            match = re.search(r"[”\"],\s*([^,，]+)$|”，(\S+)$", name)
            suffix = ""
            if match:
                suffix = (match.group(1) or match.group(2) or "").strip()
            out[val.split(".")[-1]] = (name[:60], suffix)
    return out


def surface_button(config: KitConfig, surface: str, names: tuple[str, ...]) -> dict[str, Any] | None:
    for label in names:
        resp = ad("find", "--app", config.app_name, "--surface", surface, "--role", "button", "--name", label)
        if resp.get("ok") and resp["data"].get("matches"):
            return resp["data"]["matches"][0]
    return None


def _tilde_path(path_str: str) -> str:
    home = str(Path.home())
    return "~" + path_str[len(home) :] if path_str.startswith(home) else path_str


def _run_osascript(*lines: str) -> None:
    args: list[str] = []
    for line in lines:
        args += ["-e", line]
    subprocess.run(["osascript", *args], check=True, capture_output=True)


def _snap_menu(config: KitConfig) -> dict[str, Any]:
    try:
        return snap(config, "--surface", "menu", tries=4)
    except RuntimeError:
        return snap(config)


def pick_folder(config: KitConfig, folder: str) -> str:
    """Attach the requested local folder in Gemini's Task Mode composer."""
    labels = config.ui_labels
    tree = snap(config)
    base = os.path.basename(folder)

    chip = find_node(tree, lambda n: n.get("role") == "button" and n.get("name") == base)
    remove = find_node(tree, lambda n: n.get("role") == "button" and n.get("name") in labels.remove_folder)
    if chip and remove:
        return "kept"
    if remove:
        click(remove, "remove-folder")

    btn = None
    for _ in range(5):
        time.sleep(0.8)
        tree = snap(config)
        btn = find_node(tree, lambda n: n.get("role") == "button" and n.get("name") in labels.folder_button)
        if btn:
            break
    if not btn:
        raise RuntimeError("folder selector button not found (ensure Task Mode is active)")

    click(btn, "folder-selector")
    time.sleep(0.8)
    menu = _snap_menu(config)
    search = find_node(menu, lambda n: n.get("role") == "textfield")
    if search:
        ad("type", search["ref_id"], base)
        time.sleep(0.6)
        menu = _snap_menu(config)

    item = find_node(
        menu,
        lambda n: n.get("role") == "menuitem" and n.get("value") in (_tilde_path(folder), folder),
    )
    if item:
        click(item, "recent-folder-item")
        how = "recent"
    else:
        add = find_node(
            menu,
            lambda n: n.get("role") == "menuitem"
            and any((n.get("name") or "").startswith(pfx) for pfx in labels.add_folder_prefix),
        )
        if not add:
            raise RuntimeError("folder menu has no 'Add new folder' option")
        click(add, "add-new-folder")

        for _ in range(20):
            if any(w.get("title") in labels.open_panel_title for w in list_windows(config)):
                break
            time.sleep(0.3)
        else:
            raise RuntimeError("NSOpenPanel did not appear")

        old_clip = subprocess.run(["pbpaste"], capture_output=True).stdout
        try:
            subprocess.run(["pbcopy"], input=folder.encode("utf-8"), check=True)
            _run_osascript(
                f'tell application "{config.app_name}" to activate',
                "delay 0.4",
                'tell application "System Events" to keystroke "g" using {command down, shift down}',
                "delay 0.8",
                'tell application "System Events" to keystroke "v" using {command down}',
                "delay 0.4",
                'tell application "System Events" to key code 36',
                "delay 0.8",
            )
        finally:
            subprocess.run(["pbcopy"], input=old_clip)

        panel = next(w for w in list_windows(config) if w.get("title") in labels.open_panel_title)
        matched_select = None
        for sel_name in labels.select_folder_button:
            resp = ad("find", "--window-id", panel["id"], "--role", "button", "--name", sel_name)
            if resp.get("ok") and resp["data"].get("matches"):
                matched_select = resp["data"]["matches"][0]
                break
        if not matched_select:
            raise RuntimeError("Select Folder button not found in NSOpenPanel")
        ad("click", matched_select["ref_id"])
        how = "added"

    time.sleep(1.0)
    allow = surface_button(config, "alert", labels.allow_button)
    if allow:
        ad("click", allow["ref_id"])
        how += "+allowed"
    time.sleep(0.5)
    tree = snap(config)
    if not find_node(tree, lambda n: n.get("role") == "button" and n.get("name") == base):
        raise RuntimeError(f"folder chip '{base}' not visible after selection")
    return how


def start_task(
    config: KitConfig,
    folder: str,
    prompt: str,
    task_id: str | None = None,
) -> dict[str, Any]:
    """Start a new Gemini Carbon task. Caller must hold config.ui_lock_file."""
    store = TaskStore(config)
    labels = config.ui_labels
    if not Path(folder).is_dir():
        raise RuntimeError(f"no such folder: {folder}")

    tid = task_id or time.strftime("g%m%d-%H%M%S")
    if store.load(tid):
        raise RuntimeError(f"task id {tid} already exists")

    tree = snap(config)
    convs = conversations(tree)
    active = running_tasks(store, convs)
    if len(active) >= config.max_running:
        active_ids = ", ".join(t["id"] for t in active)
        raise RuntimeError(f"busy: {len(active)} running ({active_ids}); max {config.max_running}")

    before = set(convs)
    new_btn = find_node(tree, lambda n: n.get("role") == "button" and n.get("name") in labels.new_chat)
    if not new_btn:
        raise RuntimeError("New chat button not found")
    click(new_btn, "new-chat")
    time.sleep(1.0)

    tree = snap(config)
    mode = find_node(tree, lambda n: nid(n) == "chat-input-mode-assign")
    if not mode:
        raise RuntimeError("Task Mode button (chat-input-mode-assign) not found")
    if "selected" not in (mode.get("states") or []):
        click(mode, "task-mode")
        time.sleep(0.6)
        tree = snap(config)

    if config.model_prefix:
        model = find_node(tree, lambda n: nid(n) == "tab_stop_model_selector")
        if not model or not (model.get("name") or "").startswith(config.model_prefix):
            raise RuntimeError(
                f"selected model does not start with '{config.model_prefix}': {model and model.get('name')}"
            )

    how = pick_folder(config, folder)
    tasks_dir = config.resolve_tasks_dir(folder)
    tasks_dir.mkdir(parents=True, exist_ok=True)
    report_path = tasks_dir / f"{tid}.md"
    status_path = tasks_dir / f"{tid}.status.json"

    tree = snap(config)
    box = find_node(
        tree,
        lambda n: n.get("role") == "textfield"
        and "SetValue" in (n.get("available_actions") or [])
        and not nid(n).startswith("sidebar")
        and n.get("name") not in labels.search_folder_placeholder,
    )
    if not box:
        raise RuntimeError("composer input box not found")

    full_prompt = prompt.rstrip() + build_task_footer(
        task_id=tid,
        report_path=report_path,
        status_path=status_path,
        dev_env_prefix=config.dev_env_prefix,
        orchestrator_name=config.orchestrator_name,
    )
    typed = ad("type", box["ref_id"], full_prompt)
    if not typed.get("ok"):
        raise RuntimeError(f"typing prompt failed: {typed.get('error', typed)}")

    time.sleep(0.5)
    tree = snap(config)
    send = find_node(tree, lambda n: nid(n) == "send_button")
    if not send:
        raise RuntimeError("send_button not found")
    click(send, "send")

    conv = None
    for _ in range(30):
        time.sleep(1.0)
        order = list(conversations(snap(config)))
        if order and order[0] not in before:
            conv = order[0]
            break

    # Leave the active conversation so the sidebar displays its status suffix
    tree = snap(config)
    leave_btn = find_node(tree, lambda n: n.get("role") == "button" and n.get("name") in labels.new_chat)
    if leave_btn:
        click(leave_btn, "leave-to-new-chat")

    record = {
        "id": tid,
        "folder": folder,
        "conv": conv,
        "started": time.time(),
        "folder_pick": how,
        "report_path": str(report_path),
        "status_path": str(status_path),
        "prompt_head": prompt.strip()[:120],
    }
    store.save(record)
    return {"ok": True, "id": tid, "conv": conv, "report": str(report_path), "folder_pick": how}


def pump_queue(config: KitConfig) -> list[str]:
    """Dispatch queued tasks while concurrency slots are available."""
    store = TaskStore(config)
    started: list[str] = []
    with open(config.ui_lock_file, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for qpath, job in store.queued_jobs():
            if len(running_tasks(store, conversations(snap(config)))) >= config.max_running:
                break
            try:
                start_task(config, job["folder"], job["prompt"], job["id"])
                started.append(job["id"])
                qpath.unlink(missing_ok=True)
            except RuntimeError as exc:
                job["last_error"] = str(exc)
                qpath.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                ad("press", "escape", "--app", config.app_name)
                break
    return started


def handle_attention(config: KitConfig, task: dict[str, Any]) -> tuple[bool, str]:
    """Open a blocked conversation and auto-approve its tool card only if approval_ok() passes."""
    labels = config.ui_labels
    tree = snap(config)
    row = find_node(tree, lambda n: nid(n) == f"sidebar.conversation.{task.get('conv')}")
    if not row:
        return False, "conversation row not found"

    ad("click", row["ref_id"])
    allow = None
    for _ in range(4):
        time.sleep(1.5)
        resp = ad("snapshot", "--window-id", main_window_id(config) or "", "--compact")
        if not resp.get("ok"):
            return False, "snapshot failed"
        tree = resp["data"]["tree"]
        allow = find_node(
            tree,
            lambda n: nid(n) in ("tab_stop_允许", "tab_stop_Allow")
            or (n.get("role") == "button" and n.get("name") in labels.allow_button),
        )
        if allow:
            break

    note = "no approval card"
    if allow:
        texts = [
            str(n.get("name") or n.get("value") or "")
            for n in walk(tree)
            if n.get("role") in ("statictext", "heading")
        ]
        idx = next(
            (
                k
                for k, txt in enumerate(texts)
                if any(txt.startswith(pfx) for pfx in labels.approval_prompt_prefixes)
            ),
            None,
        )
        detail = " ".join(texts[idx : idx + 6]) if idx is not None else " ".join(texts[-12:])
        ok, why = approval_ok(task["folder"], detail)
        with open(config.approvals_log_file, "a", encoding="utf-8") as logf:
            logf.write(
                f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{task['id']}\t"
                f"{'APPROVE' if ok else 'HOLD'}\t{why}\t{detail[:400]}\n"
            )
        if ok:
            ad("click", allow["ref_id"])
            note = "approved: " + detail[:160]
        else:
            note = f"held ({why}): {detail[:300]}"

    back = find_node(snap(config), lambda n: n.get("role") == "button" and n.get("name") in labels.new_chat)
    if back:
        ad("click", back["ref_id"])
    return note.startswith("approved"), note


def nudge_task(config: KitConfig, task: dict[str, Any], custom_text: str | None = None) -> bool:
    """Open an existing task thread and remind Gemini to write its .md report and .status.json."""
    store = TaskStore(config)
    labels = config.ui_labels
    rep = str(store.report_file(task))
    st_path = str(store.status_file(task))
    message = custom_text or (
        f"Please write the full task report now via `write_to_file` to `{rep}` "
        "(ending with `STATUS: DONE` or `STATUS: FAILED`), and overwrite "
        f"`{st_path}` with `{{\"id\":\"{task['id']}\",\"state\":\"done\",\"report\":\"{rep}\"}}`. "
        "If work is still in progress, first write `state=\"running\"` with your current `step`, then finish."
    )

    row = find_node(snap(config), lambda n: nid(n) == f"sidebar.conversation.{task.get('conv')}")
    if not row:
        raise RuntimeError("conversation row not found")
    ad("click", row["ref_id"])
    time.sleep(2.0)

    box = None
    for _ in range(5):
        tree = snap(config)
        box = find_node(
            tree,
            lambda n: n.get("role") == "textfield"
            and "SetValue" in (n.get("available_actions") or [])
            and not nid(n).startswith("sidebar")
            and n.get("name") not in labels.search_folder_placeholder,
        )
        if box:
            break
        time.sleep(1.0)
    if not box:
        raise RuntimeError("composer input box not found")

    ad("type", box["ref_id"], message)
    time.sleep(0.5)
    send = find_node(snap(config), lambda n: nid(n) == "send_button")
    if not send:
        raise RuntimeError("send_button not found")
    click(send, "send-nudge")
    task["nudged"] = time.time()
    store.save(task)
    return True


def watch_ui_approvals_loop(config: KitConfig, interval_sec: float | None = None) -> None:
    """Poll Gemini sidebar and auto-approve safe in-folder tool cards when needed."""
    store = TaskStore(config)
    sleep_sec = interval_sec if interval_sec is not None else config.ui_watch_interval_sec
    while True:
        try:
            convs = conversations(snap(config))
            for task in store.all_tasks():
                if task.get("acked") or not evaluate_task(task, convs, config)[0].startswith("attention"):
                    continue
                if time.time() - task.get("held_at", 0) < 300:
                    continue
                with open(config.ui_lock_file, "w") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    ok, note = handle_attention(config, task)
                task.setdefault("notes", []).append(note)
                task["held_at"] = 0 if ok else time.time()
                store.save(task)
                print(time.strftime("%Y-%m-%d %H:%M:%S"), task["id"], note[:200], flush=True)
        except Exception as exc:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "error:", exc, flush=True)
        time.sleep(sleep_sec)
