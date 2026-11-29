"""七种状态的叠加 / 损失规则 —— 全项目的状态口径只在这里定义。

**数据来源**：灰机 wiki `Data:Buff.tabx`（2026-11-29 抓取，1720 行），
逐条抄 desc 原文，再翻译成「什么时候掉层、掉哪一层、掉多少血」：

    呼吸法 Breath       正面  下{1}次攻击命中时有 {0}×5% 概率暴击
    充能   Charge       正面  技能资源，最大 20 层；回合结束时层数 -1
    震颤   Vibration    负面  受到「震颤引爆」时混乱阈值前移 = 强度（层数 = 持续回合）
    破裂   Burst        负面  下{1}次被攻击时额外受到{0}点固定伤害
    沉沦   Sinking      负面  下{1}次被攻击时额外受到{0}点固定理智伤害
                             （没有理智值的目标改为受到忧郁属性伤害）
    烧伤   Combustion   负面  回合结束时受到{0}点固定伤害，持续{1}回合
    流血   Laceration   负面  下{1}次掷出硬币时受到{0}点固定伤害

读法固定为：**强度（= 级）= 每次触发吃多少伤害，层数 = 还能触发几次**。
用户 2026-11-29 的口径：沉沦按 DOT 算（项目里没有理智值，按 desc 的
「没有理智值的目标则受到忧郁属性伤害」结算成体力伤害）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: 界面上的固定顺序：先正面后负面，和游戏状态栏一致
ORDER: tuple[str, ...] = ("呼吸法", "充能", "震颤", "破裂", "沉沦", "烧伤", "流血")

#: 需要「叠给敌人」的五个负面状态 —— 叠层手的判定就看这五个
DEBUFFS: tuple[str, ...] = ("震颤", "破裂", "沉沦", "烧伤", "流血")

#: 自身资源，不参与敌方叠层统计
SELF_BUFFS: tuple[str, ...] = ("呼吸法", "充能")


@dataclass(frozen=True)
class Rule:
    """一条状态的完整口径。"""

    key: str            # 中文名（项目内唯一标识）
    en: str             # wiki 的 buffid
    polarity: str       # 正面 / 负面
    trigger: str        # 命中时 / 回合结束时 / 掷硬币时 / 引爆时 / 不触发
    decay: str          # 触发-1 / 回合-1 / 不衰减
    damage: str         # 无 / 体力 / 理智 / 混乱
    cap: int | None     # 层数上限（None = 不设限）
    desc: str           # 一句话口径，直接显示在界面上
    alias: tuple[str, ...] = ()

    @property
    def is_debuff(self) -> bool:
        return self.polarity == "负面"

    @property
    def dots(self) -> bool:
        """会不会真的掉体力（充能/呼吸法/震颤不算）。"""
        return self.damage == "体力"


RULES: dict[str, Rule] = {
    "呼吸法": Rule(
        key="呼吸法", en="Breath", polarity="正面",
        trigger="命中时", decay="不衰减", damage="无", cap=None,
        desc="暴击率 = 强度 × 5%，层数 = 能暴击几次；暴击时层数 -1",
        alias=("Poise", "呼吸", "呼吸法"),
    ),
    "充能": Rule(
        key="充能", en="Charge", polarity="正面",
        trigger="不触发", decay="回合-1", damage="无", cap=20,
        desc="技能资源，最大 20 层；回合结束时层数 -1",
        alias=("Charge",),
    ),
    "震颤": Rule(
        key="震颤", en="Vibration", polarity="负面",
        trigger="引爆时", decay="回合-1", damage="混乱", cap=None,
        desc="被「震颤引爆」时混乱阈值前移 = 强度；层数 = 持续回合",
        alias=("Vibration", "Tremor"),
    ),
    "破裂": Rule(
        key="破裂", en="Burst", polarity="负面",
        trigger="命中时", decay="触发-1", damage="体力", cap=None,
        desc="每次被命中额外受到「强度」点固定伤害，层数 -1",
        alias=("Rupture", "Burst"),
    ),
    "沉沦": Rule(
        key="沉沦", en="Sinking", polarity="负面",
        trigger="命中时", decay="触发-1", damage="理智", cap=None,
        desc="每次被命中额外受到「强度」点理智伤害（无理智的目标 → 忧郁属性伤害）",
        alias=("Sinking",),
    ),
    "烧伤": Rule(
        key="烧伤", en="Combustion", polarity="负面",
        trigger="回合结束时", decay="回合-1", damage="体力", cap=None,
        desc="回合结束时受到「强度」点固定伤害，层数 = 剩余回合",
        alias=("Burn", "Combustion"),
    ),
    "流血": Rule(
        key="流血", en="Laceration", polarity="负面",
        trigger="掷硬币时", decay="触发-1", damage="体力", cap=None,
        desc="目标每次掷出硬币受到「强度」点固定伤害，层数 -1",
        alias=("Bleed", "Laceration", "出血"),
    ),
}

_ALIAS: dict[str, str] = {}
for _key, _rule in RULES.items():
    _ALIAS[_key] = _key
    for _a in _rule.alias:
        _ALIAS.setdefault(_a, _key)


def canonical(name: str | None) -> str | None:
    """任意写法（中文 / 英文 buffid / 简称）→ 规范中文名；不认识的返回 None。"""
    if not name:
        return None
    text = str(name).strip()
    return _ALIAS.get(text)


def rule_of(name: str | None) -> Rule | None:
    key = canonical(name)
    return RULES.get(key) if key else None


def is_debuff(name: str | None) -> bool:
    rule = rule_of(name)
    return bool(rule and rule.is_debuff)


def is_dot(name: str | None) -> bool:
    """会掉体力的状态（沉沦按用户口径也算进来）。"""
    key = canonical(name)
    return key in ("破裂", "沉沦", "烧伤", "流血")


def public() -> list[dict[str, Any]]:
    """给界面用的规则表。"""
    out: list[dict[str, Any]] = []
    for key in ORDER:
        rule = RULES[key]
        out.append({
            "key": rule.key,
            "en": rule.en,
            "polarity": rule.polarity,
            "trigger": rule.trigger,
            "decay": rule.decay,
            "damage": rule.damage,
            "cap": rule.cap,
            "desc": rule.desc,
            "is_debuff": rule.is_debuff,
        })
    return out
