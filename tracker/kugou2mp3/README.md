# 酷狗音乐批量解密转 MP3 工具

批量解密酷狗音乐加密文件（`.kgg` / `.kgm` / `.kgma` / `.vpr`），并转换为 320kbps MP3。自动递归查找子目录中的加密歌曲（例如 `中文歌\KugouMusic\*.kgg`）。

## 环境要求

- Windows + Python 3.8+
- 依赖库：`numpy`（可选，用于加速解密，不装也能跑）
- 酷狗客户端（处理 `.kgg` 时需要，用于读取本地密钥数据库）

## 使用方法

```bash
python convert.py <文件夹路径> [--out 输出目录] [--bitrate 320] [--kgg-db 路径] [--force]
```

### 示例

```bash
# 处理整个文件夹，输出到 <文件夹>/mp3
python convert.py "D:\yx\KugouMusicDownloads\中文歌"

# 指定输出目录
python convert.py "D:\yx\KugouMusicDownloads\中文歌" --out "D:\output"

# 强制覆盖已存在的 mp3
python convert.py "D:\yx\KugouMusicDownloads\中文歌" --force
```

## 参数说明

| 参数 | 说明 |
|------|------|
| `folder` | 要处理的文件夹路径（默认当前目录）|
| `--out` | 输出目录（默认 `<文件夹>/mp3`）|
| `--bitrate` | MP3 码率 kbps（默认 320）|
| `--kgg-db` | KGMusicV3.db 路径（默认自动定位 `APPDATA/KuGou8/KGMusicV3.db`）|
| `--force` | 强制覆盖已存在的 mp3 |

## 支持格式

| 格式 | 说明 |
|------|------|
| `.kgg` | 酷狗 v5 加密，密钥在本地数据库 KGMusicV3.db 中 |
| `.kgm` / `.kgma` | 酷狗 v3 加密，密钥在文件头 + 公钥 kugou_key.xz |
| `.vpr` | 酷狗加密，与 kgm 同源 |

## 目录结构

```
kugou2mp3/
├── convert.py                       # 批量转换入口
├── README.md
├── assets/
│   ├── ffmpeg-win-x86_64-v7.1.exe   # 自带 ffmpeg
│   ├── kugou_key.xz                 # v3 公钥
│   └── kudog_native.dll             # native 加速后端
└── src/
    └── Infrastructure/              # 解密核心（来自 QKKDecrypt）
```

## 注意事项

- `.kgg` 解密依赖酷狗客户端本地数据库 `KGMusicV3.db`，需保证酷狗已安装、登录过并下载过歌曲。
- 解密原理：v5 密钥不随文件走，而是存在酷狗本地加密数据库（SQLCipher）中，用文件头里的 `audio_hash` 反查出 `ekey`，再做 QMC 流解密。
