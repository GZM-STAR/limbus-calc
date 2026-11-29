"""一场战斗的状态模拟 —— 判断这张人格是「输出手」还是「叠层手」。

为什么要这一层：单技能拉表只能告诉你「这一下打多少」，看不出这张人格
在 6 回合里把敌方身上的状态堆到多高、这些血是靠直伤掉的还是靠持续伤害掉的。
所以这里把时间轴拉成 6 回合，逐回合跑：

    拼点 → 命中结算直伤 → 按币序施加状态 → 触发型状态（破裂/沉沦）立刻掉血
    → 敌方行动（流血触发） → 回合末（烧伤掉血、层数衰减、充能 -1）

建模范围（按用户 m00102 第 4 条：先搭基础框架）：
- 不算被动、不算 E.G.O、不算守备转 3 技能这类**技能转化**，只按顺序用行动槽里的技能。
- 呼吸法只影响暴击率，这里不掷暴击（要的是可复现的期望值），单独给出暴击概率。
- 震颤按官方口径**只压混乱阈值、不掉血**，所以它不进伤害，只计「混乱前移」。
- 沉沦按用户口径算 DOT（打击时掉理智，无理智单位吃忧郁伤害）。
- 充能回合末 -1、上限 20；呼吸法不衰减。

输出给界面的东西：逐回合明细 + 直伤/持续伤分开 + 峰值层数 + 在全体 188 张
人格里的百分位，最后据此判「输出手 / 叠层手 / 两者都行 / 平稳」。
"""

from __future__ import annotations

from typing import Any, Iterable

from . import damage, effects, statuses
from .formula import DEFAULT_TIER, coin_values, iround, pick_tier, skill_row

#: 6 回合默认行动槽（1-2-1-3-2-1）；8/10 回合版本见 STANDARD_AXES
STANDARD_AXES: dict[int, list[str]] = {
    6: ["1", "2", "1", "3", "2", "1"],
    8: ["1", "2", "1", "3", "1", "2", "1", "3"],
    10: ["1", "2", "1", "3", "1", "2", "1", "3", "2", "1"],
}

#: 追击 / 装填规则（按人格 id）。被动不是通用公式，只能一条条写死：
#: 余香·孤独「未曾满足的空虚」——关卡开始 6 发弹药-孤独；
#: 弹药 >= 1 且敌方理智 < -40 或陷入混乱时，用 S1「砰。砰。」单方面追击（每回合 1 次）；
#: 自身攻击结束时弹药 = 0，则用「无尽的故事」攻击并重新装填（wiki 无该技能数值，只记账）。
FOLLOWUP: dict[str, dict[str, Any]] = {
    "良秀脑叶公司E.G.O_余香·孤独": {
        "ammo": "弹药-孤独",
        "start": 6,
        "slot": "1",
        "per_turn": 1,
        "refill_name": "无尽的故事",
        "note": "敌方理智<-40 或混乱时追击 S1；弹药耗尽后改用「无尽的故事」并装填",
    },
}

#: 触发型状态：命中时消耗一层层数、按强度掉血
BREATH = "呼吸法"
ON_HIT_TRIGGER = ("破裂", "沉沦")
#: 回合末触发
ON_TURN_END_TRIGGER = ("烧伤",)
#: 敌方掷硬币时触发
ON_ENEMY_COIN_TRIGGER = ("流血",)

MAX_LAYERS = 99


def _blank() -> dict[str, int]:
    return {"layers": 0, "intensity": 0}


def _add(state: dict[str, dict[str, int]], name: str, layers: int = 0, intensity: int = 0) -> None:
    slot = state.setdefault(name, _blank())
    slot["layers"] = max(0, slot["layers"] + layers)
    slot["intensity"] = max(0, slot["intensity"] + intensity)


def _skill_by_slot(identity: dict[str, Any], slot: str) -> dict[str, Any] | None:
    for skill in identity.get("skills") or []:
        if str(skill.get("slot")) == str(slot):
            return skill
    return None


def simulate(
    identity: dict[str, Any],
    sequence: Iterable[str] | None = None,
    tier: str = DEFAULT_TIER,
    static: float = 0.0,
    dynamic: float = 0.0,
    enemy_clash: int = 10,
    enemy_hp: int = 2000,
    cond: bool = True,
    enemy_coins: int = 1,
    decay: bool = True,
) -> dict[str, Any]:
    """跑一场 6 回合（或自定义序列）的战斗，返回逐回合与合计。"""
    axis = [str(s).strip() for s in (STANDARD_AXES[6] if sequence is None else sequence)]
    mult = (1.0 + static) * (1.0 + dynamic)

    enemy = {name: _blank() for name in statuses.DEBUFFS}
    mine = {name: _blank() for name in statuses.SELF_BUFFS}

    rule = FOLLOWUP.get(str(identity.get("id") or ""))
    ammo_name = str(rule["ammo"]) if rule else ""
    ammo = int(rule["start"]) if rule else 0
    followups = 0
    refills = 0
    done_turns: set[int] = set()

    def layers_now() -> dict[str, int]:
        """当前层数（敌方 + 自身），给「每层 +N%」这类条件加伤用。"""
        out = {name: v["layers"] for name, v in enemy.items() if v["layers"]}
        for name, v in mine.items():
            if v["layers"]:
                out[name] = out.get(name, 0) + v["layers"]
        return out

    rows: list[dict[str, Any]] = []
    direct_total = 0
    dot_total = 0
    hp = int(enemy_hp)
    kill_turn: int | None = None
    clash_lost = 0
    unclashable_hits = 0
    applied_layers = 0
    applied_intensity = 0
    peak_layers = 0
    confusion_shift = 0
    crit_chance = 0.0
    breath_used = 0
    breath_extra = 0.0
    crit_credit = 0.0
    events: list[dict[str, Any]] = []
    event_seq = [0]
    current: dict[str, Any] = {"evs": None}

    def ev(kind: str, **kw: Any) -> None:
        """记一条结算流水。

        界面要靠这个顺序还原「这一手到底发生了什么」：拼点 → 逐枚硬币 →
        每枚硬币上的状态施加 / 消耗 / 引爆 → 命中触发的持续伤害 → 回合末。
        所以每一条都带 `seq`（全局流水号）和 `turn`。
        """
        event_seq[0] += 1
        item: dict[str, Any] = {"seq": event_seq[0], "kind": kind}
        item.update(kw)
        events.append(item)
        if current["evs"] is not None:
            current["evs"].append(item)

    def end_turn(detail: dict[str, Any], turn: int) -> None:
        """跑完回合末三件事，并落一条 `turn_end` 流水。"""
        _end_of_turn(enemy, mine, detail, enemy_coins, decay)
        ev("turn_end", turn=turn, enemy=detail.get("snapshot") or {},
           dot=detail.get("dot", 0))

    def _with_breath(value: int) -> float:
        """呼吸法：每命中一枚硬币消耗 1 层，按「强度×5%」概率暴击（暴击 +20% 伤害）。

        期望口径：不掷骰，直接把「概率 × 暴击增伤」加进这一枚的伤害。
        呼吸法层数就是这个技能能吃几次暴击，所以层数用完就恢复原值。
        """
        nonlocal breath_used, breath_extra
        breath = mine[BREATH]
        if breath["layers"] < 1 or breath["intensity"] <= 0:
            return float(value)
        chance = min(1.0, breath["intensity"] * 0.05)
        breath["layers"] -= 1
        breath_used += 1
        extra = value * chance * damage.crit_bonus()
        breath_extra += extra
        return value + extra

    for turn, slot in enumerate(axis, 1):
        current["evs"] = []
        skill = _skill_by_slot(identity, slot)
        detail: dict[str, Any] = {
            "turn": turn,
            "slot": slot,
            "name": "",
            "clash": None,
            "win": False,
            "direct": 0,
            "dot": 0,
            "dmg_kind": {},
            "skip": "",
            "status_delta": {},
            "snapshot": {},
            "events": current["evs"],
        }
        if skill is None:
            detail["skip"] = "空槽未填" if not slot else "该行动槽没有技能"
            end_turn(detail, turn)
            rows.append(detail)
            continue

        real_tier = pick_tier(skill, tier)
        if real_tier is None:
            detail["skip"] = "wiki 未维护 %s 阶" % tier
            end_turn(detail, turn)
            rows.append(detail)
            continue

        row = skill_row(skill, real_tier, static, dynamic, identity.get("name"), cond, layers_now())
        detail["name"] = row["name"]
        detail["coins"] = row["coins"]
        detail["sin"] = row["sin"]
        detail["clash"] = row["clash"]
        win = bool(row["unclashable"]) or (row["clash"] is not None and row["clash"] >= enemy_clash)
        detail["win"] = win
        detail["unclashable"] = bool(row["unclashable"])
        if row["unclashable"]:
            unclashable_hits += 1
        ev("clash", turn=turn, slot=slot, name=row["name"], clash=row["clash"],
           enemy=enemy_clash, win=win, unclashable=bool(row["unclashable"]))

        delta: dict[str, int] = {}
        turn_direct = 0
        turn_dot = 0

        if not win:
            clash_lost += 1
            end_turn(detail, turn)
            direct_total += 0
            dot_total += detail["dot"]
            hp = max(0, hp - detail["dot"])
            peak_layers = max(peak_layers, max((enemy[n]["layers"] for n in statuses.DEBUFFS), default=0))
            rows.append(detail)
            if hp <= 0 and kill_turn is None:
                kill_turn = turn
                break
            continue

        # —— 守备回合：不攻击，但「回合结束时」的自身资源照常结算 ——
        if row.get("is_guard"):
            detail["win"] = None
            detail["note"] = "守备"
            for op in row["effects"].get(0, []):
                _apply_op(op, enemy, mine, delta)
            for op in (row.get("extras") or {}).get(0, []):
                _apply_op(op, enemy, mine, delta)
            detail["status_delta"] = {k: v for k, v in delta.items() if v}
            end_turn(detail, turn)
            rows.append(detail)
            continue

        # —— 命中逐币结算 ——
        # 第 0 桶是「使用时」这类不绑硬币的效果，先结算。
        for op in row["effects"].get(0, []):
            shift, _ = _burst_of(op, enemy)
            confusion_shift += shift
            applied = _apply_op(op, enemy, mine, delta)
            if applied:
                applied_layers += applied.get("layers", 0)
                applied_intensity += applied.get("intensity", 0)
            ev("status", turn=turn, coin=0, phase="使用时", op=op.get("op"),
               name=op.get("name"), n=op.get("n"), target=op.get("target"))

        for idx, value in enumerate(row["coins"], 1):
            raw = row["damage_per_coin"][idx - 1]
            got = _with_breath(raw)
            turn_direct += got
            ev("coin", turn=turn, coin=idx, points=row["coins"][idx - 1],
               damage=iround(got), crit=iround(got - raw) if got > raw else 0)
            for op in row["effects"].get(idx, []):
                shift, _ = _burst_of(op, enemy)
                confusion_shift += shift
                applied = _apply_op(op, enemy, mine, delta)
                if applied:
                    applied_layers += applied.get("layers", 0)
                    applied_intensity += applied.get("intensity", 0)
                ev("status", turn=turn, coin=idx, phase="命中时", op=op.get("op"),
                   name=op.get("name"), n=op.get("n"), target=op.get("target"),
                   burst=bool(shift))
            # 弹药这类自资源：每枚硬币消耗 1 发
            for op in (row.get("extras") or {}).get(idx, []):
                if op.get("op") == "consume" and ammo_name and op.get("name") == ammo_name:
                    ammo = max(0, ammo - min(int(op.get("n") or 0), ammo))
                    ev("ammo", turn=turn, coin=idx, name=op.get("name"), left=ammo)
                elif op.get("op") == "apply":
                    _apply_op(op, enemy, mine, delta)
                    ev("status", turn=turn, coin=idx, phase="命中时", op="apply",
                       name=op.get("name"), n=op.get("n"), target=op.get("target"))
            hit = _trigger_on_hit(enemy, detail["dmg_kind"])
            turn_dot += hit
            if hit:
                ev("dot", turn=turn, coin=idx, damage=hit)

        # —— 追击（被动）：余香·孤独的「砰。砰。」 ——
        if rule and cond and ammo >= 1 and turn not in done_turns:
            fo_skill = _skill_by_slot(identity, rule["slot"])
            fo_tier = pick_tier(fo_skill, tier) if fo_skill else None
            if fo_skill and fo_tier:
                fo_row = skill_row(fo_skill, fo_tier, static, dynamic,
                                  identity.get("name"), cond, layers_now())
                for i, _v in enumerate(fo_row["coins"], 1):
                    turn_direct += _with_breath(fo_row["damage_per_coin"][i - 1])
                for op in fo_row["effects"].get(0, []):
                    shift, _ = _burst_of(op, enemy)
                    confusion_shift += shift
                    _apply_op(op, enemy, mine, delta)
                for i, _v in enumerate(fo_row["coins"], 1):
                    for op in fo_row["effects"].get(i, []):
                        shift, _ = _burst_of(op, enemy)
                        confusion_shift += shift
                        applied = _apply_op(op, enemy, mine, delta)
                        if applied:
                            applied_layers += applied.get("layers", 0)
                            applied_intensity += applied.get("intensity", 0)
                    for op in (fo_row.get("extras") or {}).get(i, []):
                        if op.get("op") == "consume" and op.get("name") == ammo_name:
                            ammo = max(0, ammo - int(op.get("n") or 0))
                    turn_dot += _trigger_on_hit(enemy, detail["dmg_kind"])
                for i, _v in enumerate(fo_row["coins"], 1):
                    ev("coin", turn=turn, coin=i, source="追击",
                       points=fo_row["coins"][i - 1],
                       damage=iround(fo_row["damage_per_coin"][i - 1]))
                ev("followup", turn=turn, name=fo_row["name"], damage=fo_row["damage"])
                followups += 1
                done_turns.add(turn)
                detail["followup"] = True
                detail["followup_name"] = fo_row["name"]
                detail["followup_damage"] = fo_row["damage"]

        # 弹药打空 → 被动用「无尽的故事」再打一次并装填（wiki 没有该技能数值，只记账）
        if rule and cond and ammo <= 0:
            ammo = int(rule["start"])
            refills += 1
            detail["refill"] = rule["refill_name"]
            detail["refill_turn"] = turn
            ev("refill", turn=turn, name=rule["refill_name"], ammo=ammo)

        turn_direct = iround(turn_direct)
        detail["direct"] = turn_direct
        detail["dot"] = turn_dot
        detail["crit_extra"] = iround(breath_extra - crit_credit) if breath_extra else 0
        crit_credit = breath_extra
        detail["status_delta"] = {k: v for k, v in delta.items() if v}

        peak_layers = max(peak_layers, max((enemy[n]["layers"] for n in statuses.DEBUFFS), default=0))

        direct_total += turn_direct
        end_turn(detail, turn)
        dot_total += detail["dot"]
        damage_now = turn_direct + detail["dot"]
        hp = max(0, hp - damage_now)
        if hp <= 0 and kill_turn is None:
            kill_turn = turn
        rows.append(detail)
        if kill_turn is not None:
            break

    # 呼吸法 → 暴击概率（不掷骰，只报「每次命中」的概率 = 强度 × 5%）
    breath = mine.get("呼吸法") or _blank()
    crit_chance = min(1.0, breath["intensity"] * 0.05) if breath["layers"] else 0.0

    turns = len(rows) or 1
    total = direct_total + dot_total
    return {
        "tier": tier,
        "axis": axis,
        "turns": len(rows),
        "direct_damage": direct_total,
        "dot_damage": dot_total,
        "total_damage": total,
        "dot_share": round(dot_total / total, 3) if total else 0.0,
        "avg_per_turn": round(total / turns, 1),
        "hp_left": hp,
        "kill_turn": kill_turn,
        "clash_lost": clash_lost,
        "unclashable": unclashable_hits,
        "applied_layers": applied_layers,
        "applied_intensity": applied_intensity,
        "layers_per_turn": round((applied_layers + applied_intensity) / turns, 2),
        "peak_layers": peak_layers,
        "confusion_shift": confusion_shift,
        "crit_chance": round(crit_chance, 3),
        "crit_used": breath_used,
        "crit_damage": iround(breath_extra),
        "enemy_final": {k: dict(v) for k, v in enemy.items() if v["layers"] or v["intensity"]},
        "self_final": {k: dict(v) for k, v in mine.items() if v["layers"] or v["intensity"]},
        "followups": followups,
        "refills": refills,
        "ammo_left": ammo,
        "followup_note": (rule or {}).get("note", ""),
        "rows": rows,
    }


def _burst_of(op: dict[str, Any], enemy: dict[str, dict[str, int]]) -> tuple[int, int]:
    """震颤引爆 / 震颤爆发：把「混乱阈值前移」按当前强度结算，不掉血。

    返回 (混乱前移量, 消耗掉的层数)。
    """
    if op.get("op") != "burst":
        return (0, 0)
    slot = enemy.get("震颤") or _blank()
    if slot["intensity"] <= 0:
        return (0, 0)
    shift = slot["intensity"]
    spent = min(slot["layers"], int(op.get("n") or 1))
    slot["layers"] = max(0, slot["layers"] - spent)
    return (shift, spent)


def _end_of_turn(
    enemy: dict[str, dict[str, int]],
    mine: dict[str, dict[str, int]],
    detail: dict[str, Any],
    enemy_coins: int = 1,
    decay: bool = True,
) -> None:
    """敌方行动 → 回合末触发 → 层数衰减，三件事固定这个顺序。"""
    _enemy_phase(enemy, detail, "dmg_kind", coins=enemy_coins)
    _turn_end_trigger(enemy, detail)
    if decay:
        _tick_turn_end(enemy, mine)
    detail["snapshot"] = {
        name: dict(v) for name, v in enemy.items() if v["layers"] or v["intensity"]
    }


def _apply_op(
    op: dict[str, Any],
    enemy: dict[str, dict[str, int]],
    mine: dict[str, dict[str, int]],
    delta: dict[str, int],
) -> dict[str, int] | None:
    name = effects.label(op.get("name"))
    if not name:
        return None
    kind = op.get("op")
    n = int(op.get("n") or 0)
    if kind not in ("apply", "level", "reduce", "consume"):
        return None
    target = mine if op.get("target") == "self" else enemy
    if name not in target:
        target[name] = _blank()
    slot = target[name]
    # 七状态以外（芬芳 / 余香 / 花瓣 / 弹药）只记账，不计进「挂层速度」——
    # 那是七状态的指标，资源混进去会把叠层手判歪。
    counted = bool(statuses.canonical(name))
    if kind == "apply":
        slot["layers"] = min(MAX_LAYERS, slot["layers"] + n)
        delta[name] = delta.get(name, 0) + n
        return {"layers": n if counted else 0, "intensity": 0, "extra": not counted}
    if kind == "level":
        slot["intensity"] = min(MAX_LAYERS, slot["intensity"] + n)
        delta[name + "强度"] = delta.get(name + "强度", 0) + n
        return {"layers": 0, "intensity": n if counted else 0, "extra": not counted}
    got = min(slot["layers"], n)
    slot["layers"] -= got
    if got:
        delta[name] = delta.get(name, 0) - got
    return {"layers": -got if counted else 0, "intensity": 0, "extra": not counted}


def _trigger_on_hit(enemy: dict[str, dict[str, int]], kinds: dict[str, int]) -> int:
    """命中触发的持续伤害：破裂（体力）、沉沦（理智/忧郁）。每次命中各触发一次。"""
    dealt = 0
    for name in ON_HIT_TRIGGER:
        slot = enemy.get(name) or _blank()
        if slot["layers"] <= 0 or slot["intensity"] <= 0:
            continue
        dealt += slot["intensity"]
        kinds[name] = kinds.get(name, 0) + slot["intensity"]
        slot["layers"] -= 1
    return dealt


def _enemy_phase(
    enemy: dict[str, dict[str, int]],
    detail: dict[str, Any],
    key: str,
    coins: int = 1,
) -> None:
    """敌方掷硬币 —— 流血在这里触发（每枚硬币掉一次）。"""
    for _ in range(max(1, coins)):
        for name in ON_ENEMY_COIN_TRIGGER:
            slot = enemy.get(name) or _blank()
            if slot["layers"] <= 0 or slot["intensity"] <= 0:
                continue
            detail["dot"] += slot["intensity"]
            detail.setdefault(key, {})[name] = detail.get(key, {}).get(name, 0) + slot["intensity"]
            slot["layers"] -= 1


def _turn_end_trigger(enemy: dict[str, dict[str, int]], detail: dict[str, Any]) -> None:
    """回合末触发：烧伤掉血，层数 -1。"""
    for name in ON_TURN_END_TRIGGER:
        slot = enemy.get(name) or _blank()
        if slot["layers"] <= 0 or slot["intensity"] <= 0:
            continue
        detail["dot"] += slot["intensity"]
        detail.setdefault("dmg_kind", {})[name] = detail.get("dmg_kind", {}).get(name, 0) + slot["intensity"]
        slot["layers"] -= 1


def _tick_turn_end(enemy: dict[str, dict[str, int]], mine: dict[str, dict[str, int]]) -> None:
    """回合末衰减：震颤层数 -1、充能层数 -1（上限 20）、呼吸法不衰减。"""
    for name in statuses.DEBUFFS:
        rule = statuses.rule_of(name)
        if rule and rule.decay == "回合-1":
            enemy[name]["layers"] = max(0, enemy[name]["layers"] - 1)
    charge = mine.get("充能") or _blank()
    if charge["layers"]:
        charge["layers"] = max(0, charge["layers"] - 1)
    charge["layers"] = min(20, charge["layers"])


# ---------------------------------------------------------------- 定位判定

def metrics(identity: dict[str, Any], tier: str = DEFAULT_TIER, **kwargs: Any) -> dict[str, Any]:
    """只取判定定位要用的那几个数。"""
    sim = simulate(identity, tier=tier, **kwargs)
    return {
        "id": identity.get("id"),
        "name": identity.get("name"),
        "damage": sim["total_damage"],
        "direct": sim["direct_damage"],
        "dot": sim["dot_damage"],
        "dot_share": sim["dot_share"],
        "layers_per_turn": sim["layers_per_turn"],
        "peak_layers": sim["peak_layers"],
    }


def _rank(value: float, pool: Iterable[float]) -> float:
    """百分位（0~1）：池子里有多少比例的人比你低。"""
    data = sorted(pool)
    if not data:
        return 0.0
    below = sum(1 for v in data if v < value)
    return round(below / len(data), 3)


#: 判定阈值 —— 都写成常量，方便以后按新人格数据调
THRESHOLD = {"damage": 0.70, "stack": 0.70, "dot_share": 0.35}


def classify(mine: dict[str, Any], pool: list[dict[str, Any]]) -> dict[str, Any]:
    """按全体人格的百分位给这张人格贴标签。"""
    dmg_rank = _rank(mine["damage"], [p["damage"] for p in pool])
    stack_rank = _rank(mine["layers_per_turn"], [p["layers_per_turn"] for p in pool])
    dot_rank = _rank(mine["dot_share"], [p["dot_share"] for p in pool])

    is_dps = dmg_rank >= THRESHOLD["damage"]
    is_stack = stack_rank >= THRESHOLD["stack"]
    is_dot = mine["dot_share"] >= THRESHOLD["dot_share"]

    if is_dps and is_stack:
        kind, label = "hybrid", "输出 + 叠层"
    elif is_dps:
        kind, label = "dps", "输出手"
    elif is_stack:
        kind, label = "stacker", "叠层手"
    else:
        kind, label = "steady", "平稳"

    reasons = [
        "6 回合直伤 %d，全人格第 %d%%" % (mine["direct"], round(dmg_rank * 100)),
        "每回合给敌方挂 %.2f 层/级，第 %d%%" % (mine["layers_per_turn"], round(stack_rank * 100)),
    ]
    if is_dot:
        reasons.append("持续伤害占 %.0f%%，第 %d%%，算 DOT 流" % (mine["dot_share"] * 100, round(dot_rank * 100)))
    if mine["peak_layers"]:
        reasons.append("单场峰值 %d 层" % mine["peak_layers"])

    return {
        "kind": kind,
        "label": label,
        "damage_rank": dmg_rank,
        "stack_rank": stack_rank,
        "dot_rank": dot_rank,
        "dot_stream": is_dot,
        "reasons": reasons,
        "threshold": dict(THRESHOLD),
        "pool_size": len(pool),
    }
