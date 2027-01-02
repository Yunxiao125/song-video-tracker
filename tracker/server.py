# -*- coding: utf-8 -*-
"""
本地追踪看板服务：
1. 提供 index.html / data.js 静态访问
2. /api/audio?path=... & /api/media?path=...  支持 Range 断点拖动试听音频、预览成品视频与封面图片
3. /api/reveal          在 Windows 资源管理器中打开并选中目标文件或工程目录
4. /api/open            使用系统默认播放器打开音频或视频
5. /api/state           持久化勾选与备注到 tracker_state.json
6. /api/rescan          加锁并发保护，重载 scan_and_build.scan_all() 刷新曲库、制作进度与视频匹配
7. /api/data            返回最新 JSON 数据供前端热更新（不中断音频/视频播放）
8. /api/auto-scan       后台定时自动扫描开关与扫描周期配置
9. /api/prompt-state    MV 提示词工作台状态持久化（跨浏览器/端口共享）
"""

import argparse
import hashlib
import importlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff2", ".woff2")

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)
import app_paths

BASE_DIR = app_paths.RES_DIR
DATA_DIR = app_paths.DATA_DIR
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import kugou_service
import scan_and_build

DATA_JS = os.path.join(DATA_DIR, "data.js")
STATE_FILE = os.path.join(DATA_DIR, "tracker_state.json")
PROMPT_STATE_FILE = os.path.join(DATA_DIR, "prompt_builder_state.json")
PROMPT_STATE_LOCK = threading.Lock()
THUMB_CACHE_DIR = os.path.join(DATA_DIR, ".thumb_cache")
RESCAN_LOCK = threading.Lock()
DATA_META_LOCK = threading.Lock()
AUTO_SCAN_WAKE = threading.Event()
_THUMB_SEMAPHORE = threading.Semaphore(4)
_THUMB_LOCKS_GUARD = threading.Lock()
_THUMB_KEY_LOCKS = {}
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

AUTO_SCAN_ENABLED = True
AUTO_SCAN_INTERVAL = 30
LAST_SCAN_AT = ""
LAST_CHANGE_AT = ""
LAST_SCAN_ERROR = ""
_CACHED_STAT_KEY = None
_CACHED_DATA_META = {"dataVersion": "", "generatedAt": "", "contentHash": ""}
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8765
SERVER_LAN_ACTIVE = False


def _find_ffmpeg_exe() -> str:
    return app_paths.find_ffmpeg()


def is_local_client(client_ip: str) -> bool:
    ip = (client_ip or "").strip().lower()
    return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost")


def get_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        _, _, addrs = socket.gethostbyname_ex(socket.gethostname())
        for addr in addrs:
            if not addr or addr.startswith("127.") or addr.startswith("169.254."):
                continue
            if ":" in addr:
                continue
            if addr not in ips:
                ips.append(addr)
    except Exception:
        pass
    return ips


def ensure_lan_token() -> str:
    cfg = scan_and_build.get_lan_config()
    tok = cfg.get("lanToken") or ""
    if not tok:
        tok = secrets.token_urlsafe(8)
        scan_and_build.save_lan_config(lan_token=tok)
    return tok


def build_lan_info(include_secret: bool = False) -> dict:
    cfg = scan_and_build.get_lan_config()
    enabled = bool(cfg.get("lanEnabled", False))
    info = {
        "enabled": enabled,
        "active": SERVER_LAN_ACTIVE,
        "host": SERVER_HOST,
        "port": SERVER_PORT,
    }
    if include_secret:
        token = ensure_lan_token() if (enabled or SERVER_LAN_ACTIVE) else (cfg.get("lanToken") or "")
        info["token"] = token
        if token:
            info["urls"] = [f"http://{ip}:{SERVER_PORT}/?token={token}" for ip in get_lan_ips()]
        else:
            info["urls"] = []
    return info


def _empty_data_skeleton() -> dict:
    roots = scan_and_build.get_roots_config()
    return {
        "generatedAt": "",
        "recentDays": 7,
        "musicRoot": roots.get("musicRoot", ""),
        "videoBuildRoot": roots.get("videoBuildRoot", ""),
        "workspaceRoot": roots.get("workspaceRoot", ""),
        "biliProjRoot": roots.get("biliProjRoot", ""),
        "extraVideoRoots": roots.get("extraVideoRoots", []),
        "smartCategoryOrder": [
            "华语流行 · 经典抒情",
            "华语乐队 · 独立民谣",
            "国风古韵 · 中文二次元",
            "日语歌曲 · 动漫原声",
            "英文流行 · 民谣 / 励志",
            "欧美电音 · 游戏 / 燃曲",
            "纯音乐 · 钢琴 / 治愈轻音乐",
            "纯音乐 · 配乐 / 电音 / 氛围",
        ],
        "folderCategoryOrder": ["中文歌", "英文positive歌", "日语歌", "纯音乐", "done_Msmv", "new_kgm"],
        "videoCategoryOrder": [],
        "videoBatchOrder": [],
        "songs": [],
        "allVideos": [],
        "unmatchedVideos": [],
    }


def get_video_thumb_file(video_path: str) -> str:
    """Extract & disk-cache second-2 frame from video as JPEG; falls back to 0s for <2s videos."""
    try:
        st = os.stat(video_path)
    except OSError:
        return ""
    norm = os.path.normcase(os.path.abspath(video_path))
    cache_key = hashlib.sha1(f"{norm}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")).hexdigest()[:20]
    os.makedirs(THUMB_CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(THUMB_CACHE_DIR, f"{cache_key}_2s.jpg")
    if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path

    ffmpeg = _find_ffmpeg_exe()
    if not ffmpeg:
        return ""

    with _THUMB_LOCKS_GUARD:
        lock = _THUMB_KEY_LOCKS.setdefault(cache_key, threading.Lock())

    with lock:
        if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0:
            return cache_path
        tmp_path = os.path.join(THUMB_CACHE_DIR, f"{cache_key}_{threading.get_ident()}.tmp.jpg")
        with _THUMB_SEMAPHORE:
            for seek_sec in ("2", "0"):
                try:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
                    res = subprocess.run(
                        [
                            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                            "-ss", seek_sec, "-i", video_path,
                            "-frames:v", "1", "-vf", "scale='min(480,iw)':-2",
                            "-q:v", "4", tmp_path,
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=15,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    if res.returncode == 0 and os.path.isfile(tmp_path) and os.path.getsize(tmp_path) > 0:
                        os.replace(tmp_path, cache_path)
                        return cache_path
                except Exception:
                    pass
                finally:
                    if os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
    return ""


def get_allowed_roots():
    roots_cfg = scan_and_build.get_roots_config()
    candidates = [
        BASE_DIR,
        str(kugou_service.OUTPUT),
        str(kugou_service.STAGE),
        roots_cfg.get("musicRoot", ""),
        roots_cfg.get("videoBuildRoot", ""),
        roots_cfg.get("workspaceRoot", ""),
        roots_cfg.get("biliProjRoot", ""),
        *(roots_cfg.get("extraVideoRoots") or []),
    ]
    out = []
    for p in candidates:
        if p and os.path.abspath(p) not in out:
            out.append(os.path.abspath(p))
    return out


def _recycle_or_delete_file(file_path: str) -> tuple[bool, bool, str]:
    """Delete a file by moving to Windows Recycle Bin when available, else os.remove."""
    norm = os.path.normpath(os.path.abspath(file_path))
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND),
                    ("wFunc", ctypes.c_uint),
                    ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort),
                    ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR),
                ]

            op = SHFILEOPSTRUCTW()
            op.hwnd = None
            op.wFunc = 3  # FO_DELETE
            op.pFrom = norm + "\0\0"
            op.pTo = None
            op.fFlags = 0x0040 | 0x0010 | 0x0400 | 0x0004  # ALLOWUNDO | NOCONFIRMATION | NOERRORUI | SILENT
            rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            if rc == 0 and not op.fAnyOperationsAborted and not os.path.exists(norm):
                return True, True, ""
            return False, False, f"无法移至回收站（文件可能正被占用，错误码 {rc}）"
        except Exception as e:
            return False, False, str(e)
    try:
        os.remove(norm)
        return True, False, ""
    except OSError as e:
        return False, False, str(e)


def is_allowed_path(target_path: str) -> bool:
    if not target_path:
        return False
    abs_target = os.path.normcase(os.path.abspath(target_path))
    for root in get_allowed_roots():
        abs_root = os.path.normcase(os.path.abspath(root))
        try:
            if os.path.commonpath([abs_target, abs_root]) == abs_root:
                return True
        except ValueError:
            continue
    return False


def _clamp_interval(val) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        return 30
    return max(10, min(3600, num))


def _update_auto_scan_from_dict(cfg: dict):
    global AUTO_SCAN_ENABLED, AUTO_SCAN_INTERVAL
    if not isinstance(cfg, dict):
        return
    changed = False
    if "autoScanEnabled" in cfg:
        new_en = bool(cfg["autoScanEnabled"])
        if new_en != AUTO_SCAN_ENABLED:
            AUTO_SCAN_ENABLED = new_en
            changed = True
    if "autoScanInterval" in cfg:
        new_iv = _clamp_interval(cfg["autoScanInterval"])
        if new_iv != AUTO_SCAN_INTERVAL:
            AUTO_SCAN_INTERVAL = new_iv
            changed = True
    if changed:
        AUTO_SCAN_WAKE.set()


def load_auto_scan_config():
    if not os.path.isfile(STATE_FILE):
        return
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
        _update_auto_scan_from_dict(st)
    except Exception:
        pass


def read_data_js_payload() -> dict:
    if not os.path.isfile(DATA_JS):
        return {}
    with open(DATA_JS, "r", encoding="utf-8") as f:
        txt = f.read().strip()
    if "=" not in txt:
        return {}
    raw_json = txt[txt.index("=") + 1:].strip().rstrip(";").strip()
    return json.loads(raw_json)


def get_current_data_meta() -> dict:
    global _CACHED_STAT_KEY, _CACHED_DATA_META
    if not os.path.isfile(DATA_JS):
        return {"dataVersion": "", "generatedAt": "", "contentHash": ""}
    try:
        st = os.stat(DATA_JS)
        stat_key = (st.st_mtime_ns, st.st_size)
    except OSError:
        return _CACHED_DATA_META
    with DATA_META_LOCK:
        if stat_key == _CACHED_STAT_KEY:
            return dict(_CACHED_DATA_META)
        try:
            payload = read_data_js_payload()
            gen_at = str(payload.get("generatedAt", ""))
            chash = str(payload.get("contentHash", ""))
            ver = f"{chash}:{gen_at}" if chash else f"mtime:{st.st_mtime_ns}"
            _CACHED_DATA_META = {
                "dataVersion": ver,
                "generatedAt": gen_at,
                "contentHash": chash,
            }
            _CACHED_STAT_KEY = stat_key
        except Exception:
            pass
        return dict(_CACHED_DATA_META)


def get_auto_scan_status() -> dict:
    return {
        "enabled": AUTO_SCAN_ENABLED,
        "intervalSec": AUTO_SCAN_INTERVAL,
        "scanning": RESCAN_LOCK.locked(),
        "lastScanAt": LAST_SCAN_AT,
        "lastChangeAt": LAST_CHANGE_AT,
        "lastError": LAST_SCAN_ERROR,
    }


def run_scan(force_write: bool = True, quiet: bool = False, wait_timeout: float = 0.0):
    global LAST_SCAN_AT, LAST_CHANGE_AT, LAST_SCAN_ERROR
    if wait_timeout and wait_timeout > 0:
        acquired = RESCAN_LOCK.acquire(timeout=wait_timeout)
    else:
        acquired = RESCAN_LOCK.acquire(blocking=False)
    if not acquired:
        return False, {"ok": False, "error": "扫描进行中"}, HTTPStatus.CONFLICT
    try:
        if BASE_DIR not in sys.path:
            sys.path.insert(0, BASE_DIR)
        if "scan_and_build" in sys.modules:
            scan_and_build = importlib.reload(sys.modules["scan_and_build"])
        else:
            import scan_and_build
        generated_at = scan_and_build.scan_all(force_write=force_write, quiet=quiet)
        info = getattr(scan_and_build, "LAST_SCAN_INFO", {}) or {}
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        LAST_SCAN_AT = info.get("lastCheckedAt") or now_str
        LAST_SCAN_ERROR = ""
        if info.get("changed"):
            LAST_CHANGE_AT = LAST_SCAN_AT
        meta = get_current_data_meta()
        status_info = get_auto_scan_status()
        status_info["scanning"] = False
        return True, {
            "ok": True,
            "generatedAt": generated_at or meta.get("generatedAt", ""),
            "dataVersion": meta.get("dataVersion", ""),
            "contentHash": info.get("contentHash", meta.get("contentHash", "")),
            "changed": bool(info.get("changed", False)),
            "autoScan": status_info,
        }, HTTPStatus.OK
    except Exception as e:
        LAST_SCAN_ERROR = str(e)
        return False, {"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR
    finally:
        RESCAN_LOCK.release()


def auto_scan_loop():
    # Give server a brief moment to finish binding before initial background check
    if AUTO_SCAN_WAKE.wait(timeout=3):
        AUTO_SCAN_WAKE.clear()
    if AUTO_SCAN_ENABLED:
        ok, res, _ = run_scan(force_write=False, quiet=True)
        if ok and res.get("changed"):
            print(f"[自动扫描] 检测到曲库/工程变更，已更新 data.js ({res.get('generatedAt', '')})")
    while True:
        AUTO_SCAN_WAKE.wait(timeout=AUTO_SCAN_INTERVAL)
        AUTO_SCAN_WAKE.clear()
        if not AUTO_SCAN_ENABLED:
            continue
        ok, res, _ = run_scan(force_write=False, quiet=True)
        if ok and res.get("changed"):
            print(f"[自动扫描] 检测到曲库/工程变更，已更新 data.js ({res.get('generatedAt', '')})")


class TrackerHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self._set_token_cookie = ""
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def _is_local(self) -> bool:
        try:
            return is_local_client(self.client_address[0])
        except Exception:
            return False

    def _check_lan_auth(self, parsed) -> bool:
        if self._is_local():
            return True
        lan_cfg = scan_and_build.get_lan_config()
        expected = lan_cfg.get("lanToken") or ""
        if not expected:
            self._send_auth_error(parsed)
            return False
        qs = urllib.parse.parse_qs(parsed.query)
        q_tok = qs.get("token", [""])[0]
        if q_tok and secrets.compare_digest(q_tok, expected):
            self._set_token_cookie = expected
            return True
        cookie_hdr = self.headers.get("Cookie", "")
        if cookie_hdr:
            try:
                c = SimpleCookie()
                c.load(cookie_hdr)
                m = c.get("tracker_token")
                if m and secrets.compare_digest(m.value, expected):
                    return True
            except Exception:
                pass
        self._send_auth_error(parsed)
        return False

    def _send_auth_error(self, parsed):
        if parsed.path.startswith("/api/"):
            return self._send_json({"ok": False, "error": "需要有效的访问令牌 (token)"}, HTTPStatus.FORBIDDEN)
        body = (
            "<!DOCTYPE html><html lang='zh-CN'><meta charset='utf-8'>"
            "<body style='font-family:sans-serif;background:#12161a;color:#eee;padding:40px;text-align:center'>"
            "<h2>403 未授权访问</h2>"
            "<p>请使用电脑端“设置 → 手机访问”生成的完整带 <code>?token=...</code> 链接访问。</p>"
            "</body></html>"
        ).encode("utf-8")
        self.send_response(HTTPStatus.FORBIDDEN)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        # Quiet clean log
        pass

    def _send_json(self, obj, status=HTTPStatus.OK, allow_cors=False):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if allow_cors:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if not self._check_lan_auth(parsed):
            return
        if parsed.path == "/api/ping":
            meta = get_current_data_meta()
            return self._send_json({
                "ok": True,
                "mode": "local-server",
                "dataVersion": meta["dataVersion"],
                "generatedAt": meta["generatedAt"],
                "contentHash": meta["contentHash"],
                "autoScan": get_auto_scan_status(),
            }, allow_cors=True)

        if parsed.path == "/api/data":
            try:
                payload = read_data_js_payload()
                if not payload:
                    return self._send_json({"ok": False, "error": "data.js 不存在或为空"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"ok": True, "data": payload})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        if parsed.path == "/api/state":
            if os.path.exists(STATE_FILE):
                try:
                    with open(STATE_FILE, "r", encoding="utf-8") as f:
                        return self._send_json({"ok": True, "state": json.load(f)})
                except Exception as e:
                    return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return self._send_json({"ok": True, "state": None})

        if parsed.path == "/api/prompt-state":
            with PROMPT_STATE_LOCK:
                if not os.path.exists(PROMPT_STATE_FILE):
                    return self._send_json({"ok": True, "data": None})
                try:
                    with open(PROMPT_STATE_FILE, "r", encoding="utf-8") as f:
                        return self._send_json({"ok": True, "data": json.load(f)})
                except Exception as e:
                    return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        if parsed.path in ("/api/audio", "/api/media"):
            qs = urllib.parse.parse_qs(parsed.query)
            file_path = qs.get("path", [""])[0]
            if not is_allowed_path(file_path) or not os.path.isfile(file_path):
                return self._send_json({"ok": False, "error": "文件不存在或不在允许目录内"}, HTTPStatus.NOT_FOUND)
            return self._serve_range_file(file_path)

        if parsed.path == "/api/video-thumb":
            qs = urllib.parse.parse_qs(parsed.query)
            file_path = qs.get("path", [""])[0]
            if not is_allowed_path(file_path) or not os.path.isfile(file_path):
                return self._send_json({"ok": False, "error": "视频不存在或不在允许目录内"}, HTTPStatus.NOT_FOUND)
            thumb_path = get_video_thumb_file(file_path)
            if not thumb_path or not os.path.isfile(thumb_path):
                return self._send_json({"ok": False, "error": "无法生成视频封面"}, HTTPStatus.NOT_FOUND)
            try:
                with open(thumb_path, "rb") as f:
                    data = f.read()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return

        if parsed.path.startswith("/fonts/"):
            rel = urllib.parse.unquote(parsed.path[len("/fonts/"):]).lstrip("/\\")
            proj_root = scan_and_build.get_roots_config().get("biliProjRoot", "")
            font_dirs = [
                os.path.join(BASE_DIR, "fonts"),
                os.path.join(os.path.dirname(BASE_DIR), "fonts"),
            ]
            if proj_root:
                font_dirs.append(os.path.join(proj_root, "fonts"))
            font_dirs.append(r"D:\yx\bilibi_video\fonts")
            for fonts_dir in font_dirs:
                fonts_root = os.path.abspath(fonts_dir)
                target = os.path.abspath(os.path.join(fonts_root, rel))
                try:
                    in_root = os.path.commonpath([os.path.normcase(target), os.path.normcase(fonts_root)]) == os.path.normcase(fonts_root)
                except ValueError:
                    in_root = False
                if in_root and os.path.isfile(target):
                    return self._serve_range_file(target)
            return self._send_json({"ok": False, "error": "字体文件不存在"}, HTTPStatus.NOT_FOUND)

        if parsed.path == "/data.js":
            try:
                if os.path.isfile(DATA_JS) and os.path.getsize(DATA_JS) > 0:
                    with open(DATA_JS, "rb") as f:
                        body = f.read()
                else:
                    body = (
                        "window.SONG_TRACKER_DATA = "
                        + json.dumps(_empty_data_skeleton(), ensure_ascii=False)
                        + ";\n"
                    ).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return

        if parsed.path == "/api/config":
            return self._send_json({
                "ok": True,
                "baseDir": BASE_DIR,
                "dataDir": DATA_DIR,
                "configFile": scan_and_build.CONFIG_FILE,
                "roots": scan_and_build.get_roots_config(),
                "lan": build_lan_info(include_secret=self._is_local()),
            })

        if parsed.path == "/api/kugou/ping":
            return self._send_json(kugou_service.get_ping())

        if parsed.path == "/api/kugou/job":
            qs = urllib.parse.parse_qs(parsed.query)
            jid = qs.get("jid", [""])[0]
            try:
                since = int(qs.get("since", ["0"])[0] or 0)
            except ValueError:
                since = 0
            snap = kugou_service.get_job_snapshot(jid, since)
            if not snap:
                return self._send_json({"error": "任务不存在"}, HTTPStatus.NOT_FOUND)
            return self._send_json(snap)

        if parsed.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def end_headers(self):
        # Prevent stale caching of index.html and data.js after rescan
        if hasattr(self, "path") and not self.path.startswith("/api/") and (self.path.endswith("data.js") or self.path.endswith(".html") or self.path == "/"):
            self.send_header("Cache-Control", "no-store")
        tok = getattr(self, "_set_token_cookie", "")
        if tok:
            self.send_header("Set-Cookie", f"tracker_token={tok}; Path=/; Max-Age=31536000; SameSite=Lax")
            self._set_token_cookie = ""
        super().end_headers()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if not self._check_lan_auth(parsed):
            return

        # Binary upload must stream raw bytes before _read_json_body consumes rfile
        if parsed.path == "/api/kugou/upload":
            qs = urllib.parse.parse_qs(parsed.query)
            batch = qs.get("batch", ["adhoc"])[0]
            rel = qs.get("rel", ["file.bin"])[0]
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            res = kugou_service.save_upload_stream(batch, rel, self.rfile, length)
            return self._send_json(res)

        try:
            body = self._read_json_body()
        except Exception:
            body = {}

        if parsed.path == "/api/state":
            try:
                with open(STATE_FILE, "w", encoding="utf-8") as f:
                    json.dump(body, f, ensure_ascii=False, indent=2)
                _update_auto_scan_from_dict(body)
                return self._send_json({"ok": True})
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        if parsed.path == "/api/prompt-state":
            if not isinstance(body, dict) or not isinstance(body.get("current"), dict):
                return self._send_json({"ok": False, "error": "Invalid prompt state payload"}, HTTPStatus.BAD_REQUEST)
            tmp_file = PROMPT_STATE_FILE + ".tmp"
            with PROMPT_STATE_LOCK:
                try:
                    with open(tmp_file, "w", encoding="utf-8") as f:
                        json.dump(body, f, ensure_ascii=False, indent=1)
                    os.replace(tmp_file, PROMPT_STATE_FILE)
                    return self._send_json({"ok": True, "updatedAt": body.get("updatedAt")})
                except Exception as e:
                    if os.path.exists(tmp_file):
                        try:
                            os.remove(tmp_file)
                        except OSError:
                            pass
                    return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        if parsed.path == "/api/auto-scan":
            cfg_patch = {}
            if "enabled" in body:
                cfg_patch["autoScanEnabled"] = bool(body["enabled"])
            if "intervalSec" in body:
                cfg_patch["autoScanInterval"] = _clamp_interval(body["intervalSec"])
            _update_auto_scan_from_dict(cfg_patch)
            try:
                cur_state = {}
                if os.path.isfile(STATE_FILE):
                    with open(STATE_FILE, "r", encoding="utf-8") as f:
                        cur_state = json.load(f) or {}
                cur_state.update(cfg_patch)
                with open(STATE_FILE, "w", encoding="utf-8") as f:
                    json.dump(cur_state, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
            if body.get("triggerNow") and AUTO_SCAN_ENABLED:
                AUTO_SCAN_WAKE.set()
            return self._send_json({"ok": True, "autoScan": get_auto_scan_status()})

        if parsed.path == "/api/reveal":
            target = body.get("path", "")
            if not is_allowed_path(target) or not os.path.exists(target):
                return self._send_json({"ok": False, "error": "目标路径不存在"}, HTTPStatus.NOT_FOUND)
            norm = os.path.normpath(target)
            if os.path.isdir(norm):
                subprocess.Popen(["explorer", norm])
            else:
                subprocess.Popen(["explorer", "/select,", norm])
            return self._send_json({"ok": True, "path": norm})

        if parsed.path == "/api/open":
            target = body.get("path", "")
            if not is_allowed_path(target) or not os.path.exists(target):
                return self._send_json({"ok": False, "error": "目标文件不存在"}, HTTPStatus.NOT_FOUND)
            os.startfile(os.path.normpath(target))
            return self._send_json({"ok": True, "path": target})

        if parsed.path == "/api/delete":
            target = str(body.get("path") or "").strip()
            if not is_allowed_path(target) or not os.path.isfile(target):
                return self._send_json({"ok": False, "error": "视频文件不存在或不在允许目录内"}, HTTPStatus.NOT_FOUND)
            ext = os.path.splitext(target)[1].lower()
            if ext not in scan_and_build.VIDEO_EXTS:
                return self._send_json({"ok": False, "error": "仅支持删除视频文件"}, HTTPStatus.BAD_REQUEST)
            norm = os.path.normpath(os.path.abspath(target))
            ok_del, recycled, err_msg = _recycle_or_delete_file(norm)
            if not ok_del:
                return self._send_json({"ok": False, "error": err_msg or "删除失败"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            ok_scan, res_scan, _ = run_scan(force_write=True, quiet=True, wait_timeout=15.0)
            return self._send_json({
                "ok": True,
                "path": norm,
                "recycled": recycled,
                "scanOk": ok_scan,
                "dataVersion": res_scan.get("dataVersion", ""),
                "generatedAt": res_scan.get("generatedAt", ""),
            })

        if parsed.path == "/api/rescan":
            _, res, status = run_scan(force_write=True, quiet=False, wait_timeout=15.0)
            return self._send_json(res, status)

        if parsed.path == "/api/config":
            if not self._is_local():
                return self._send_json({"ok": False, "error": "仅允许本机修改配置"}, HTTPStatus.FORBIDDEN)
            try:
                patch = body if isinstance(body, dict) else {}
                prev_lan_enabled = scan_and_build.get_lan_config().get("lanEnabled", False)
                roots = scan_and_build.save_roots_config(patch)
                if patch.get("lanEnabled"):
                    ensure_lan_token()
                new_lan_enabled = scan_and_build.get_lan_config().get("lanEnabled", False)
                ok_scan, res_scan, status_scan = run_scan(force_write=True, quiet=False, wait_timeout=15.0)
                out = dict(res_scan)
                out["roots"] = roots
                out["baseDir"] = BASE_DIR
                out["dataDir"] = DATA_DIR
                out["lan"] = build_lan_info(include_secret=True)
                out["restartRequired"] = (bool(new_lan_enabled) != bool(SERVER_LAN_ACTIVE)) or (bool(prev_lan_enabled) != bool(new_lan_enabled))
                return self._send_json(out, status_scan if ok_scan else HTTPStatus.OK)
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        if parsed.path == "/api/import-legacy":
            if not self._is_local():
                return self._send_json({"ok": False, "error": "仅允许本机导入旧数据"}, HTTPStatus.FORBIDDEN)
            src_dir = str(body.get("dir") or "").strip().strip('"')
            if not src_dir or not os.path.isdir(src_dir):
                return self._send_json({"ok": False, "error": f"目录不存在: {src_dir}"}, HTTPStatus.BAD_REQUEST)
            copied = []
            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                src_abs = os.path.normcase(os.path.abspath(src_dir))
                dst_abs = os.path.normcase(os.path.abspath(DATA_DIR))
                for fname in app_paths.LEGACY_FILES:
                    sp = os.path.join(src_dir, fname)
                    dp = os.path.join(DATA_DIR, fname)
                    if os.path.isfile(sp):
                        if src_abs != dst_abs:
                            shutil.copy2(sp, dp)
                        if fname == "prompt_builder_state.json":
                            try:
                                with open(dp, "r", encoding="utf-8") as pf:
                                    pdata = json.load(pf)
                                if isinstance(pdata, dict):
                                    now_ms = int(time.time() * 1000)
                                    pdata["updatedAt"] = max(int(pdata.get("updatedAt") or 0), now_ms)
                                    if isinstance(pdata.get("current"), dict):
                                        pdata["current"]["updatedAt"] = pdata["updatedAt"]
                                    with open(dp, "w", encoding="utf-8") as pf:
                                        json.dump(pdata, pf, ensure_ascii=False, indent=1)
                            except Exception:
                                pass
                        copied.append(fname)
                ok_scan, res_scan, _ = run_scan(force_write=True, quiet=True, wait_timeout=15.0)
                load_auto_scan_config()
                return self._send_json({
                    "ok": True,
                    "copied": copied,
                    "dataDir": DATA_DIR,
                    "scanOk": ok_scan,
                    "dataVersion": res_scan.get("dataVersion", ""),
                    "generatedAt": res_scan.get("generatedAt", ""),
                })
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        if parsed.path == "/api/kugou/run":
            def _on_kugou_done(job):
                if getattr(job, "ok", 0) > 0 and AUTO_SCAN_ENABLED:
                    AUTO_SCAN_WAKE.set()
            _, res, status = kugou_service.start_job(body, on_done=_on_kugou_done)
            return self._send_json(res, status)

        if parsed.path == "/api/kugou/cancel":
            _, res, status = kugou_service.cancel_job(body.get("jid") or "")
            return self._send_json(res, status)

        if parsed.path == "/api/kugou/open":
            _, res, status = kugou_service.open_path(body.get("path") or "")
            return self._send_json(res, status)

        if parsed.path == "/api/kugou/validate":
            return self._send_json(kugou_service.validate_path(body.get("path") or ""))

        return self._send_json({"ok": False, "error": "Unknown endpoint"}, HTTPStatus.NOT_FOUND)

    def _serve_range_file(self, file_path: str):
        file_size = os.path.getsize(file_path)
        ctype, _ = mimetypes.guess_type(file_path)
        if not ctype:
            ctype = "application/octet-stream"

        range_header = self.headers.get("Range")
        start = 0
        end = file_size - 1
        status = HTTPStatus.OK

        if range_header:
            m = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), file_size - 1)
                if start > end or start >= file_size:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{file_size}")
                    self.end_headers()
                    return
                status = HTTPStatus.PARTIAL_CONTENT

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    break
                remaining -= len(chunk)


def find_free_port(start_port=8765, host="127.0.0.1"):
    for port in range(start_port, start_port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return 0


def start_server(open_browser=True, lan=None, port=None):
    global SERVER_HOST, SERVER_PORT, SERVER_LAN_ACTIVE
    load_auto_scan_config()
    if not os.path.isfile(DATA_JS):
        try:
            run_scan(force_write=True, quiet=True)
        except Exception as e:
            print(f"[警告] 初始扫描失败: {e}")

    lan_cfg = scan_and_build.get_lan_config()
    lan_active = bool(lan_cfg.get("lanEnabled", False)) if lan is None else bool(lan)
    host = "0.0.0.0" if lan_active else "127.0.0.1"
    if lan_active:
        ensure_lan_token()

    preferred_port = int(port) if port else 8765
    try:
        server = ThreadingHTTPServer((host, preferred_port), TrackerHandler)
    except OSError:
        free_port = find_free_port(preferred_port + 1 if port else 8765, host=host)
        server = ThreadingHTTPServer((host, free_port), TrackerHandler)

    server.daemon_threads = True
    actual_port = server.server_address[1]
    SERVER_HOST = host
    SERVER_PORT = actual_port
    SERVER_LAN_ACTIVE = lan_active

    url = f"http://127.0.0.1:{actual_port}/index.html"
    t = threading.Thread(target=auto_scan_loop, daemon=True)
    t.start()
    print(f"歌曲视频追踪看板服务已启动: {url}")
    print(f"数据目录: {DATA_DIR}")
    if lan_active:
        info = build_lan_info(include_secret=True)
        for u in info.get("urls", []):
            print(f"手机局域网访问地址: {u}")
    print(f"自动扫描更新: {'已开启' if AUTO_SCAN_ENABLED else '已关闭'} (每 {AUTO_SCAN_INTERVAL} 秒检查一次曲库与工程目录)")
    print("按 Ctrl+C 可关闭服务。请保持此窗口开启以支持网页试听与打开本地文件夹。")
    if open_browser:
        webbrowser.open(url)
    return server, url


def main(argv=None):
    parser = argparse.ArgumentParser(description="歌曲视频追踪看板本地服务")
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动打开浏览器")
    parser.add_argument("--lan", action="store_true", help="允许局域网/手机通过访问令牌连接")
    parser.add_argument("--port", type=int, default=None, help="指定监听端口（默认优先 8765）")
    args = parser.parse_args(argv)
    server, _ = start_server(
        open_browser=not args.no_browser,
        lan=True if args.lan else None,
        port=args.port,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已关闭。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
