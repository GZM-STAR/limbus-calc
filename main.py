"""边狱巴士拉表工具 · 桌面入口。

用法（源码运行）：
    .venv\\Scripts\\python.exe main.py
    .venv\\Scripts\\python.exe main.py --window app --debug

打包后：
    LimbusCalc.exe [--window app] [--debug]

窗口名对应 html/<窗口名>/index.html，一个窗口一个目录（借鉴 FaustLauncher 的进程模型：
需要多窗口时由本入口带不同参数再拉起一个进程，互不影响）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _ensure_src_on_path() -> None:
    """源码运行时把 src/ 加进 sys.path，免去 pip install -e 的前置步骤。"""
    if getattr(sys, "frozen", False):
        return
    src = Path(__file__).resolve().parent / "src"
    if src.is_dir() and str(src) not in sys.path:
        sys.path.insert(0, str(src))


def _say(text: str) -> None:
    """命令行模式的输出：有控制台就打印，没有（打包成无控制台 exe）就写日志文件。"""

    stream = sys.stdout
    if stream is not None:
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - 旧解释器 / 重定向流没有这个接口
            pass
        try:
            print(text)
            return
        except Exception:  # noqa: BLE001 - 无控制台时 write 会抛 OSError
            pass
    try:
        from limbus_calc.app import paths

        log = paths.writable_dir("logs") / "cli.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except Exception:  # noqa: BLE001 - 连日志都写不了就算了
        pass


def main(argv: list[str] | None = None) -> int:
    _ensure_src_on_path()

    from limbus_calc.app.bootstrap import run

    parser = argparse.ArgumentParser(prog="LimbusCalc", description="边狱巴士拉表工具")
    parser.add_argument("--window", default="app", help="要打开的窗口名（对应 html/<名称>/）")
    parser.add_argument("--debug", action="store_true", help="开启 WebView 调试（F12 打开开发者工具）")
    parser.add_argument("--export-sheet", metavar="人格ID", default="",
                        help="不开窗口，直接导出一份拉表 xlsx 后退出（批处理用）")
    parser.add_argument("--out", default="", help="配合 --export-sheet 指定输出目录")
    parser.add_argument("--tier", default="4", help="配合 --export-sheet 指定阶段（3 / 4）")
    args = parser.parse_args(argv)

    if args.export_sheet:
        from limbus_calc.app.api import JsApi

        result = JsApi().export_sheet({
            "identity": args.export_sheet,
            "tier": args.tier,
            "out_dir": args.out or "",
        })
        ok = bool(result.get("ok"))
        text = str(result["data"]["file"]) if ok else "导出失败：" + str(result.get("error"))
        _say(text)
        return 0 if ok else 1

    return run(window=args.window, debug=args.debug)


if __name__ == "__main__":
    raise SystemExit(main())
