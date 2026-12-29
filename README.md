# 歌曲视频追踪看板 (Song Video Tracker)

将本地歌曲曲库、视频制作工程进度、成品视频匹配与常用工具（快捷指令手册、MV 提示词工作台、酷狗转 MP3）整合为可安装的 **Windows 桌面软件**、**Android APK** 与 **PWA 网页应用**。

## 主要功能

- **曲库与视频制作追踪**：自动扫描歌曲目录、工程目录与成品视频目录，展示 7 步制作进度与完成度。
- **在线试听与预览**：支持 Range 断点拖动试听音频、视频封面缩略图预览与文件快速定位。
- **内置工具箱**：
  - 快捷指令手册
  - MV 提示词工作台（状态持久化）
  - 酷狗加密音频批量解密转 MP3（支持 `.kgg` / `.kgm` / `.kgma` / `.vpr`）
- **局域网手机访问**：电脑端开启后生成带访问令牌（`?token=...`）的局域网地址，手机可通过 APK 或浏览器访问并试听。
- **独立数据目录与旧数据导入**：个人曲库数据、勾选状态、备注与配置保存在用户数据目录，不随源码或安装包分发。

## 下载与安装

前往本仓库的 [Releases 页面](https://github.com/Yunxiao125/song-video-tracker/releases) 下载对应版本产物：

| 文件 | 说明 |
| --- | --- |
| `SongVideoTracker-Setup-<version>.exe` | Windows 安装包（推荐，含桌面/开始菜单快捷方式） |
| `SongVideoTracker-portable-<version>.zip` | Windows 免安装便携版 |
| `SongVideoTracker-<version>.apk` | Android 手机端外壳（连接局域网内电脑上的服务） |

## 手机端使用步骤

1. 确保手机和电脑连接在 **同一个 Wi-Fi / 局域网**。
2. 启动电脑端「歌曲视频追踪看板」。
3. 点击左侧「设置」→ 勾选「允许同一局域网的手机通过令牌访问」→ 点击「保存并立即扫描」→ **重启电脑端软件**。
4. 在设置中复制生成的完整访问地址（形如 `http://192.168.x.x:8765/?token=xxxx`）。
5. 打开手机端 App（或手机浏览器），粘贴该地址并点击「测试并连接」。
6. 若连接后需要更换地址，在看板首页按手机返回键即可弹出「修改服务器地址」。

> **提示**：首次开启局域网访问时，如果 Windows 防火墙弹出提示，请允许该程序访问「专用网络」。若无法连接，请确认防火墙放行 `8765` 端口。

## 数据目录与导入旧数据

- **打包版 Windows 软件**：数据默认保存在 `%LOCALAPPDATA%\SongVideoTracker\`（包括 `data.js`、`tracker_state.json`、`prompt_builder_state.json`、`tracker_config.json`、缩略图缓存及日志）。
- **源码运行**：默认保存在 `tracker\` 目录；也可设置环境变量 `TRACKER_DATA_DIR` 指定其他位置。
- **一键导入旧数据**：在电脑端「设置」→「手机访问 / 导入旧数据」中填入旧项目目录（默认 `D:\yx\bilibi_video\a_song_video_tracker`），点击「导入旧数据」即可复制历史状态并重新扫描。

## 从源码运行

需要 Python 3.10+：

```powershell
# 方式 1：双击启动脚本
.\启动看板.bat

# 方式 2：命令行启动（可选 --lan 开启局域网，--port 指定端口）
python tracker\server.py --no-browser --lan --port 8765
```

## 本地构建

### Windows 桌面端（PyInstaller + 可选 Inno Setup）

```powershell
pwsh -File desktop/build_windows.ps1 -Version 1.0.0
```

脚本会自动安装依赖、从 `imageio-ffmpeg` 提取 `ffmpeg` 到构建目录（不会提交到 git）、生成 `desktop/dist/SongVideoTracker/`；如果本机已安装 Inno Setup 6，还会编译安装包到 `desktop/dist/installer/`。

### Android APK

推送 `v*` 标签到 GitHub 会由 `.github/workflows/build.yml` 自动构建 Windows 安装包、便携版 zip 与 Android APK 并发布到 Release；也可在本地使用 JDK 17 + Android SDK + Gradle 8.7 执行：

```bash
gradle -p mobile/android assembleRelease
```

## 目录结构

```text
song-video-tracker/
├── tracker/                  # 本地 HTTP 服务、扫描器、前端页面、PWA 与工具模块
├── desktop/                  # pywebview 启动器、PyInstaller spec、Inno Setup 脚本与构建脚本
├── mobile/android/           # Android 原生 WebView 外壳工程
├── .github/workflows/        # GitHub Actions 自动构建与发布工作流
└── 启动看板.bat               # 源码模式快速启动脚本
```
