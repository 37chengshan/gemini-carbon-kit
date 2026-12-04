<#
.SYNOPSIS
    Bootstrap, verify, and launch the Dual-MCP Golden Combo on Windows 10/11:
      1) gemini-local-mcp   (Python 3.10+ stdlib --root workspace sandbox & CRLF/UTF-8/GBK patch engine)
      2) CursorTouch/Windows-MCP (MIT, Python 3.14+ via `uvx windows-mcp` for Windows UIA Computer Use)

.DESCRIPTION
    Checks prerequisites (`Python 3.10+`, `uv`/`uvx`, and `Python 3.14+` managed by uv),
    smoke-tests `gemini_local_mcp.py` over JSON-RPC, pre-warms `uvx windows-mcp` so MCP clients
    do not hit first-run dependency timeouts, writes a ready-to-merge Dual-MCP JSON file using
    resolved executable paths (safe for MSIX/Electron desktop apps that omit user PATH), and
    optionally launches both servers side-by-side over loopback Streamable HTTP.

    Secrets are never echoed unless -ShowToken is explicitly passed.

.EXAMPLE
    .\scripts\setup-windows-mcp.ps1 -Root D:\workspace\my-project
    .\scripts\setup-windows-mcp.ps1 -Root D:\workspace\my-project -EnsurePython314 -OutConfig $HOME\.gemini\settings.mcp.json
    .\scripts\setup-windows-mcp.ps1 -Root D:\workspace\my-project -LaunchMode dual-http
#>

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Root = (Get-Location).Path,

    [ValidateSet("check", "stdio-config", "dual-http")]
    [string]$LaunchMode = "check",

    [string]$HostAddr = "127.0.0.1",

    [int]$LocalMcpPort = 8765,

    [int]$WindowsMcpPort = 8000,

    [string]$AllowCmds = "python,py,pytest,uv,node,npm,npx,pnpm,git,rg",

    [string]$ExcludeTools = "PowerShell,Registry",

    [string]$OutConfig = "",

    [string]$TokenFile = (Join-Path $HOME ".gemini\gemini-local-mcp.token"),

    [switch]$AutoInstallUv,

    [switch]$EnsurePython314,

    [switch]$NoAuth,

    [switch]$ShowToken
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$LocalMcpEntry = Join-Path $RepoRoot "mcp\gemini_local_mcp.py"
$LocalLauncher = Join-Path $RepoRoot "mcp\start-windows-mcp.ps1"

if (-not (Test-Path -LiteralPath $LocalMcpEntry)) {
    throw "gemini_local_mcp.py not found at: $LocalMcpEntry"
}

$ResolvedRoot = (Resolve-Path -LiteralPath $Root).Path
if (-not (Test-Path -LiteralPath $ResolvedRoot -PathType Container)) {
    throw "Workspace root directory does not exist: $Root"
}

function Find-HostPython310 {
    foreach ($cand in @("python", "python3")) {
        $cmds = Get-Command $cand -All -ErrorAction SilentlyContinue
        foreach ($c in $cmds) {
            if ($c.Source -like "*WindowsApps*") {
                continue
            }
            try {
                $ok = & $c.Source -c "import sys; assert sys.version_info >= (3, 10); print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $ok) {
                    return $ok.Trim()
                }
            } catch {}
        }
    }
    if (Get-Command "py" -ErrorAction SilentlyContinue) {
        try {
            $ok = & py -3 -c "import sys; assert sys.version_info >= (3, 10); print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ok) {
                return $ok.Trim()
            }
        } catch {}
    }
    throw "Python 3.10+ not found for gemini-local-mcp. Install via: winget install Python.Python.3.12"
}

function Find-OrInstallUv {
    $extraCandidates = @(
        (Join-Path $HOME ".local\bin\uv.exe"),
        (Join-Path $HOME ".cargo\bin\uv.exe")
    )
    $uvCmd = Get-Command "uv" -ErrorAction SilentlyContinue
    if ($uvCmd -and $uvCmd.Source) {
        return $uvCmd.Source
    }
    foreach ($p in $extraCandidates) {
        if (Test-Path -LiteralPath $p) {
            return $p
        }
    }
    if ($AutoInstallUv) {
        Write-Host "[setup] Installing Astral uv via winget..." -ForegroundColor Yellow
        & winget install --id=Astral-sh.uv -e
        foreach ($p in $extraCandidates) {
            if (Test-Path -LiteralPath $p) {
                return $p
            }
        }
        $uvCmd = Get-Command "uv" -ErrorAction SilentlyContinue
        if ($uvCmd -and $uvCmd.Source) {
            return $uvCmd.Source
        }
    }
    throw (
        "uv / uvx not found (required for CursorTouch/Windows-MCP). " +
        "Install with `winget install --id=Astral-sh.uv -e` or re-run with -AutoInstallUv."
    )
}

function Resolve-UvxBinary([string]$UvExe) {
    $sibling = Join-Path (Split-Path -Parent $UvExe) "uvx.exe"
    if (Test-Path -LiteralPath $sibling) {
        return $sibling
    }
    $uvxCmd = Get-Command "uvx" -ErrorAction SilentlyContinue
    if ($uvxCmd -and $uvxCmd.Source) {
        return $uvxCmd.Source
    }
    throw "uvx.exe not found alongside $UvExe"
}

function Ensure-UvPython314([string]$UvExe) {
    $found = ""
    try {
        $found = (& $UvExe python find ">=3.14" 2>$null | Select-Object -First 1)
    } catch {}

    if ($LASTEXITCODE -eq 0 -and $found) {
        return $found.Trim()
    }

    if ($EnsurePython314) {
        Write-Host "[setup] Installing Python 3.14 via uv for CursorTouch/Windows-MCP..." -ForegroundColor Yellow
        & $UvExe python install 3.14
        $found = (& $UvExe python find ">=3.14" 2>$null | Select-Object -First 1)
        if ($LASTEXITCODE -eq 0 -and $found) {
            return $found.Trim()
        }
    }

    throw (
        "Python 3.14+ is required by upstream CursorTouch/Windows-MCP (`uvx windows-mcp`), " +
        "while gemini-carbon-kit core stays on Python 3.10+ stdlib. " +
        "Run `uv python install 3.14` or re-run this script with -EnsurePython314."
    )
}

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " gemini-carbon-kit :: Windows Dual-MCP Setup & Launcher" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan

$Py310Exe = Find-HostPython310
Write-Host " [OK] Host Python (gemini-local-mcp) : $Py310Exe" -ForegroundColor Green

$UvExe = Find-OrInstallUv
$UvxExe = Resolve-UvxBinary -UvExe $UvExe
Write-Host " [OK] uvx Launcher (Windows-MCP)     : $UvxExe" -ForegroundColor Green

$Py314Exe = Ensure-UvPython314 -UvExe $UvExe
Write-Host " [OK] Python 3.14+ Runtime (uv)      : $Py314Exe" -ForegroundColor Green

# Smoke-test gemini_local_mcp.py initialize handshake
$InitReq = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}}'
$SmokeOut = $InitReq | & $Py310Exe $LocalMcpEntry --root $ResolvedRoot
if ($LASTEXITCODE -ne 0 -or ($SmokeOut -notmatch "gemini-carbon-local-mcp")) {
    throw "gemini_local_mcp.py failed initialize smoke test: $SmokeOut"
}
Write-Host " [OK] gemini-local-mcp smoke test    : PASSED (--root $ResolvedRoot)" -ForegroundColor Green

# Pre-warm uvx windows-mcp environment so desktop clients do not time out on first boot
Write-Host " [..] Verifying uvx windows-mcp CLI..." -ForegroundColor DarkCyan
$null = & $UvxExe --python ">=3.14" windows-mcp --help 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Warning "uvx windows-mcp --help exited with code $LASTEXITCODE (check internet access on first run to cache PyPI wheels)."
} else {
    Write-Host " [OK] CursorTouch/Windows-MCP cached : READY (MIT upstream)" -ForegroundColor Green
}

$WinMcpArgs = @("--python", ">=3.14", "windows-mcp", "serve")
if ($ExcludeTools) {
    $WinMcpArgs += @("--exclude-tools", $ExcludeTools)
}

$ComboObject = [ordered]@{
    mcpServers = [ordered]@{
        "gemini-local-workspace" = [ordered]@{
            command = $Py310Exe
            args    = @(
                $LocalMcpEntry,
                "--root", $ResolvedRoot,
                "--allow-cmds", $AllowCmds
            )
            env     = [ordered]@{
                PYTHONUTF8 = "1"
            }
        }
        "windows-mcp"            = [ordered]@{
            command = $UvxExe
            args    = $WinMcpArgs
            env     = [ordered]@{
                PYTHONUTF8                   = "1"
                WINDOWS_MCP_DISABLE_FLASH    = "1"
                WINDOWS_MCP_MERGE_WORD_NODES = "1"
            }
        }
    }
}

$ComboJson = $ComboObject | ConvertTo-Json -Depth 6

if ($OutConfig) {
    $OutDir = Split-Path -Parent $OutConfig
    if ($OutDir -and -not (Test-Path -LiteralPath $OutDir)) {
        New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
    }
    [IO.File]::WriteAllText($OutConfig, $ComboJson + "`n", [Text.UTF8Encoding]::new($false))
    Write-Host " [OK] Wrote Dual-MCP config to       : $OutConfig" -ForegroundColor Green
}

if ($LaunchMode -in @("check", "stdio-config")) {
    Write-Host ""
    Write-Host "Merge the following Dual-MCP config into your MCP client settings:" -ForegroundColor Cyan
    Write-Host $ComboJson
    exit 0
}

# LaunchMode == 'dual-http': start both Streamable HTTP servers on loopback
$PlainProto = "http" + "://"
Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " Launching Dual-MCP HTTP Stack on $HostAddr" -ForegroundColor Cyan
Write-Host "   1) gemini-local-mcp : $($PlainProto)$HostAddr`:$LocalMcpPort/mcp"
Write-Host "   2) windows-mcp      : $($PlainProto)$HostAddr`:$WindowsMcpPort/mcp"
Write-Host " Press Ctrl+C to stop both servers." -ForegroundColor Yellow
Write-Host "================================================================" -ForegroundColor Cyan

$LocalLaunchArgs = @(
    "-NoProfile",
    "-ExecutionPolicy", "Bypass",
    "-File", $LocalLauncher,
    "-Root", $ResolvedRoot,
    "-Mode", "local-http",
    "-HostAddr", $HostAddr,
    "-Port", "$LocalMcpPort",
    "-TokenFile", $TokenFile,
    "-AllowCmds", $AllowCmds
)
if ($NoAuth) {
    $LocalLaunchArgs += "-NoAuth"
}
if ($ShowToken) {
    $LocalLaunchArgs += "-ShowToken"
}

$HttpWinArgs = @(
    "--python", ">=3.14",
    "windows-mcp", "serve",
    "--transport", "streamable-http",
    "--host", $HostAddr,
    "--port", "$WindowsMcpPort"
)
if ($ExcludeTools) {
    $HttpWinArgs += @("--exclude-tools", $ExcludeTools)
}

$ShellExe = if (Get-Command "pwsh" -ErrorAction SilentlyContinue) { "pwsh" } else { "powershell.exe" }
$LocalProc = Start-Process -FilePath $ShellExe -ArgumentList $LocalLaunchArgs -PassThru -NoNewWindow
$WinProc = Start-Process -FilePath $UvxExe -ArgumentList $HttpWinArgs -PassThru -NoNewWindow

try {
    Wait-Process -Id @($LocalProc.Id, $WinProc.Id)
} finally {
    foreach ($p in @($LocalProc, $WinProc)) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
