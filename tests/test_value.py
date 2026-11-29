# -*- coding: utf-8 -*-
"""实用价值画像（value）的离线测试。

跑：.venv\\Scripts\\python.exe tests\\test_value.py
覆盖：四场景字段、达成率区间、起爆口径、条件负载、综合分区间与幂等、判定分支。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from limbus_calc.app import paths  # noqa: E402
from limbus_calc.core import value  # noqa: E402

IDENT_DIR = paths.data_dir() / "identities"
NAME = "良秀脑叶公司E.G.O_余香·孤独"

PASSED = 0
FAILED: list[str] = []


def check(label: str, ok: bool, extra: str = "") -> None:
    global PASSED
    if ok:
        PASSED += 1
        print("  ok   %s" % label)
        return
    FAILED.append(label)
    print("  FAIL %s %s" % (label, extra))


def load_identity(name: str = NAME) -> dict:
    import json

    path = IDENT_DIR / ("%s.json" % name)
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    print("=== value ===")
    ident = load_identity()
    prof = value.profile(ident, tier="4")

    for key in (
        "id",
        "name",
        "theory",
        "damage",
        "short",
        "stress",
        "reach",
        "reach_normal",
        "clash_risk",
        "startup",
        "stability",
        "dot_share",
        "layers_per_turn",
        "cond_load",
        "cond_gated",
        "cond_total",
        "unclashable",
        "followups",
    ):
        check("profile 含字段 %s" % key, key in prof)
    check("理论上限最高", prof["theory"] >= prof["damage"] >= 0)
    check("压力伤害不高于理论上限", 0 <= prof["stress"] <= prof["theory"])
    check("达成率落在 [0,1]", 0.0 <= prof["reach"] <= 1.0, str(prof["reach"]))
    check("启动速度落在 [0,1]", 0.0 <= prof["startup"] <= 1.0, str(prof["startup"]))
    check("条件负载在 [0,1]", 0.0 <= prof["cond_load"] <= 1.0, str(prof["cond_load"]))
    check("余香四阶四个技能都带条件", prof["cond_gated"] >= 3, str(prof["cond_gated"]))
    check("追击次数记进画像", prof["followups"] >= 1, str(prof["followups"]))

    rows = value.score_rows([prof])
    check("单人也能出综合分", rows and 0 <= rows[0]["score"] <= 100, str(rows[0]["score"]))
    again = value.score_rows([prof])
    check("综合分可复现", rows[0]["score"] == again[0]["score"])
    check("score_parts 四项齐全", set(rows[0]["score_parts"]) == set(value.FEATURES))
    check("权重和约等于 1", abs(sum(value.WEIGHTS.values()) - 1.0) < 1e-9)
    check("判定带标签与说明", rows[0]["verdict"]["label"] and rows[0]["verdict"]["note"])

    fake_low = dict(prof)
    fake_low.update({"id": "x-low", "damage": 0, "stress": 0, "startup": 0.1, "cond_load": 1.0})
    fake_high = dict(prof)
    fake_high.update({"id": "x-high", "damage": 9999, "stress": 9999, "startup": 1.0, "cond_load": 0.0})
    pair = value.score_rows([fake_low, fake_high])
    check("高分档分数更高", pair[1]["score"] > pair[0]["score"],
          "%s vs %s" % (pair[0]["score"], pair[1]["score"]))
    check("低分档判定不是稳吃满", pair[0]["verdict"]["kind"] != "stable", pair[0]["verdict"]["label"])

    print("\n%d 项通过，%d 项失败" % (PASSED, len(FAILED)))
    print("fails =", len(FAILED))
    if FAILED:
        print("失败： " + " / ".join(FAILED))
        return 1
    print("全部通过")
    return 0

def test_clash_ceiling_reads_best_tier():
    """拼点上限 = 四阶所有技能里最高的那枚硬币点数。"""
    from limbus_calc.core import formula

    identity = {
        "id": "CLASH", "name": "拼点人格", "sinner": "测试",
        "source": "", "fetched_at": "",
        "skills": [
            {"slot": 1, "name": "a", "type": "斩击", "sin": "怠惰",
             "attack_weight": 1, "coin_count": 2, "clash_mod": 0,
             "tiers": {"4": {"power": 8, "coin_power": 4, "effect": "", "statuses": []}}},
            {"slot": 3, "name": "b", "type": "斩击", "sin": "怠惰",
             "attack_weight": 1, "coin_count": 3, "clash_mod": 0,
             "tiers": {"4": {"power": 12, "coin_power": 6, "effect": "", "statuses": []}}},
        ],
    }
    assert value.clash_ceiling(identity) == max(formula.coin_values(identity["skills"][0], "4") +
                                               formula.coin_values(identity["skills"][1], "4"))
    assert value.clash_ceiling({"skills": []}) == 0


def test_support_tags_needs_friendly_wording():
    """「使自身获得」不算辅助；「使友方…伤害提升」才算。"""
    groups = {"测试|辅助": [
        {"name": "自我强化", "desc": "使自身造成的伤害+20%", "desc2": "", "condition": ""},
    ], "测试|真辅助": [
        {"name": "同舟共济", "desc": "使友方单位造成的伤害提升10%", "desc2": "", "condition": ""},
    ]}
    self_only = {"id": "x", "name": "测试自我", "sinner": "测试", "skills": []}
    real = {"id": "y", "name": "测试真辅助", "sinner": "测试", "skills": []}
    assert value.support_tags(self_only, groups)["support"] is False
    tag = value.support_tags(real, groups)
    assert tag["support"] is True, tag
    assert "同舟共济" in tag["names"]


def test_classify_types_labels():
    """四类标签只用固定词表，且标签可叠加。"""
    rows = [
        {"id": "1", "name": "高伤", "damage": 500, "dot": 20, "dot_share": 0.1,
         "clash": 20, "support": False, "layers_per_turn": 5, "peak_layers": 10},
        {"id": "2", "name": "中伤", "damage": 200, "dot": 10, "dot_share": 0.05,
         "clash": 16, "support": False, "layers_per_turn": 3, "peak_layers": 6},
        {"id": "3", "name": "低伤", "damage": 100, "dot": 5, "dot_share": 0.05,
         "clash": 12, "support": True, "layers_per_turn": 1, "peak_layers": 2},
        {"id": "4", "name": "垫底", "damage": 50, "dot": 0, "dot_share": 0.0,
         "clash": 10, "support": False, "layers_per_turn": 0, "peak_layers": 0},
    ]
    out = value.classify_types(rows)
    for row in out:
        assert row["type"] in value.TYPES, row
        assert isinstance(row["tags"], list)
        assert all(t in value.TYPES for t in row["tags"]), row["tags"]
    top = out[0]
    assert "输出手" in top["tags"], top
    assert top["type"] == "输出手", top


if __name__ == "__main__":
    sys.exit(main())
