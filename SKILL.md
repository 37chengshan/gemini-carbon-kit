---
name: gemini-carbon-kit
description: Dispatch, queue, and watch coding or review tasks in the Gemini desktop app (Task Mode, Carbon model) via macOS Accessibility, sync repos with cloud subagents over Google Drive, or attach a root-jailed local MCP server on Windows.
---

# gemini-carbon-kit (`gemtask` / `gemwatch` / `gemdrive`)

Use `gemini-carbon-kit` to treat the Gemini desktop app as a programmable, zero-popup local worker with up to `max_running` (default `4`) concurrent tasks.

## Core Commands

```bash
# Dispatch immediately (opens New Chat -> Task Mode -> verifies Carbon -> selects folder -> submits)
gemtask start --folder ~/workspace/my-repo --prompt-file spec.md --id fix-auth

# Queue tasks when slots are full; `gemtask check` dispatches as slots free up
gemtask enqueue --folder ~/workspace/my-repo --prompt-file spec.md --id add-tests

# Inspect task states (running / done / failed / ready-no-file / attention:<ui>)
gemtask status
gemtask status fix-auth --no-ui

# Block until completion (exit codes: 0=done, 1=failed, 2=timeout, 4=needs attention)
gemtask wait fix-auth --timeout 3600 --interval 30

# Fast file-only precheck (for 1-minute cron/orchestrator heartbeats; 10-min UI fallback)
gemtask events

# Full orchestrator check (pumps queue, checks approvals, exits 0 when action is needed)
gemtask check

# Remind a task thread to write its missing report / status.json
gemtask nudge fix-auth

# Mark completed tasks as handled so watchers stop notifying
gemtask ack fix-auth

# 3-second file watcher -> POSTs {"id","state","report","updated"} to configured webhook
gemwatch
```

## Dual-Signal State Machine

1. **Self-Maintained Status & Report Files**:
   - Every prompt receives an automatic contract footer instructing Gemini to maintain `<folder>/.gemini-tasks/<id>.status.json` (`state: "running"` + live `step` -> `"done"` | `"failed"`) and write a final Markdown report `<folder>/.gemini-tasks/<id>.md` ending with `STATUS: DONE` or `STATUS: FAILED`.
2. **Sidebar UI Verification**:
   - On macOS, `gemtask` also reads the conversation sidebar via `agent-desktop` (`进行中` / `In progress` -> `准备就绪` / `Ready`) to catch tasks that finished speaking without writing their report (`ready-no-file`) or paused on an approval card (`attention:<status>`).
3. **3-Second Webhook Wakeup**:
   - `gemwatch` polls `<id>.status.json` every 3 seconds (configurable) and sends a one-shot JSON POST to the URL stored in `~/.config/gemwatch/webhook` (or `GEMWATCH_WEBHOOK_URL`), waking your orchestrator (Orca, n8n, custom webhook) without ever logging the secret URL.

## Zero-Popup Execution Rules

- Connect a stable parent workspace directory once in the Gemini macOS app so repeat runs reuse the existing Connected Folder chip (`kept` / `recent`) without triggering macOS TCC folder prompts.
- Keep `RequiresNetworkAccess=false` on local `run_command` calls inside Gemini Task Mode; delegate network actions (`git push`, package installs, PR creation) to the external orchestrator after `STATUS: DONE`.
- Configure `dev_env_prefix` in `~/.config/gemini-carbon-kit/config.json` if background shells require a PATH bootstrap wrapper.

## Operational Notes

- Add `.gemini-tasks/` to your project `.gitignore` so worker reports are never committed.
- If `agent-desktop` reports `ELEMENT_NOT_FOUND` due to a lingering popup menu, run `agent-desktop press escape --app Gemini` and retry.
- Cloud subagents spawned via `invoke_subagent` only have `drive:*` tools (no local filesystem access). Use `gemdrive pack` and `gemdrive apply` (see `docs/drive-sync-protocol.md`) to relay code snapshots through `Drive/gemini-dev/<project>/`.
- On Windows, use the Dual-MCP Golden Combo (`examples/windows-mcp-combo.json` + `scripts/setup-windows-mcp.ps1`): `mcp/gemini_local_mcp.py --root <DIR>` for root-jailed file/test operations paired with `uvx windows-mcp` (`CursorTouch/Windows-MCP`, MIT) for Windows UIA GUI automation (`gemtask --ui-backend windows`; see `docs/windows-mcp-setup.md`).
