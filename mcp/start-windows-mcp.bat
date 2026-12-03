@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

REM Usage:
REM   mcp\start-windows-mcp.bat [ROOT_DIR] [MODE] [PORT]
REM Examples:
REM   mcp\start-windows-mcp.bat D:\workspace\my-project tunnel 8765
REM   mcp\start-windows-mcp.bat D:\workspace\my-project local-http 8765

set "SCRIPT_DIR=%~dp0"
set "ROOT_DIR=%~1"
if "%ROOT_DIR%"=="" set "ROOT_DIR=%CD%"

set "MCP_MODE=%~2"
if "%MCP_MODE%"=="" set "MCP_MODE=local-http"

set "MCP_PORT=%~3"
if "%MCP_PORT%"=="" set "MCP_PORT=8765"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%start-windows-mcp.ps1" -Root "%ROOT_DIR%" -Mode "%MCP_MODE%" -Port %MCP_PORT%
exit /b %ERRORLEVEL%
