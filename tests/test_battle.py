"""战斗模拟单测 —— 锁 `core/battle.py` 的结算顺序与定位口径。

用**合成人格**（不读 data/）保证断言与游戏数据解耦：
只要口径没变，换了 wiki 数据这些断言依然成立。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from limbus_calc.core import battle, formula, rotation  # noqa: E402


def make_identity(effect: str, coin_power: int = 4, power: int = 8) -> dict:
    """造一个只有 S1 的假人格，效果文本由参数给。"""
    return {
        "id": "TEST",
        "name": "测试人格",
        "sinner": "测试",
        "source": "",
        "fetched_at": "",
        "skills": [{
            "slot": 1,
            "name": "试一",
            "type": "斩击",
            "sin": "怠惰",
            "attack_weight": 1,
            "coin_count": 2,
            "clash_mod": 0,
            "tiers": {"4": {
                "power": power,
                "coin_power": coin_power,
                "effect": effect,
                "statuses": [],
            }},
        }],
    }


BURN = "{{硬币|1}}施加 3 层 {{状态2|烧伤}}\n{{硬币|2}}增加 2 级 {{状态2|烧伤}}"
SINK = "{{硬币|1}}施加 3 层 {{状态2|沉沦}}\n{{硬币|2}}增加 4 级 {{状态2|沉沦}}"
PLAIN = "{{硬币|1}}造成的伤害+0%"


def test_pick_tier_no_fallback():
    ident = make_identity(PLAIN)
    skill = ident["skills"][0]
    assert formula.pick_tier(skill, "4") == "4"
    # 缺的阶段如实返回 None，不再拿 4 阶顶替
    assert formula.pick_tier(skill, "1") is None
    assert formula.pick_tier(skill, "3") is None
    info = formula.tier_info(skill, "3")
    assert info["available"] is False and info["have"] == ["4"]


def test_empty_sequence_is_empty():
    # battle 层：空轴就是 0 回合，不偷偷跑标准轴
    sim = battle.simulate(make_identity(PLAIN), sequence=[], tier="4")
    assert sim["turns"] == 0 and sim["total_damage"] == 0
    # rotation 层：空轴摆 6 个空槽给界面
    out = rotation.simulate(make_identity(PLAIN), [], tier="4")
    assert out["turns"] == 6 and out["filled"] == 0
    assert all(r["note"] == "空槽未填" for r in out["rows"])


def test_burn_is_dot():
    sim = battle.simulate(make_identity(BURN), sequence=["1"] * 3, tier="4",
                          enemy_clash=0)
    assert sim["dot_damage"] > 0, sim
    assert sim["dot_share"] > 0
    assert sim["enemy_final"]["烧伤"]["layers"] > 0


def test_sinking_is_dot():
    # 用户口径：沉沦按 DOT 计入持续伤害
    sim = battle.simulate(make_identity(SINK), sequence=["1"] * 3, tier="4",
                          enemy_clash=0)
    assert sim["dot_damage"] > 0, sim
    assert sim["enemy_final"]["沉沦"]["intensity"] > 0


def test_decay_switch():
    on = battle.simulate(make_identity(BURN), sequence=["1"] * 4, tier="4",
                         enemy_clash=0, decay=True)
    off = battle.simulate(make_identity(BURN), sequence=["1"] * 4, tier="4",
                          enemy_clash=0, decay=False)
    assert off["enemy_final"]["烧伤"]["layers"] > on["enemy_final"]["烧伤"]["layers"]


def test_clash_loss_skips_damage():
    sim = battle.simulate(make_identity(PLAIN), sequence=["1"] * 3, tier="4",
                          enemy_clash=999)
    assert sim["clash_lost"] == 3
    assert sim["direct_damage"] == 0
    assert sim["total_damage"] == sim["dot_damage"]


def test_totals_add_up():
    sim = battle.simulate(make_identity(BURN), sequence=["1"] * 4, tier="4",
                          enemy_clash=0, enemy_hp=5000)
    assert sim["total_damage"] == sim["direct_damage"] + sim["dot_damage"]
    assert abs(sim["avg_per_turn"] - sim["total_damage"] / sim["turns"]) < 1.0


def test_classify_shape():
    mine = {"damage": 300, "direct": 250, "layers_per_turn": 6.0,
            "peak_layers": 9, "dot_share": 0.4}
    pool = [{"damage": d, "direct": d, "layers_per_turn": s,
             "peak_layers": 0, "dot_share": 0.2}
            for d in (100, 200, 300, 400) for s in (2.0, 4.0, 6.0, 8.0)]
    role = battle.classify(mine, pool)
    assert role["kind"] in ("dps", "stacker", "hybrid", "steady")
    assert role["label"] and role["reasons"]
    assert 0.0 <= role["damage_rank"] <= 1.0
    # 300 分位 = 8/16；6.0 层分位 = 8/16 → 双 0.5 都不到阈值，判平稳
    assert role["kind"] == "steady", role


def test_rotation_legacy_tier_and_fields():
    # 老存档里的 1/2 阶按 3 阶兜住；3 阶缺失就如实标注
    out = rotation.simulate(make_identity(PLAIN), ["1", "", "1"], tier="1")
    assert out["tier"] == "3"
    assert out["turns"] == 3 and out["filled"] == 2 and out["gaps"] == [2]
    assert out["rows"][1]["note"] == "空槽未填"
    assert "coins" in out["rows"][0] and "sin" in out["rows"][0]

# ---------------------------------------------------------------- 被动追击

FOLLOWUP_ID = "良秀脑叶公司E.G.O_余香·孤独"
AMMO_TEXT = (
    "{{硬币|1}}消耗 1 发 {{BuffPro|BulletGodok}}}\n"
    "{{硬币|2}}消耗 1 发 {{BuffPro|BulletGodok}}"
)


def make_followup_identity() -> dict:
    """只保留 S1（耗弹药）+ S2（不耗），用来验证追击与装填记账。"""
    ident = make_identity(AMMO_TEXT)
    ident["id"] = FOLLOWUP_ID
    ident["skills"].append({
        "slot": 2,
        "name": "试二",
        "type": "突刺",
        "sin": "嫉妒",
        "attack_weight": 1,
        "coin_count": 2,
        "clash_mod": 0,
        "tiers": {"4": {"power": 8, "coin_power": 0, "effect": PLAIN, "statuses": []}},
    })
    return ident


def test_followup_needs_cond():
    ident = make_followup_identity()
    seq = ["1", "1", "1", "1", "1", "1"]
    on = battle.simulate(ident, seq, tier="4", cond=True)
    off = battle.simulate(ident, seq, tier="4", cond=False)
    assert on["followups"] >= 1, on["followups"]
    assert off["followups"] == 0
    assert on["total_damage"] > off["total_damage"]


def test_ammo_refills():
    ident = make_followup_identity()
    out = battle.simulate(ident, ["1", "1", "1", "1", "1", "1"], tier="4")
    assert out["refills"] >= 1, out
    assert 0 <= out["ammo_left"] <= 6
    assert any(r.get("refill") for r in out["rows"])


# ---------------------------------------------------------------- 条件加伤

def test_dmg_pct_per_layer():
    skill = {
        "slot": 1, "name": "加伤", "type": "突刺", "sin": "嫉妒",
        "attack_weight": 1, "coin_count": 1, "clash_mod": 0,
        "tiers": {"4": {
            "power": 10, "coin_power": 0, "statuses": [],
            "effect": "{{硬币|1}}目标的{{状态2|芬芳|4=特殊}}层数每有1层，"
                      "使本技能造成的伤害+1%",
        }},
    }
    pct = formula.pct_multiplier(skill, "4", {"芬芳": 20})
    assert pct["percent"] == 20, pct
    assert abs(pct["factor"] - 1.2) < 1e-9
    # 没层数就一分不加，绝不凭空编
    assert formula.pct_multiplier(skill, "4", None)["percent"] == 0
    row = formula.skill_row(skill, "4", 0.0, 0.0, None, True, {"芬芳": 20})
    assert row["damage"] == 12, row["damage"]


def test_final_power_on_last_coin():
    skill = {
        "slot": 5, "name": "终局", "type": "突刺", "sin": "忧郁",
        "attack_weight": 1, "coin_count": 1, "clash_mod": 0,
        "tiers": {"4": {
            "power": 19, "coin_power": 0, "statuses": [],
            "effect": "全体目标芬芳层数之和每5层，最终威力+1(最多+6)",
        }},
    }
    assert formula.coin_values(skill, "4", None, True, None) == [19]
    assert formula.coin_values(skill, "4", None, True, {"芬芳": 10}) == [21]
    assert formula.coin_values(skill, "4", None, True, {"芬芳": 100}) == [25]  # 上限 +6


# ---------------------------------------------------------------- 呼吸法暴击

BREATH = ("{{硬币|1}}使自身获得 6 层 {{状态2|呼吸法}}\n"
          "{{硬币|2}}使自身获得 4 级 {{状态2|呼吸法}}强度")


def test_breath_adds_expected_damage():
    """呼吸法层数 > 0 时，伤害应比同一套技能不带呼吸法更高。"""
    plain = battle.simulate(make_identity(PLAIN), ["1", "1", "1"], tier="4")
    breath = battle.simulate(make_identity(BREATH), ["1", "1", "1"], tier="4")
    assert breath["crit_used"] > 0 or breath["crit_damage"] > 0, breath
    assert breath["total_damage"] >= plain["total_damage"], (breath, plain)


def test_breath_without_layers_is_zero():
    """没有呼吸法的技能，crit 记账必须是 0，不能凭空加伤。"""
    out = battle.simulate(make_identity(PLAIN), ["1", "1"], tier="4")
    assert out["crit_used"] == 0, out
    assert out["crit_damage"] == 0, out


def test_breath_consumption_is_bounded():
    """消耗层数不能超过本场累计施加的层数（每用一次 S1 加 6 层）。"""
    out = battle.simulate(make_identity(BREATH), ["1"] * 6, tier="4")
    granted = 6 * sum(1 for r in out["rows"] if r.get("win"))
    final = out["self_final"].get("呼吸法", {}).get("layers", 0)
    assert out["crit_used"] <= granted, (out["crit_used"], granted)
    assert final >= 0


def _yuxiang():
    import json

    from limbus_calc.app import paths

    path = paths.data_dir() / "identities" / "良秀脑叶公司E.G.O_余香·孤独.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_events_in_order():
    """事件流：seq 递增、第一条是拼点、最后一条是回合末，中间有硬币和状态。"""
    from limbus_calc.core import rotation

    out = rotation.simulate(_yuxiang(), ["1", "2"], tier="4", static=0.15)
    events = out["rows"][0]["events"]
    assert events, "第一回合应该有事件"
    assert events[0]["kind"] == "clash", events[0]["kind"]
    assert events[-1]["kind"] == "turn_end", events[-1]["kind"]
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs), seqs
    kinds = [e["kind"] for e in events]
    assert "coin" in kinds and "status" in kinds, kinds
    assert "followup" in kinds, kinds


def test_events_empty_axis():
    """空轴：每回合都有 events（空列表），不会崩。"""
    from limbus_calc.core import rotation

    out = rotation.simulate(_yuxiang(), [], tier="4", static=0.15)
    assert out["turns"] == 6
    assert all(isinstance(r["events"], list) for r in out["rows"])
    # 空槽不打伤害，但回合末结算仍然记一条 turn_end
    for row in out["rows"]:
        kinds = [e["kind"] for e in row["events"]]
        assert kinds == ["turn_end"], kinds


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok   " + name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL " + name + ": " + repr(e))
    print("---")
    print("fails =", fails)
    sys.exit(1 if fails else 0)
