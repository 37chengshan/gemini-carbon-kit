<p align="center"><img src="docs/icon.svg" width="112" alt="gemini-carbon-kit logo"></p>

<h1 align="center">gemini-carbon-kit</h1>

<p align="center">
  <strong>把桌面版 Gemini App（macOS &amp; Windows）与云端子代理改造成可无人值守、零弹窗、状态自动唤醒的本地编码 Worker</strong><br>
  <em>Turn the Gemini desktop app and cloud subagents into unattended, zero-popup, webhook-driven local coding workers.</em>
</p>

<p align="center">
  <code>MIT License</code> · <code>Python 3.10+</code> · <code>Zero External Python Dependencies</code>
</p>

<p align="center">
  <a href="#中文文档">中文文档</a> ·
  <a href="#解决什么问题">解决什么问题</a> ·
  <a href="#架构总览--architecture">架构图</a> ·
  <a href="#安装">安装</a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="#已知限制">限制</a> ·
  <a href="#english-documentation">English</a> ·
  <a href="docs/drive-sync-protocol.md">Drive Sync</a> ·
  <a href="docs/windows-mcp-setup.md">Windows MCP</a>
</p>

## 架构总览 / Architecture

```mermaid
flowchart TB
    Orca["Orca / External Orchestrator (n8n · Webhook · Cron)"]

    subgraph MacLoop["macOS Core Loop · Unattended Dispatch & Auto-Wakeup"]
        direction TB
        GemTask["gemtask CLI (start · enqueue · status · check · nudge · ack)"]
        QueueLock["Queue & 4-Slot Limiter (max_running=4 · fcntl ui.lock)"]
        AXDriver["macOS Accessibility Driver (agent-desktop · AX Tree)"]
        GeminiMac["Gemini Desktop App (Carbon · Task Mode)"]
        StatusFiles[".gemini-tasks/<id>.status.json + <id>.md"]
        GemWatch["gemwatch Daemon (3s Poller · Idempotent Dedup)"]

        GemTask -->|"Check Queue & Acquire Slot (<= 4)"| QueueLock
        QueueLock -->|"Serialized UI Dispatch"| AXDriver
        AXDriver -->|"New Chat -> Task Mode -> Folder -> Contract"| GeminiMac
        GeminiMac -->|"Zero-Popup Offline Tools Write"| StatusFiles
        GeminiMac -.->|"Sidebar UI Status (In progress / Ready)"| GemTask
        StatusFiles -->|"3s File Watch (done / failed)"| GemWatch
    end

    Orca -->|"1. Dispatch / Pump Queue"| GemTask
    GemWatch -->|"2. HTTPS Webhook POST (Wake Orca)"| Orca

    subgraph DriveRelay["Extension A · Cloud Subagent Sync (gemdrive)"]
        direction LR
        GemDrive["gemdrive CLI (pack · status · SHA-256 apply)"]
        GDrive["Google Drive (Drive/gemini-dev/<project>/)"]
        Subagents["Cloud Subagents (invoke_subagent · drive:* Only)"]

        GemDrive <-->|"manifest.json + context.md + outbox/"| GDrive
        GDrive <-->|"Parallel Read / Isolated Write"| Subagents
    end

    GeminiMac <-->|"Parent Session"| GemDrive

    subgraph WinSandbox["Extension B · Root-Jailed MCP (gemini-local-mcp v0.2.0)"]
        direction TB
        BridgeOrHTTP["Transport & Auth (stdio · stdio_http_bridge · HTTP /mcp · OAuth 2.1)"]
        WinMCP["gemini-local-mcp (--root Jail · 9 Tools · shell=False Allowlist)"]
        WinClient["Gemini on Windows / Desktop / Web"]

        WinClient <-->|"MCP Tool Calls"| BridgeOrHTTP
        BridgeOrHTTP <-->|"Host & Origin Verified"| WinMCP
    end

    WinMCP -.->|"read_status / write_status"| StatusFiles
```

配套可视化与物料：[交互式架构图（HTML）](docs/architecture.html) · [静态架构全览图（PNG）](docs/architecture.png) · [演示视频工程](video/README.md) · [发布物料](launch/README.md)

## 中文文档

### 解决什么问题

桌面版 **Gemini App（Carbon 任务模式）** 具备充沛的长上下文编码与审查算力，但开箱即用时只是一个孤立的图形聊天窗口，直接接入自动化研发流水线会遇到三大断层：

1. **无人值守（零弹窗执行 + 4 路并发队列）**
   手工点击新建对话、切换任务模式、选目录耗时费力，且运行期间只要命令触网或越界访问就会弹出确认卡导致流水线卡死。`gemtask` 通过 macOS 辅助功能自动建会话、切模式、静默复用已授权 Connected Folder（`kept` / `recent`），并自动注入**离线执行契约**（仅用内置文件工具 + 本地离线命令跑单测；`git push`、装包、建 PR 等联网步骤写入报告遗留项交给沙盒外的编排器），配合单会话 `max_running=4` 队列实现全程零弹窗无人值守。
2. **状态自动唤醒（双重完成判定 + 3 秒 Webhook 回调）**
   桌面端无原生完成回调，模型偶尔在对话框回答完却漏写结果文件，且内置沙盒阻断本机回环网络无法自行向外通知。`gemini-carbon-kit` 让任务在仓库内实时维护 `.gemini-tasks/<id>.status.json`（`running` + `step` → `done` / `failed`）与 `<id>.md` 报告（末尾 `STATUS: DONE` / `STATUS: FAILED`），结合侧边栏 UI 状态识别漏写报告（`ready-no-file`，支持 `gemtask nudge` 催写）或卡片阻塞（`attention:<ui>`）。沙盒外的 `gemwatch` **每 3 秒轮询**状态文件，一旦进入终态立即发送 JSON 事件 **Webhook 秒级唤醒 Orca**（或 n8n、Cron、任意外部编排器），密钥地址全程不落日志。
3. **跨云端与 Windows 本地工作区补齐**
   - **云端子代理同步（`gemdrive`）**：打通仅具 `drive:*` 工具、无本地磁盘权限的云端子代理（`invoke_subagent`），按 `Drive/gemini-dev/<project>/` 规范打包快照并在回写时执行 **SHA-256 基线防冲突校验**与路径越界拦截。
   - **本地根目录沙盒 MCP（`gemini-local-mcp` v0.2.0）**：补齐 Windows 桌面端缺少关联文件夹入口的短板，纯标准库提供严格限定在 `--root` 内的 9 个工具（含多块/unified diff 原子补丁 `patch_file`，自动保留 Windows `CRLF` 与 `UTF-8`/`GBK` 编码），支持 `stdio`、Streamable HTTP（`/mcp`）、Legacy SSE（`/sse`）、Token 与标准 OAuth 2.1。

### 核心架构链路

主闭环严格遵循以下 5 步流水线：

1. **Orca 派发任务 → `gemtask`**：外部编排器（Orca）调用 `gemtask start`（立即派发）或 `gemtask enqueue`（满载入队），指定项目路径 `--folder` 与需求规格 `--prompt-file`。
2. **本地队列与 4 路并发控制**：`TaskStore` 维护本地状态与 `queue/` 队列，限制单桌面会话最多同时运行 **`4` 路并发任务（`max_running=4`）**，并通过 `fcntl` 排他文件锁（`ui.lock`）串行化窗口操作，避免多任务抢焦点。
3. **macOS 辅助功能操控 Gemini App**：`ui_macos.py` 调用 `agent-desktop` 读取 macOS 无障碍树（AX Tree），自动点击新建对话、切换任务模式（`chat-input-mode-assign`）、校验 `Carbon` 模型前缀、挂载目录并追加自动化契约尾注，发送后切回空白新会话使侧边栏展示实时状态后缀（`进行中` / `In progress` → `准备就绪` / `Ready`）。
4. **维护 `status.json` 与结项报告**：Gemini 在仓库内完成编码与离线验证，按阶段更新 `.gemini-tasks/<id>.status.json` 的 `step` 字段，结束前写入 `.gemini-tasks/<id>.md` 完整报告并将 `status.json` 置为 `done` 或 `failed`。
5. **`gemwatch` 3 秒监听 → Webhook 唤醒 Orca**：沙盒外的 `gemwatch` 每 `3` 秒扫描未确认（un-acked）任务的 `status.json`，捕获 `done` / `failed` 后向配置的 Webhook 发送 `{"id","state","report","updated"}` JSON 事件（基于 `gemwatch-sent.json` 幂等去重）。Orca 被秒级唤醒后读取报告、在沙盒外执行联网收尾（提交、推送、建 PR），最后执行 `gemtask ack <id>` 归档。

### 安装

1. **基础环境**：Python `3.10+`（零第三方 Python 包依赖，仅依赖标准库）。
2. **macOS 辅助功能依赖（仅 `gemtask` UI 自动化需要）**：要求 macOS 13+ 已登录图形桌面并安装 Gemini 桌面端；通过 npm 或 Homebrew 安装 [`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop)（如 `brew install agent-desktop`），运行 `agent-desktop permissions --guide` 为宿主终端或真实二进制开启 macOS「辅助功能（Accessibility）」权限，并用 `agent-desktop status` 确认已生效。
3. **安装 CLI 入口（可选）**：
   ```bash
   cd gemini-carbon-kit
   python3 -m pip install -e .
   ```
   不安装也可直接运行源码根目录下的 `./gemtask.py`、`./gemwatch.py`、`./scripts/drive_sync.py` 与 `./mcp/gemini_local_mcp.py`。
4. **参数与 Webhook 配置**：参考 [`examples/config.example.json`](examples/config.example.json) 创建用户配置文件定制 `max_running`、`watch_interval_sec`、`dev_env_prefix` 或 `orchestrator_name`；将编排器 Webhook URL 存入配置指定的密钥文件（权限 `0600`）或环境变量 `GEMWATCH_WEBHOOK_URL`，运行 `python3 gemtask.py config` 核验（密钥自动脱敏），并在业务仓库 `.gitignore` 中忽略 `.gemini-tasks/`。

### 快速上手

```bash
# 1. 立即派发任务到 Gemini App（新建会话 -> 任务模式 -> 校验 Carbon -> 选目录 -> 注入契约）
python3 gemtask.py start --folder ~/workspace/my-repo --prompt-file spec.md --id fix-42

# 2. 4 个并发槽位占满时排入本地队列，空出槽位后由 check 自动补位派发
python3 gemtask.py enqueue --folder ~/workspace/my-repo --prompt "补充解析器边界单测" --id tests-01

# 3. 启动 3 秒 status.json 监听守护进程，done/failed 时自动通过 Webhook 唤醒 Orca
python3 gemwatch.py

# 4. 查询状态、轻量预检、队列补位巡检、阻塞等待、漏写报告催办与归档确认
python3 gemtask.py status
python3 gemtask.py status fix-42 --no-ui
python3 gemtask.py events
python3 gemtask.py check
python3 gemtask.py wait fix-42 --timeout 3600 --interval 30
python3 gemtask.py nudge fix-42
python3 gemtask.py ack fix-42

# 5. Google Drive 云端子代理打包、状态检查、SHA-256 预检与正式回写
python3 scripts/drive_sync.py pack --project-dir ~/workspace/my-repo --staging-dir /tmp/drive-stage/my-repo --snapshot-id snap-01
python3 scripts/drive_sync.py status --staging-dir /tmp/drive-stage/my-repo
python3 scripts/drive_sync.py apply --project-dir ~/workspace/my-repo --manifest /tmp/drive-stage/my-repo/snapshots/snap-01-manifest.json --result /tmp/drive-stage/my-repo/outbox/sub-1.result.json --dry-run

# 6. Windows 本地根目录沙盒 MCP（支持 stdio / local-http / tunnel / tailscale 四种模式，及 stdio_http_bridge.py 桥接）
python C:\tools\gemini-carbon-kit\mcp\gemini_local_mcp.py --root D:\workspace\my-project
```

### 已知限制

- **macOS 图形会话与首次目录挂载切换**：`gemtask` 依赖处于登录状态的 macOS GUI 会话及辅助功能权限。挂载**从未关联过的新目录**时需通过系统打开面板短暂激活 Gemini 窗口约 `1` 秒并临时借用/恢复剪贴板；已关联目录后续静默复用。
- **单桌面会话 4 路并发上限**：受单实例桌面客户端流式会话稳定性限制，默认并发上限为 `4`（`max_running: 4`），超出任务自动入队排队。
- **Connected Folders 沙盒与离线网络边界**：任务模式仅能读写当前会话已挂载的 Connected Folder（及沙盒工作区与 `/tmp`），若将 `dev_env_prefix` 指向未挂载的外部脚本路径会报 `Operation not permitted`（需挂载公共父目录或用标准系统路径）；同时离线模式禁止外网与本地回环 `socket.bind`（`127.0.0.1`），端口监听测试、`git push`、装包与发 Webhook 均须在沙盒外执行。
- **24 小时工作区回滚快照开销**：Gemini 任务模式会对挂载目录维护 24 小时回滚快照，请避免直接挂载含数 GB 构建缓存的顶层巨型目录。
- **云端子代理磁盘隔离**：`invoke_subagent` 云端子代理仅有 `drive:*` 工具，读写本地仓库需经父会话或同步盘配合 `gemdrive` 中转。
- **Windows 桌面端与远程 MCP 限制**：Windows 版 Gemini 桌面端暂无原生 Connected Folders；桌面自定义本地 MCP 仅接受 `stdio` 命令（HTTP 端点可通过 `mcp/stdio_http_bridge.py` 桥接），且写/改文件可能触发应用内确认卡；接入 Gemini Web/移动端 Connected Apps 则需公网 HTTPS 端点与标准 OAuth 2.1。

## English Documentation

`gemini-carbon-kit` turns the Gemini desktop app (**Carbon** in **Task Mode**) and cloud subagents into unattended, zero-popup, webhook-driven local coding workers:

- **Unattended Dispatch & 4-Slot Queue (`gemtask`)**: Drives the macOS Gemini app via Accessibility ([`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop)), reuses authorized Connected Folders, serializes UI actions with an `fcntl` lock across up to `4` concurrent slots, and injects an offline task contract.
- **Automatic State Wakeup (`gemwatch`)**: Pairs `.gemini-tasks/<id>.status.json` + `<id>.md` reports with macOS sidebar UI verification (`In progress` → `Ready`, catching `ready-no-file` and `attention:<ui>`), polling every `3s` outside the sandbox to wake **Orca** (or any HTTPS webhook) on `done` / `failed` with secrets redacted.
- **Cloud Subagent Relay (`gemdrive`) & Root-Jailed MCP (`gemini-local-mcp` v0.2.0)**: Syncs snapshots and SHA-256-verified results through `Drive/gemini-dev/<project>/`, and provides a 9-tool (`read_file`, `write_file`, `replace_in_file`, `patch_file`, `list_directory`, `search_files`, `run_command`, `read_status`, `write_status`) `--root` sandbox over `stdio`, Streamable HTTP (`/mcp`), Legacy SSE (`/sse`), `mcp/stdio_http_bridge.py`, and optional OAuth 2.1.

### Quick Start

#### 1. Install (Python 3.10+, Zero Third-Party Packages)

```bash
cd gemini-carbon-kit

# Optional editable install to expose gemtask, gemwatch, gemdrive, gemini-local-mcp on PATH:
python3 -m pip install -e .
```

All entrypoints (`./gemtask.py`, `./gemwatch.py`, `./scripts/drive_sync.py`, `./mcp/gemini_local_mcp.py`) also run directly from a source checkout without `pip install`.

#### 2. Configure Paths, Concurrency & Webhook

1. Copy [`examples/config.example.json`](examples/config.example.json) to `~/.config/gemini-carbon-kit/config.json` (or point `GEMINI_CARBON_CONFIG` to a custom JSON file) to customize `max_running`, `state_dir`, `watch_interval_sec`, or `dev_env_prefix`.
2. Save your orchestrator's webhook URL as a single line inside `~/.config/gemwatch/webhook` (with user-only file permissions) or pass `GEMWATCH_WEBHOOK_URL` in the environment.
3. Verify the active configuration (all secret values are automatically redacted):

```bash
python3 gemtask.py config
```

#### 3. Dispatch & Watch Tasks on macOS (`gemtask` + `gemwatch`)

Prerequisite on macOS: [`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop) installed (`brew install agent-desktop` or via npm) with macOS Accessibility permission granted (`agent-desktop permissions --guide`).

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

# Block until completion (exit codes: 0=done, 1=failed, 2=timeout, 4=needs attention)
python3 gemtask.py wait fix-42 --timeout 3600 --interval 30

# Remind a conversation that finished talking without writing its report file
python3 gemtask.py nudge fix-42

# Acknowledge handled tasks so watchers stop reporting them
python3 gemtask.py ack fix-42
```

#### 4. Relay Code With Cloud Subagents via Google Drive (`gemdrive`)

See [`docs/drive-sync-protocol.md`](docs/drive-sync-protocol.md) and [`prompts/drive-sync/`](prompts/drive-sync/) for full schemas and Gemini prompt templates.

```bash
# Pack local repo (excludes .git, node_modules, .env*, keys, .gemini-tasks)
python3 scripts/drive_sync.py pack \
  --project-dir ~/workspace/my-repo \
  --staging-dir /tmp/drive-stage/my-repo \
  --snapshot-id snap-01

# Inspect staged snapshots and cloud subagent outbox results
python3 scripts/drive_sync.py status --staging-dir /tmp/drive-stage/my-repo

# Verify base SHA-256 hashes and preview cloud subagent result
python3 scripts/drive_sync.py apply \
  --project-dir ~/workspace/my-repo \
  --manifest /tmp/drive-stage/my-repo/snapshots/snap-01-manifest.json \
  --result /tmp/drive-stage/my-repo/outbox/sub-1.result.json \
  --dry-run
```

#### 5. Enable Local Workspace Access on Windows & Remote Hosts (`gemini-local-mcp` v0.2.0)

See [`docs/windows-mcp-setup.md`](docs/windows-mcp-setup.md), [`examples/mcp-config.example.json`](examples/mcp-config.example.json), and [`examples/mcp-http-config.example.json`](examples/mcp-http-config.example.json) for step-by-step setup (`stdio`, `local-http`, `tunnel`, and `tailscale` modes via `mcp/gemini_local_mcp.py`, plus `mcp/stdio_http_bridge.py` for bridging `stdio`-only desktop connectors to Streamable HTTP `/mcp` endpoints).

```powershell
python C:\tools\gemini-carbon-kit\mcp\gemini_local_mcp.py --root D:\workspace\my-project
```

### Security Model: How Zero-Popup Execution Works

Unattended agent pipelines stall whenever an OS permission dialog or in-app confirmation card blocks execution. `gemini-carbon-kit` eliminates popups by separating privileges cleanly:

1. **Connected Folder Reuse**: Connect your workspace parent folder once in the macOS Gemini app. Subsequent `gemtask start` runs reuse the authorized folder chip (`kept` / `recent`) without triggering macOS TCC folder prompts.
2. **Strictly Offline In-Sandbox Commands**: The injected task contract instructs Gemini to use built-in file tools (`view_file`, `write_to_file`, `replace_file_content`, `grep_search`) and run local test commands with `RequiresNetworkAccess=false` (which runs without a confirmation card). Network-dependent steps (branch publishing, package installation, PR creation) are recorded in `<id>.md` for the external orchestrator to execute outside the sandbox.
3. **Out-of-Sandbox Notification**: Because Gemini's local sandbox restricts loopback/arbitrary outbound sockets, Gemini only writes `.gemini-tasks/<id>.status.json` on disk; `gemwatch` runs outside the sandbox and dispatches the webhook without ever printing or logging the secret URL.
4. **Defense-in-Depth Approval & MCP Guards**:
   - If a task ever pauses on a tool confirmation card (`attention:<ui>`), `approval_ok()` rejects privileged or write-remote commands, destructive deletions, and any path outside the task folder before clicking Allow.
   - `gemini-local-mcp` resolves symlinks and junctions via `Path.resolve()`, enforces `is_relative_to(root)`, blocks `.env*` / `*.pem` / `*.key`, preserves Windows CRLF and UTF-8/GBK encodings across `write_file` / `replace_in_file` / `patch_file`, executes binaries with `shell=False`, and restricts programs to `--allow-cmds`.

### Known Limitations

- **macOS Accessibility & Initial Folder Attach**: `gemtask` on macOS requires an active GUI user session and Accessibility permissions for `agent-desktop`. Attaching a brand-new folder via `NSOpenPanel` briefly activates the Gemini window (~1s) and borrows the clipboard (restored immediately).
- **Concurrency Ceiling**: The Gemini desktop app comfortably runs up to `4` concurrent Carbon tasks per desktop session (`max_running: 4` by default).
- **Connected Folder & Offline Sandbox Boundaries**: Tasks can only read files inside the attached Connected Folder (plus sandbox workdirs and `/tmp`); pointing `dev_env_prefix` to an unattached parent path fails with `Operation not permitted`. Keeping `RequiresNetworkAccess=false` also blocks loopback `socket.bind`, so local HTTP server tests, `git push`, and webhooks must run outside the sandbox.
- **Workspace Snapshot Overhead**: Gemini Task Mode snapshots attached folders for 24-hour rollback; avoid attaching multi-gigabyte build caches directly when a narrower repo path suffices.
- **Cloud Subagent Isolation**: Cloud subagents still require the parent local session (or a mounted Google Drive folder) to upload snapshots and pull `outbox/` results.
- **Windows & Remote MCP Constraints**: Windows Gemini Desktop lacks native Connected Folders; desktop custom local MCP connectors accept `stdio` commands and may prompt per-call confirmation cards on writes, while Gemini Web/Mobile Connected Apps require public HTTPS + standard OAuth 2.1.

## Running Unit Tests

```bash
python3 -m unittest discover -s tests -v
```

*(Note: 3 HTTP/OAuth loopback tests in `tests/test_mcp_server.py` bind a local port on `127.0.0.1` and require a normal host terminal rather than a `socket.bind`-restricted sandbox.)*

## Video & Launch Assets

- [`video/`](video/README.md): Remotion v4 React/TypeScript project with both **16:9 Landscape (`1920×1080`)** and **9:16 Vertical (`1080×1920`)** screen-recording style demo compositions plus three `<Still>` cover compositions (`Cover16x9`, `Cover9x16`, `Cover3x4`).
- [`launch/`](launch/README.md): Ready-to-use X short + long-form posts, Bilibili & Douyin copy, and standalone `16:9` / `9:16` / `3:4` SVG covers.

## License

[MIT](LICENSE)
