# Windows Dual-MCP Setup & GUI Orchestration Guide

On macOS, `gemini-carbon-kit` pairs **Connected Folders** with [`vercel-labs/agent-desktop`](https://github.com/vercel-labs/agent-desktop) (macOS Accessibility). On **Windows 10 / 11**, the Gemini desktop app lacks a native Connected Folders picker and macOS AX APIs do not exist.

`gemini-carbon-kit` provides **first-class Windows parity** through a **Dual-MCP Golden Combo** architecture—combining our zero-dependency `--root` workspace sandbox (`gemini-local-mcp`) with upstream [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) (`MIT License`, `uvx windows-mcp`):

1. **`gemini-local-mcp` (Workspace Code & Test Sandbox — Python 3.10+ Stdlib)**
   Strict `--root` path confinement, byte-exact `CRLF` + `UTF-8`/`UTF-8 BOM`/`GBK` file editing (`patch_file`, `replace_in_file`, `write_file`), `shell=False` allowlisted command execution (`pytest`, `python`, `git`, `node`), and `.gemini-tasks/<id>.status.json` state tracking.
2. **`CursorTouch/Windows-MCP` (Windows UIA Computer Use — MIT, Python 3.14+ via `uvx`)**
   Native Windows 10/11 UI Automation tree capture (`Snapshot`), fast screenshots (`Screenshot`), coordinate/element clicking (`Click`), text entry (`Type`), keyboard shortcuts (`Shortcut`), window/app lifecycle (`App`), and clipboard automation (`Clipboard`)—used both by `gemtask` on Windows (`ui_windows.py`) to drive the Gemini Desktop App unattended and by MCP clients for general desktop Computer Use.

> **Why keep `gemini-carbon-kit` zero-dependency instead of vendoring `Windows-MCP`?**
> `gemini-carbon-kit` core runs anywhere on **Python 3.10+ standard library** with zero `pip` dependencies. Upstream `CursorTouch/Windows-MCP` depends on Windows-specific native packages (`pywin32`, `comtypes`, `dxcam`, `fastmcp`) and targets **Python 3.14+**. Running `Windows-MCP` in an isolated `uvx windows-mcp` tool environment over standard MCP JSON-RPC (`stdio` or `streamable-http`) gives full native Windows UIA performance while keeping `gemini-carbon-kit` lightweight and cross-platform.

## 1. One-Command Bootstrap on Windows (`setup-windows-mcp.ps1`)

Clone `gemini-carbon-kit` (for example to `C:\tools\gemini-carbon-kit`) and run the guided PowerShell bootstrapper against your project directory:

```powershell
powershell -ExecutionPolicy Bypass -File C:\tools\gemini-carbon-kit\scripts\setup-windows-mcp.ps1 `
  -Root D:\workspace\my-project `
  -AutoInstallUv `
  -EnsurePython314 `
  -OutConfig "$HOME\.gemini\windows-mcp-combo.json"
```

What `scripts\setup-windows-mcp.ps1` verifies automatically:
- Locates a real **Python 3.10+** interpreter for `gemini-local-mcp` (skipping Microsoft Store `WindowsApps` stub aliases).
- Locates **`uv` / `uvx`** (or installs `Astral-sh.uv` via `winget` when `-AutoInstallUv` is passed).
- Verifies **Python 3.14+** inside `uv` (`uv python find ">=3.14"`, or installs it via `uv python install 3.14` when `-EnsurePython314` is passed).
- Smoke-tests `mcp\gemini_local_mcp.py` over JSON-RPC `initialize` against `-Root`.
- Pre-warms `uvx --python ">=3.14" windows-mcp --help` so desktop MCP clients do not time out while caching wheels on first launch.
- Writes a ready-to-merge `mcpServers` JSON file using **full resolved paths** to `python.exe` and `uvx.exe` (preventing `"Connection closed"` errors in MSIX/Electron desktop apps that do not inherit user `PATH`).

Validate any Dual-MCP JSON file offline at any time:

```powershell
python C:\tools\gemini-carbon-kit\gemtask.py validate-mcp C:\tools\gemini-carbon-kit\examples\windows-mcp-combo.json
```

## 2. Dual-MCP Golden Combo Configuration (`examples/windows-mcp-combo.json`)

Merge [`examples/windows-mcp-combo.json`](../examples/windows-mcp-combo.json) into your Gemini Desktop / Gemini CLI (`%USERPROFILE%\.gemini\settings.json`) / Claude Desktop / Cursor MCP configuration:

```json
{
  "mcpServers": {
    "gemini-local-workspace": {
      "command": "python",
      "args": [
        "C:\\tools\\gemini-carbon-kit\\mcp\\gemini_local_mcp.py",
        "--root",
        "D:\\workspace\\my-project",
        "--allow-cmds",
        "python,py,pytest,uv,node,npm,npx,pnpm,git,rg"
      ],
      "env": {
        "PYTHONUTF8": "1"
      }
    },
    "windows-mcp": {
      "command": "uvx",
      "args": [
        "windows-mcp",
        "serve",
        "--exclude-tools",
        "PowerShell,Registry"
      ],
      "env": {
        "PYTHONUTF8": "1",
        "WINDOWS_MCP_DISABLE_FLASH": "1",
        "WINDOWS_MCP_MERGE_WORD_NODES": "1"
      }
    }
  }
}
```

### Defense-in-Depth Division of Responsibilities

| Layer | Server | Responsibility & Security Boundary |
| --- | --- | --- |
| **Workspace Code & CLI** | `gemini-local-workspace` (`gemini-local-mcp`) | Confined strictly to `--root` (`Path.resolve()` + `is_relative_to()`), blocks `.env*` / `*.pem` / `*.key` + NTFS ADS/junction escapes, preserves `CRLF` & `UTF-8`/`GBK`, runs allowlisted test binaries with `shell=False`, and writes `.gemini-tasks/<id>.status.json`. |
| **Desktop GUI Automation** | `windows-mcp` (`CursorTouch/Windows-MCP`) | Drives Windows UIA controls (`Snapshot`, `Screenshot`, `Click`, `Type`, `Shortcut`, `App`, `Clipboard`, `Scroll`, `Move`, `Wait`, `WaitFor`). Passing `--exclude-tools "PowerShell,Registry"` ensures shell commands and registry writes cannot bypass `gemini-local-mcp`'s `--root` allowlist. |

Recommended environment variables for `windows-mcp`:
- `WINDOWS_MCP_DISABLE_FLASH=1`: Suppresses the brief glowing capture border around screenshots during unattended runs.
- `WINDOWS_MCP_MERGE_WORD_NODES=1`: Merges per-character glyph leaves in Electron/Chromium apps (including Gemini Desktop with Chinese/English UI) into single clickable text runs.
- Unattended consent gate (`~/.windows-mcp/config.toml`): Upstream `Windows-MCP` gates desktop ownership with an amber countdown dialog on first input; set `consent_countdown_seconds = 0` (or `enabled = false` inside dedicated automation VMs) for zero-prompt unattended dispatch.

## 3. Driving Windows Gemini Desktop via `gemtask` (`ui_windows.py`)

`src/gemini_carbon_kit/ui_windows.py` implements the Windows counterpart to `ui_macos.py`, speaking MCP JSON-RPC 2.0 to `CursorTouch/Windows-MCP` over either **`stdio`** (default, spawning `uvx windows-mcp serve`) or **`streamable-http`** (`uvx windows-mcp serve --transport streamable-http --host 127.0.0.1 --port 8000`).

On Windows, `gemtask` automatically selects `ui_backend = "windows"` (you can also pass `--ui-backend windows` explicitly):

```powershell
# 1. Dispatch a coding task to Windows Gemini Desktop
python C:\tools\gemini-carbon-kit\gemtask.py start --folder D:\workspace\my-project --prompt-file spec.md --id win-fix-01

# 2. Queue additional tasks (up to max_running=4 concurrent slots, serialized with msvcrt ui.lock)
python C:\tools\gemini-carbon-kit\gemtask.py enqueue --folder D:\workspace\my-project --prompt "Add edge-case unit tests" --id win-tests-02

# 3. Start the 3-second status.json watcher -> wakes Orca / webhook on done or failed
python C:\tools\gemini-carbon-kit\gemwatch.py

# 4. Inspect status, pump queue, auto-approve safe in-folder confirmation cards, nudge, and ack
python C:\tools\gemini-carbon-kit\gemtask.py status
python C:\tools\gemini-carbon-kit\gemtask.py check
python C:\tools\gemini-carbon-kit\gemtask.py nudge win-fix-01
python C:\tools\gemini-carbon-kit\gemtask.py ack win-fix-01
```

### Supported Upstream `CursorTouch/Windows-MCP` Tools & Version Compatibility

`WindowsMCPToolMap` inspects `tools/list` at handshake time and transparently supports both **modern `Windows-MCP` (`v0.7+` / `v0.8+` / `v1.x`)** tool names and **legacy `< v0.7` `-Tool` aliases**:

| Canonical Action | Modern Tool (`v0.7+` / `v1.x`) | Legacy Alias (`< v0.7`) | Key Parameters Used by `ui_windows.py` |
| --- | --- | --- | --- |
| UI State Snapshot | `Snapshot` | `State-Tool` | `use_vision=False`, optional `use_dom`, `display` |
| Fast Capture | `Screenshot` | `Screenshot-Tool` | `use_annotation=False`, optional `display` / `region` |
| Pointer Click | `Click` | `Click-Tool` | `loc=[x, y]` (or `label`), `button="left"`, `clicks=1` |
| Text Entry | `Type` | `Type-Tool` | `loc=[x, y]`, `text`, `clear=False`, `press_enter=False` |
| Keyboard Hotkey | `Shortcut` | `Shortcut-Tool` | `shortcut="ctrl+v"` / `"ctrl+shift+o"` / `"enter"` (auto-adapts array schema) |
| App Lifecycle | `App` | `App-Tool` / `Launch-Tool` | `mode="switch" \| "launch" \| "resize"`, `name="Gemini"` |
| Clipboard I/O | `Clipboard` | `Clipboard-Tool` | `mode="get" \| "set"` (`"paste" \| "copy"` on legacy), `text` |
| Pause / Poll | `Wait` / `WaitFor` | `Wait-Tool` | `duration` (seconds) |

### Launching Both Servers Over Loopback Streamable HTTP (Optional)

If you prefer persistent background HTTP daemons instead of per-session `stdio` subprocesses:

```powershell
powershell -ExecutionPolicy Bypass -File C:\tools\gemini-carbon-kit\scripts\setup-windows-mcp.ps1 `
  -Root D:\workspace\my-project `
  -LaunchMode dual-http `
  -LocalMcpPort 8765 `
  -WindowsMcpPort 8000
```

Then set `"windows_mcp_transport": "streamable-http"` in your `gemini-carbon-kit` `config.json` (default endpoint port `8000`, path `/mcp`).

## 4. Exposed Tools in `gemini-local-mcp` (`v0.2.0`)

| Tool | Purpose |
| --- | --- |
| `read_file` | Read UTF-8 / UTF-8 BOM / GBK / UTF-16 text file inside `--root` (supports `start_line` / `end_line`) |
| `write_file` | Create or overwrite file inside `--root` preserving existing `CRLF`/`LF` and encoding |
| `replace_in_file` | Exact block replacement normalized across `CRLF`/`LF` |
| `patch_file` | Atomic multi-hunk search/replace or unified diff (`@@ -a,b +c,d @@`) preserving `CRLF` and encoding |
| `list_directory` | List files and subdirectories inside `--root` |
| `search_files` | Glob file search + substring or regex content search across UTF-8 & GBK files |
| `run_command` | Execute an allowlisted binary (`python`, `pytest`, `git`, `node`, etc.) inside `--root` with `shell=False` |
| `read_status` | Read `.gemini-tasks/<task_id>.status.json` and the tail of `<task_id>.md` |
| `write_status` | Write `.gemini-tasks/<task_id>.status.json` (`running` / `done` / `failed`) and optional `<task_id>.md` report |

## 5. Named Tunnel + Pre-registered OAuth (Gemini Web Connected Apps)

For exposing `gemini-local-mcp` to Gemini Web / Mobile Connected Apps through a named Cloudflare tunnel with pre-registered OAuth 2.1, use `mcp\start-windows-mcp.ps1 -Mode tunnel` with `-PublicBaseUrl`, `-AllowHosts`, `-OAuthClientIdFile`, and `-OAuthClientSecretFile` (values are read from local files and never echoed unless `-ShowToken` is passed in a private terminal).

> **Session Refresh Tip:** After restarting an HTTP MCP server, Gemini Web may retry a cached `Mcp-Session-Id`. In *Gemini → Settings → Connected Apps*, disconnect and re-associate the custom app to trigger a clean OAuth exchange.

## 6. Windows Troubleshooting

- **`uvx` or `python` not found inside MSIX / Electron apps**: Run `.\scripts\setup-windows-mcp.ps1 -OutConfig ...` to generate absolute executable paths (`C:\Users\<you>\.local\bin\uvx.exe`), or disable Windows Store `python.exe` App Execution Aliases in *Settings → Apps → Advanced app settings → App execution aliases*.
- **IME / CJK character corruption during prompt entry**: Keep `"windows_use_clipboard_paste": true` (default in `KitConfig`). `ui_windows.py` saves your existing clipboard, pastes the full UTF-8 prompt atomically via `Clipboard` + `Ctrl+V`, and restores your clipboard immediately.
- **`USER_CONTROL` or `CONTROL_DENIED` returned by `Windows-MCP`**: Moving the physical mouse/keyboard during the initial countdown hands control back to the user; wait for `idle_timeout_seconds` or set `consent_countdown_seconds = 0` in `~/.windows-mcp/config.toml` on dedicated worker machines.

## Upstream Acknowledgements

- Windows UI Automation MCP server powered by **[CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP)** (`io.github.CursorTouch/Windows-MCP`), released under the **MIT License**.
