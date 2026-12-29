"""Rohost desktop app — a real application window on your machine.

Wraps the local UI in a native window (pywebview: WebView2 on Windows,
WKWebView on macOS, WebKitGTK on Linux). The background daemon keeps
running whether the window is open or closed. Falls back to the
browser if pywebview is not installed: pip install "rohost[app]".
"""
from __future__ import annotations

import threading


def run_app(port: int = 8765) -> int:
    from .webui import serve
    server_thread = threading.Thread(
        target=serve, kwargs={"port": port, "open_browser": False},
        daemon=True)
    server_thread.start()
    try:
        import webview
    except ImportError:
        print('Desktop window needs: pip install "rohost[app]"')
        print(f"Falling back to browser UI at http://127.0.0.1:{port}")
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{port}")
        server_thread.join()
        return 0
    webview.create_window("Rohost", f"http://127.0.0.1:{port}",
                          width=1200, height=800)
    webview.start()
    return 0
