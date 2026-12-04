@echo off
chcp 65001 >nul
title Windows-MCP - Stop and Uninstall
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows_mcp.ps1" -Uninstall
pause
