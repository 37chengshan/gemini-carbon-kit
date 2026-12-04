# Windows Local MCP Setup Guide (`gemini-local-mcp`)

On macOS, the Gemini desktop app includes a native **Connected Folders** picker in Task Mode. On **Windows 10 / 11**, that folder picker is not yet available—meaning Gemini cannot read local repositories, run local tests, or update `.gemini-tasks/<id>.status.json` out of the box.

`gemini-carbon-kit` ships a **zero-dependency Python MCP server** (`mcp/gemini_local_mcp.py`) that bridges this gap safely on Windows.

## Features & Security Boundaries

- **Zero External Dependencies**: Uses only the Python 3.10+ standard library (no `pip install` or `venv` required if you just clone the repo).
- **Strict Workspace Root Jail (`--root`)**: Every path (`read_file`, `write_file`, `replace_in_file`, `list_directory`, `search_files`, `run_command`, `read_status`, `write_status`) is resolved with `Path.resolve()` and verified via `is_relative_to(root)`. Relative `..` escapes, drive switches, and symlink/junction escapes outside `--root` are rejected with `WorkspaceSandboxError`.
- **Blocked Secret Patterns**: Files matching `.env`, `.env.*`, `*.pem`, `*.key`, and `*credentials*` cannot be read, searched, or overwritten through MCP tools.
- **`shell=False` Command Allowlist**: `run_command` executes binaries directly without `cmd.exe` or PowerShell interpolation (preventing `&`, `|`, `;`, and subshell injection). Only executable names in `--allow-cmds` are permitted, and destructive git operations (`git push`, `git commit`, `git reset`, `git clean`, `git rebase`) are blocked by default unless `--allow-git-write` is explicitly enabled.

## Exposed MCP Tools

| Tool | Purpose |
| --- | --- |
| `read_file` | Read UTF-8 file inside `--root` (supports optional `start_line` / `end_line`) |
| `write_file` | Create or overwrite UTF-8 file inside `--root` |
| `replace_in_file` | Exact substring block edit inside an existing file |
| `list_directory` | List files and subdirectories inside `--root` |
| `search_files` | Glob file search + optional case-insensitive text search |
| `run_command` | Run an allowlisted developer binary (`python`, `pytest`, `node`, `git`, etc.) inside `--root` |
| `read_status` | Read `.gemini-tasks/<task_id>.status.json` and the tail of `<task_id>.md` |
| `write_status` | Write `.gemini-tasks/<task_id>.status.json` (`running` / `done` / `failed`) and optional `<task_id>.md` report |

## Step-by-Step Installation on Windows

### 1. Prerequisites

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/windows/) or via `winget`:
   ```powershell
   winget install Python.Python.3.12
   ```
   Verify in PowerShell:
   ```powershell
   python --version
   ```

2. Clone or unpack `gemini-carbon-kit` to a stable path such as `C:\tools\gemini-carbon-kit`:
   ```powershell
   git clone https://github.com/<your-org>/gemini-carbon-kit.git C:\tools\gemini-carbon-kit
   ```
   *(Optional)* Install CLI entrypoints globally or in a virtualenv:
   ```powershell
   python -m pip install -e C:\tools\gemini-carbon-kit
   ```

### 2. Smoke-Test the MCP Server in PowerShell

Verify that `gemini_local_mcp.py` responds to an MCP `initialize` handshake against your project folder (for example `D:\workspace\my-project`):

```powershell
$init = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}'
$init | python C:\tools\gemini-carbon-kit\mcp\gemini_local_mcp.py --root D:\workspace\my-project
```

Expected output (single JSON line):

```json
{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{"listChanged":false}},"serverInfo":{"name":"gemini-carbon-local-mcp","version":"0.1.0"}}}
```

### 3. Register in Gemini Desktop App (Windows)

Open your Gemini desktop app MCP configuration file (or Settings → Extensions / MCP Servers) and merge the entry from [`examples/mcp-config.example.json`](../examples/mcp-config.example.json):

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
        "python,py,pytest,node,npm,npx,pnpm,git,rg"
      ],
      "env": {
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

Restart the Gemini app (or reload MCP servers). Gemini on Windows can now read/edit files inside `D:\workspace\my-project`, run unit tests via `run_command`, and maintain `.gemini-tasks/<id>.status.json` via `write_status`—allowing `gemwatch` (`python C:\tools\gemini-carbon-kit\gemwatch.py`) to watch completions on Windows with the exact same 3-second webhook protocol used on macOS!

### 4. Using a JSON Policy File (Optional)

Instead of passing long CLI flags, you can point `--config` to a JSON file:

```json
{
  "root": "D:\\workspace\\my-project",
  "tasks_subdir": ".gemini-tasks",
  "allowed_commands": ["python", "py", "pytest", "git", "node", "npm"],
  "allow_git_write": false,
  "max_read_bytes": 512000,
  "max_output_chars": 32000,
  "default_timeout_sec": 30
}
```

## Windows Troubleshooting

- **`UnicodeDecodeError` or garbled Chinese characters in command output**: Keep `"PYTHONUTF8": "1"` in the `env` block (the server also sets `PYTHONUTF8=1` for child processes automatically).
- **`python` opens Microsoft Store instead of running Python**: Either disable the `python.exe` App Execution Alias in *Settings → Apps → Advanced app settings → App execution aliases*, or set `"command"` to the full interpreter path (e.g. `"C:\\Users\\<you>\\AppData\\Local\\Programs\\Python\\Python312\\python.exe"`).
- **`npm` or `npx` not found on Windows**: On Windows, Node package runners are `.cmd` shims (`npm.cmd`, `npx.cmd`). Pass `"program": "npm.cmd"` (the allowlist normalizes `.exe` and `.cmd` extensions automatically so `npm` in `--allow-cmds` permits `npm.cmd`).

### 5. Named Tunnel + Pre-registered OAuth (Gemini Web Connected Apps)

For a stable public endpoint instead of a quick tunnel, point a named Cloudflare
tunnel at the local HTTP server and give Gemini a custom app that authenticates
with OAuth (no token in the URL):

```powershell
.\mcp\start-windows-mcp.ps1 -Root F:\dev\mcp-win-sandbox -Mode tunnel -Port 18766 `
  -TokenFile F:\dev\tools\gemini-carbon-kit\secrets\token `
  -AllowHosts mcp-win.citygenius.top `
  -PublicBaseUrl https://mcp-win.citygenius.top `
  -OAuthClientIdFile F:\dev\tools\gemini-carbon-kit\secrets\oauth-client.id `
  -OAuthClientSecretFile F:\dev\tools\gemini-carbon-kit\secrets\oauth-client.secret
```

- `-OAuthClientIdFile` / `-OAuthClientSecretFile` are read at startup and passed
  through `GEMINI_MCP_OAUTH_CLIENT_ID` / `GEMINI_MCP_OAUTH_CLIENT_SECRET`; the
  values are never echoed. Use the same client pair in the Gemini custom-app
  advanced settings so authorization auto-approves.
- `-PublicBaseUrl` enables the OAuth discovery endpoints; the public MCP URL is
  `https://mcp-win.citygenius.top/mcp`.
- The bearer token and capability path are no longer printed by default. Pass
  `-ShowToken` only in a private terminal when you need them.
- The named tunnel's ingress service must point at `http://127.0.0.1:18766`
  (the `-Port` used above) and its DNS record at `<tunnel-id>.cfargotunnel.com`.

> **Restarting the server:** Gemini caches an `Mcp-Session-Id` per connected custom
> app. After a server restart that ID is gone; Google may then show
> "encountered an error / something went wrong" while retrying with stale auth.
> Fix: in Gemini → Settings → Connected Apps, open the custom app, disconnect
> (解除关联) and re-associate it (关联). A fresh OAuth authorize/token exchange re-establishes
> the connection (verified 2026-12-04 against `mcp-win.citygenius.top`).
