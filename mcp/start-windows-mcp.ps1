<#
.SYNOPSIS
    Start gemini-local-mcp on Windows 10/11 (Streamable HTTP + SSE + Token Auth + Root Sandbox).

.DESCRIPTION
    Zero-dependency launcher for gemini-carbon-kit's Windows Local MCP server.
    Supports four deployment modes:
      - local-http : Bind 127.0.0.1:8765 (for browser bridges, Antigravity/CLI HTTP, or manual tunnel)
      - tunnel     : Bind 127.0.0.1:8765 with mandatory token + tunnel Host allowlist (*.trycloudflare.com, *.ts.net)
      - tailscale  : Bind Tailscale IP (or specified -HostAddr) with mandatory token for cross-machine Gemini Desktop
      - stdio      : Run JSON-RPC over stdin/stdout

.EXAMPLE
    .\mcp\start-windows-mcp.ps1 -Root D:\workspace\my-app -Mode tunnel
    .\mcp\start-windows-mcp.ps1 -Root D:\workspace\my-app -Mode local-http -NoAuth
#>

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Root = (Get-Location).Path,

    [ValidateSet("local-http", "tunnel", "tailscale", "stdio")]
    [string]$Mode = "local-http",

    [string]$HostAddr = "127.0.0.1",

    [int]$Port = 8765,

    [string]$TokenFile = (Join-Path $HOME ".gemini\gemini-local-mcp.token"),

    [switch]$NoAuth,

    [string]$AllowHosts = "",

    [string]$AllowCmds = "",

    [string]$PublicBaseUrl = "",

    [string]$OAuthClientIdFile = "",

    [string]$OAuthClientSecretFile = "",

    [switch]$ShowToken
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$McpEntry = Join-Path $ScriptDir "gemini_local_mcp.py"

if (-not (Test-Path -LiteralPath $McpEntry)) {
    throw "MCP entrypoint not found: $McpEntry"
}

$ResolvedRoot = (Resolve-Path -LiteralPath $Root).Path
if (-not (Test-Path -LiteralPath $ResolvedRoot -PathType Container)) {
    throw "Workspace root is not a valid directory: $Root"
}

function Find-WorkingPython {
    # Prefer Windows py launcher (-3) or real python.exe, skipping Microsoft Store App Execution Alias stubs
    if (Get-Command "py" -ErrorAction SilentlyContinue) {
        try {
            $ver = & py -3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver) {
                return @("py", "-3")
            }
        } catch {}
    }

    foreach ($cand in @("python", "python3")) {
        $cmds = Get-Command $cand -All -ErrorAction SilentlyContinue
        foreach ($c in $cmds) {
            if ($c.Source -like "*WindowsApps*") {
                continue
            }
            try {
                $ver = & $c.Source -c "import sys; assert sys.version_info >= (3, 10); print('ok')" 2>$null
                if ($LASTEXITCODE -eq 0 -and $ver -eq "ok") {
                    return @($c.Source)
                }
            } catch {}
        }
    }
    throw "Python 3.10+ not found on PATH (or blocked by Windows Store python.exe alias). Install Python 3.12+ via winget install Python.Python.3.12"
}

$PyCmd = Find-WorkingPython
$PyExe = $PyCmd[0]
$PyPrefixArgs = @()
if ($PyCmd.Count -gt 1) {
    $PyPrefixArgs = $PyCmd[1..($PyCmd.Count - 1)]
}

if ($Mode -eq "stdio") {
    $ArgsList = @($PyPrefixArgs + @($McpEntry, "--root", $ResolvedRoot, "--transport", "stdio"))
    if ($AllowCmds) {
        $ArgsList += @("--allow-cmds", $AllowCmds)
    }
    & $PyExe @ArgsList
    exit $LASTEXITCODE
}

if ($Mode -eq "tailscale" -and $HostAddr -eq "127.0.0.1") {
    if (Get-Command "tailscale" -ErrorAction SilentlyContinue) {
        $tsIp = (& tailscale ip -4 2>$null | Select-Object -First 1).Trim()
        if ($tsIp) {
            $HostAddr = $tsIp
        }
    }
}

$UseAuth = -not $NoAuth
if (($Mode -in @("tunnel", "tailscale")) -and $NoAuth) {
    throw "-NoAuth is not permitted in '$Mode' mode. Keep token authentication enabled when exposing beyond loopback."
}

$TokenValue = ""
if ($UseAuth) {
    $TokenDir = Split-Path -Parent $TokenFile
    if (-not (Test-Path -LiteralPath $TokenDir)) {
        New-Item -ItemType Directory -Path $TokenDir -Force | Out-Null
    }
    if (-not (Test-Path -LiteralPath $TokenFile)) {
        $GenArgs = @($PyPrefixArgs + @($McpEntry, "--generate-token"))
        $Generated = (& $PyExe @GenArgs).Trim()
        # Write BOM-less UTF-8: Windows PowerShell 5.1's -Encoding UTF8 adds a BOM that
        # would become part of the token when the server reads it back.
        [IO.File]::WriteAllText($TokenFile, $Generated, [Text.UTF8Encoding]::new($false))
        # Restrict token file ACL to current Windows user only
        $null = & icacls $TokenFile /inheritance:r /grant:r "$($env:USERNAME):(R,W)" 2>$null
    }
    $TokenValue = (Get-Content -LiteralPath $TokenFile -Raw -Encoding UTF8).Trim()
}

$EffectiveHosts = $AllowHosts
if ($Mode -eq "tunnel" -and -not $EffectiveHosts) {
    $EffectiveHosts = "*.trycloudflare.com,*.ts.net,*.ngrok-free.app,*.ngrok.app"
}

# Pre-registered OAuth client for Gemini Connected Apps (values stay in files; never echoed)
if ($OAuthClientIdFile -and $OAuthClientSecretFile) {
    if (-not (Test-Path -LiteralPath $OAuthClientIdFile)) { throw "OAuth client ID file not found: $OAuthClientIdFile" }
    if (-not (Test-Path -LiteralPath $OAuthClientSecretFile)) { throw "OAuth client secret file not found: $OAuthClientSecretFile" }
    $env:GEMINI_MCP_OAUTH_CLIENT_ID = ([IO.File]::ReadAllText($OAuthClientIdFile, [Text.UTF8Encoding]::new($false))).Trim()
    $env:GEMINI_MCP_OAUTH_CLIENT_SECRET = ([IO.File]::ReadAllText($OAuthClientSecretFile, [Text.UTF8Encoding]::new($false))).Trim()
}

$PlainProto = "http" + "://"
$TlsProto = "https" + "://"

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " gemini-local-mcp ($Mode)" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " Workspace Root : $ResolvedRoot"
Write-Host " Bind Address   : $HostAddr`:$Port"
Write-Host " Local MCP URL  : $($PlainProto)$HostAddr`:$Port/mcp"
Write-Host " Local SSE URL  : $($PlainProto)$HostAddr`:$Port/sse"
if ($UseAuth) {
    Write-Host " Token File     : $TokenFile"
    if ($ShowToken) {
        Write-Host " Bearer Header  : Authorization: Bearer $TokenValue" -ForegroundColor Yellow
        Write-Host " Capability Path: /mcp/$TokenValue" -ForegroundColor Green
    }
    if ($Mode -eq "tunnel" -and $PublicBaseUrl) {
        Write-Host ""
        Write-Host " Public MCP URL : $($PublicBaseUrl.TrimEnd('/'))/mcp"
        Write-Host " Gemini custom app auth: OAuth (pre-registered client; no token in URL)" -ForegroundColor Magenta
    } elseif ($Mode -eq "tunnel") {
        Write-Host ""
        Write-Host " [Tunnel Next Step] Run cloudflared in another window:" -ForegroundColor Magenta
        Write-Host "   cloudflared tunnel --url $($PlainProto)127.0.0.1:$Port"
    }
} else {
    Write-Host " Auth Mode      : DISABLED (loopback-only browser extension mode)" -ForegroundColor Yellow
}
Write-Host "================================================================" -ForegroundColor Cyan

$ServerArgs = @(
    $PyPrefixArgs + @(
        $McpEntry,
        "--root", $ResolvedRoot,
        "--transport", "http",
        "--host", $HostAddr,
        "--port", "$Port"
    )
)

if ($UseAuth) {
    $ServerArgs += @("--auth-token-file", $TokenFile)
}
if ($EffectiveHosts) {
    $ServerArgs += @("--allow-hosts", $EffectiveHosts)
}
if ($AllowCmds) {
    $ServerArgs += @("--allow-cmds", $AllowCmds)
}
if ($PublicBaseUrl) {
    $ServerArgs += @("--public-base-url", $PublicBaseUrl)
}

& $PyExe @ServerArgs
exit $LASTEXITCODE
