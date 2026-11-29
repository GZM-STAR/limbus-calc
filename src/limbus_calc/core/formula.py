"""伤害内核 —— 只用标准库，可脱离界面单测。

口径（按用户 2026-11-28 的实测口径修正）：

    基础点数 B      = 技能威力（卡面左侧的大字，不含修正值）
    硬币威力 CP     = wiki 硬币威力 + 条件加成（默认条件满足，按「最多+N」加满）
    第 i 枚硬币点数 = B + i × CP              （i 从 1 开始，正硬币累积）
    拼点值          = 最后一枚硬币点数（全正硬币时点得最高）
    单枚伤害        = 硬币点数 × (1 + 静态) × (1 + 动态)
    技能总伤害      = Σ 单枚伤害
例：余香·孤独 4 阶 1 技能 —— 威力 4 / 硬币威力 4(+2) = 6 / 2 枚 → 10、16，
    拼点 16，伤害 10+16 = 26（用户 2026-11-28 在游戏里核对过）。

伤害一律取整（四舍五入，没有小数）。
静态修正是敌我抗性、暴击、攻击等级差之和；动态修正是脆弱/拼点加成等。
两者乘算：wiki《Damage Formula》原文即 (1+静态)×(1+动态)。

**同步阶段（2026-11-29 用户口径）**：只算 4 阶，外加 3 阶作为对照；
1 / 2 阶不再参与计算，wiki 也没维护 1 阶（S3、S4 全 188 张都缺），
所以 `pick_tier` 只做精确匹配，**不再向下回退**——缺就如实标缺。
"""

from __future__ import annotations

import re
from typing import Any

from . import effects, statuses
from .effects import all_ops, parse_effects

#: 参与计算的同步阶段：4 阶为主，3 阶对照。1 / 2 阶不算。
TIER_ORDER = ("3", "4")
SUPPORTED_TIERS = ("3", "4")
DEFAULT_TIER = "4"

#: 界面文案：为什么只有这两档
TIER_NOTE = {
    "4": "4 阶（最高，188 张人格全有数据）",
    "3": "3 阶（对照用，11 个技能 wiki 没维护）",
}

#: 守备类技能（反击/格挡/闪避），不参与常规拉表
GUARD_TYPES = frozenset({"守备", "防御", "反击", "迎击", "格挡", "闪避"})


def _is_guard(skill_type: Any) -> bool:
    """判断是否守备技能。

    wiki 的 `type` 字段偶尔是脏值，例如「守备|4技能-突破=1」——纯 + 相邻参数被
    `_params()` 吞成了一格（辛克莱楔子事务所收尾人 S4）。所以按「以守备类词开头」判，
    避免它被算进攻击合计。
    """
    text = str(skill_type or "").strip()
    if not text:
        return False
    if text in GUARD_TYPES:
        return True
    head = text.split("|")[0].split("=")[0].strip()
    return head in GUARD_TYPES

#: wiki 硬币数与游戏卡面不一致时的修补表：{人格名: {槽号: 枚数}}
#: 目前为空 —— 余香·孤独 1 技能卡面写 ×3，但按用户实测点数是 10/16 两枚，
#: 说明卡面的 ×3 不是硬币枚数，wiki 的 2 枚才是对的。
COIN_COUNT_FIX: dict[str, dict[int, int]] = {}


def iround(x: float) -> int:
    """四舍五入取整（不用 Python 的银行家舍入）。"""
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def coin_count(skill: dict[str, Any], identity_name: str | None = None) -> int:
    """该技能的硬币枚数（含对 wiki 数据的修补）。"""
    base = int(skill.get("coin_count") or 0)
    slot = skill.get("slot")
    if identity_name and slot is not None:
        fix = COIN_COUNT_FIX.get(identity_name) or {}
        if int(slot) in fix:
            return int(fix[int(slot)])
    return base


def pick_tier(skill: dict[str, Any], want: str = DEFAULT_TIER) -> str | None:
    """精确取同步阶段；没有就是没有（不回退，避免 1 阶冒充 4 阶）。"""
    tiers = skill.get("tiers") or {}
    return want if want in tiers else None


def tier_info(skill: dict[str, Any], want: str = DEFAULT_TIER) -> dict[str, Any]:
    """这个技能在 want 阶段能不能用，不能用的话缺什么。"""
    tiers = skill.get("tiers") or {}
    have = [t for t in TIER_ORDER if t in tiers]
    if want in tiers:
        return {"tier": want, "available": True, "have": have, "note": ""}
    note = "wiki 未维护 %s 阶" % want if not have else "wiki 未维护 %s 阶（有 %s 阶）" % (
        want, "/".join(have))
    return {"tier": None, "available": False, "have": have, "note": note}


def coin_power_parts(skill: dict[str, Any], tier: str) -> dict[str, Any]:
    """拆开硬币威力：wiki 原始值 + 条件加成。

    「条件默认满足」时按上限加满：卡面写「每有 6 级 +1(最多 +2)」，就取 +2。
    """
    data = (skill.get("tiers") or {}).get(tier) or {}
    raw = int(data.get("coin_power") or 0)
    eff = parse_effects(data.get("effect"))
    cond = eff["cond"].get("power")
    bonus = 0
    if cond:
        cap = cond.get("cap")
        bonus = cap if cap is not None else cond["bonus"]
    return {"raw": raw, "bonus": bonus, "cap": (cond or {}).get("cap"), "text": (cond or {}).get("text")}


def base_point(skill: dict[str, Any], tier: str) -> int:
    """基础点数 = 技能威力（卡面左侧大字）。修正值 clash_mod 只做展示，不进点数和。"""
    data = (skill.get("tiers") or {}).get(tier) or {}
    return int(data.get("power") or 0)


def coin_values(
    skill: dict[str, Any],
    tier: str,
    identity_name: str | None = None,
    cond: bool = True,
    layers: dict[str, int] | None = None,
) -> list[int]:
    """展开每枚硬币的点数。

    两种硬币威力都真实存在（wiki 原文如此）：
    * 正硬币威力：首枚 = 威力 + 硬币威力，之后每枚再 + 硬币威力。
      例：余香·孤独 1 技能 威力 4 / 硬币威力 4(+2) → 10、16。
    * **负硬币威力**：首枚就是威力本身，之后每枚递减 |硬币威力|。
      例：辛克莱准执柄者 3 技能 威力 30 / 硬币威力 -12 → 30、18、6
      （gacha-data 与灰机 wiki 的「Power 30 · 3× -12」一致）。
    * 「最终威力 +N」只抬最后一枚（拼点值）。
    """
    count = coin_count(skill, identity_name)
    if count <= 0:
        return []
    parts = coin_power_parts(skill, tier)
    cp = parts["raw"] + (parts["bonus"] if cond else 0)
    base = base_point(skill, tier)
    if cp >= 0:
        values = [base + (i + 1) * cp for i in range(count)]
    else:
        values = [base + i * cp for i in range(count)]
    final = final_power_bonus(skill, tier, layers, cond)
    if final:
        values[-1] += final
    return values


def pct_multiplier(
    skill: dict[str, Any],
    tier: str,
    layers: dict[str, int] | None = None,
    cond: bool = True,
) -> dict[str, Any]:
    """技能自带的「造成的伤害 +N%」加伤。

    两种写法：
    * 固定加伤 —— 「攻击容量高于目标数时，每高 1 点伤害 +30%」→ 直接取 30%
    * 按层数 —— 「目标的芬芳层数每有 1 层，本技能造成伤害 +1%」→ 30 层就是 +30%
      层数从战斗模拟传进来（`layers`），没有就按 0 层算，绝不凭空编数字。
    """
    data = (skill.get("tiers") or {}).get(tier) or {}
    eff = parse_effects(data.get("effect"))
    counted = layers or {}
    total = 0
    parts: list[dict[str, Any]] = []
    for item in eff["cond"].get("damage_pct") or []:
        of = item.get("per_layer_of")
        if of:
            base = int(counted.get(of) or 0)
            got = item["pct"] * base
            parts.append({"pct": item["pct"], "of": of, "layers": base, "got": got,
                          "text": item["text"]})
        else:
            got = item["pct"] if cond else 0
            parts.append({"pct": item["pct"], "of": None, "layers": 0, "got": got,
                          "text": item["text"]})
        total += got
    return {"percent": total, "factor": 1.0 + total / 100.0, "parts": parts}


def final_power_bonus(
    skill: dict[str, Any],
    tier: str,
    layers: dict[str, int] | None = None,
    cond: bool = True,
) -> int:
    """「最终威力 +N」——只加在最后一枚硬币上。

    三种写法：
    * 直接 +N（条件满足时）
    * 余香·孤独 S5「全体目标芬芳层数之和每 5 层，最终威力 +1（最多 +6）」
    * 黎明浮士德「目标的烧伤强度与震颤强度之和每有 4 级，最终威力 +1（最多 +3）」
      —— 这里的「层」其实是对手身上那两个状态的**强度合计**，由 `layers` 传进来。
    """
    if not cond:
        return 0
    data = (skill.get("tiers") or {}).get(tier) or {}
    text = data.get("effect") or ""
    eff = parse_effects(text)
    item = eff["cond"].get("final_power")
    if not item:
        return 0
    bonus = int(item["bonus"])
    cap = item.get("cap")
    if "每" in (item.get("text") or "") and "芬芳" in (item.get("text") or ""):
        per = int(layers.get("芬芳") or 0) if layers else 0
        bonus = bonus * (per // 5)
    elif "强度之和每有" in (item.get("text") or ""):
        shown = item.get("text") or ""
        summed = _intensity_sum(shown, layers)
        per = _per_level(shown)
        if per:
            bonus = int(item["bonus"]) * (summed // per)
    if cap is not None:
        bonus = min(bonus, int(cap))
    return bonus


_STATUS_ALT = "|".join(statuses.ORDER)
_INTENSITY_SUM = re.compile(
    r"(" + _STATUS_ALT + r")强度与(" + _STATUS_ALT + r")强度之和每有\s*(\d+)\s*级"
)
_PER_LEVEL = re.compile(r"之和每有\s*(\d+)\s*级")


def _per_level(text: str) -> int:
    hit = _PER_LEVEL.search(text)
    return int(hit.group(1)) if hit else 0


def _intensity_sum(text: str, layers: dict[str, int] | None) -> int:
    """把「A 强度与 B 强度之和」里的两个状态名翻成层数表里的强度，加起来。"""

    hit = _INTENSITY_SUM.search(text)
    if not hit:
        return 0
    counted = layers or {}
    total = 0
    for raw in (hit.group(1), hit.group(2)):
        name = effects.label(raw.strip()) or raw.strip()
        total += int(counted.get(f"{name}强度") or counted.get(name) or 0)
    return total


def status_bundle(skill: dict[str, Any], tier: str) -> dict[str, Any]:
    """把该阶段的状态效果按「敌方 / 自身」分好，外加引爆与转化次数。

    返回：
        enemy : {状态名: {"layers": int, "intensity": int, "reduce": int}}
        self  : 同上（呼吸法 / 充能这类只作用于自己的）
        burst : 引爆次数（震颤引爆）
        convert: [{"name": 状态, "sin": 罪孽}] 按状态强度直接结算的伤害
    """
    data = (skill.get("tiers") or {}).get(tier) or {}
    eff = parse_effects(data.get("effect"))
    enemy: dict[str, dict[str, int]] = {}
    mine: dict[str, dict[str, int]] = {}
    burst = 0
    convert: list[dict[str, Any]] = []

    for op in all_ops(eff):
        name = op["name"]
        if not statuses.canonical(name):
            continue
        if op["op"] == "burst":
            burst += 1
            continue
        if op["op"] == "convert":
            convert.append({"name": name, "sin": op.get("sin") or ""})
            continue
        bucket = enemy if op["target"] == "enemy" else mine
        slot = bucket.setdefault(name, {"layers": 0, "intensity": 0, "reduce": 0})
        if op["op"] == "apply":
            slot["layers"] += int(op["n"])
        elif op["op"] == "level":
            slot["intensity"] += int(op["n"])
        elif op["op"] in ("reduce", "consume"):
            slot["reduce"] += int(op["n"])
    return {"enemy": enemy, "self": mine, "burst": burst, "convert": convert}


def layer_flow(skill: dict[str, Any], tier: str) -> dict[str, Any]:
    """这个技能是「赚层」还是「亏层」。

    只看敌方身上那五个负面状态：赚 = 施加层数，亏 = 减少/消耗层数；
    强度（级）单列，混在一起会看不懂。自身增益（呼吸法/充能）另算。
    """
    bundle = status_bundle(skill, tier)
    gained: dict[str, int] = {}
    spent: dict[str, int] = {}
    intensity: dict[str, int] = {}
    self_gained: dict[str, int] = {}

    for name, v in bundle["enemy"].items():
        if not statuses.is_debuff(name):
            continue
        if v["layers"]:
            gained[name] = v["layers"]
        if v["intensity"]:
            intensity[name] = v["intensity"]
        if v["reduce"]:
            spent[name] = v["reduce"]
    for name, v in bundle["self"].items():
        if v["layers"] - v["reduce"]:
            self_gained[name] = v["layers"] - v["reduce"]

    net = sum(gained.values()) - sum(spent.values())
    if net > 0:
        label = "赚 %d 层" % net
    elif net < 0:
        label = "亏 %d 层" % (-net)
    else:
        label = "持平" if (gained or spent) else "—"
    return {
        "gained": gained,
        "spent": spent,
        "intensity": intensity,
        "self": self_gained,
        "net": net,
        "label": label,
        "burst": bundle["burst"],
        "convert": bundle["convert"],
    }


def dot_of(skill: dict[str, Any], tier: str) -> list[dict[str, Any]]:
    """该阶段会给敌方挂上的、会掉血的持续状态（沉沦按用户口径算 DOT）。"""
    bundle = status_bundle(skill, tier)
    out: list[dict[str, Any]] = []
    for name in statuses.DEBUFFS:
        v = bundle["enemy"].get(name)
        if not v:
            continue
        rule = statuses.rule_of(name)
        out.append({
            "name": name,
            "layers": max(0, v["layers"] - v["reduce"]),
            "intensity": v["intensity"],
            "damage": rule.damage if rule else "",
            "dot": bool(rule and statuses.is_dot(name)),
        })
    return out


def skill_row(
    skill: dict[str, Any],
    tier: str,
    static: float = 0.0,
    dynamic: float = 0.0,
    identity_name: str | None = None,
    cond: bool = True,
    layers: dict[str, int] | None = None,
) -> dict[str, Any]:
    """单个技能的一行结果（伤害取整数）。"""
    data = (skill.get("tiers") or {}).get(tier) or {}
    values = coin_values(skill, tier, identity_name, cond, layers)
    pct = pct_multiplier(skill, tier, layers, cond)
    mult = (1.0 + static) * (1.0 + dynamic) * pct["factor"]
    per_coin = [iround(max(1, v) * mult) for v in values]
    eff = parse_effects(data.get("effect"))
    parts = coin_power_parts(skill, tier)
    return {
        "slot": skill.get("slot"),
        "name": skill.get("name", ""),
        "type": skill.get("type", ""),
        "sin": skill.get("sin", ""),
        "attack_weight": skill.get("attack_weight"),
        "coin_count": coin_count(skill, identity_name),
        "clash_mod": skill.get("clash_mod") or 0,
        "power": data.get("power"),
        "coin_power": parts["raw"],
        "coin_power_eff": parts["raw"] + (parts["bonus"] if cond else 0),
        "cond_bonus": parts["bonus"] if cond else 0,
        "cond_text": parts["text"],
        "final_power": final_power_bonus(skill, tier, layers, cond),
        "dmg_pct": pct["percent"],
        "dmg_pct_parts": pct["parts"],
        "base": base_point(skill, tier),
        "coins": values,
        "clash": max(values) if values else None,
        "sum": sum(values),
        "damage_base": sum(values),
        "damage": sum(per_coin),
        "damage_per_coin": per_coin,
        "dot": dot_of(skill, tier),
        "flow": layer_flow(skill, tier),
        "statuses": status_bundle(skill, tier),
        "effects": eff["coins"],
        "extras": eff["extras"],
        "cond_notes": eff["cond"],
        "effect_notes": eff["notes"],
        "unclashable": eff["unclashable"],
        "is_guard": _is_guard(skill.get("type")),
        "tier": tier,
    }


def summarize_identity(
    identity: dict[str, Any],
    tier: str = DEFAULT_TIER,
    static: float = 0.0,
    dynamic: float = 0.0,
    cond: bool = True,
) -> dict[str, Any]:
    """整张人格报告：每个技能一行 + 合计 + 缺失阶段。"""
    name = identity.get("name")
    rows: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for skill in identity.get("skills") or []:
        info = tier_info(skill, tier)
        if not info["available"]:
            missing.append({
                "slot": skill.get("slot"),
                "name": skill.get("name", ""),
                "note": info["note"],
            })
            continue
        rows.append(skill_row(skill, info["tier"], static, dynamic, name, cond))

    attack = [r for r in rows if not r["is_guard"]]
    guard = [r for r in rows if r["is_guard"]]
    return {
        "id": identity.get("id"),
        "name": identity.get("name"),
        "sinner": identity.get("sinner", ""),
        "tier": tier,
        "tier_note": TIER_NOTE.get(tier, ""),
        "supported_tiers": list(SUPPORTED_TIERS),
        "multiplier": round((1.0 + static) * (1.0 + dynamic), 4),
        "rows": rows,
        "attack_rows": len(attack),
        "guard_rows": len(guard),
        "missing": missing,
        "total_damage": sum(r["damage"] for r in attack),
        "total_sum": sum(r["sum"] for r in attack),
        "status_rules": statuses.public(),
    }
