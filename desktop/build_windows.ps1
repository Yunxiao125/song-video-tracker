param(
    [string]$Version = "1.0.0",
    [switch]$SkipPip
)

$ErrorActionPreference = "Stop"
$DesktopDir = $PSScriptRoot
$RootDir = Split-Path -Parent $DesktopDir
Set-Location $DesktopDir

Write-Host "=== 构建歌曲视频追踪看板 Windows 安装包 (v$Version) ===" -ForegroundColor Cyan

# 定位 Python
$Py = $null
if (Test-Path "D:\miniconda3\envs\yunxiao\python.exe") {
    $Py = "D:\miniconda3\envs\yunxiao\python.exe"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $Py = (Get-Command python).Source
} else {
    throw "未找到 Python 解释器"
}
Write-Host "使用 Python: $Py"

if (-not $SkipPip) {
    & $Py -m pip install --upgrade pip
    & $Py -m pip install -r (Join-Path $DesktopDir "requirements.txt")
}

# 准备 ffmpeg（不进入 git，打包时从 imageio-ffmpeg 提取）
$FfmpegDst = Join-Path $RootDir "tracker\kugou2mp3\assets\ffmpeg-win-x86_64-v7.1.exe"
if (-not (Test-Path $FfmpegDst)) {
    Write-Host "正在从 imageio-ffmpeg 提取 ffmpeg..."
    $FfmpegSrc = & $Py -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
    if (-not $FfmpegSrc -or -not (Test-Path $FfmpegSrc)) {
        throw "无法获取 imageio-ffmpeg 内置 ffmpeg"
    }
    $AssetsDir = Split-Path -Parent $FfmpegDst
    New-Item -ItemType Directory -Force -Path $AssetsDir | Out-Null
    Copy-Item -Path $FfmpegSrc -Destination $FfmpegDst -Force
    Write-Host "已复制 ffmpeg -> $FfmpegDst"
} else {
    Write-Host "ffmpeg 已存在: $FfmpegDst"
}

# 生成图标（如缺失）
$IconPath = Join-Path $DesktopDir "app.ico"
$PwaIcon = Join-Path $RootDir "tracker\icons\icon-192.png"
if (-not (Test-Path $IconPath) -or -not (Test-Path $PwaIcon)) {
    Write-Host "正在生成应用图标..."
    & $Py (Join-Path $DesktopDir "make_icons.py")
}

# 清理旧产物并执行 PyInstaller
$DistDir = Join-Path $DesktopDir "dist\SongVideoTracker"
if (Test-Path $DistDir) {
    Remove-Item -Recurse -Force $DistDir
}
Write-Host "正在运行 PyInstaller..."
& $Py -m PyInstaller --noconfirm (Join-Path $DesktopDir "tracker.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败 (exit=$LASTEXITCODE)"
}

# 查找 Inno Setup 编译器
$Iscc = $null
$IsccCandidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "C:\ProgramData\chocolatey\bin\ISCC.exe"
)
foreach ($c in $IsccCandidates) {
    if ($c -and (Test-Path $c)) {
        $Iscc = $c
        break
    }
}
if (-not $Iscc) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $Iscc = $cmd.Source }
}

if ($Iscc) {
    Write-Host "找到 Inno Setup: $Iscc"
    New-Item -ItemType Directory -Force -Path (Join-Path $DesktopDir "dist\installer") | Out-Null
    & $Iscc "/DMyAppVersion=$Version" (Join-Path $DesktopDir "installer.iss")
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup 编译失败 (exit=$LASTEXITCODE)"
    }
    Write-Host "安装包已生成: $(Join-Path $DesktopDir "dist\installer")" -ForegroundColor Green
} else {
    Write-Host "未检测到 Inno Setup (ISCC.exe)，已完成 PyInstaller 输出: $DistDir" -ForegroundColor Yellow
}
