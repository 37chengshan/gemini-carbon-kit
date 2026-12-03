<p align="center"><img src="docs/icon.svg" width="120"></p>

# gemini-carbon-kit

**Turn the Gemini desktop app (macOS & Windows) and cloud subagents into programmable, zero-popup local coding workers.**

`MIT License` · `Python 3.10+` · `Zero External Python Dependencies`

[English](#architecture) · [中文说明](#中文说明) · [Drive Sync Protocol](docs/drive-sync-protocol.md) · [Windows MCP Setup](docs/windows-mcp-setup.md) · [Video Suite](video/README.md) · [Launch Assets](launch/README.md)

The Gemini desktop app (especially **Carbon** in **Task Mode**) offers generous coding and review throughput, yet out of the box it behaves like an isolated GUI chat window: manual folder picking, no completion webhook, cloud subagents that cannot read your local disk, and a Windows app without Connected Folders.

`gemini-carbon-kit` bridges all three gaps with **zero external Python dependencies**:

1. **Task State Machine (`gemtask` + `gemwatch`)** — Drives the macOS Gemini app via Accessibility (`agent-desktop`), enforces concurrency slots (default `4`), injects a contract so Gemini maintains `<id>.status.json` + `<id>.md` reports, and polls every `3s` to fire an orchestrator webhook (Orca, n8n, or any HTTPS endpoint).
2. **Google Drive Sync (`gemdrive`)** — Packages local repositories into `Drive/gemini-dev/<project>/` so cloud-only subagents (`drive:*` tools only) can collaborate in parallel, then verifies base SHA-256 hashes before applying results locally.
3. **Windows Local MCP (`gemini-local-mcp`)** — A minimal, strictly root-jailed (`--root`) stdio MCP server giving Windows Gemini safe file read/write/replace, directory listing, search, allowlisted `shell=False` command execution, and `status.json` tools.

## 架构 / Architecture

![gemini-carbon-kit architecture](docs/architecture.png)

[交互式架构图 / Interactive architecture diagram](docs/architecture.html)

Orca 通过 `gemtask` 派发任务，经 macOS Accessibility 驱动 Gemini 应用；`gemwatch` 每 3 秒轮询 `.gemini-tasks/` 状态文件并回调 Orca 自动化；`gemdrive` 与 Windows 本地 MCP 负责跨端协作。
Orca dispatches work through `gemtask`, which drives the Gemini macOS app via Accessibility; `gemwatch` polls the `.gemini-tasks/` status files every 3 seconds and calls back into Orca automation; `gemdrive` and the Windows local MCP cover cross-machine collaboration.

## Architecture

```mermaid
flowchart TB
    Orch["External Orchestrator (Orca / Webhook / Cron)"]
    GemTask["gemtask CLI (Queue, Lock, macOS AX Driver)"]
    GemWatch["gemwatch Daemon (3s status.json Poller)"]
    GeminiApp["Gemini Desktop App (Carbon Task Mode)"]
    StatusFiles[".gemini-tasks/<id>.status.json + <id>.md"]
    GemDrive["gemdrive CLI (Pack & SHA-256 Apply)"]
    GDrive["Google Drive (Drive/gemini-dev/<project>/)"]
    Subagents["Cloud Subagents (drive:* Tools Only)"]
    WinMCP["gemini-local-mcp (--root Jail + Allowlist)"]

    Orch -->|"Dispatch / Check"| GemTask
    GemTask -->|"macOS Accessibility"| GeminiApp
    GeminiApp -->|"Native Offline Tools"| StatusFiles
    StatusFiles -->|"3s File Watch"| GemWatch
    GemWatch -->|"JSON Event Notification"| Orch

    GeminiApp <-->|"Local Parent Session"| GemDrive
    GemDrive <-->|"manifest.json + context.md + outbox/"| GDrive
    GDrive <-->|"Parallel Read / Isolated Write"| Subagents

    GeminiApp <-->|"stdio JSON-RPC (Windows)"| WinMCP
    WinMCP -->|"Root-Confined Read / Write"| StatusFiles
```

## Quick Start

### 1. Install (Python 3.10+, Zero Third-Party Packages)

```bash
cd gemini-carbon-kit

# Optional editable install to expose gemtask, gemwatch, gemdrive, gemini-local-mcp on PATH:
python3 -m pip install -e .
```

All entrypoints (`./gemtask.py`, `./gemwatch.py`, `./scripts/drive_sync.py`, `./mcp/gemini_local_mcp.py`) also run directly from a source checkout without `pip install`.

### 2. Configure Paths, Concurrency & Webhook

1. Copy [`examples/config.example.json`](examples/config.example.json) to `~/.config/gemini-carbon-kit/config.json` (or point `GEMINI_CARBON_CONFIG` to a custom JSON file) to customize `max_running`, `state_dir`, `watch_interval_sec`, or `dev_env_prefix`.
2. Save your orchestrator's webhook URL as a single line inside `~/.config/gemwatch/webhook` (with user-only file permissions) or pass `GEMWATCH_WEBHOOK_URL` in the environment.
3. Verify the active configuration (all secret values are automatically redacted):

```bash
python3 gemtask.py config
```

### 3. Dispatch & Watch Tasks on macOS (`gemtask` + `gemwatch`)

Prerequisite on macOS: `agent-desktop` CLI installed with Accessibility permission granted.

```bash
# Dispatch immediately to Gemini App (Task Mode -> Carbon -> Connected Folder)
python3 gemtask.py start --folder ~/workspace/my-repo --prompt-file spec.md --id fix-42

# Enqueue tasks when all 4 slots are busy
python3 gemtask.py enqueue --folder ~/workspace/my-repo --prompt "Add parser unit tests" --id tests-01

# Inspect status (running / done / failed / ready-no-file / attention:<ui>)
python3 gemtask.py status

# Start the 3-second file watcher to notify your orchestrator on done/failed
python3 gemwatch.py

# Fast file-only check (ideal for 1-minute cron prechecks; falls back to full UI check every 10m)
python3 gemtask.py events

# Check queue + approvals and exit 0 when orchestrator attention is required
python3 gemtask.py check

# Remind a conversation that finished talking without writing its report file
python3 gemtask.py nudge fix-42

# Acknowledge handled tasks so watchers stop reporting them
python3 gemtask.py ack fix-42
```

### 4. Relay Code With Cloud Subagents via Google Drive (`gemdrive`)

See [`docs/drive-sync-protocol.md`](docs/drive-sync-protocol.md) and [`prompts/drive-sync/`](prompts/drive-sync/) for full schemas and Gemini prompt templates.

```bash
# Pack local repo (excludes .git, node_modules, .env*, keys, .gemini-tasks)
python3 scripts/drive_sync.py pack \
  --project-dir ~/workspace/my-repo \
  --staging-dir /tmp/drive-stage/my-repo \
  --snapshot-id snap-01

# Verify base SHA-256 hashes and preview cloud subagent result
python3 scripts/drive_sync.py apply \
  --project-dir ~/workspace/my-repo \
  --manifest /tmp/drive-stage/my-repo/snapshots/snap-01-manifest.json \
  --result /tmp/drive-stage/my-repo/outbox/sub-1.result.json \
  --dry-run
```

### 5. Enable Local Workspace Access on Windows (`gemini-local-mcp`)

See [`docs/windows-mcp-setup.md`](docs/windows-mcp-setup.md) and [`examples/mcp-config.example.json`](examples/mcp-config.example.json) for step-by-step Windows 10/11 setup.

```powershell
python C:\tools\gemini-carbon-kit\mcp\gemini_local_mcp.py --root D:\workspace\my-project
```

## Security Model: How Zero-Popup Execution Works

Unattended agent pipelines stall whenever an OS permission dialog or in-app confirmation card blocks execution. `gemini-carbon-kit` eliminates popups by separating privileges cleanly:

1. **Connected Folder Reuse**: Connect your workspace parent folder once in the macOS Gemini app. Subsequent `gemtask start` runs reuse the authorized folder chip (`kept` / `recent`) without triggering macOS TCC folder prompts.
2. **Strictly Offline In-Sandbox Commands**: The injected task contract instructs Gemini to use built-in file tools (`view_file`, `write_to_file`, `replace_file_content`, `grep_search`) and run local test commands with `RequiresNetworkAccess=false` (which runs without a confirmation card). Network-dependent steps (branch publishing, package installation, PR creation) are recorded in `<id>.md` for the external orchestrator to execute outside the sandbox.
3. **Out-of-Sandbox Notification**: Because Gemini's local sandbox restricts loopback/arbitrary outbound sockets, Gemini only writes `.gemini-tasks/<id>.status.json` on disk; `gemwatch` runs outside the sandbox and dispatches the webhook without ever printing or logging the secret URL.
4. **Defense-in-Depth Approval & MCP Guards**:
   - If a task ever pauses on a tool confirmation card (`attention:<ui>`), `approval_ok()` rejects privileged or write-remote commands, destructive deletions, and any path outside the task folder before clicking Allow.
   - On Windows, `gemini-local-mcp` resolves symlinks via `Path.resolve()`, enforces `is_relative_to(root)`, blocks `.env*` / `*.pem` / `*.key`, executes binaries with `shell=False`, and restricts programs to `--allow-cmds`.

## Known Limitations

- **macOS Accessibility & Initial Folder Attach**: `gemtask` on macOS requires an active GUI user session and Accessibility permissions for `agent-desktop`. Attaching a brand-new folder via `NSOpenPanel` briefly activates the Gemini window (~1s) and borrows the clipboard (restored immediately).
- **Concurrency Ceiling**: The Gemini desktop app comfortably runs up to `4` concurrent Carbon tasks per desktop session (`max_running: 4` by default).
- **Workspace Snapshot Overhead**: Gemini Task Mode snapshots attached folders for 24-hour rollback; avoid attaching multi-gigabyte build caches directly when a narrower repo path suffices.
- **Cloud Subagent Isolation**: Cloud subagents still require the parent local session (or a mounted Google Drive folder) to upload snapshots and pull `outbox/` results.

## Running Offline Unit Tests

```bash
python3 -m unittest discover -s tests -v
```

## Video & Launch Assets

- [`video/`](video/README.md): Remotion v4 React/TypeScript project with both **16:9 Landscape (`1920×1080`)** and **9:16 Vertical (`1080×1920`)** concept + demo compositions (bilingual subtitles, no voiceover) plus three `<Still>` cover compositions (`Cover16x9`, `Cover9x16`, `Cover3x4`).
- [`launch/`](launch/README.md): Ready-to-use X short + long-form posts, Bilibili & Douyin copy, and standalone `16:9` / `9:16` / `3:4` SVG covers.

---

## 中文说明

`gemini-carbon-kit` 将桌面版 **Gemini App（Carbon 任务模式）** 改造为可排队、零弹窗、可被外部编排器（如 Orca、n8n 或自定义 Webhook）自动调度的本地开发 Agent 套件，纯 Python 3.10+ 标准库实现（零第三方运行时依赖）：

1. **任务状态机（`gemtask` + `gemwatch`）**：通过 macOS 无障碍接口自动新建会话、切换任务模式、校验 Carbon 模型、挂载目录并注入状态契约；由 Gemini 实时维护 `.gemini-tasks/<id>.status.json`（`running/step` → `done/failed`）与 `<id>.md` 报告，结合侧边栏状态双重判定；`gemwatch` 每 3 秒扫描状态变化并回调 Webhook（密钥全程不落日志）。
2. **Google Drive 云盘同步（`gemdrive`）**：按 `Drive/gemini-dev/<项目>/` 约定将本地代码打包为 `manifest.json` + `context.md` + `bundle.tar.gz`，让只能调用 `drive:*` 的云端子代理并行参与开发，拉回时自动执行 SHA-256 基线哈希校验与路径越界拦截（详见 [`docs/drive-sync-protocol.md`](docs/drive-sync-protocol.md) 与 [`prompts/drive-sync/`](prompts/drive-sync/)）。
3. **Windows 本地沙盒 MCP（`gemini-local-mcp`）**：补齐 Windows 版 Gemini 无法选择本地目录的短板，提供严格限定在 `--root` 根目录内的读写替换、目录遍历、文件搜索、白名单 `shell=False` 命令执行与 `status.json` 读写工具（安装步骤见 [`docs/windows-mcp-setup.md`](docs/windows-mcp-setup.md)）。

渲染双比例演示视频（B 站 `16:9` 横屏 + 抖音 `9:16` 竖屏）与三比例封面（`16:9` / `9:16` / `3:4`）请参见 [`video/README.md`](video/README.md) 与 [`launch/README.md`](launch/README.md)。

## License

[MIT](LICENSE)
