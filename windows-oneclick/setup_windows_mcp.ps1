param(
    [switch]$SilentBoot,
    [switch]$Reconfigure,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# ============================================================================
# 1. 自动请求 Windows 管理员最高权限 (UAC Administrator)
# ============================================================================
$currentIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($currentIdentity)
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    $argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"")
    if ($SilentBoot)  { $argList += "-SilentBoot" }
    if ($Reconfigure) { $argList += "-Reconfigure" }
    if ($Uninstall)   { $argList += "-Uninstall" }
    Start-Process -FilePath "powershell.exe" -ArgumentList $argList -Verb RunAs
    exit 0
}

$BaseDir     = Join-Path $env:USERPROFILE ".windows-mcp-gemini"
$BinDir      = Join-Path $BaseDir "bin"
$LogDir      = Join-Path $BaseDir "logs"
$CredFile    = Join-Path $BaseDir "credentials.json"
$UserCfgFile = Join-Path $BaseDir "tunnel_config.json"
$StateFile   = Join-Path $BaseDir "oauth_state.json"
$CfTokenFile = Join-Path $BaseDir "cf_token.txt"
$GwScript    = Join-Path $BaseDir "gemini_mcp_gateway.py"
$PersistPs1  = Join-Path $BaseDir "setup_windows_mcp.ps1"
$TaskName    = "Windows-MCP-Gemini-MaxPrivilege"

function Stop-McpStack {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        ($_.Name -match "^(windows-mcp|cloudflared|python).*") -and (
            $_.CommandLine -match "8765" -or
            $_.CommandLine -match "8766" -or
            $_.CommandLine -match "gemini_mcp_gateway\.py" -or
            $_.CommandLine -match "\.windows-mcp-gemini"
        )
    } | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
}

# ============================================================================
# 卸载与清理模式
# ============================================================================
if ($Uninstall) {
    Write-Host "[*] 正在停止后台服务并移除开机自启任务..." -ForegroundColor Yellow
    Stop-McpStack
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    & route.exe delete 198.41.192.0 2>$null | Out-Null
    & route.exe delete 198.41.200.0 2>$null | Out-Null
    Write-Host "[OK] 已停止所有后台进程、移除开机自启及隧道静态路由。" -ForegroundColor Green
    Write-Host "    (如需彻底删除配置目录，可手动删除文件夹: $BaseDir)" -ForegroundColor Gray
    exit 0
}

New-Item -ItemType Directory -Force -Path $BaseDir, $BinDir, $LogDir | Out-Null

# 同步脚本与网关至持久化目录
$SrcGw = Join-Path $PSScriptRoot "gemini_mcp_gateway.py"
if ((Test-Path $SrcGw) -and ($SrcGw -ne $GwScript)) {
    Copy-Item -Path $SrcGw -Destination $GwScript -Force
}
if ($PSCommandPath -and ($PSCommandPath -ne $PersistPs1)) {
    Copy-Item -Path $PSCommandPath -Destination $PersistPs1 -Force
}
if (-not (Test-Path $GwScript)) {
    throw "未找到 gemini_mcp_gateway.py，请确认已将压缩包【全部解压缩】到同一个文件夹后再运行！"
}

# ============================================================================
# 2. 首次运行交互向导（空白配置，引导用户填入自己的隧道或选择免费临时模式）
# ============================================================================
$TunnelCfg = $null
if ((Test-Path $UserCfgFile) -and (-not $Reconfigure)) {
    try {
        $TunnelCfg = Get-Content -Path $UserCfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        $TunnelCfg = $null
    }
}

if (-not $TunnelCfg) {
    if ($SilentBoot) { exit 0 }
    Write-Host "================================================================" -ForegroundColor Cyan
    Write-Host "     Windows-MCP -> Gemini [最高权限 + 全盘访问] 首次配置向导     " -ForegroundColor Cyan
    Write-Host "================================================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "请选择你的公网 HTTPS 连接方式：" -ForegroundColor Yellow
    Write-Host "  [1] 永久固定域名模式（推荐：需有托管在 Cloudflare 的域名，重启电脑地址永久不变）"
    Write-Host "  [2] 免域名快速体验模式（零门槛：无需域名和账号，每次重启电脑后需重新绑定一次新地址）"
    Write-Host ""
    $ModeChoice = (Read-Host "请输入数字 1 或 2（默认选 1）").Trim()
    if ($ModeChoice -eq "2") {
        $TunnelCfg = [PSCustomObject]@{
            Mode      = "quick"
            PublicUrl = ""
        }
    } else {
        Write-Host ""
        Write-Host "--- 配置 Cloudflare 永久固定隧道 ---" -ForegroundColor Cyan
        Write-Host "提示：请先在 Cloudflare 控制台 -> 联网(Networking) -> 隧道(Tunnels) 创建 Cloudflared 隧道，"
        Write-Host "      并添加一条【已发布的应用程序】路由指向 http://127.0.0.1:8766（路径 Path 留空）。" -ForegroundColor Gray
        Write-Host ""

        $RawDomain = ""
        while (-not $RawDomain) {
            $RawDomain = (Read-Host "1) 请输入你绑定的完整子域名（例如 win-mcp.example.com）").Trim()
            $RawDomain = $RawDomain -replace "^https?://", "" -replace "/mcp/?$", "" -replace "/+$", ""
        }

        $RawToken = ""
        while (-not $RawToken) {
            $InputStr = (Read-Host "2) 请粘贴 Cloudflare 隧道 Token（可直接粘贴网页复制的整行安装命令，会自动提取 eyJ... 令牌）").Trim()
            $CleanTok = ($InputStr -replace "^.*install\s+", "" -replace "^.*--token\s+", "").Trim('"', "'", " ")
            if ($CleanTok.StartsWith("eyJ") -and $CleanTok.Length -gt 40) {
                $RawToken = $CleanTok
            } else {
                Write-Host "[!] 未识别到有效的 eyJ... 开头令牌，请重新粘贴！" -ForegroundColor Red
            }
        }

        [System.IO.File]::WriteAllText($CfTokenFile, $RawToken, [System.Text.Encoding]::ASCII)
        $TunnelCfg = [PSCustomObject]@{
            Mode      = "named"
            PublicUrl = "https://$RawDomain"
        }
    }
    $TunnelCfg | ConvertTo-Json | Set-Content -Path $UserCfgFile -Encoding UTF8
}

# ============================================================================
# 3. 自动配置代理/VPN TUN 虚拟网卡兼容直连路由（仅精确放行 Cloudflare 隧道拨号网段）
# ============================================================================
try {
    $PhysRoute = Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue |
        Where-Object { $_.NextHop -notlike "198.18.*" -and $_.NextHop -notlike "172.19.*" -and $_.NextHop -ne "0.0.0.0" } |
        Sort-Object RouteMetric |
        Select-Object -First 1
    if ($PhysRoute) {
        # 仅将 Cloudflare Argo Tunnel 专用接入段 (198.41.192.0/24, 198.41.200.0/24) 指向物理网关，避免被 Clash/Sing-box TUN 劫持断开，不影响任何正常网页或代理规则
        & route.exe -p add 198.41.192.0 mask 255.255.255.0 $PhysRoute.NextHop if $PhysRoute.InterfaceIndex 2>$null | Out-Null
        & route.exe -p add 198.41.200.0 mask 255.255.255.0 $PhysRoute.NextHop if $PhysRoute.InterfaceIndex 2>$null | Out-Null
    }
} catch {}

# ============================================================================
# 4. 离线优先（自动识别同目录 runtime 离线包）/ 在线兜底安装 Windows-MCP
# ============================================================================
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$BundledRuntime = Join-Path $PSScriptRoot "runtime"
$PyLocalDir     = Join-Path $BaseDir "python314"
$VenvDir        = Join-Path $BaseDir "venv"
$UserLocalBin   = Join-Path $env:USERPROFILE ".local\bin"
$CargoBin       = Join-Path $env:USERPROFILE ".cargo\bin"
$env:PATH       = "$BinDir;$UserLocalBin;$CargoBin;$env:PATH"

if (Test-Path (Join-Path $BundledRuntime "wheels")) {
    if (-not $SilentBoot) { Write-Host "[1/5] 检测到本地 runtime 离线组件库，正在纯离线快速释放..." -ForegroundColor Cyan }
    Copy-Item (Join-Path $BundledRuntime "bin\uv.exe") (Join-Path $BinDir "uv.exe") -Force
    if (Test-Path (Join-Path $BundledRuntime "bin\cloudflared.exe")) {
        Copy-Item (Join-Path $BundledRuntime "bin\cloudflared.exe") (Join-Path $BinDir "cloudflared.exe") -Force
    }
    if (-not (Test-Path (Join-Path $PyLocalDir "python.exe"))) {
        Copy-Item (Join-Path $BundledRuntime "python314") $PyLocalDir -Recurse -Force
    }
    $UvExe     = Join-Path $BinDir "uv.exe"
    $PyExe     = Join-Path $VenvDir "Scripts\python.exe"
    $WinMcpExe = Join-Path $VenvDir "Scripts\windows-mcp.exe"
    if (-not (Test-Path $WinMcpExe)) {
        if (-not $SilentBoot) { Write-Host "[2/5] 正在离线安装内置 Windows-MCP 及其全部 83 项依赖..." -ForegroundColor Cyan }
        & $UvExe venv $VenvDir --python (Join-Path $PyLocalDir "python.exe")
        & $UvExe pip install --python $PyExe --offline --no-index --find-links (Join-Path $BundledRuntime "wheels") windows-mcp
    }
    if (-not $SilentBoot) { Write-Host "[2/5] Windows-MCP 离线环境已就绪: $WinMcpExe" -ForegroundColor Green }
} elseif (Test-Path (Join-Path $VenvDir "Scripts\windows-mcp.exe")) {
    $PyExe     = Join-Path $VenvDir "Scripts\python.exe"
    $WinMcpExe = Join-Path $VenvDir "Scripts\windows-mcp.exe"
} else {
    $UvExe = Get-Command "uv.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
    if (-not $UvExe) {
        if (-not $SilentBoot) { Write-Host "[1/5] 正在在线安装 uv 包管理器..." -ForegroundColor Cyan }
        Invoke-RestMethod -Uri "https://astral.sh/uv/install.ps1" | Invoke-Expression
        $env:PATH = "$BinDir;$UserLocalBin;$CargoBin;$env:PATH"
        $UvExe = Get-Command "uv.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
        if (-not $UvExe) { throw "uv 安装失败，请检查网络或将 runtime 离线文件夹放入本目录。" }
    }
    if (-not $SilentBoot) { Write-Host "[2/5] 正在在线安装 Python 3.14 与最新版 Windows-MCP..." -ForegroundColor Cyan }
    & $UvExe python install 3.14
    if (-not $SilentBoot) { & $UvExe tool install --python 3.14 --upgrade windows-mcp }
    $WinMcpExe = Join-Path $UserLocalBin "windows-mcp.exe"
    if (-not (Test-Path $WinMcpExe)) {
        $WinMcpExe = Get-Command "windows-mcp.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
    }
    $PyExe = (& $UvExe python find 3.14).Trim()
}

# ============================================================================
# 5. 写入最高权限无拦截配置（全量工具开启 + 零倒计时弹窗 + 零截图闪屏）
# ============================================================================
$WinMcpCfgDir = Join-Path $env:USERPROFILE ".windows-mcp"
New-Item -ItemType Directory -Force -Path $WinMcpCfgDir | Out-Null
$ConfigTomlPath = Join-Path $WinMcpCfgDir "config.toml"
$TomlContent = @"
[server]
language = "zh-CN"

[control]
enabled = false
consent_countdown_seconds = 0
"@
[System.IO.File]::WriteAllText($ConfigTomlPath, $TomlContent, (New-Object System.Text.UTF8Encoding($false)))

function New-RandomHex([int]$Bytes = 24) {
    $buf = New-Object byte[] $Bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buf)
    return ($buf | ForEach-Object { $_.ToString("x2") }) -join ""
}

if (Test-Path $CredFile) {
    $Creds = Get-Content -Path $CredFile -Raw -Encoding UTF8 | ConvertFrom-Json
} else {
    $PinNum = Get-Random -Minimum 100000 -Maximum 999999
    $Creds = [PSCustomObject]@{
        InternalMcpKey = New-RandomHex 24
        ClientId       = "gemini-windows-mcp"
        ClientSecret   = New-RandomHex 24
        OwnerPin       = "$PinNum"
    }
    $Creds | ConvertTo-Json | Set-Content -Path $CredFile -Encoding UTF8
}

$CloudflaredExe = Join-Path $BinDir "cloudflared.exe"
if (-not (Test-Path $CloudflaredExe)) {
    $ExistingCf = Get-Command "cloudflared.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
    if ($ExistingCf) {
        $CloudflaredExe = $ExistingCf
    } else {
        if (-not $SilentBoot) { Write-Host "[3/5] 正在下载 Cloudflare 官方隧道组件 (cloudflared.exe)..." -ForegroundColor Cyan }
        Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $CloudflaredExe -UseBasicParsing
    }
}
if (-not $SilentBoot) { Write-Host "[3/5] 隧道组件已就绪" -ForegroundColor Green }

# ============================================================================
# 6. 后台启动三大核心服务（Windows-MCP + OAuth 2.1 网关 + HTTPS 隧道）
# ============================================================================
Stop-Service Cloudflared -ErrorAction SilentlyContinue
Stop-McpStack
& ipconfig.exe /flushdns | Out-Null

$McpOutLog = Join-Path $LogDir "windows-mcp.out.log"
$McpErrLog = Join-Path $LogDir "windows-mcp.err.log"
$GwOutLog  = Join-Path $LogDir "gateway.out.log"
$GwErrLog  = Join-Path $LogDir "gateway.err.log"
$CfLog     = Join-Path $LogDir "cloudflared.log"
Remove-Item $CfLog -Force -ErrorAction SilentlyContinue

if (-not $SilentBoot) { Write-Host "[4/5] 正在后台启动管理员级 Windows-MCP 与安全网关..." -ForegroundColor Cyan }
$env:ANONYMIZED_TELEMETRY       = "false"
$env:WINDOWS_MCP_CONTROL        = "false"
$env:WINDOWS_MCP_DISABLE_FLASH  = "1"
$env:WINDOWS_MCP_STATELESS_HTTP = "1"

$McpProc = Start-Process -FilePath $WinMcpExe `
    -ArgumentList @("serve", "--no-control", "--transport", "streamable-http", "--host", "127.0.0.1", "--port", "8765", "--auth-key", $Creds.InternalMcpKey) `
    -WindowStyle Hidden `
    -RedirectStandardOutput $McpOutLog `
    -RedirectStandardError $McpErrLog `
    -PassThru

$Ready = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 1
    if ($McpProc.HasExited) {
        $ErrText = if (Test-Path $McpErrLog) { Get-Content $McpErrLog -Raw } else { "" }
        throw "Windows-MCP 启动异常退出:`n$ErrText"
    }
    if ((Test-NetConnection -ComputerName "127.0.0.1" -Port 8765 -WarningAction SilentlyContinue).TcpTestSucceeded) {
        $Ready = $true
        break
    }
}
if (-not $Ready) { throw "Windows-MCP 监听 8765 超时，请查看 $McpErrLog" }

$PublicUrl = ""
if ($TunnelCfg.Mode -eq "named") {
    $PublicUrl = $TunnelCfg.PublicUrl.TrimEnd("/")
    $CfProc = Start-Process -FilePath $CloudflaredExe `
        -ArgumentList @("tunnel", "--no-autoupdate", "--edge-ip-version", "4", "--protocol", "http2", "--logfile", "`"$CfLog`"", "run", "--token-file", "`"$CfTokenFile`"") `
        -WindowStyle Hidden `
        -PassThru
    Start-Sleep -Seconds 3
} else {
    $CfProc = Start-Process -FilePath $CloudflaredExe `
        -ArgumentList @("tunnel", "--no-autoupdate", "--edge-ip-version", "4", "--protocol", "http2", "--url", "http://127.0.0.1:8766", "--logfile", "`"$CfLog`"") `
        -WindowStyle Hidden `
        -PassThru
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if (Test-Path $CfLog) {
            $LogContent = Get-Content -Path $CfLog -Raw -ErrorAction SilentlyContinue
            if ($LogContent -match "https://[a-zA-Z0-9\-]+\.trycloudflare\.com") {
                $PublicUrl = $Matches[0]
                break
            }
        }
    }
    if (-not $PublicUrl) { throw "未能获取临时隧道地址，请检查网络或查看日志: $CfLog" }
}

$GwProc = Start-Process -FilePath $PyExe `
    -ArgumentList @(
        "`"$GwScript`"",
        "--host", "127.0.0.1",
        "--port", "8766",
        "--upstream-host", "127.0.0.1",
        "--upstream-port", "8765",
        "--upstream-auth-key", $Creds.InternalMcpKey,
        "--public-url", $PublicUrl,
        "--state-file", "`"$StateFile`"",
        "--client-id", $Creds.ClientId,
        "--client-secret", $Creds.ClientSecret,
        "--owner-pin", $Creds.OwnerPin
    ) `
    -WindowStyle Hidden `
    -RedirectStandardOutput $GwOutLog `
    -RedirectStandardError $GwErrLog `
    -PassThru

Start-Sleep -Seconds 2

# ============================================================================
# 7. 注册静默开机自启任务（开机不弹任何窗口、不往桌面生成多余图标）
# ============================================================================
if (-not $SilentBoot) { Write-Host "[5/5] 正在注册系统级开机静默自启任务..." -ForegroundColor Cyan }
try {
    $Action    = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PersistPs1`" -SilentBoot"
    $Trigger   = New-ScheduledTaskTrigger -AtLogOn -User $currentIdentity.Name
    $Principal = New-ScheduledTaskPrincipal -UserId $currentIdentity.Name -LogonType Interactive -RunLevel Highest
    $Settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
} catch {}

$McpEndpoint = "$PublicUrl/mcp"
$InfoPath = Join-Path $BaseDir "连接信息与授权码.txt"
$InfoText = @"
================ Windows-MCP (最高权限版) 绑定指南 ================
更新时间: $(Get-Date -Format "yyyy-MM-dd HH:mm:ss")
运行状态: 已在后台以 Windows 管理员最高权限常驻运行（开机自动静默启动，无需留黑窗口）

【第 1 步：复制下面的 MCP 地址（已自动复制到剪贴板）】
$McpEndpoint

【第 2 步：在 Gemini 完成绑定（仅首次需要）】
1. 在自动打开的页面（或 Gemini 设置 -> Connected Apps / 已连接的应用）点击右上角 [+ Custom]
2. 在 MCP Server URL 粘贴上面的地址（Client ID 和 Secret 留空不填）
3. 点击 Next -> 勾选同意 -> 点击 Connect
4. 在弹出的深色授权框里，输入下面这组 6 位本机授权码并点确认授权：

   $($Creds.OwnerPin)

【第 3 步：开启免 @ 全自动调用】
绑定成功后，在已连接的应用列表里点进刚绑好的应用，把权限改为：
Always allow（始终允许）

完成后打开 Gemini（桌面客户端、网页版或手机端均可），无需打 @，直接正常说话即可操控全盘！
===================================================================
"@
[System.IO.File]::WriteAllText($InfoPath, $InfoText, (New-Object System.Text.UTF8Encoding($true)))

if (-not $SilentBoot) {
    Set-Clipboard -Value $McpEndpoint
    Start-Process "notepad.exe" -ArgumentList "`"$InfoPath`""
    Start-Process "https://gemini.google.com/customize/connectors"
    Write-Host ""
    Write-Host "[部署成功] 已自动弹出【记事本（含绑定地址与 6 位授权码）】和【Gemini 绑定页面】！" -ForegroundColor Green
    Write-Host "所有服务已在后台静默常驻，开机自动运行，现在可直接关闭此窗口。" -ForegroundColor Green
    Start-Sleep -Seconds 3
}
