"""人格被动 —— 数据来自 `data/passives.json`（由 tools/fetch_passives.py 生成）。

被动表按 (罪人, 人格代号) 分组，人格代号是人格 id 去掉罪人名后的**前缀或包含片段**：
    「李箱LCB罪人」        → 代号 LCB
    「李箱Dieci协会南部4科」→ 代号 Dieci协会
    「奥提斯拉·曼却领理发师」→ 代号 理发师（不是前缀，靠包含匹配）

所以匹配规则是「代号是人称 id 的子串，取最长的那个」，避免 LCB 抢走 LCCB 的被动。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache(maxsize=4)
def _load(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    if not path.is_file():
        return {"groups": {}}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load(data_dir: Path) -> dict[str, Any]:
    return _load(str(Path(data_dir) / "passives.json"))


def code_of(identity: dict[str, Any]) -> str:
    """人格 id 去掉罪人名，得到代号串（如 LCB罪人 → LCB罪人）。"""
    name = identity.get("name") or identity.get("id") or ""
    sinner = identity.get("sinner") or ""
    return name[len(sinner):] if sinner and name.startswith(sinner) else name


def _norm(s: str) -> str:
    """只保留中日韩文字与字母数字：`LCE E.G.O` 与 `LCE_E.G.O` 视为同一个。"""
    return "".join(ch for ch in s if ch.isalnum())


def for_identity(identity: dict[str, Any], groups: dict[str, list[dict]]) -> list[dict[str, Any]]:
    """找出该人格的战斗被动与支援被动。"""
    sinner = identity.get("sinner") or ""
    code = _norm(code_of(identity))
    best_key = None
    best_len = 0
    for key in groups:
        s, _, pic = key.partition("|")
        if s != sinner or not pic:
            continue
        npic = _norm(pic)
        if npic and npic in code and len(npic) > best_len:
            best_key, best_len = key, len(npic)
    if best_key is None:
        return []
    out = []
    for item in groups[best_key]:
        out.append(dict(item, code=best_key.split("|", 1)[1]))
    # 战斗被动排前面
    out.sort(key=lambda it: 0 if it.get("where") == "战斗" else 1)
    return out
