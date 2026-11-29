"""资源与路径解析。

源码运行与 PyInstaller 打包运行两种情况下，"东西在哪"完全不同，全部收敛到这里，
其它模块一律不许自己拼路径。

查找顺序（三级回退，第一级命中即用）：
1. 可执行文件同级目录 —— 打包后允许直接改 html/config 而不重新打包
2. 打包内部只读目录（sys._MEIPASS）
3. 源码仓库根目录
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

#: 需要外部可编辑的资源目录名
RESOURCE_DIRS = ("html", "config", "assets")
#: 用户可写的数据目录名
DATA_DIRS = ("data", "output", "logs")


def is_frozen() -> bool:
    """是否为 PyInstaller 打包后的运行环境。"""
    return bool(getattr(sys, "frozen", False))


def exe_dir() -> Path:
    """可执行文件所在目录（源码运行时为仓库根目录）。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return project_root()


def bundle_dir() -> Path:
    """打包内部只读目录；源码运行时等同仓库根目录。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return project_root()


def project_root() -> Path:
    """仓库根目录（本文件位于 src/limbus_calc/app/paths.py）。"""
    return Path(__file__).resolve().parents[3]


def _candidates(*parts: str) -> list[Path]:
    return [exe_dir().joinpath(*parts), bundle_dir().joinpath(*parts), project_root().joinpath(*parts)]


def resource(*parts: str) -> Path:
    """定位一个只读资源；找不到时抛 FileNotFoundError 并列出试过的路径。"""
    tried = _candidates(*parts)
    for p in tried:
        if p.exists():
            return p
    raise FileNotFoundError(
        "找不到资源 " + "/".join(parts) + "，已尝试：\n" + "\n".join("  " + str(p) for p in tried)
    )


def window_html(window: str) -> Path:
    """定位某个窗口的 index.html。"""
    if not window.replace("_", "").isalnum():
        raise ValueError("窗口名只能是字母、数字、下划线：" + window)
    return resource("html", window, "index.html")


def settings_path() -> Path:
    """配置文件路径：优先可写位置，其次包内默认值。"""
    writable = exe_dir() / "config" / "settings.json"
    if writable.exists():
        return writable
    for p in (bundle_dir() / "config" / "settings.json", project_root() / "config" / "settings.json"):
        if p.exists():
            return p
    raise FileNotFoundError("找不到 config/settings.json")


def writable_dir(name: str) -> Path:
    """取一个可写目录（data / output / logs），不存在就建。"""
    target = exe_dir() / name
    target.mkdir(parents=True, exist_ok=True)
    return target


def data_dir() -> Path:
    """数据目录：可写位置有内容就用它，否则回退到包内随附数据。"""
    local = exe_dir() / "data"
    if local.is_dir() and any(local.iterdir()):
        return local
    try:
        return resource("data")
    except FileNotFoundError:
        # 首次运行：既没有用户数据也没有随附数据，就用手边的可写目录
        local.mkdir(parents=True, exist_ok=True)
        return local


def ensure_user_dirs() -> None:
    """首次运行时把可写目录准备好。"""
    for name in DATA_DIRS:
        try:
            writable_dir(name)
        except OSError:
            pass


def describe() -> dict[str, str]:
    """给「关于」页展示的环境信息。"""
    return {
        "frozen": "是" if is_frozen() else "否",
        "python": sys.version.split()[0],
        "exe_dir": str(exe_dir()),
        "bundle_dir": str(bundle_dir()),
        "project_root": str(project_root()),
        "cwd": os.getcwd(),
    }
