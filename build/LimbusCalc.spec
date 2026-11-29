# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（onedir）。

用法（在项目根目录）：
    .venv\\Scripts\\python.exe -m PyInstaller build\\LimbusCalc.spec --noconfirm

为什么是 onedir 而不是 onefile：
    onefile 每次启动都要把 40MB 运行时解压到临时目录，冷启动 2~4 秒，
    且杀软扫描更重。onedir 的 exe 只是个引导器，启动快、报错能看到真实路径。

datas 里的三个目录会原样放进 dist/LimbusCalc/ 下：
    html/    界面（打包后仍可直接改，不用重新打包）
    config/  配置 schema
    docs/    架构与公式文档
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "html"), "html"),
    (str(ROOT / "config"), "config"),
]
if (ROOT / "docs").is_dir():
    datas.append((str(ROOT / "docs"), "docs"))

hiddenimports = [
    # pywebview 的 Windows 后端是运行期动态 import 的，PyInstaller 静态分析看不到
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "webview.platforms.mshtml",
    "clr_loader",
    "pythonnet",
    "bottle",
    "proxy_tools",
    "cffi",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 用不到的大件，剔掉能省几十 MB
        "tkinter",
        "unittest",
        "pydoc_data",
        "lib2to3",
        "test",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="霍恩海姆体检所",
    icon=str(ROOT / "assets" / "icon.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # 双击不弹黑框；排查问题时可临时改 True
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="霍恩海姆体检所",
)
