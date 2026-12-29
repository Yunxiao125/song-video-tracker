# -*- coding: utf-8 -*-
"""统一管理资源目录、用户数据目录与 ffmpeg 定位（兼容源码运行与 PyInstaller 打包）。"""

import glob
import os
import shutil
import sys

FROZEN = getattr(sys, "frozen", False)
_MEIPASS = getattr(sys, "_MEIPASS", "")

if FROZEN and _MEIPASS:
    RES_DIR = os.path.join(_MEIPASS, "tracker")
else:
    RES_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_data_dir() -> str:
    env = os.environ.get("TRACKER_DATA_DIR", "").strip()
    if env:
        d = os.path.abspath(os.path.expanduser(os.path.expandvars(env)))
    elif FROZEN:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "SongVideoTracker")
    else:
        d = RES_DIR
    os.makedirs(d, exist_ok=True)
    return d


DATA_DIR = _resolve_data_dir()

LEGACY_FILES = [
    "data.js",
    "tracker_state.json",
    "prompt_builder_state.json",
    "tracker_config.json",
]


def find_ffmpeg() -> str:
    """按优先级定位 ffmpeg 可执行文件。"""
    search_dirs = [os.path.join(RES_DIR, "kugou2mp3", "assets")]
    if FROZEN and _MEIPASS:
        search_dirs.append(os.path.join(_MEIPASS, "assets"))
        search_dirs.append(os.path.join(os.path.dirname(sys.executable), "assets"))

    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for pat in ("ffmpeg*.exe", "ffmpeg.exe", "ffmpeg"):
            matches = sorted(glob.glob(os.path.join(d, pat)))
            for m in matches:
                if os.path.isfile(m):
                    return m

    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass

    return shutil.which("ffmpeg") or ""
