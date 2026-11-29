"""界面自检 —— 不打开真窗口，用 Edge headless 渲染同一份 HTML 截图。

为什么不用 pywebview 截屏：WebView2 的子 HWND 不响应 WM_PRINT，`PrintWindow` 抓不到内容；
`TOPMOST + CopyFromScreen` 又会盖住用户正在用的窗口。所以造一个假桥
（`_mock.js` 冒充 `window.pywebview.api`，数据来自真实 `JsApi` 返回值），
让 Edge headless 渲染 `_check_*.html` 并出图，版式与真机一致。

用法：

    .venv\\Scripts\\python.exe tools\\ui_check.py            # 生成自检页
    .venv\\Scripts\\python.exe tools\\ui_check.py --shot     # 顺带截图到 docs/img/
    .venv\\Scripts\\python.exe tools\\ui_check.py --clean    # 删掉生成的自检文件

生成物（都已 gitignore）：`html/app/_mock-data.js`、`_mock.js`、`_check_*.html`。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "html" / "app"
sys.path.insert(0, str(ROOT / "src"))

IDENTITY = "良秀脑叶公司E.G.O_余香·孤独"
SCENES = {
    "calc": "setTimeout(function () { var b = document.getElementById('btn-calc');\n"
            "  if (b) b.click(); }, 400);",
    "rank": "setTimeout(function () {\n"
            "  var n = document.querySelector('.nav-item[data-view=\"rank\"]'); if (n) n.click();\n"
            "}, 400);",
    "lab": "setTimeout(function () { var b = document.getElementById('btn-calc');\n"
           "  if (b) b.click(); }, 300);\n"
           "setTimeout(function () {\n"
           "  var n = document.querySelector('.nav-item[data-view=\"lab\"]'); if (n) n.click();\n"
           "}, 800);",
}
EDGE_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)

MOCK_JS = """/* 假桥：把 window.__MOCK__ 包成 pywebview 的 Promise 接口（仅供自检，正式运行不加载） */
(function () {
  var M = window.__MOCK__ || {};
  function wrap(data) { return Promise.resolve(data); }
  window.pywebview = { api: {
    app_info: function () { return wrap(M.app_info); },
    get_settings: function () { return wrap(M.get_settings); },
    save_settings: function () { return wrap({ ok: true, data: { saved: 1 } }); },
    reset_settings: function () { return wrap(M.get_settings); },
    list_identities: function () { return wrap(M.list_identities); },
    list_sinners: function () { return wrap(M.list_sinners); },
    identity_detail: function () { return wrap(M.detail); },
    calc: function () { return wrap(M.calc); },
    status_rules: function () { return wrap(M.status_rules); },
    rank_identities: function () { return wrap(M.rank); },
    simulate: function () { return wrap(M.simulate); },
    list_labs: function () { return wrap({ ok: true, data: [] }); },
    save_lab: function () { return wrap({ ok: true, data: { id: 'x', file: 'labs/x.json' } }); },
    load_lab: function () { return wrap({ ok: true, data: {} }); },
    delete_lab: function () { return wrap({ ok: true, data: { removed: true } }); },
    pick_directory: function () { return wrap({ ok: true, data: '' }); },
    open_folder: function () { return wrap({ ok: true, data: '' }); },
    open_url: function () { return wrap({ ok: true, data: '' }); },
    window_action: function () { return wrap({ ok: true, data: '' }); }
  } };
  window.dispatchEvent(new Event('pywebviewready'));
})();
"""


def dump_mock() -> Path:
    from limbus_calc.app.api import JsApi

    api = JsApi()
    payload = {
        "app_info": api.app_info(),
        "get_settings": api.get_settings(),
        "list_sinners": api.list_sinners(),
        "list_identities": api.list_identities(),
        "status_rules": api.status_rules(),
        "calc": api.calc({"identity": IDENTITY, "tier": "4", "static": 0.15}),
        "rank": api.rank_identities({"tier": "4", "static": 0.15, "cond": True}),
        "simulate": api.simulate({
            "identity": IDENTITY, "tier": "4", "static": 0.15,
            "sequence": ["1", "2", "1", "3", "2", "1"],
            "enemy_clash": 10, "enemy_hp": 2000, "enemy_coins": 2,
        }),
        "detail": api.identity_detail(IDENTITY),
    }
    out = APP / "_mock-data.js"
    out.write_text("window.__MOCK__ = " + json.dumps(payload, ensure_ascii=False) + ";\n",
                   encoding="utf-8")
    (APP / "_mock.js").write_text(MOCK_JS, encoding="utf-8")
    return out


def build_pages() -> list[Path]:
    html = (APP / "index.html").read_text(encoding="utf-8")
    made = []
    for name, script in SCENES.items():
        page = html.replace('<script src="js/app.js',
                            '<script src="_mock-data.js"></script>\n'
                            '<script src="_mock.js"></script>\n'
                            '<script src="js/app.js')
        page = page.replace("</body>", "<script>\n" + script + "\n</script>\n</body>")
        out = APP / ("_check_%s.html" % name)
        out.write_text(page, encoding="utf-8")
        made.append(out)
    return made


def edge() -> str | None:
    for path in EDGE_CANDIDATES:
        if Path(path).exists():
            return path
    return None


def shoot(names: list[str], height: int = 2500) -> None:
    exe = edge()
    if not exe:
        print("没找到 msedge.exe，跳过截图")
        return
    img_dir = ROOT / "docs" / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    base = APP.as_posix()
    for name in names:
        png = img_dir / ("%s.png" % name)
        subprocess.run([
            exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--window-size=1400,%d" % height, "--virtual-time-budget=6000",
            "--screenshot=%s" % png,
            "file:///%s/_check_%s.html" % (base, name),
        ], capture_output=True)
        print("截图 " + str(png.relative_to(ROOT)))


def clean() -> None:
    for path in list(APP.glob("_check_*.html")) + [APP / "_mock.js", APP / "_mock-data.js"]:
        if path.exists():
            path.unlink()
            print("删除 " + path.name)


def main() -> int:
    ap = argparse.ArgumentParser(description="界面自检（headless 截图）")
    ap.add_argument("--shot", action="store_true", help="生成后顺带截图到 docs/img/")
    ap.add_argument("--clean", action="store_true", help="只清理生成物")
    ap.add_argument("--only", default="", help="只截某几页：calc,rank,lab")
    args = ap.parse_args()

    if args.clean:
        clean()
        return 0

    dump_mock()
    pages = build_pages()
    print("生成：" + "、".join(p.name for p in pages))
    if args.shot:
        names = [n for n in (args.only.split(",") if args.only else SCENES) if n]
        shoot(names)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
