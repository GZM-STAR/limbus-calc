"""状态体系单测 —— 锁「七状态规则表 + 效果文本解析」的口径。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from limbus_calc.core import effects, statuses  # noqa: E402


def test_seven_statuses():
    assert statuses.ORDER == ("呼吸法", "充能", "震颤", "破裂", "沉沦", "烧伤", "流血")
    assert set(statuses.DEBUFFS) == {"震颤", "破裂", "沉沦", "烧伤", "流血"}
    assert set(statuses.SELF_BUFFS) == {"呼吸法", "充能"}


def test_canonical_aliases():
    assert statuses.canonical("Sinking") == "沉沦"
    assert statuses.canonical("Burst") == "破裂"
    assert statuses.canonical("命中时") is None
    assert statuses.canonical("出血") == "流血"   # 旧写法也要认
    assert statuses.canonical("呼吸") == "呼吸法"


def test_dot_membership():
    # 沉沦必须算 DOT（旧代码写成「沉水」漏掉了）
    assert statuses.is_dot("沉沦")
    assert statuses.is_dot("流血") and statuses.is_dot("烧伤") and statuses.is_dot("破裂")
    assert not statuses.is_dot("震颤")   # 震颤只压混乱阈值，不打血
    assert not statuses.is_dot("充能")


def test_rule_table_fields():
    for name in statuses.ORDER:
        rule = statuses.rule_of(name)
        assert rule is not None, name
        assert rule.trigger and rule.decay and rule.desc, name
    assert statuses.rule_of("充能").cap == 20
    assert statuses.rule_of("呼吸法").decay == "不衰减"
    assert statuses.rule_of("流血").trigger == "掷硬币时"


def test_render_templates():
    text = "{{硬币|1}}{{颜色|命中时}}施加 {{状态2|破裂|4=负面}} 4 层"
    out = effects.render(text)
    assert "§1§" in out and "〔命中时〕" in out and "破裂" in out
    assert "状态2" not in out and "{{" not in out


def test_parse_apply_enemy_and_self():
    parsed = effects.parse_effects(
        "{{硬币|1}}{{颜色|命中时}}施加 {{状态2|破裂|4=负面}} 3 层"
    )
    ops = effects.all_ops(parsed)
    assert any(o["op"] == "apply" and o["name"] == "破裂" and o["n"] == 3
               and o["target"] == "enemy" for o in ops), ops

    parsed2 = effects.parse_effects("使自身增加 2 级 {{状态2|呼吸法|4=正面}}")
    ops2 = effects.all_ops(parsed2)
    assert any(o["op"] == "level" and o["name"] == "呼吸法" and o["n"] == 2
               and o["target"] == "self" for o in ops2), ops2


def test_parse_burst_and_consume():
    parsed = effects.parse_effects("{{状态2|震颤|4=负面}} 震颤引爆，消耗 5 层 {{状态2|充能}}")
    ops = effects.all_ops(parsed)
    assert any(o["op"] == "burst" and o["name"] == "震颤" for o in ops), ops
    assert any(o["op"] == "consume" and o["name"] == "充能" and o["n"] == 5 for o in ops), ops


def test_unclashable_flag():
    parsed = effects.parse_effects("本技能无法拼点，直接结算")
    assert parsed["unclashable"] is True


def test_damage_pct_condition():
    parsed = effects.parse_effects("造成的伤害+20%")
    pcts = parsed["cond"]["damage_pct"]
    assert pcts and pcts[0]["pct"] == 20, parsed["cond"]


def test_coin_buckets():
    parsed = effects.parse_effects(
        "{{硬币|1}}施加 2 层 {{状态2|流血}}\n{{硬币|2}}施加 3 层 {{状态2|流血}}"
    )
    assert effects.coin_ops(parsed, 1) and effects.coin_ops(parsed, 2)
    assert effects.coin_ops(parsed, 1)[0]["n"] == 2
    assert effects.coin_ops(parsed, 2)[0]["n"] == 3


def test_unknown_status_not_counted():
    # 非七状态不许混进状态收支
    parsed = effects.parse_effects("{{状态2|迅捷}} 施加 2 层 麻痹")
    assert not effects.all_ops(parsed), effects.all_ops(parsed)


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
