# -*- coding: utf-8 -*-
"""酷狗音乐解密转 MP3 任务管理服务（供 server.py 的 /api/kugou/* 路由调用）。"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import unquote

import app_paths

BASE = Path(app_paths.RES_DIR)
DATA_BASE = Path(app_paths.DATA_DIR)
PROJECT = BASE / "kugou2mp3"
CONVERT = PROJECT / "convert.py"
CONVERT_EXE = Path(sys.executable).resolve().parent / "kugou_convert.exe"
STAGE = DATA_BASE / ".kugou_stage"
OUTPUT = DATA_BASE / "kugou_output"
LOGS = DATA_BASE / "kugou_logs"

SUPPORTED = {".kgg", ".kgm", ".kgma", ".vpr"}
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

_JOB_LOCK = threading.Lock()
_JOBS: dict[str, "KugouJob"] = {}
_ACTIVE: list[str] = []


class KugouJob:
    def __init__(self, folder: Path, out_dir: Path, bitrate: int, force: bool, label: str):
        self.id = uuid.uuid4().hex[:12]
        self.folder = folder
        self.out_dir = out_dir
        self.bitrate = bitrate
        self.force = force
        self.label = label
        self.lines: list[str] = []
        self.status = "running"
        self.total = 0
        self.index = 0
        self.ok = 0
        self.skip = 0
        self.fail = 0
        self.returncode: int | None = None
        self.error: str | None = None
        self.t0 = time.time()
        self.elapsed = 0.0
        self.proc: subprocess.Popen | None = None
        self.log_path: str | None = None
        self._last_ts = time.time()
        self.lock = threading.Lock()

    def add_line(self, text: str) -> None:
        with self.lock:
            self.lines.append(text)

    def snapshot(self, since: int) -> dict:
        with self.lock:
            return {
                "jid": self.id,
                "status": self.status,
                "lines": self.lines[since:],
                "next": len(self.lines),
                "total": self.total,
                "index": self.index,
                "ok": self.ok,
                "skip": self.skip,
                "fail": self.fail,
                "elapsed": round(self.elapsed or (time.time() - self.t0), 1),
                "outDir": str(self.out_dir),
                "logPath": self.log_path,
                "error": self.error,
            }

    def feed(self, line: str) -> None:
        line = line.rstrip("\r\n")
        stamp = time.strftime("%H:%M:%S")
        now = time.time()
        m = re.match(r"\[(\d+)/(\d+)\]\s*(.*)", line)
        extra = ""
        if m:
            idx = int(m.group(1))
            with self.lock:
                self.index = idx
                self.total = int(m.group(2))
                tail = m.group(3)
                if tail.startswith("OK"):
                    self.ok += 1
                elif tail.startswith("跳过"):
                    self.skip += 1
                elif tail.startswith("失败"):
                    self.fail += 1
                cost = now - self._last_ts
                self._last_ts = now
            extra = f"{stamp}    ⏱ 本首 {cost:.1f}s" + ("（含启动）" if idx == 1 else "")
        m2 = re.match(r"完成[:：]\s*成功\s*(\d+)[,，]\s*跳过\s*(\d+)[,，]\s*失败\s*(\d+)[,，]\s*用时", line)
        if m2:
            with self.lock:
                self.ok, self.skip, self.fail = (int(x) for x in m2.groups())
        self.add_line(f"[{stamp}] {line}")
        if extra:
            self.add_line(extra)


def safe_rel(rel: str) -> str:
    rel = unquote(rel).replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".", "..")]
    parts = [re.sub(r'[:*?"<>|]', "_", p) for p in parts]
    return "/".join(parts) or "unnamed"


def scan_count(folder: Path, limit: int = 200000) -> int:
    n = 0
    for f in folder.rglob("*"):
        if f.is_file() and f.suffix.lower() in SUPPORTED:
            n += 1
            if n >= limit:
                break
    return n


def _is_python_310_plus(exe_path: str) -> bool:
    try:
        res = subprocess.run(
            [exe_path, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
        return res.returncode == 0
    except Exception:
        return False


def _find_convert_python() -> str:
    if sys.version_info >= (3, 10):
        return sys.executable
    candidates: list[Path] = []
    conda_prefix = os.environ.get("CONDA_PREFIX", "").strip()
    if conda_prefix:
        candidates.append(Path(conda_prefix) / "python.exe")
    for root in [
        Path(r"D:\miniconda3\envs"),
        Path.home() / "miniconda3" / "envs",
        Path.home() / "anaconda3" / "envs",
    ]:
        if (root / "yunxiao" / "python.exe").is_file():
            candidates.append(root / "yunxiao" / "python.exe")
        if root.is_dir():
            for child in sorted(root.iterdir()):
                py = child / "python.exe"
                if py.is_file() and py not in candidates:
                    candidates.append(py)
    which_py = shutil.which("python")
    if which_py and "WindowsApps" not in which_py:
        candidates.append(Path(which_py))
    for cand in candidates:
        if cand.is_file() and _is_python_310_plus(str(cand)):
            return str(cand)
    return sys.executable


def get_ping() -> dict:
    if app_paths.FROZEN:
        return {
            "ok": True,
            "python": str(CONVERT_EXE),
            "serverPython": sys.executable,
            "convert": str(CONVERT_EXE),
            "convertExists": CONVERT_EXE.exists(),
            "frozen": True,
            "kggDb": (Path(os.environ.get("APPDATA", "")) / "KuGou8" / "KGMusicV3.db").exists(),
            "output": str(OUTPUT),
            "busy": bool(_ACTIVE),
        }
    return {
        "ok": True,
        "python": _find_convert_python(),
        "serverPython": sys.executable,
        "convert": str(CONVERT),
        "convertExists": CONVERT.exists(),
        "frozen": False,
        "kggDb": (Path(os.environ.get("APPDATA", "")) / "KuGou8" / "KGMusicV3.db").exists(),
        "output": str(OUTPUT),
        "busy": bool(_ACTIVE),
    }


def get_job_snapshot(jid: str, since: int = 0) -> dict | None:
    job = _JOBS.get(jid)
    if not job:
        return None
    return job.snapshot(since)


def save_upload_stream(batch: str, rel: str, rfile, length: int) -> dict:
    STAGE.mkdir(exist_ok=True)
    safe_batch = safe_rel(batch or "adhoc")
    safe_file_rel = safe_rel(rel or "file.bin")
    dest = STAGE / safe_batch / "in" / safe_file_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    remain = max(0, int(length))
    with open(dest, "wb") as fh:
        while remain > 0:
            chunk = rfile.read(min(1 << 20, remain))
            if not chunk:
                break
            fh.write(chunk)
            remain -= len(chunk)
    return {
        "ok": True,
        "saved": str(dest),
        "size": dest.stat().st_size if dest.exists() else 0,
    }


def _run_job_worker(job: KugouJob, on_done=None) -> None:
    LOGS.mkdir(exist_ok=True)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    if app_paths.FROZEN:
        cmd = [
            str(CONVERT_EXE), str(job.folder),
            "--out", str(job.out_dir), "--bitrate", str(job.bitrate),
        ]
        run_cwd = str(DATA_BASE)
    else:
        cmd = [
            _find_convert_python(), "-u", str(CONVERT), str(job.folder),
            "--out", str(job.out_dir), "--bitrate", str(job.bitrate),
        ]
        run_cwd = str(PROJECT)
    if job.force:
        cmd.append("--force")

    job.add_line(f"$ {' '.join(cmd)}")
    try:
        job.proc = subprocess.Popen(
            cmd, cwd=run_cwd,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            bufsize=1, env=env, creationflags=CREATE_NO_WINDOW,
        )
        assert job.proc.stdout is not None
        for line in job.proc.stdout:
            job.feed(line)
        job.returncode = job.proc.wait()
        if job.returncode == 0:
            job.status = "done"
        elif job.returncode == 1:
            job.status = "failed"
        else:
            job.status = "cancelled"
    except Exception as exc:
        job.error = str(exc)
        job.status = "failed"
        job.add_line(f"服务端错误: {exc}")
    finally:
        job.elapsed = time.time() - job.t0
        with _JOB_LOCK:
            if job.id in _ACTIVE:
                _ACTIVE.remove(job.id)
        try:
            safe = re.sub(r'[\\/:*?"<>|\s]+', "_", job.label)[:40] or "task"
            log_file = LOGS / f"{time.strftime('%m%d-%H%M%S')}_{safe}.log"
            log_file.write_text("\n".join(job.lines), encoding="utf-8")
            job.log_path = str(log_file)
        except Exception:
            pass
        if str(job.folder).startswith(str(STAGE)):
            shutil.rmtree(job.folder.parent, ignore_errors=True)
        if on_done:
            try:
                on_done(job)
            except Exception:
                pass


def start_job(body: dict, on_done=None) -> tuple[bool, dict, int]:
    if app_paths.FROZEN:
        if not CONVERT_EXE.exists():
            return False, {"error": f"找不到转换程序: {CONVERT_EXE}"}, 500
    elif not CONVERT.exists():
        return False, {"error": f"找不到转换脚本: {CONVERT}"}, 500
    with _JOB_LOCK:
        if _ACTIVE:
            return False, {"error": "已有任务在运行，请等它结束"}, 409

        mode = body.get("mode") or "upload"
        bitrate = int(body.get("bitrate") or 320)
        force = bool(body.get("force"))
        out_arg = (body.get("out") or "").strip()

        if mode == "upload":
            batch = body.get("batch") or ""
            folder = STAGE / safe_rel(batch) / "in"
            label = (body.get("label") or "拖入文件").strip() or "拖入文件"
            if not folder.is_dir():
                return False, {"error": f"目录不存在: {folder}"}, 400
            default_path_out = None
        else:
            raw = (body.get("path") or "").strip().strip('"')
            if not raw:
                return False, {"error": "路径为空"}, 400
            target = Path(os.path.expandvars(os.path.expanduser(raw)))
            if target.is_file():
                if target.suffix.lower() not in SUPPORTED:
                    return False, {"error": f"不支持的音频格式: {target.suffix}"}, 400
                STAGE.mkdir(exist_ok=True)
                single_batch = f"single_{uuid.uuid4().hex[:8]}"
                folder = STAGE / single_batch / "in"
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, folder / target.name)
                label = target.stem or "单曲转换"
                default_path_out = target.parent
            elif target.is_dir():
                folder = target
                label = folder.name or "指定目录"
                default_path_out = folder
            else:
                return False, {"error": f"目录或文件不存在: {target}"}, 400

        OUTPUT.mkdir(exist_ok=True)
        if out_arg:
            out_dir = Path(os.path.expandvars(os.path.expanduser(out_arg)))
        elif mode == "path" and default_path_out is not None:
            out_dir = default_path_out
        elif label != "拖入文件":
            out_dir = OUTPUT / label
        else:
            out_dir = OUTPUT
        out_dir.mkdir(parents=True, exist_ok=True)

        job = KugouJob(folder, out_dir, bitrate, force, label)
        job.total = scan_count(folder)
        _JOBS[job.id] = job
        _ACTIVE.append(job.id)

    threading.Thread(target=_run_job_worker, args=(job, on_done), daemon=True).start()
    return True, {"jid": job.id, "total": job.total, "outDir": str(out_dir), "folder": str(folder)}, 200


def cancel_job(jid: str) -> tuple[bool, dict, int]:
    job = _JOBS.get(jid or "")
    if job and job.proc and job.proc.poll() is None:
        job.proc.kill()
        job.add_line("已请求中断…")
        return True, {"ok": True}, 200
    return False, {"ok": False, "error": "没有可中断的任务"}, 400


def validate_path(raw_path: str) -> dict:
    raw = (raw_path or "").strip().strip('"')
    if not raw:
        return {"ok": False, "error": "路径不存在"}
    target = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not target.exists():
        return {"ok": False, "error": "路径不存在"}
    if target.is_file():
        ok = target.suffix.lower() in SUPPORTED
        return {
            "ok": ok,
            "isDir": False,
            "count": 1 if ok else 0,
            "error": "" if ok else "不是支持的加密格式",
        }
    return {"ok": True, "isDir": True, "count": scan_count(target)}


def open_path(raw_path: str) -> tuple[bool, dict, int]:
    raw = (raw_path or "").strip().strip('"')
    if not raw:
        return False, {"error": "路径为空"}, 400
    target = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not target.exists():
        return False, {"error": f"目录不存在: {target}"}, 400
    os.startfile(str(target))
    return True, {"ok": True}, 200
