@echo off
chcp 65001 >nul
title Windows-MCP - Reconfigure Domain or Token
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows_mcp.ps1" -Reconfigure
pause
