# -*- coding: utf-8 -*-
"""歌曲视频追踪看板 Windows 桌面启动器（pywebview 窗口 + 内置 HTTP 服务）。"""

import json
import os
import sys
import threading
import urllib.request
import webbrowser

FROZEN = getattr(sys, "frozen", False)
_MEIPASS = getattr(sys, "_MEIPASS", "")

if FROZEN and _MEIPASS:
    TRACKER_DIR = os.path.join(_MEIPASS, "tracker")
else:
    TRACKER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "tracker"))

if TRACKER_DIR not in sys.path:
    sys.path.insert(0, TRACKER_DIR)

import app_paths  # noqa: E402


def _setup_windowed_stdio():
    """PyInstaller windowed 模式下 stdout/stderr 可能为 None，重定向到日志文件避免 print 报错。"""
    if sys.stdout is None or sys.stderr is None:
        os.makedirs(app_paths.DATA_DIR, exist_ok=True)
        log_path = os.path.join(app_paths.DATA_DIR, "app.log")
        log_fh = open(log_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_fh
        if sys.stderr is None:
            sys.stderr = log_fh


def _find_running_instance(ports=range(8765, 8785)) -> str:
    """检查是否已有实例在本地端口运行，避免重复启动。"""
    for port in ports:
        url = f"http://127.0.0.1:{port}/api/ping"
        try:
            with urllib.request.urlopen(url, timeout=0.35) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if isinstance(data, dict) and data.get("ok") and data.get("mode") == "local-server":
                        return f"http://127.0.0.1:{port}/index.html"
        except Exception:
            continue
    return ""


def _acquire_mutex():
    """使用 Windows 命名互斥体防止多开。"""
    if os.name != "nt":
        return None
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, "Local\\SongVideoTracker_SingleInstance_v1")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        return handle
    except Exception:
        return None


def main():
    _setup_windowed_stdio()

    mutex = _acquire_mutex()
    if mutex is False:
        existing_url = _find_running_instance()
        if existing_url:
            webbrowser.open(existing_url)
        return

    import server  # noqa: E402

    httpd, url = server.start_server(open_browser=False)

    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    used_webview = False
    try:
        import webview  # type: ignore

        webview.create_window(
            "歌曲视频追踪看板",
            url,
            width=1400,
            height=900,
            min_size=(900, 600),
            text_select=True,
        )
        used_webview = True
        webview.start()
    except Exception as e:
        print(f"[提示] 无法启动内置窗口 ({e})，回退到系统浏览器打开: {url}")
        webbrowser.open(url)
        try:
            srv_thread.join()
        except KeyboardInterrupt:
            pass
    finally:
        if used_webview:
            try:
                httpd.shutdown()
            except Exception:
                pass
        try:
            httpd.server_close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
