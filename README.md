<p align="center"><img src="docs/icon.svg" width="112" alt="gemini-carbon-kit logo"></p>

<h1 align="center">gemini-carbon-kit</h1>

<p align="center">
  <strong>把桌面版 Gemini App（macOS &amp; Windows）与云端子代理改造成可无人值守、零弹窗、状态自动唤醒的本地编码 Worker</strong><br>
  <em>Turn the Gemini desktop app (macOS &amp; Windows) and cloud subagents into unattended, zero-popup, webhook-driven local coding workers.</em>
</p>

<p align="center">
  <code>MIT License</code> · <code>Python 3.10+</code> · <code>Zero External Python Dependencies</code>
</p>

<p align="center">
  <a href="#windows-用户-1-分钟开箱即用双击一键接入-gemini"><strong>⚡ Windows 一键部署</strong></a> ·
  <a href="#中文文档">中文文档</a> ·
  <a href="#解决什么问题">解决什么问题</a> ·
  <a href="#架构总览--architecture">架构图</a> ·
  <a href="#安装">安装</a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="#已知限制">限制</a> ·
  <a href="#english-documentation">English</a> ·
  <a href="docs/drive-sync-protocol.md">Drive Sync</a> ·
  <a href="docs/windows-mcp-setup.md">Windows Dual-MCP</a> ·
  <a href="#开源致谢--acknowledgements">Acknowledgements</a>
</p>

## 架构总览 / Architecture

```mermaid
flowchart TB
    Orca["Orca / External Orchestrator (n8n · Webhook · Cron)"]

    subgraph CoreLoop["Cross-Platform Core Loop · Unattended Dispatch & Auto-Wakeup"]
        direction TB
        GemTask["gemtask CLI (start · enqueue · status · check · nudge · ack · validate-mcp)"]
        QueueLock["Queue & 4-Slot Limiter (max_running=4 · fcntl / msvcrt ui.lock)"]
        MacDriver["ui_macos.py (agent-desktop · macOS AX Tree)"]
        WinDriver["ui_windows.py (CursorTouch/Windows-MCP · Windows UIA)"]
        GeminiApp["Gemini Desktop App (macOS & Windows · Carbon Task Mode)"]
        StatusFiles[".gemini-tasks/<id>.status.json + <id>.md"]
        GemWatch["gemwatch Daemon (3s Poller · Idempotent Dedup)"]

        GemTask -->|"Check Queue & Acquire Slot (<= 4)"| QueueLock
        QueueLock -->|"macOS Backend"| MacDriver
        QueueLock -->|"Windows Backend (stdio / HTTP)"| WinDriver
        MacDriver -->|"AX Tree + Connected Folder"| GeminiApp
        WinDriver -->|"Snapshot / Click / Clipboard / Shortcut"| GeminiApp
        GeminiApp -->|"Offline Tools or gemini-local-mcp"| StatusFiles
        GeminiApp -.->|"Sidebar UI Status (In progress / Ready)"| GemTask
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

    GeminiApp <-->|"Parent Session"| GemDrive

    subgraph WinCombo["Extension B · Windows Dual-MCP Golden Combo"]
        direction TB
        LocalMCP["gemini-local-mcp (--root Sandbox · CRLF/GBK patch_file · shell=False)"]
        UpstreamWinMCP["uvx windows-mcp (CursorTouch/Windows-MCP MIT · UIA Computer Use)"]
    end

    GeminiApp <-->|"Code Edit & Allowlisted Tests"| LocalMCP
    GeminiApp <-->|"Desktop GUI Computer Use"| UpstreamWinMCP
    WinDriver <-->|"JSON-RPC 2.0"| UpstreamWinMCP
    LocalMCP -.->|"read_status / write_status"| StatusFiles
```

配套可视化与物料：[交互式架构图（HTML）](docs/architecture.html) · [静态架构全览图（PNG）](docs/architecture.png) · [演示视频工程](video/README.md) · [发布物料](launch/README.md)

## 中文文档

### Windows 用户 1 分钟开箱即用（双击一键接入 Gemini）

如果你是 **Windows 10 / 11 用户**，只想最快把本机接入 **Google Gemini（Windows 客户端 / 网页端 / macOS / 手机端通用，开启 `Always allow` 后无需敲 `@` 直接说话操控电脑）**，不需要手写任何命令或配置文件，直接用仓库内置的实测一键包 [`windows-oneclick/`](windows-oneclick/) 即可：

#### 获取一键包（二选一）
- **最省事（无需装 Git）**：前往 [GitHub Releases 最新版本](https://github.com/37chengshan/gemini-carbon-kit/releases/latest) 直接下载 **`gemini-carbon-kit-windows-oneclick.zip`**，**右键 → 全部解压缩**。
- **已克隆仓库**：直接进入本仓库的 [`windows-oneclick/`](windows-oneclick/) 目录。

#### 3 步完成接入（全程 1~2 分钟）
1. **双击 `1_双击一键安装与配置.cmd`**（弹出管理员权限 UAC 提示点「是」），脚本会自动安装 `uv`、Python 3.14、`CursorTouch/Windows-MCP` 与 `cloudflared`，并在后台拉起零依赖 OAuth 2.1 安全网关（`gemini_mcp_gateway.py`，端口 `:8766` → 反代本地 Windows-MCP `:8765`）。
2. **在中文向导里二选一配置公网 HTTPS 地址**：
   - **`[1]` 永久固定域名（推荐，重启电脑地址永不变）**：提前在 Cloudflare 控制台 → 联网（Networking）→ 隧道（Tunnels）新建一个 Cloudflared 隧道，添加一条公共主机名路由指向 **`http://127.0.0.1:8766`**（路径 Path **务必留空**）；在向导里填入你的子域名（如 `win-mcp.example.com`），再直接粘贴页面上复制的整行隧道安装命令（脚本自动提取 `eyJ...` 令牌）。
   - **`[2]` 免域名零门槛体验（推荐先试跑）**：什么账号和域名都不用准备，直接输入 `2` 回车，自动生成 `https://xxx.trycloudflare.com/mcp` 免费临时加密地址（仅重启电脑后需重新绑定一次）。
3. **在 Gemini 完成绑定（首次仅 30 秒，全端自动同步）**：
   - 安装完成后会**自动复制 MCP 地址到剪贴板**，并自动弹出**记事本（含地址 + 6 位本机授权码）**与 **Gemini 连接器绑定页**（[`gemini.google.com/customize/connectors`](https://gemini.google.com/customize/connectors)）；
   - 点击右上角 **`+ Custom`** → 在 MCP Server URL 框按 `Ctrl+V` 粘贴地址（**Client ID / Secret 留空不填**）→ 点 **`Next`** → 勾选同意 → 点 **`Connect`**；
   - 在弹出的本机深色授权页里输入记事本显示的 **6 位本机授权码** 点击确认；
   - 绑定成功后，点进刚添加的应用，将权限改为 **`Always allow（始终允许）`**；
   - 回到 Gemini Windows 桌面端 / 网页端 / 手机端，新建对话直接说 *“帮我看一下这台电脑有哪些硬盘分区和剩余空间”* 即可生效！

#### 内置已解决的 Windows 实战坑 & 日常管理
- **Clash / Sing-box / v2rayN「TUN 虚拟网卡模式」防断连**：脚本已自动把 Cloudflare Argo 隧道边缘段（`198.41.192.0/24`、`198.41.200.0/24`）指向物理网卡直连路由，不影响日常代理分流；若开启了强 DNS 劫持仍连接超时，在 Clash 扩展脚本 `dns.fake-ip-filter` 中加入 `"+.argotunnel.com"` 与 `"+.cftunnel.com"` 即可。
- **静默开机自启 / 改配置 / 一键卸载**：首次配置已注册系统级静默开机自启（重启后后台无黑窗常驻）；改域名或 Token 双击 `2_重新修改域名或Token.cmd`；彻底停止并清理任务与路由双击 `3_停止并卸载开机自启.cmd`。
- **支持纯离线秒装**：若在同目录放入预打包的 `runtime/` 离线组件库（含 `uv.exe`、`cloudflared.exe`、`python314` 与 `wheels/`），脚本会自动走纯离线安装。
- **两档安全模式按需选用**：
  - [`windows-oneclick/`](windows-oneclick/) 为**管理员最高权限全盘控制版**（零弹窗、零闪屏、全量工具开启），自带 6 位本机 PIN + OAuth 2.1 校验，**请勿将公网地址或授权码泄露给他人**；
  - 若用于团队/无人值守自动化编码并需要把文件与命令锁死在项目目录内，请使用下方开发者沙盒双 MCP 模式（`scripts/setup-windows-mcp.ps1` + `gemini-local-mcp --root` + `uvx windows-mcp --exclude-tools PowerShell,Registry`）。

### 解决什么问题

桌面版 **Gemini App（Carbon 任务模式）** 具备充沛的长上下文编码与审查算力，但开箱即用时只是一个孤立的图形聊天窗口，直接接入自动化研发流水线会遇到三大断层：

1. **无人值守（跨平台 GUI 驱动 + 零弹窗执行 + 4 路并发队列）**
   手工点击新建对话、切换任务模式、选目录耗时费力，且运行期间只要命令触网或越界访问就会弹出确认卡导致流水线卡死。`gemtask` 通过统一驱动分发层（`ui_driver.py`）在 **macOS** 上调用 `agent-desktop` 操控无障碍树并静默复用 Connected Folder，在 **Windows** 上通过上游 [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP)（`ui_windows.py`）读取 Windows UIA 树并经剪贴板原子注入多行中英文提示词；同时自动注入**离线/沙盒执行契约**，配合单会话 `max_running=4` 队列与跨平台文件锁（POSIX `fcntl` / Windows `msvcrt`）实现全程无人值守。
2. **状态自动唤醒（双重完成判定 + 3 秒 Webhook 回调）**
   桌面端无原生完成回调，模型偶尔在对话框回答完却漏写结果文件，且内置沙盒阻断本机回环网络无法自行向外通知。`gemini-carbon-kit` 让任务在仓库内实时维护 `.gemini-tasks/<id>.status.json`（`running` + `step` → `done` / `failed`）与 `<id>.md` 报告（末尾 `STATUS: DONE` / `STATUS: FAILED`），结合侧边栏 UI 状态识别漏写报告（`ready-no-file`，支持 `gemtask nudge` 催写）或卡片阻塞（`attention:<ui>`）。沙盒外的 `gemwatch` **每 3 秒轮询**状态文件，一旦进入终态立即发送 JSON 事件 **Webhook 秒级唤醒 Orca**（或 n8n、Cron、任意外部编排器），密钥地址全程不落日志。
3. **跨云端与 Windows 双 MCP 黄金组合补齐**
   - **云端子代理同步（`gemdrive`）**：打通仅具 `drive:*` 工具、无本地磁盘权限的云端子代理（`invoke_subagent`），按 `Drive/gemini-dev/<project>/` 规范打包快照并在回写时执行 **SHA-256 基线防冲突校验**与路径越界拦截。
   - **Windows 双 MCP 黄金组合（`gemini-local-mcp` + `uvx windows-mcp`）**：
     1. **`gemini-local-mcp`（Python 3.10+ 纯标准库）**：提供严格限定在 `--root` 内的 9 个工具（含原子补丁 `patch_file`，自动保留 Windows `CRLF` 与 `UTF-8`/`GBK` 编码，`shell=False` 命令白名单，以及 `read_status`/`write_status`），支持 `stdio`、Streamable HTTP（`/mcp`）、Legacy SSE（`/sse`）与标准 OAuth 2.1。
     2. **[`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP)（MIT 协议，`uvx windows-mcp`，Python 3.14+ 独立工具环境）**：提供原生 Windows 10/11 UIA 桌面操控能力（`Snapshot`、`Screenshot`、`Click`、`Type`、`Shortcut`、`App`、`Clipboard` 等），默认通过 `--exclude-tools "PowerShell,Registry"` 收敛宿主命令面，把代码编辑与测试严格留在 `gemini-local-mcp` 的 `--root` 沙盒内。

### 核心架构链路

主闭环严格遵循以下 5 步流水线：

1. **Orca 派发任务 → `gemtask`**：外部编排器（Orca）调用 `gemtask start`（立即派发）或 `gemtask enqueue`（满载入队），指定项目路径 `--folder` 与需求规格 `--prompt-file`。
2. **本地队列与 4 路并发控制**：`TaskStore` 维护本地状态与 `queue/` 队列，限制单桌面会话最多同时运行 **`4` 路并发任务（`max_running=4`）**，并通过 `ui_file_lock`（macOS/Linux `fcntl`、Windows `msvcrt`）串行化窗口操作，避免多任务抢焦点。
3. **跨平台桌面驱动操控 Gemini App**：
   - **macOS（`ui_macos.py`）**：调用 `agent-desktop` 读取 macOS AX Tree，自动点击新建对话、切换任务模式、校验 `Carbon` 模型前缀、挂载 Connected Folder 并注入离线契约。
   - **Windows（`ui_windows.py`）**：通过 `stdio` 或 `streamable-http` 连接 `CursorTouch/Windows-MCP`（自动兼容新版 `Snapshot`/`Click`/`Type`/`App`/`Shortcut`/`Clipboard` 与旧版 `*-Tool` 工具签名），唤醒/聚焦 Gemini 窗口、切换任务模式、保护并恢复系统剪贴板完成多行 Unicode 提示词粘贴（附带 `gemini-local-workspace` 双 MCP 契约）。
4. **维护 `status.json` 与结项报告**：Gemini 在仓库内完成编码与离线验证，按阶段更新 `.gemini-tasks/<id>.status.json` 的 `step` 字段，结束前写入 `.gemini-tasks/<id>.md` 完整报告并将 `status.json` 置为 `done` 或 `failed`。
5. **`gemwatch` 3 秒监听 → Webhook 唤醒 Orca**：沙盒外的 `gemwatch` 每 `3` 秒扫描未确认（un-acked）任务的 `status.json`，捕获 `done` / `failed` 后向配置的 Webhook 发送 `{"id","state","report","updated"}` JSON 事件（基于 `gemwatch-sent.json` 幂等去重）。Orca 被秒级唤醒后读取报告、在沙盒外执行联网收尾（提交、推送、建 PR），最后执行 `gemtask ack <id>` 归档。

### 安装

1. **基础环境**：`gemini-carbon-kit` 核心仅需 **Python `3.10+` 标准库**（零第三方 Python 包依赖）。
2. **平台桌面驱动依赖（按操作系统二选一）**：
   - **macOS**：安装 [`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop)（如 `brew install agent-desktop`），运行 `agent-desktop permissions --guide` 开启辅助功能权限，并用 `agent-desktop status` 确认生效。
   - **Windows 10 / 11**：安装 [`uv`](https://docs.astral.sh/uv/) 并准备 `Python 3.14+`（上游 `CursorTouch/Windows-MCP` 独立运行环境需要，不影响本仓库 Python 3.10+ 核心）。可直接运行一键引导脚本检查并生成双 MCP 配置：
     ```powershell
     powershell -ExecutionPolicy Bypass -File .\scripts\setup-windows-mcp.ps1 `
       -Root D:\workspace\my-project -AutoInstallUv -EnsurePython314
     ```
3. **安装 CLI 入口（可选）**：
   ```bash
   cd gemini-carbon-kit
   python3 -m pip install -e .
   ```
   不安装也可直接运行源码根目录下的 `./gemtask.py`、`./gemwatch.py`、`./scripts/drive_sync.py` 与 `./mcp/gemini_local_mcp.py`。
4. **参数与 Webhook 配置**：参考 [`examples/config.example.json`](examples/config.example.json) 创建用户配置文件定制 `max_running`、`ui_backend`、`watch_interval_sec` 或 `windows_mcp_*` 参数；将编排器 Webhook URL 存入配置指定的密钥文件（权限 `0600`）或环境变量 `GEMWATCH_WEBHOOK_URL`，运行 `python3 gemtask.py config` 核验（密钥自动脱敏），并在业务仓库 `.gitignore` 中忽略 `.gemini-tasks/`。

### 快速上手

```bash
# 1. 立即派发任务到 Gemini App（macOS 自动走 agent-desktop，Windows 自动走 Windows-MCP）
python3 gemtask.py start --folder ~/workspace/my-repo --prompt-file spec.md --id fix-42

# 2. 4 个并发槽位占满时排入本地队列，空出槽位后由 check 自动补位派发
python3 gemtask.py enqueue --folder ~/workspace/my-repo --prompt "补充解析器边界单测" --id tests-01

# 3. 启动 3 秒 status.json 监听守护进程，done/failed 时自动通过 Webhook 唤醒 Orca
python3 gemwatch.py

# 4. 查询状态、轻量预检、队列补位巡检、阻塞等待、漏写报告催办、归档确认与双 MCP 配置校验
python3 gemtask.py status
python3 gemtask.py status fix-42 --no-ui
python3 gemtask.py events
python3 gemtask.py check
python3 gemtask.py wait fix-42 --timeout 3600 --interval 30
python3 gemtask.py nudge fix-42
python3 gemtask.py ack fix-42
python3 gemtask.py validate-mcp examples/windows-mcp-combo.json

# 5. Google Drive 云端子代理打包、状态检查、SHA-256 预检与正式回写
python3 scripts/drive_sync.py pack --project-dir ~/workspace/my-repo --staging-dir /tmp/drive-stage/my-repo --snapshot-id snap-01
python3 scripts/drive_sync.py status --staging-dir /tmp/drive-stage/my-repo
python3 scripts/drive_sync.py apply --project-dir ~/workspace/my-repo --manifest /tmp/drive-stage/my-repo/snapshots/snap-01-manifest.json --result /tmp/drive-stage/my-repo/outbox/sub-1.result.json --dry-run

# 6. Windows 一键检查并拉起双 MCP（gemini-local-mcp + uvx windows-mcp）
powershell -ExecutionPolicy Bypass -File .\scripts\setup-windows-mcp.ps1 -Root D:\workspace\my-project -LaunchMode dual-http
```

### 已知限制

- **桌面图形会话要求**：`gemtask` UI 自动化依赖处于登录状态的 macOS 或 Windows 桌面会话（锁屏/安全桌面下操作系统会阻断 UIA / AX 注入）。挂载从未关联过的 macOS 新目录或 Windows 剪贴板粘贴期间会短暂借用并立即恢复系统剪贴板。
- **单桌面会话 4 路并发上限**：受单实例桌面客户端流式会话稳定性限制，默认并发上限为 `4`（`max_running: 4`），超出任务自动入队排队。
- **Connected Folders 沙盒与离线网络边界**：macOS 任务模式仅能读写已挂载的 Connected Folder（及沙盒工作区与 `/tmp`），离线模式禁止外网与本地回环 `socket.bind`，端口监听测试、`git push`、装包与发 Webhook 均须在沙盒外执行。
- **Windows-MCP 权限边界**：上游 `CursorTouch/Windows-MCP` 直接操作真实 Windows 桌面；生产/无人值守环境请保持 `--exclude-tools "PowerShell,Registry"`（如 [`examples/windows-mcp-combo.json`](examples/windows-mcp-combo.json) 所示），让文件修改与命令执行始终受控于 `gemini-local-mcp` 的 `--root` 沙盒。
- **云端子代理磁盘隔离**：`invoke_subagent` 云端子代理仅有 `drive:*` 工具，读写本地仓库需经父会话配合 `gemdrive` 中转。

## English Documentation

### Windows 1-Minute One-Click Setup (No CLI Required)

Windows 10/11 users who want to connect their PC directly to **Google Gemini Connected Apps** (works across Gemini Windows desktop, web, macOS, and mobile apps—zero `@` mention once `Always allow` is enabled) can use the battle-tested [`windows-oneclick/`](windows-oneclick/) bundle directly:

1. Download **`gemini-carbon-kit-windows-oneclick.zip`** from [GitHub Releases](https://github.com/37chengshan/gemini-carbon-kit/releases/latest) (or open [`windows-oneclick/`](windows-oneclick/) in this repo) and **extract all files**.
2. Double-click **`1_双击一键安装与配置.cmd`** (accept UAC), then choose:
   - **`[1]` Permanent custom domain (Cloudflare Named Tunnel)** pointing to `http://127.0.0.1:8766` (leave Path empty); or
   - **`[2]` Zero-setup Quick Tunnel** (`trycloudflare.com`, no domain or Cloudflare account required).
3. The script automatically installs `uv`, Python 3.14, `CursorTouch/Windows-MCP`, `cloudflared`, starts the zero-dependency OAuth 2.1 + RFC 9728/8414/7591 gateway (`gemini_mcp_gateway.py`), configures physical-gateway static routes so Clash/Sing-box **TUN mode** will not drop the tunnel, copies your `https://<domain>/mcp` URL, opens Notepad with your **6-digit Owner PIN**, and launches [`gemini.google.com/customize/connectors`](https://gemini.google.com/customize/connectors).
4. Click **`+ Custom`** → paste the URL (leave Client ID / Secret blank) → **`Next`** → **`Connect`** → enter the 6-digit PIN → set permission to **`Always allow`**. Reconfigure anytime with `2_重新修改域名或Token.cmd` or fully stop & uninstall scheduled tasks/routes with `3_停止并卸载开机自启.cmd`.
   - *Security note*: `windows-oneclick/` runs with full local admin privileges for personal PC control (keep your URL and 6-digit PIN private). For root-jailed automated coding pipelines, use the Developer Dual-MCP Sandbox setup below (`scripts/setup-windows-mcp.ps1` + `gemini-local-mcp --root`).

`gemini-carbon-kit` turns the Gemini desktop app (**Carbon** in **Task Mode** on **macOS & Windows**) and cloud subagents into unattended, zero-popup, webhook-driven local coding workers:

- **Cross-Platform Unattended Dispatch & 4-Slot Queue (`gemtask`)**: Drives the macOS Gemini app via [`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop) (`ui_macos.py`) and the Windows Gemini app via [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) (`ui_windows.py`), serializing UI actions with a cross-platform lock (`fcntl` / `msvcrt`) across up to `4` concurrent slots.
- **Automatic State Wakeup (`gemwatch`)**: Pairs `.gemini-tasks/<id>.status.json` + `<id>.md` reports with sidebar UI verification (`In progress` → `Ready`, catching `ready-no-file` and `attention:<ui>`), polling every `3s` outside the sandbox to wake **Orca** (or any HTTPS webhook) on `done` / `failed` with secrets redacted.
- **Windows Dual-MCP Golden Combo (`gemini-local-mcp` + `uvx windows-mcp`)**: Combines our zero-dependency Python 3.10+ `--root` workspace sandbox (`read_file`, `write_file`, `replace_in_file`, `patch_file`, `list_directory`, `search_files`, `run_command`, `read_status`, `write_status`) with upstream `CursorTouch/Windows-MCP` (`MIT`, Python 3.14+ via `uvx windows-mcp`) for full Windows 10/11 UIA Computer Use—excluding `PowerShell` and `Registry` on the GUI server so all code edits and test runs stay strictly inside `--root`.
- **Cloud Subagent Relay (`gemdrive`)**: Syncs snapshots and SHA-256-verified results through `Drive/gemini-dev/<project>/`.

### Quick Start

#### 1. Install (Python 3.10+ Core, Zero Third-Party Python Dependencies)

```bash
cd gemini-carbon-kit

# Optional editable install to expose gemtask, gemwatch, gemdrive, gemini-local-mcp on PATH:
python3 -m pip install -e .
```

All entrypoints (`./gemtask.py`, `./gemwatch.py`, `./scripts/drive_sync.py`, `./mcp/gemini_local_mcp.py`) also run directly from a source checkout without `pip install`.

#### 2. Configure Paths, Concurrency & Webhook

1. Copy [`examples/config.example.json`](examples/config.example.json) to `~/.config/gemini-carbon-kit/config.json` (or point `GEMINI_CARBON_CONFIG` to a custom JSON file) to customize `max_running`, `ui_backend` (`auto` / `macos` / `windows`), `state_dir`, or `watch_interval_sec`.
2. Save your orchestrator's webhook URL as a single line inside `~/.config/gemwatch/webhook` (with user-only file permissions) or pass `GEMWATCH_WEBHOOK_URL` in the environment.
3. Verify the active configuration and validate the Windows Dual-MCP combo (all secret values are automatically redacted):

```bash
python3 gemtask.py config
python3 gemtask.py validate-mcp examples/windows-mcp-combo.json
```

#### 3. Dispatch & Watch Tasks (`gemtask` + `gemwatch`)

- **macOS Prerequisite**: [`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop) installed with macOS Accessibility permission granted (`agent-desktop permissions --guide`).
- **Windows 10/11 Prerequisite**: Run `.\scripts\setup-windows-mcp.ps1 -Root D:\workspace\my-project -AutoInstallUv -EnsurePython314` to verify Python 3.10+, `uv`/`uvx`, and `uv`-managed Python 3.14+ for `CursorTouch/Windows-MCP`, and merge [`examples/windows-mcp-combo.json`](examples/windows-mcp-combo.json).

```bash
# Dispatch immediately to Gemini Desktop App (auto-selects macOS AX or Windows-MCP backend)
python3 gemtask.py start --folder ~/workspace/my-repo --prompt-file spec.md --id fix-42

# Enqueue tasks when all 4 slots are busy
python3 gemtask.py enqueue --folder ~/workspace/my-repo --prompt "Add parser unit tests" --id tests-01

# Inspect status (running / done / failed / ready-no-file / attention:<ui>)
python3 gemtask.py status

# Start the 3-second file watcher to notify your orchestrator on done/failed
python3 gemwatch.py

# Check queue + approvals and exit 0 when orchestrator attention is required
python3 gemtask.py check

# Block until completion (exit codes: 0=done, 1=failed, 2=timeout, 4=needs attention)
python3 gemtask.py wait fix-42 --timeout 3600 --interval 30

# Remind a conversation that finished talking without writing its report file
python3 gemtask.py nudge fix-42

# Acknowledge handled tasks so watchers stop reporting them
python3 gemtask.py ack fix-42
```

#### 4. Windows Dual-MCP Setup & Launcher (`gemini-local-mcp` + `CursorTouch/Windows-MCP`)

See [`docs/windows-mcp-setup.md`](docs/windows-mcp-setup.md) and [`examples/windows-mcp-combo.json`](examples/windows-mcp-combo.json) for full setup details (`stdio`, `dual-http`, Cloudflare tunnel + OAuth 2.1, and general Windows desktop automation via `run_desktop_steps`).

```powershell
# Verify Python 3.10+, uv, Python 3.14+, smoke-test both MCP servers, and write resolved config:
powershell -ExecutionPolicy Bypass -File C:\tools\gemini-carbon-kit\scripts\setup-windows-mcp.ps1 `
  -Root D:\workspace\my-project -EnsurePython314 -OutConfig "$HOME\.gemini\windows-mcp-combo.json"

# Or launch both Streamable HTTP servers side-by-side on loopback:
powershell -ExecutionPolicy Bypass -File C:\tools\gemini-carbon-kit\scripts\setup-windows-mcp.ps1 `
  -Root D:\workspace\my-project -LaunchMode dual-http
```

#### 5. Relay Code With Cloud Subagents via Google Drive (`gemdrive`)

See [`docs/drive-sync-protocol.md`](docs/drive-sync-protocol.md) and [`prompts/drive-sync/`](prompts/drive-sync/) for full schemas and Gemini prompt templates.

```bash
python3 scripts/drive_sync.py pack \
  --project-dir ~/workspace/my-repo \
  --staging-dir /tmp/drive-stage/my-repo \
  --snapshot-id snap-01
```

## Running Unit Tests

```bash
python3 -m unittest discover -s tests -v
```

All unit tests use only the Python 3.10+ standard library (loopback `socket.bind` HTTP/OAuth tests skip gracefully inside network-restricted sandboxes and execute in full on normal host terminals).

## Video & Launch Assets

- [`video/`](video/README.md): Remotion v4 React/TypeScript project with **16:9 Landscape (`1920×1080`)** and **9:16 Vertical (`1080×1920`)** demo compositions plus three `<Still>` covers.
- [`launch/`](launch/README.md): Ready-to-use X, Bilibili, and Douyin launch copy and standalone SVG covers.

## 开源致谢 / Acknowledgements

- **[CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP)** (`MIT License`) — Upstream Windows UI Automation MCP server (`uvx windows-mcp`) powering `gemini-carbon-kit`'s Windows GUI driver (`ui_windows.py`) and Dual-MCP Computer Use stack.
- **[vercel-labs/agent-desktop](https://github.com/vercel-labs/agent-desktop)** — macOS Accessibility CLI powering `ui_macos.py`.

## License

[MIT](LICENSE)
