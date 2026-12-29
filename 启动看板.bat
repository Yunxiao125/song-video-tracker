@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title 歌曲与视频制作追踪看板

set "PY="

REM 1. 检查项目内置便携版/虚拟环境 Python (3.10+)
if exist "%~dp0python\python.exe" call :try_py310 "%~dp0python\python.exe"
if not defined PY if exist "%~dp0.venv\Scripts\python.exe" call :try_py310 "%~dp0.venv\Scripts\python.exe"

REM 2. 检查当前激活的 Conda 环境
if not defined PY if defined CONDA_PREFIX if exist "%CONDA_PREFIX%\python.exe" call :try_py310 "%CONDA_PREFIX%\python.exe"

REM 3. 检查常见 Conda / Miniconda / Anaconda 环境 (优先 yunxiao 等 3.10+ 环境)
if not defined PY for %%R in ("D:\miniconda3" "D:\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined PY if exist "%%~R\envs\yunxiao\python.exe" call :try_py310 "%%~R\envs\yunxiao\python.exe"
  if not defined PY if exist "%%~R\envs" (
    for /d %%E in ("%%~R\envs\*") do (
      if not defined PY if exist "%%~E\python.exe" call :try_py310 "%%~E\python.exe"
    )
  )
)

REM 4. 检查 Python Launcher (py) 与系统 PATH (跳过 WindowsApps 商店占位符)
if not defined PY (
  for %%V in (-3.12 -3.11 -3.10 -3) do (
    if not defined PY (
      for /f "delims=" %%i in ('py %%V -c "import sys; print(sys.executable)" 2^>nul') do (
        if not defined PY call :try_py310 "%%i"
      )
    )
  )
)

if not defined PY (
  for /f "delims=" %%i in ('where python 2^>nul') do (
    if not defined PY (
      echo "%%i" | findstr /I "WindowsApps" >nul
      if errorlevel 1 call :try_py310 "%%i"
    )
  )
)

REM 5. 兜底回退任意可用 Python (非 WindowsApps)
if not defined PY (
  for /f "delims=" %%i in ('where python 2^>nul') do (
    if not defined PY (
      echo "%%i" | findstr /I "WindowsApps" >nul
      if errorlevel 1 if exist "%%i" set "PY=%%i"
    )
  )
)

if not defined PY goto :no_python

echo 使用解释器: %PY%
echo 项目目录: %~dp0
echo 正在启动本地追踪看板服务...
echo.
"%PY%" "%~dp0tracker\server.py" %*
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" goto :eof

echo.
echo [错误] 服务异常退出（退出码 %RC%），请查看上方报错信息。
pause
exit /b %RC%

:try_py310
if not exist "%~1" goto :eof
"%~1" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 goto :eof
set "PY=%~1"
goto :eof

:no_python
echo.
echo [错误] 未找到可用的 Python（建议安装 Python 3.10+ 或 Miniconda）。
echo 你也可以将便携版 python 目录放到本文件夹下：%~dp0python\python.exe
pause
exit /b 1
