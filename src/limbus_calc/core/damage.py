"""边狱巴士伤害计算体系 —— 只用标准库，可脱离界面单测。

体系来自用户提供的公式图（2026-11-28），这里逐条落成函数：

    总伤害   = 硬币伤害 + 状态触发伤害 + 追加伤害
    硬币伤害 = 硬币数值 × 第一类乘算 × 第二类乘算 + 第一类加算 + 第二类加算

    第一类乘算 = 拼点胜利增伤 + 暴击增伤 + 攻防等级增伤
                 + 异想体观察等级增伤 + 物理抗性增伤 + 罪孽抗性增伤
    第二类乘算 = 进攻方（伤害强化 / 罪孽强化 / 攻击类型强化）
                 + 受击方（易损 / 罪孽易损 / 攻击类型易损）
                 - 受击方（守护 / 罪孽守护 / 攻击类型守护）

几条容易算错的地方，单独写成函数并在 tests 里锁住：
  * 攻防等级差不是加减法，是 d/(|d|+25)，差 25 才 +50%；
  * 抗性增伤是三段式，免疫（0）是 -50% 不是免伤；
  * 物理抗性数值有优先级：陷入混乱 > 抗性覆盖 > 基础抗性；
  * 拼点胜利增伤按「双方拼点次数 ×3%」，不是按胜利次数；
  * 第一类与第二类之间是乘算，内部是加算。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .formula import iround

#: 伤害类型
DAMAGE_TYPES = ("斩击", "突刺", "打击")

#: 罪孽
SINS = ("愤怒", "色欲", "怠惰", "暴食", "忧郁", "傲慢", "嫉妒")


# --------------------------------------------------------------------------
# 单项增伤
# --------------------------------------------------------------------------
def resist_bonus(value: float) -> float:
    """物理 / 罪孽抗性增伤（三段式）。

    value > 1  → value - 1
    value > 0  → (value - 1) * 0.5
    value <= 0 → -0.5          （免疫[x0] 是减半，不是免伤）
    """
    if value > 0:
        if value > 1:
            return value - 1.0
        return (value - 1.0) * 0.5
    return -0.5


def level_diff_bonus(atk_level: int, def_level: int) -> float:
    """攻防等级差增伤：d / (|d| + 25)，正负皆有。"""
    d = atk_level - def_level
    return d / (abs(d) + 25.0)


def clash_bonus(clash_count: int) -> float:
    """拼点胜利增伤：双方拼点次数 × 3%。"""
    return max(0, int(clash_count)) * 0.03


def crit_bonus(static_crit: float = 0.0, crit_multiplier: float = 0.0) -> float:
    """暴击增伤：(0.2 + 静态暴击修正) × (1 + 暴击倍率修正)。

    只在「必定暴击」的假设下计入；期望值模式下由调用方乘暴击率。
    """
    return (0.2 + static_crit) * (1.0 + crit_multiplier)


def observation_bonus(level: int, per_level: float = 0.03) -> float:
    """异想体观察等级增伤（每级 3%，可在 settings 里改）。"""
    return max(0, int(level)) * per_level


def phys_value(
    phys_res: float,
    stagger_level: int | None = None,
    stagger_add: float = 0.0,
    cover: list[float] | None = None,
    mult: float = 0.0,
    add: float = 0.0,
) -> float:
    """物理增伤数值：按优先级取一个数，再交给 resist_bonus 换算成增伤。

    优先级（高 → 低）：
      1. 陷入混乱：2 + (混乱等级 - 1) × 0.5 + 加算，可以大于 2
      2. 抗性覆盖：多来源取「最差」的那个（数值最低），区间 -2 ~ 2
      3. 基础抗性 × (1 + 乘算) + 加算，区间 -2 ~ 2
    """
    if stagger_level is not None:
        return 2.0 + (max(1, int(stagger_level)) - 1) * 0.5 + float(stagger_add)
    if cover:
        return clamp(min(cover), -2.0, 2.0)
    return clamp(phys_res * (1.0 + mult) + add, -2.0, 2.0)


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


# --------------------------------------------------------------------------
# 攻击 / 目标快照
# --------------------------------------------------------------------------
@dataclass
class Target:
    """受击方。"""

    damage_type: str = "斩击"
    sin: str = "忧郁"
    phys_res: float = 1.0
    sin_res: float = 1.0
    def_level: int = 0
    #: 状态带来的第二类增伤（易损类，正数代表受伤加成）
    vulnerable: float = 0.0
    sin_vulnerable: float = 0.0
    type_vulnerable: float = 0.0
    #: 守护类减伤（正数代表减伤）
    guard: float = 0.0
    sin_guard: float = 0.0
    type_guard: float = 0.0
    #: 物理增伤数值的三个来源
    stagger_level: int | None = None
    stagger_add: float = 0.0
    resist_cover: list[float] = field(default_factory=list)
    phys_mult: float = 0.0
    phys_add: float = 0.0


@dataclass
class Attacker:
    """进攻方。"""

    atk_level: int = 0
    clash_count: int = 0
    #: 本次攻击是否暴击（不暴击就不计暴击增伤）
    crit: bool = False
    crit_static: float = 0.0
    crit_multiplier: float = 0.0
    crit_rate: float = 1.0
    observation_level: int = 0
    damage_up: float = 0.0
    sin_damage_up: float = 0.0
    type_damage_up: float = 0.0


# --------------------------------------------------------------------------
# 第一类 / 第二类
# --------------------------------------------------------------------------
def first_class(atk: Attacker, tgt: Target, expect: bool = False) -> dict[str, float]:
    """第一类乘算增伤：逐项列出，最后给合计。"""
    crit = 0.0
    if atk.crit:
        crit = crit_bonus(atk.crit_static, atk.crit_multiplier)
        if expect:
            crit *= clamp(atk.crit_rate, 0.0, 1.0)
    items = {
        "拼点胜利": clash_bonus(atk.clash_count),
        "暴击": crit,
        "攻防等级差": level_diff_bonus(atk.atk_level, tgt.def_level),
        "观察等级": observation_bonus(atk.observation_level),
        "物理抗性": resist_bonus(
            phys_value(
                tgt.phys_res,
                tgt.stagger_level,
                tgt.stagger_add,
                tgt.resist_cover,
                tgt.phys_mult,
                tgt.phys_add,
            )
        ),
        "罪孽抗性": resist_bonus(tgt.sin_res),
    }
    items["合计"] = sum(items.values())
    return items


def second_class(atk: Attacker, tgt: Target) -> dict[str, float]:
    """第二类乘算增伤：进攻方加成 + 受击方易损 − 受击方守护。"""
    items = {
        "伤害强化": atk.damage_up,
        "罪孽强化": atk.sin_damage_up,
        "攻击类型强化": atk.type_damage_up,
        "易损": tgt.vulnerable,
        "罪孽易损": tgt.sin_vulnerable,
        "攻击类型易损": tgt.type_vulnerable,
        "守护": -tgt.guard,
        "罪孽守护": -tgt.sin_guard,
        "攻击类型守护": -tgt.type_guard,
    }
    items["合计"] = sum(items.values())
    return items


# --------------------------------------------------------------------------
# 硬币伤害 / 总伤害
# --------------------------------------------------------------------------
def coin_damage(
    coin_value: int,
    atk: Attacker,
    tgt: Target,
    first_add: float = 0.0,
    second_add: float = 0.0,
    expect: bool = False,
) -> dict[str, object]:
    """单枚硬币的伤害与拆解。

    硬币伤害 = 硬币数值 × (1 + 第一类) × (1 + 第二类) + 第一类加算 + 第二类加算
    三者都按四舍五入取整（游戏里没有小数）。
    """
    f = first_class(atk, tgt, expect)
    s = second_class(atk, tgt)
    raw = coin_value * (1.0 + f["合计"]) * (1.0 + s["合计"]) + first_add + second_add
    return {
        "coin": coin_value,
        "first": f,
        "second": s,
        "raw": raw,
        "damage": max(1, iround(raw)),
    }


def skill_damage(
    coins: list[int],
    atk: Attacker,
    tgt: Target,
    status_triggered: int = 0,
    extra: int = 0,
    expect: bool = False,
) -> dict[str, object]:
    """整个技能一回合的伤害（逐枚结算后相加）。

    总伤害 = Σ 硬币伤害 + 状态触发伤害 + 追加伤害
    """
    rows = [coin_damage(c, atk, tgt, expect=expect) for c in coins]
    coin_total = sum(r["damage"] for r in rows)
    return {
        "rows": rows,
        "coin_total": coin_total,
        "status_triggered": status_triggered,
        "extra": extra,
        "total": coin_total + status_triggered + extra,
    }


def rotation_damage(per_skill: dict[str, int], turns: int = 6) -> dict[str, int]:
    """一轮伤转 = 六回合：3 个 1 技能 + 2 个 2 技能 + 1 个 3 技能。

    per_skill 传 {"1": 伤害, "2": 伤害, "3": 伤害}，缺的按 0 计。
    """
    seq = ["1", "2", "1", "3", "2", "1"]
    total = 0
    for i, slot in enumerate(seq[:turns], start=1):
        total += int(per_skill.get(slot, 0))
    return {"total": total, "turns": turns, "average": iround(total / max(1, turns))}
