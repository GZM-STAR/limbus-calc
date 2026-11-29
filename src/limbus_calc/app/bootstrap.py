"""窗口启动流程。

一个窗口 = 一个 html/<名称>/index.html + 一个 pywebview 窗口 + 一个 JsApi 实例。
需要多窗口时，按 FaustLauncher 的做法由入口带 --window=<名称> 再拉起一个进程，
而不是在同一进程里开多个窗口 —— 崩溃隔离、内存独立、开发时互不干扰。
"""

from __future__ import annotations

import logging
import sys

import webview

from . import paths
from .api import APP_NAME, JsApi

log = logging.getLogger(__name__)

#: 窗口尺寸；与 html 里的布局断点对应
WINDOW_SIZE = (1200, 780)
MIN_SIZE = (900, 620)
BACKGROUND = "#15171c"


def run(window: str = "app", debug: bool = False) -> int:
    """打开指定窗口并进入事件循环，返回进程退出码。"""
    _setup_logging()
    paths.ensure_user_dirs()

    try:
        html = paths.window_html(window)
    except (FileNotFoundError, ValueError) as exc:
        _fail(str(exc))
        return 2

    api = JsApi()
    view = webview.create_window(
        title=f"{APP_NAME}",
        url=html.as_uri(),
        js_api=api,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=MIN_SIZE,
        background_color=BACKGROUND,
        text_select=True,
    )
    api.bind(view)

    log.info("启动窗口 %s -> %s", window, html)
    try:
        # debug=True 时可用 F12 打开开发者工具
        webview.start(debug=debug, private_mode=False)
    except Exception as exc:  # noqa: BLE001
        log.exception("WebView 启动失败")
        _fail(f"界面内核启动失败：{exc}\n\n常见原因：未安装 pythonnet，或系统缺少 WebView2 运行时。")
        return 3
    return 0


def _setup_logging() -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        logfile = paths.writable_dir("logs") / "app.log"
        handlers.append(logging.FileHandler(logfile, encoding="utf-8"))
    except OSError:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def _fail(message: str) -> None:
    """启动失败时，终端运行时打印到 stderr，双击运行时弹窗。"""
    log.error(message)
    if getattr(sys, "frozen", False):
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, message, APP_NAME, 0x10)
        except Exception:  # noqa: BLE001
            pass
    print(message, file=sys.stderr)
