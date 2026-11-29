"""人格「实用价值」画像。

拉表算出来的总伤是「条件全满足 + 拼点全赢」的上限值，实战里打不出来 —— 这个模块
把上限和现实之间的距离量化，回答三个问题：

1. 这个人的理论上限有多高？（敌方拼点 0 = 我方全胜）
2. 在真实拼点压力下还剩多少？（拼点 14 / 18 两档）
3. 剩下的部分是靠什么打出来的？（起爆快 / 慢热 / 吃拼点 / 吃队友铺场）

只做量化，不做主观打分：四项指标各自给百分位，权重放在 `WEIGHTS` 里，谁想改就改。
"""
from __future__ import annotations

import re
from typing import Any

from . import battle, formula, effects

# 三个场景：常规、短战（3 回合，看起爆）、压力（敌方拼点 18，看稳不稳）
SCENARIOS: dict[str, dict[str, int]] = {
    "normal": {"turns": 6, "clash": 14, "enemy_hp": 2000},
    "short": {"turns": 3, "clash": 14, "enemy_hp": 900},
    "stress": {"turns": 6, "clash": 18, "enemy_hp": 2000},
    "theory": {"turns": 6, "clash": 0, "enemy_hp": 2000},
}

# 综合分权重：伤害占大头，其余三项是「打折项」
WEIGHTS: dict[str, float] = {
    "damage": 0.50,   # 常规场景总伤
    "reach": 0.20,    # 达成率（现实 / 理论）
    "startup": 0.15,  # 启动速度（打到自己巅峰单回合伤害要几回合）
    "stability": 0.15,  # 压力场景下的存活能力（1 - 拼点失败率）
}

FEATURES: tuple[str, ...] = ("damage", "reach", "startup", "stability")


def _axis(turns: int) -> list[str]:
    """标准轴：6/8/10 有现成的，其余按 1-2-1-3 循环补齐。"""
    if turns in battle.STANDARD_AXES:
        return list(battle.STANDARD_AXES[turns])
    pattern = ["1", "2", "1", "3"]
    return [pattern[i % 4] for i in range(turns)]


def _run(identity: dict[str, Any], tier: str, static: float, dynamic: float,
         cond: bool, spec: dict[str, int]) -> dict[str, Any]:
    return battle.simulate(
        identity,
        _axis(spec["turns"]),
        tier=tier,
        static=static,
        dynamic=dynamic,
        enemy_clash=spec["clash"],
        enemy_hp=spec["enemy_hp"],
        cond=cond,
    )


#: 给「队友」上东西的措辞
SUPPORT_WORDS = ("友方", "队友", "我方", "全体", "其他罪人")
#: 只认增伤类收益（回复/护盾/理智/资源不算「辅助 C」）
SUPPORT_GAINS = ("伤害", "威力", "攻击容量", "暴击")
#: 收益必须落在同一句里，且带数值或增量措辞
SUPPORT_VERBS = ("提升", "增加", "提高", "额外", "+")
SENTENCE_SPLIT = re.compile(r"[。；;\n]")
TYPES = ("输出手", "拼点手", "dot手", "辅助C")
TYPE_NOTE = {
    "输出手": "直伤高、总伤靠前，站桩就能打出伤害",
    "拼点手": "拼点上限高，靠抢拼点压制对手、给队伍开门",
    "dot手": "伤害主要来自状态持续伤害（破裂/沉沦/烧伤/流血）",
    "辅助C": "被动能给体系队友上增伤/增益，自带团队价值",
}


def clash_ceiling(identity: dict[str, Any], tier: str = "4") -> int:
    """拼点上限：四阶所有技能里最高的那枚硬币点数。"""
    best = 0
    for skill in identity.get("skills") or []:
        data = (skill.get("tiers") or {}).get(tier)
        if not data:
            continue
        values = formula.coin_values(skill, tier)
        if values:
            best = max(best, max(values))
    return best


def support_tags(identity: dict[str, Any], groups: dict[str, Any]) -> dict[str, Any]:
    """辅助 C 判定：被动里有没有**给队友增伤**。

    被动表的键是「罪人|人格代号」（代号是短名，比如「余香」），按罪人 + 代号前缀匹配；
    再把描述切成句子，同一句里同时出现「友方/队友/全体…」「伤害/威力/攻击容量/暴击」
    与增量措辞（提升/增加/额外/±N）才算。回复、护盾、理智、资源流转不算增伤。
    """
    name = str(identity.get("name") or "")
    sinner = str(identity.get("sinner") or "")
    picked: list[dict[str, Any]] = []
    for key, items in (groups or {}).items():
        head, _, code = key.partition("|")
        if head != sinner or not code or code not in name:
            continue
        if picked and len(code) < picked[0].get("_len", 0):
            continue
        picked = [{**it, "_len": len(code)} for it in (items or [])]
    hits: list[str] = []
    for item in picked:
        text = " ".join(str(item.get(k) or "") for k in ("desc", "desc2", "condition", "trigger"))
        for sentence in SENTENCE_SPLIT.split(text):
            if not any(w in sentence for w in SUPPORT_WORDS):
                continue
            if not any(w in sentence for w in SUPPORT_GAINS):
                continue
            if not (any(w in sentence for w in SUPPORT_VERBS) or re.search(r"[+＋]\s*\d", sentence)
                    or re.search(r"\d+\s*%", sentence)):
                continue
            hits.append(str(item.get("name") or ""))
            break
    return {"support": bool(hits), "names": hits[:3], "count": len(hits)}


STARTUP_RATIO = 0.7


def startup_turn_of(item: dict[str, Any]) -> int:
    """启动回合（第几回合达到巅峰单回合伤害的 70%）。"""
    return int(item.get("startup_turn") or 99)


def condition_load(identity: dict[str, Any], tier: str = "4") -> dict[str, Any]:
    """条件负载：多少条技能要靠「若…」或按层数加成才吃得满。"""
    total = gated = 0
    for skill in identity.get("skills") or []:
        data = (skill.get("tiers") or {}).get(tier)
        if not data:
            continue
        total += 1
        cond = effects.parse_effects(data.get("effect") or "")["cond"]
        if cond["power"] or cond["final_power"] or cond["damage_pct"]:
            gated += 1
    return {"gated": gated, "total": total, "ratio": (gated / total) if total else 0.0}


def profile(identity: dict[str, Any], tier: str = "4", static: float = 0.15,
            dynamic: float = 0.0, cond: bool = True,
            groups: dict[str, Any] | None = None) -> dict[str, Any]:
    """一个人格的四场景画像 + 派生指标。"""
    theory = _run(identity, tier, static, dynamic, cond, SCENARIOS["theory"])
    normal = _run(identity, tier, static, dynamic, cond, SCENARIOS["normal"])
    short = _run(identity, tier, static, dynamic, cond, SCENARIOS["short"])
    stress = _run(identity, tier, static, dynamic, cond, SCENARIOS["stress"])

    top = theory["total_damage"]
    real = normal["total_damage"]
    turns = max(1, stress["turns"])
    stable = 1.0 - stress["clash_lost"] / turns
    # 启动速度：先看本人格每回合伤害曲线，找到「巅峰单回合」，
    # 再往回数——第几个回合就达到巅峰的 STARTUP_RATIO 倍，就是启动回合。
    curve = [(r.get("direct") or 0) + (r.get("dot") or 0) for r in normal["rows"]]
    peak = max(curve) if curve else 0
    span = max(1, len(curve) - 1)
    startup_turn = len(curve) or 1
    for i, value in enumerate(curve, 1):
        if peak and value >= STARTUP_RATIO * peak:
            startup_turn = i
            break
    # 第 1 回合就巅峰 = 1.0；拖到最后一回合 = 0.0
    startup = (len(curve) - startup_turn) / span if curve else 0.0
    load = condition_load(identity, tier)
    support = support_tags(identity, groups or {})

    return {
        "id": identity.get("id", ""),
        "name": identity.get("name", ""),
        "tier": tier,
        "theory": top,
        "damage": real,
        "short": short["total_damage"],
        "stress": stress["total_damage"],
        # reach = 压力场景（敌方拼点 18）还能保住理论值的多少
        "reach": (stress["total_damage"] / top) if top else 0.0,
        "reach_normal": (real / top) if top else 0.0,
        "clash_risk": 1.0 - stable,
        "startup": startup,
        "startup_turn": startup_turn,
        "peak_turn_damage": peak,
        "stability": stable,
        "dot_share": normal["dot_share"],
        "layers_per_turn": normal["layers_per_turn"],
        "cond_load": load["ratio"],
        "cond_gated": load["gated"],
        "cond_total": load["total"],
        "unclashable": normal["unclashable"],
        "followups": normal["followups"],
        "clash": clash_ceiling(identity, tier),
        "crit_used": normal.get("crit_used") or 0,
        "crit_damage": normal.get("crit_damage") or 0,
        "support": support["support"],
        "support_names": support["names"],
    }


def verdict(item: dict[str, Any], parts: dict[str, float] | None = None) -> dict[str, str]:
    """给画像配一句人话：理论怪 / 吃拼点 / 要铺场 / 慢热 / 稳吃满。

    `parts` 是四项指标的池内百分位；不给就退回绝对阈值（单张查询时用）。
    """
    parts = parts or {
        "damage": 0.5,
        "reach": item["reach"],
        "startup": item["startup"],
        "stability": item["stability"],
    }
    reach, startup, risk = item["reach"], item["startup"], item["clash_risk"]
    if parts["reach"] >= 0.6 and parts["startup"] >= 0.55:
        kind, label = "stable", "稳吃满"
    elif parts["reach"] <= 0.35 and parts["stability"] <= 0.55:
        kind, label = "fragile", "吃拼点"
    elif parts["reach"] <= 0.4:
        kind, label = "setup", "要铺场"
    elif parts["startup"] <= 0.35:
        kind, label = "slow", "慢热"
    else:
        kind, label = "normal", "常规"
    notes = []
    if item["theory"] and item["theory"] - item["stress"] >= 60:
        notes.append(f"理论上限 {item['theory']}，敌方拼点 18 时只剩 {item['stress']}")
    if risk >= 0.5:
        notes.append(f"拼点压力下失败率 {risk * 100:.0f}%")
    if item["cond_load"] >= 0.9:
        notes.append("几乎每个技能都要条件加成才吃满")
    if startup_turn_of(item) <= 2:
        notes.append(f"第 {startup_turn_of(item)} 回合就到自己的巅峰节奏")
    if item["followups"]:
        notes.append(f"被动追击 {item['followups']} 次已计入")
    return {"kind": kind, "label": label, "note": "；".join(notes) or "指标接近全场中位"}


def _percentile(value: float, pool: list[float]) -> float:
    """比它低的比例（0~1），和 battle._rank 同一口径。"""
    if not pool:
        return 0.5
    lower = sum(1 for v in pool if v < value)
    return lower / len(pool)


def score_rows(rows: list[dict[str, Any]], weights: dict[str, float] | None = None) -> list[dict[str, Any]]:
    """把一批画像按百分位合成综合分（0~100），返回新列表（不改入参）。"""
    weights = weights or WEIGHTS
    total_w = sum(weights.values()) or 1.0
    pools = {k: [r[k] for r in rows] for k in FEATURES}
    out = []
    for row in rows:
        item = dict(row)
        parts = {k: _percentile(row[k], pools[k]) for k in FEATURES}
        item["score"] = round(
            100.0 * sum(parts[k] * weights[k] for k in FEATURES) / total_w, 1
        )
        item["score_parts"] = {k: round(v, 3) for k, v in parts.items()}
        item["verdict"] = verdict(row, parts)
        out.append(item)
    return out

def classify_types(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """四类判定：输出手 / 拼点手 / dot 手 / 辅助 C。

    每类先算池内百分位：
      输出手 = 现实总伤分位（持续占比过高时打折）
      拼点手 = 拼点上限分位
      dot 手 = 持续伤害分位与持续占比取大
      辅助 C = 被动里给队友增伤（命中即 0.80，够进标签）
    主类型取最高分，并列按 TYPES 顺序；≥0.70 的一并进 tags。
    """
    if not rows:
        return []
    damage_pool = [r.get("damage") or 0 for r in rows]
    clash_pool = [r.get("clash") or 0 for r in rows]
    dot_pool = [r.get("dot") or 0 for r in rows]
    out = []
    for row in rows:
        item = dict(row)
        dot_share = float(row.get("dot_share") or 0.0)
        scores = {
            "输出手": _percentile(row.get("damage") or 0, damage_pool) * (1.0 - min(dot_share, 0.6)),
            "拼点手": _percentile(row.get("clash") or 0, clash_pool),
            "dot手": max(_percentile(row.get("dot") or 0, dot_pool), dot_share),
            "辅助C": 0.80 if row.get("support") else 0.0,
        }
        tags = [t for t in TYPES if scores[t] >= 0.70]
        # 主类型只看伤害向三维；辅助 C 是附加价值，只有伤害与拼点都平庸时才当主类型
        main = max(("输出手", "拼点手", "dot手"), key=lambda t: (scores[t], -TYPES.index(t)))
        if scores["辅助C"] and scores[main] < 0.45:
            item["type"] = "辅助C"
        else:
            item["type"] = main if scores[main] > 0 else "输出手"
        item["type_note"] = TYPE_NOTE[item["type"]]
        item["type_scores"] = {k: round(v, 3) for k, v in scores.items()}
        item["tags"] = tags or [item["type"]]
        out.append(item)
    return out
