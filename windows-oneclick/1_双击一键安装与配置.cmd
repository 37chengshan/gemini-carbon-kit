@echo off
chcp 65001 >nul
title Windows-MCP for Gemini - Universal Installer
if not exist "%~dp0setup_windows_mcp.ps1" (
    echo ================================================================
    echo [!] 请先右键点击压缩包 -> 选择【全部解压缩】，再进入解压后的文件夹双击运行！
    echo ================================================================
    pause
    exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows_mcp.ps1"
if errorlevel 1 (
    echo.
    echo [!] 配置过程中出现错误，请根据上方红色提示检查后重试。
    pause
)
