"""桌面层：窗口、js_api 桥、配置、资源路径。

这一层只负责"把界面和 Python 接起来"，不做任何伤害计算 ——
计算永远在内核层（limbus_calc.core），本层只做参数转发与结果整理。
"""

from __future__ import annotations

__all__ = ["api", "bootstrap", "paths", "settings"]
