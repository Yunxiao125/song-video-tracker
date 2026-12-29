# -*- coding: utf-8 -*-
"""酷狗音乐批量解密转 MP3。

用法:
    python convert.py <文件夹路径> [--out 输出目录] [--bitrate 320] [--kgg-db 路径] [--force]

说明:
    - 自动处理文件夹内的 .kgg / .kgm / .kgma / .vpr 加密歌曲
    - .kgg(v5) 需要酷狗客户端本地数据库 KGMusicV3.db(默认自动定位)
    - 输出 MP3 到 --out(默认与原输入文件所在文件夹相同)
    - 已存在的 mp3 默认跳过, 加 --force 强制覆盖
"""
import os, sys, argparse, pathlib, subprocess, tempfile, time, shutil

BASE = pathlib.Path(sys._MEIPASS) if (getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")) else pathlib.Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from src.Infrastructure.kugou_decoder import decode_file

SUPPORTED = {".kgg", ".kgm", ".kgma", ".vpr"}


def find_ffmpeg() -> str:
    local = BASE / "assets" / "ffmpeg-win-x86_64-v7.1.exe"
    if local.exists():
        return str(local)
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise SystemExit("错误: 未找到 ffmpeg, 请将 ffmpeg.exe 放到 assets/ 目录或加入系统 PATH")


def default_kgg_db() -> pathlib.Path:
    return pathlib.Path(os.environ.get("APPDATA", "")) / "KuGou8" / "KGMusicV3.db"


def main() -> int:
    ap = argparse.ArgumentParser(description="酷狗音乐批量解密转 MP3")
    ap.add_argument("folder", nargs="?", default=".", help="要处理的文件夹(默认当前目录)")
    ap.add_argument("--out", default=None, help="输出目录(默认与原输入文件所在文件夹相同)")
    ap.add_argument("--bitrate", default=320, help="MP3 码率 kbps(默认 320)")
    ap.add_argument("--kgg-db", default=None, help="KGMusicV3.db 路径(默认自动定位)")
    ap.add_argument("--force", action="store_true", help="强制覆盖已存在的 mp3")
    args = ap.parse_args()

    folder = pathlib.Path(args.folder).resolve()
    if not folder.is_dir():
        raise SystemExit(f"错误: 文件夹不存在 {folder}")

    out_dir = pathlib.Path(args.out).resolve() if args.out else folder
    same_as_input_dir = (out_dir == folder)
    out_dir.mkdir(parents=True, exist_ok=True)

    kgg_db = pathlib.Path(args.kgg_db) if args.kgg_db else default_kgg_db()

    files = sorted([f for f in folder.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED])
    if not files:
        print(f"未找到加密歌曲(.kgg/.kgm/.kgma/.vpr): {folder}")
        return 0

    if any(f.suffix.lower() == ".kgg" for f in files) and not kgg_db.exists():
        print(f"警告: 检测到 .kgg(v5) 文件但未找到酷狗数据库 KGMusicV3.db:")
        print(f"       {kgg_db}")
        print(f"       .kgg 解密依赖酷狗客户端(需已登录并下载过歌曲), 请确认酷狗已安装或指定 --kgg-db")

    ffmpeg = find_ffmpeg()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kugou2mp3-"))

    ok, skip, fail = [], [], []
    t0 = time.time()
    try:
        for i, f in enumerate(files, 1):
            out = (f.parent if same_as_input_dir else out_dir) / (f.stem + ".mp3")
            if out.exists() and out.stat().st_size > 0 and not args.force:
                skip.append(f.name)
                print(f"[{i}/{len(files)}] 跳过(已存在) {f.name}", flush=True)
                continue
            try:
                summary = decode_file(f, tmp, kgg_db_path=kgg_db)
                dec = pathlib.Path(summary["output_path"])
                subprocess.run(
                    [ffmpeg, "-y", "-i", str(dec), "-vn", "-ar", "44100",
                     "-b:a", f"{args.bitrate}k", "-c:a", "libmp3lame",
                     "-id3v2_version", "3", str(out)],
                    check=True, capture_output=True,
                )
                ok.append(f.name)
                print(f"[{i}/{len(files)}] OK   {f.name}", flush=True)
            except Exception as e:
                fail.append((f.name, str(e)))
                print(f"[{i}/{len(files)}] 失败 {f.name}: {e}", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    dt = time.time() - t0
    print(f"\n完成: 成功 {len(ok)}, 跳过 {len(skip)}, 失败 {len(fail)}, 用时 {dt:.1f}s")
    if fail:
        print("失败列表:")
        for n, e in fail:
            print(f"  {n}: {e}")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
