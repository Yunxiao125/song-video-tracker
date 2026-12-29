# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
TRACKER_DIR = os.path.join(ROOT, "tracker")
KUGOU_DIR = os.path.join(TRACKER_DIR, "kugou2mp3")
KUGOU_ASSETS_DIR = os.path.join(KUGOU_DIR, "assets")
ICON_PATH = os.path.join(SPECPATH, "app.ico")

tracker_tree = [
    entry
    for entry in Tree(
        TRACKER_DIR,
        prefix="tracker",
        excludes=[
            "__pycache__",
            "*.pyc",
            "data.js",
            "tracker_state.json",
            "prompt_builder_state.json",
            "tracker_config.json",
            ".thumb_cache",
            ".kugou_stage",
            "kugou_logs",
            "kugou_output",
            "ffmpeg*.exe",
        ],
    )
    if "kugou2mp3\\assets\\" not in entry[0].lower()
    and "kugou2mp3/assets/" not in entry[0].lower()
    and "ffmpeg" not in os.path.basename(entry[0]).lower()
]

def _drop_imageio_ffmpeg(toc):
    return [
        entry
        for entry in toc
        if not (
            "imageio_ffmpeg" in entry[0].lower()
            and "ffmpeg" in os.path.basename(entry[0]).lower()
        )
    ]

assets_datas = []
if os.path.isdir(KUGOU_ASSETS_DIR):
    assets_datas.append((KUGOU_ASSETS_DIR, "assets"))

webview_hidden = []
try:
    webview_hidden = collect_submodules("webview")
except Exception:
    webview_hidden = []

a1 = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[TRACKER_DIR, SPECPATH],
    binaries=[],
    datas=assets_datas,
    hiddenimports=[
        "server",
        "scan_and_build",
        "kugou_service",
        "app_paths",
        "mutagen",
        "mutagen.id3",
        "mutagen.flac",
        "mutagen.mp4",
        "webview",
    ] + webview_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pandas", "scipy", "IPython"],
    noarchive=False,
)

pyz1 = PYZ(a1.pure)

exe1 = EXE(
    pyz1,
    a1.scripts,
    [],
    exclude_binaries=True,
    name="SongVideoTracker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON_PATH if os.path.isfile(ICON_PATH) else None,
)

kugou_hidden = [
    "numpy",
    "mutagen",
    "mutagen.id3",
    "mutagen.flac",
    "mutagen.mp4",
    "src",
    "src.Infrastructure",
    "src.Infrastructure.kugou_decoder",
    "src.Infrastructure.native_backend",
    "src.Infrastructure.runtime_paths",
    "src.Infrastructure.transcoder",
]

a2 = Analysis(
    [os.path.join(KUGOU_DIR, "convert.py")],
    pathex=[KUGOU_DIR],
    binaries=[],
    datas=[],
    hiddenimports=kugou_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pandas", "scipy", "IPython"],
    noarchive=False,
)

pyz2 = PYZ(a2.pure)

exe2 = EXE(
    pyz2,
    a2.scripts,
    [],
    exclude_binaries=True,
    name="kugou_convert",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=ICON_PATH if os.path.isfile(ICON_PATH) else None,
)

coll = COLLECT(
    exe1,
    _drop_imageio_ffmpeg(a1.binaries),
    _drop_imageio_ffmpeg(a1.datas),
    tracker_tree,
    exe2,
    _drop_imageio_ffmpeg(a2.binaries),
    _drop_imageio_ffmpeg(a2.datas),
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SongVideoTracker",
)
