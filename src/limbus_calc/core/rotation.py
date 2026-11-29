"""排轴（rotation）—— 「实战演练」页用的逐回合模拟。

这一层只做**适配**：真正的结算全在 `core/battle.py`（一场战斗的状态模拟），
这里把它换算成界面原来那套字段，顺带把新加的直伤 / 持续伤 / 状态峰值透出去。
老接口字段（turns / filled / clash_wins / total_damage / status_final / rows…）
一个都没删，前端不用改也能跑。

口径与 battle 一致（2026-11-29 用户口径）：
    拼点胜 = 我方点数 >= 敌方拼点，或技能「无法拼点」
    拼点负 = 本回合空过（不掉血、不挂层），但敌方照样行动（流血照样触发）
    只算 4 阶 / 3 阶，缺阶段就如实写「该阶段无数据」，不再拿别的阶段顶替
"""

from __future__ import annotations

from typing import Any

from . import battle
from .formula import DEFAULT_TIER

LEGACY_TIER = {"1": "3", "2": "3"}  # 老存档里可能存着 1/2 阶，按 3 阶兜住


def fmt_status(state: dict[str, dict[str, int]]) -> str:
    """把状态字典压成一行给人看的文字（层/强度分开写）。"""
    parts = []
    for name, v in state.items():
        layers, level = int(v.get("layers") or 0), int(v.get("intensity") or v.get("level") or 0)
        if layers <= 0 and level <= 0:
            continue
        bits = []
        if layers > 0:
            bits.append("%d层" % layers)
        if level > 0:
            bits.append("强度%d" % level)
        parts.append(name + " " + " ".join(bits))
    return " / ".join(parts) if parts else "—"


def simulate(
    identity: dict[str, Any],
    sequence: list[Any],
    tier: str = DEFAULT_TIER,
    static: float = 0.0,
    dynamic: float = 0.0,
    enemy_clash: int = 10,
    enemy_hp: int = 2000,
    enemy_coins: int = 1,
    cond: bool = True,
    decay: bool = True,
) -> dict[str, Any]:
    """逐回合模拟，返回界面要的整包数据。"""
    tier = LEGACY_TIER.get(str(tier), str(tier))
    axis: list[str] = []
    gaps: list[int] = []
    for raw in sequence:
        text = str(raw or "").strip()
        if text.isdigit():
            axis.append(text)
        else:
            gaps.append(len(axis) + 1)
            axis.append("")
    if not axis:
        axis = [""] * 6  # 没排轴就摆 6 个空槽，界面照常显示 0/6

    sim = battle.simulate(
        identity,
        sequence=axis,
        tier=tier,
        static=static,
        dynamic=dynamic,
        enemy_clash=enemy_clash,
        enemy_hp=enemy_hp,
        enemy_coins=enemy_coins,
        cond=cond,
        decay=decay,
    )

    rows: list[dict[str, Any]] = []
    hp = int(enemy_hp)
    for row in sim["rows"]:
        dot_kind = row.get("dmg_kind") or {}
        hp = max(0, hp - row["direct"] - row["dot"])
        rows.append({
            "turn": row["turn"],
            "slot": int(row["slot"]) if str(row["slot"]).isdigit() else None,
            "name": row["name"],
            "sin": row.get("sin") or "",
            "coins": list(row.get("coins") or []),
            "clash": row["clash"],
            "enemy_clash": enemy_clash,
            "win": row["win"],
            "damage": row["direct"],
            "dot": row["dot"],
            "dot_kind": dot_kind,
            "hp_left": hp,
            "note": row["skip"] or ("直接结算" if row.get("unclashable") else
                                    ("拼点胜" if row["win"] else "拼点负")),
            "unclashable": bool(row.get("unclashable")),
            "status": fmt_status(row.get("snapshot") or {}),
            "delta": row.get("status_delta") or {},
            "followup": bool(row.get("followup")),
            "followup_damage": row.get("followup_damage") or 0,
            "followup_name": row.get("followup_name") or "",
            "refill": row.get("refill") or "",
            "events": list(row.get("events") or []),
        })

    filled = sum(1 for r in rows if r["slot"] is not None)
    return {
        "id": identity.get("id"),
        "name": identity.get("name"),
        "tier": tier,
        "turns": sim["turns"],
        "filled": filled,
        "attack_turns": filled,
        "clash_wins": sum(1 for r in rows if r["win"]),
        "total_damage": sim["total_damage"],
        "direct_damage": sim["direct_damage"],
        "dot_damage": sim["dot_damage"],
        "dot_share": sim["dot_share"],
        "avg_per_turn": sim["avg_per_turn"],
        "enemy_clash": enemy_clash,
        "enemy_hp": int(enemy_hp),
        "hp_left": sim["hp_left"],
        "kill_turn": sim["kill_turn"],
        "clash_lost": sim["clash_lost"],
        "applied_layers": sim["applied_layers"],
        "applied_intensity": sim["applied_intensity"],
        "layers_per_turn": sim["layers_per_turn"],
        "peak_layers": sim["peak_layers"],
        "confusion_shift": sim["confusion_shift"],
        "crit_chance": sim["crit_chance"],
        "followups": sim.get("followups", 0),
        "refills": sim.get("refills", 0),
        "ammo_left": sim.get("ammo_left", 0),
        "followup_note": sim.get("followup_note", ""),
        "status_final": fmt_status(sim["enemy_final"]),
        "self_final": fmt_status(sim["self_final"]),
        "enemy_final": sim["enemy_final"],
        "self_final_raw": sim["self_final"],
        "axis": sim["axis"],
        "gaps": gaps,
        "rows": rows,
    }
