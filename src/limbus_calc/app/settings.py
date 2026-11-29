"""配置读写（schema 驱动）。

config/settings.json 不是扁平键值，而是「配置项的自描述表」：

    "default_turns": {
        "name": "默认回合数", "type": "number", "default": 6,
        "value": 6, "description": "…", "page": "拉表"
    }

前端只要读这份 schema 就能自动生成设置界面 —— 加一个设置项不用改一行前端代码。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import paths

#: 不带 page 字段的配置项归到这一页
DEFAULT_PAGE = "通用"
#: 前端支持的控件类型
KINDS = {"string", "number", "boolean", "combobox", "path"}


class Settings:
    """配置对象：内存里一份 dict，保存时整体落盘。"""

    def __init__(self, schema: dict[str, dict[str, Any]], path: Path) -> None:
        self._schema = schema
        self._path = path

    # ---------- 构造与持久化 ----------

    @classmethod
    def load(cls) -> "Settings":
        path = paths.settings_path()
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            raise ValueError("config/settings.json 顶层必须是对象")
        schema: dict[str, dict[str, Any]] = {}
        for key, item in raw.items():
            if not isinstance(item, dict):
                raise ValueError(f"config/settings.json: 配置项 {key} 必须是对象")
            kind = item.get("type", "string")
            if kind not in KINDS:
                raise ValueError(f"config/settings.json: 配置项 {key} 的 type={kind} 不支持（{KINDS}）")
            item.setdefault("value", item.get("default"))
            item.setdefault("page", DEFAULT_PAGE)
            schema[key] = item
        return cls(schema, path)

    def save(self) -> None:
        payload = {k: dict(v) for k, v in self._schema.items()}
        tmp = self._path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=4)
        tmp.replace(self._path)

    # ---------- 读写 ----------

    def get(self, key: str, default: Any = None) -> Any:
        item = self._schema.get(key)
        if item is None:
            return default
        return item.get("value", item.get("default", default))

    def set(self, key: str, value: Any) -> None:
        if key not in self._schema:
            raise KeyError(f"未知配置项：{key}")
        self._schema[key]["value"] = self._coerce(self._schema[key], value)

    def update(self, values: dict[str, Any]) -> None:
        for key, value in values.items():
            self.set(key, value)

    def reset(self) -> None:
        for item in self._schema.values():
            item["value"] = item.get("default")

    def _coerce(self, item: dict[str, Any], value: Any) -> Any:
        """把前端传来的值收敛到 schema 声明的类型。"""
        kind = item.get("type", "string")
        if kind == "number":
            try:
                return float(value) if isinstance(value, str) and "." in value else int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{item.get('name', '')}: 需要数字，收到 {value!r}") from None
        if kind == "boolean":
            return bool(value)
        if kind == "combobox":
            options = item.get("options") or []
            if options and value not in options and value not in range(len(options)):
                raise ValueError(f"{item.get('name', '')}: 只能选 {options}，收到 {value!r}")
            return value
        return "" if value is None else str(value)

    # ---------- 给前端 ----------

    def public(self) -> dict[str, dict[str, Any]]:
        """给前端的视图：去掉内部字段，补齐 value。"""
        out: dict[str, dict[str, Any]] = {}
        for key, item in self._schema.items():
            out[key] = {
                "name": item.get("name", key),
                "type": item.get("type", "string"),
                "value": item.get("value"),
                "default": item.get("default"),
                "options": item.get("options"),
                "description": item.get("description", ""),
                "page": item.get("page", DEFAULT_PAGE),
            }
        return out

    def pages(self) -> list[str]:
        seen: list[str] = []
        for item in self._schema.values():
            page = item.get("page", DEFAULT_PAGE)
            if page not in seen:
                seen.append(page)
        return seen

    @property
    def path(self) -> Path:
        return self._path
