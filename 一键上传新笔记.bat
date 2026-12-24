@echo off
chcp 65001 >nul
setlocal
title HTML 技术笔记 - 一键上传到 GitHub Pages

echo ==================================================
echo   HTML 技术笔记一键上传工具
echo ==================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1" -Push
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if "%EXIT_CODE%"=="0" (
    echo [完成] 操作已结束。
) else (
    echo [失败] 上传过程中出现错误，退出码: %EXIT_CODE%
)
echo.
pause
exit /b %EXIT_CODE%