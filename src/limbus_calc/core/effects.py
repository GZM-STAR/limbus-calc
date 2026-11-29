"""效果文本解析 —— 把 wiki 的 `effect` 原文拆成结构化数据。

wiki 的 effect 是模板文本，同一个状态有**两套**模板，早期只认第一套，
所以 1415 个技能阶段「有状态但解析不出来」：

    {{BuffPro|Sinking}}            ← 英文 buffid（2478 次）
    {{状态2|沉沦|4=负面}}          ← 中文名 + 展示用分类（7354 次）

本模块的做法：**先把模板渲染成纯中文**（`{{硬币|2}}` 变成 `§2§` 标记），
再在纯文本上跑正则。这样两套模板共用同一套规则，也不会把
「{{状态2|不可摧毁的硬币|4=特殊}}」这种非七状态的东西算进状态收支。

只认 `core/statuses.py` 里的七种状态；认不出的整行原样放进 notes 给界面看，
绝不假装已经算进去了。
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from .statuses import canonical

#: wiki 的 BuffPro 键 → 中文名（未收录的原样显示）
NAME_MAP = {
    "Sinking": "沉沦",
    "SinkingDeluge": "沉沦泛滥",
    "Vibration": "震颤",
    "VibrationExplosion": "震颤引爆",
    "Tremor": "震颤",
    "Bleed": "流血",
    "Laceration": "流血",
    "Burn": "烧伤",
    "Combustion": "烧伤",
    "Rupture": "破裂",
    "Burst": "破裂",
    "Poison": "中毒",
    "Paralyze": "麻痹",
    "Vulnerable": "脆弱",
    "Enhancement": "强化",
    "Protection": "护盾",
    "Poise": "呼吸法",
    "Breath": "呼吸法",
    "Charge": "充能",
    "BulletGodok": "弹药-孤独",
    "AlriuneEGOThey": "芬芳",
    "AlriuneEGOWe": "余香",
}

#: 引爆类效果（不是状态本身，是一次结算）
BURSTS = frozenset({"震颤引爆", "震颤爆发", "VibrationExplosion"})

#: 七状态之外、但会影响伤害或需要记账的名字。
#: 这些不进「状态收支」（那是七状态的表），但要能被伤害公式和战斗模拟认出来：
#:   芬芳  —— 余香·孤独的「目标层数每有 1 层，本技能伤害 +1%」
#:   余香  —— 余香·孤独自身资源（守备每回合 +10）
#:   花瓣  —— 被动「不凋花」攒的层数
#:   弹药-孤独 —— S1/S2 每枚硬币消耗 1 发，打空触发追击
EXTRA_NAMES = frozenset({
    "芬芳", "余香", "花瓣", "弹药-孤独",
    "脆弱", "强化", "护盾", "麻痹", "迅捷", "中毒",
})


def label(name: str) -> str | None:
    """认名字：七状态走 canonical，其余走 EXTRA_NAMES，都不认就 None。"""
    key = canonical(name)
    if key:
        return key
    text = str(name or "").strip()
    if text in EXTRA_NAMES:
        return text
    for extra in EXTRA_NAMES:
        if extra and extra in text:
            return extra
    return None

_TOKEN = re.compile(r"\{\{(BuffPro|状态2)\|([^{}]*)\}\}")
_COIN_MARK = re.compile(r"\{\{硬币\|(\d+)\}\}")
_COLOR = re.compile(r"\{\{颜色\|([^{}]*)\}\}")
_OTHER_TPL = re.compile(r"\{\{([^{}]*)\}\}")

_NAME = r"[^\s，。；、：:§〔〕()（）\[\]【】\d]{1,10}"

_APPLY = re.compile(r"(?:施加|获得)\s*(\d+)\s*层\s*(" + _NAME + r")")
_LEVEL = re.compile(r"(?:增加|提升)\s*(\d+)\s*级\s*(" + _NAME + r")")
_LEVEL2 = re.compile(r"(\d+)\s*级\s*(" + _NAME + r")强度")
_REDUCE = re.compile(r"减少\s*(\d+)\s*层\s*(" + _NAME + r")")
_REDUCE2 = re.compile(r"(" + _NAME + r")层数减少\s*(\d+)\s*层")
_CONSUME = re.compile(r"消耗\s*(\d+)\s*[发层]\s*(" + _NAME + r")")

# wiki 里同一个意思有「施加 3 层 破裂」和「施加 破裂 3 层」两种语序，两种都要认
_APPLY_R = re.compile(r"(?:施加|获得)\s*(" + _NAME + r")\s*(\d+)\s*层")
_LEVEL_R = re.compile(r"(?:增加|提升)\s*(" + _NAME + r")\s*(\d+)\s*级")
_REDUCE_R = re.compile(r"减少\s*(" + _NAME + r")\s*(\d+)\s*层")
_CONSUME_R = re.compile(r"消耗\s*(" + _NAME + r")\s*(\d+)\s*[发层]")
_CONVERT = re.compile(r"造成相当于其(" + _NAME + r")强度的([\u4e00-\u9fa5]{1,2})伤害")

_POWER = re.compile(r"硬币威力\+(\d+)(?:\(最多\+(\d+)\))?")
_FINAL_POWER = re.compile(r"最终威力\+(\d+)(?:\(最多\+(\d+)\))?")
_DMG_PCT = re.compile(r"造成的伤害\+(\d+)%")
_PER_LAYER = re.compile(r"(" + _NAME + r")层数每有\d+层")


def zh(key: str) -> str:
    """BuffPro 键转中文，未收录的原样返回。"""
    return NAME_MAP.get(key, key)


def _first_positional(body: str) -> str:
    """`沉沦|4=负面` → `沉沦`（wiki 的展示参数是 `键=值`，第一个无等号的才是名字）。"""
    for part in body.split("|"):
        if "=" not in part:
            return part.strip()
    return ""


def render(text: str | None) -> str:
    """模板 → 纯文本。`{{硬币|2}}` 渲染成 `§2§` 用来切硬币。"""

    def _tok(m: re.Match[str]) -> str:
        kind, body = m.group(1), m.group(2)
        if kind == "BuffPro":
            return zh(_first_positional(body))
        return _first_positional(body)

    def _other(m: re.Match[str]) -> str:
        body = m.group(1)
        if body.startswith("状态|"):  # {{状态|震颤|…}} → 震颤
            parts = body.split("|")
            return parts[1].strip() if len(parts) > 1 else ""
        return ""

    s = _TOKEN.sub(_tok, text or "")
    s = _COIN_MARK.sub(lambda m: "§" + m.group(1) + "§", s)
    s = _COLOR.sub(lambda m: "〔" + m.group(1) + "〕", s)
    s = _OTHER_TPL.sub(_other, s)
    return s


def _add(ops: list[dict[str, Any]], seen: set, op: str, name: str, n: int,
         target: str, coin: int, text: str) -> None:
    key = (op, name, n, target, coin)
    if key in seen:
        return
    seen.add(key)
    ops.append({"op": op, "name": name, "n": n, "target": target, "coin": coin, "text": text})


@lru_cache(maxsize=4096)
def parse_effects(text: str | None) -> dict[str, Any]:
    """把一段 effect 文本拆成 {coins, cond, notes, unclashable}。

    coins: {硬币序号(int): [op, ...]}，0 = 还没进硬币块的「使用时」前置效果
    op   : {"op": apply|level|reduce|consume|burst|convert,
            "name": 规范状态名, "n": 层/级数, "target": enemy|self,
            "coin": 硬币序号, "text": 原文}
    cond : {"power", "final_power", "damage_pct"}
    notes: 没能结构化、但需要让人看见的整行原文
    """
    coins: dict[int, list[dict[str, Any]]] = {}
    extras: dict[int, list[dict[str, Any]]] = {}
    cond: dict[str, Any] = {"power": None, "final_power": None, "damage_pct": []}
    notes: list[str] = []
    seen: set = set()
    seen_extra: set = set()
    unclashable = False

    cur = 0
    for raw in (text or "").split("\n"):
        line = render(raw).strip()
        if not line:
            continue

        marks = re.findall(r"§(\d+)§", line)
        if marks:
            cur = int(marks[-1])
            coins.setdefault(cur, [])

        plain = line.replace("§", "").strip() or line
        if "无法拼点" in plain:
            unclashable = True
            notes.append(plain)
            continue

        m = _POWER.search(plain)
        if m:
            cond["power"] = {
                "bonus": int(m.group(1)),
                "cap": int(m.group(2)) if m.group(2) else None,
                "text": plain,
            }

        m2 = _FINAL_POWER.search(plain)
        if m2:
            cond["final_power"] = {
                "bonus": int(m2.group(1)),
                "cap": int(m2.group(2)) if m2.group(2) else None,
                "text": plain,
            }

        if _DMG_PCT.search(plain):
            per = _PER_LAYER.search(plain)
            cond["damage_pct"].append({
                "pct": int(_DMG_PCT.search(plain).group(1)),
                "per_layer_of": label(per.group(1)) if per else None,
                "text": plain,
            })
            continue

        target = "self" if "自身" in plain else "enemy"
        bucket = coins.setdefault(cur, [])
        hit = False

        # 引爆：不是状态，是一次结算（混乱阈值前移 = 震颤强度）
        for burst_name in BURSTS:
            if burst_name in plain:
                _add(bucket, seen, "burst", "震颤", 0, target, cur, plain)
                hit = True
                break

        def emit(op: str, name: str, n: int) -> bool:
            """七状态进 coins，其余（芬芳/余香/花瓣/弹药）进 extras。"""
            key = label(name)
            if not key:
                return False
            if canonical(key):
                _add(bucket, seen, op, key, n, target, cur, plain)
            else:
                _add(extras.setdefault(cur, []), seen_extra, op, key, n, target, cur, plain)
            return True

        for num, name in _APPLY.findall(plain):
            hit = emit("apply", name, int(num)) or hit
        for num, name in _LEVEL.findall(plain):
            hit = emit("level", name, int(num)) or hit
        for num, name in _LEVEL2.findall(plain):
            hit = emit("level", name, int(num)) or hit
        for num, name in _REDUCE.findall(plain):
            hit = emit("reduce", name, int(num)) or hit
        for name, num in _REDUCE2.findall(plain):
            hit = emit("reduce", name, int(num)) or hit
        for num, name in _CONSUME.findall(plain):
            hit = emit("consume", name, int(num)) or hit
        for name, num in _APPLY_R.findall(plain):
            hit = emit("apply", name, int(num)) or hit
        for name, num in _LEVEL_R.findall(plain):
            hit = emit("level", name, int(num)) or hit
        for name, num in _REDUCE_R.findall(plain):
            hit = emit("reduce", name, int(num)) or hit
        for name, num in _CONSUME_R.findall(plain):
            hit = emit("consume", name, int(num)) or hit
        for name, sin in _CONVERT.findall(plain):
            key = canonical(name)
            if key:
                _add(bucket, seen, "convert", key, 0, target, cur, plain)
                bucket[-1]["sin"] = sin
                hit = True

        if hit:
            continue
        notes.append(plain)

    return {
        "coins": coins,
        "extras": extras,
        "cond": cond,
        "notes": notes,
        "unclashable": unclashable,
    }


def coin_ops(parsed: dict[str, Any], coin: int) -> list[dict[str, Any]]:
    """取某一枚硬币的效果（coin=0 是「使用时」）。"""
    return (parsed.get("coins") or {}).get(int(coin)) or []


def all_ops(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for coin in sorted((parsed.get("coins") or {})):
        out.extend(parsed["coins"][coin])
    return out


def extra_ops(parsed: dict[str, Any], coin: int | None = None) -> list[dict[str, Any]]:
    """七状态之外的记账项（芬芳 / 余香 / 花瓣 / 弹药-孤独）。coin=None 取全部。"""
    extras = parsed.get("extras") or {}
    if coin is not None:
        return list(extras.get(int(coin)) or [])
    out: list[dict[str, Any]] = []
    for key in sorted(extras):
        out.extend(extras[key])
    return out
