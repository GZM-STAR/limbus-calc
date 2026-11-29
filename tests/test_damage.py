"""伤害体系单测 —— 只锁「口径」，不锁游戏里的具体数字。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from limbus_calc.core.damage import (  # noqa: E402
    Attacker,
    Target,
    clash_bonus,
    coin_damage,
    crit_bonus,
    first_class,
    level_diff_bonus,
    phys_value,
    resist_bonus,
    rotation_damage,
    second_class,
    skill_damage,
)


def close(a, b, tol=1e-9):
    assert abs(a - b) < tol, f"{a} != {b}"


def test_resist_three_stage():
    # >1：翻倍抗性 → +100%
    close(resist_bonus(2.0), 1.0)
    # 1.5 → +50%
    close(resist_bonus(1.5), 0.5)
    # 0.75 → (0.75-1)*0.5 = -12.5%
    close(resist_bonus(0.75), -0.125)
    # 0（免疫）→ -50%，不是免伤
    close(resist_bonus(0.0), -0.5)
    # 负数 → -50%
    close(resist_bonus(-1.0), -0.5)


def test_level_diff():
    close(level_diff_bonus(0, 0), 0.0)
    close(level_diff_bonus(25, 0), 0.5)
    close(level_diff_bonus(0, 25), -0.5)
    close(level_diff_bonus(3, 0), 3 / 28)


def test_clash_bonus():
    close(clash_bonus(0), 0.0)
    close(clash_bonus(4), 0.12)
    close(clash_bonus(-3), 0.0)


def test_crit_bonus():
    close(crit_bonus(0.0, 0.0), 0.2)
    # 技能写「暴击伤害 +100%」进的是倍率，不是静态
    close(crit_bonus(0.0, 1.0), 0.4)


def test_phys_priority():
    # 陷入混乱优先级最高，可大于 2
    close(phys_value(-1.0, stagger_level=3, cover=[0.5]), 2.0 + 1.0)
    # 没有混乱就用抗性覆盖里最差的那个
    close(phys_value(1.5, cover=[0.75, 1.25, -0.5]), -0.5)
    # 都没有就基础抗性 × (1+乘算) + 加算，并夹在 -2~2
    close(phys_value(1.0, mult=0.5, add=0.25), 1.75)
    close(phys_value(1.0, mult=5.0), 2.0)


def test_two_classes_are_multiplied():
    atk = Attacker(atk_level=0, clash_count=0, crit_rate=0.0)
    tgt = Target(phys_res=1.0, sin_res=1.0, vulnerable=0.2)
    f = first_class(atk, tgt)
    s = second_class(atk, tgt)
    close(f["合计"], 0.0)
    close(s["合计"], 0.2)
    d = coin_damage(10, atk, tgt)
    # 10 × 1 × 1.2 = 12
    assert d["damage"] == 12, d


def test_first_and_second_multiply_not_add():
    atk = Attacker(atk_level=25, clash_count=0, crit_rate=0.0)
    tgt = Target(phys_res=1.0, sin_res=1.0, vulnerable=0.2)
    d = coin_damage(10, atk, tgt)
    # (1+0.5)×(1+0.2)=1.8 → 18，而不是 10×(1+0.7)=17
    assert d["damage"] == 18, d


def test_guard_reduces():
    atk = Attacker(crit_rate=0.0)
    tgt = Target(guard=0.3)
    d = coin_damage(10, atk, tgt)
    assert d["damage"] == 7, d


def test_min_one_damage():
    atk = Attacker(crit_rate=0.0)
    tgt = Target(phys_res=-1.0, sin_res=-1.0, guard=0.9, vulnerable=0.0)
    d = coin_damage(1, atk, tgt)
    assert d["damage"] >= 1


def test_skill_total_and_status():
    atk = Attacker(crit_rate=0.0)
    tgt = Target(phys_res=1.0, sin_res=1.0)
    r = skill_damage([10, 16], atk, tgt)
    assert r["coin_total"] == 26, r
    r2 = skill_damage([10, 16], atk, tgt, status_triggered=5, extra=2)
    assert r2["total"] == 33, r2


def test_rotation_six_turns():
    r = rotation_damage({"1": 26, "2": 48, "3": 51})
    # 1+2+1+3+2+1 = 26+48+26+51+48+26
    assert r["total"] == 225, r
    assert r["turns"] == 6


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
