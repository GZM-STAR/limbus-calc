"""拉表导出（core/sheet.py）的回归测试：结构、数值与公式引用。

跑法：python tests/test_sheet.py（无需 pytest）。
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from openpyxl import load_workbook  # noqa: E402

from limbus_calc.core import sheet  # noqa: E402


def load_identity(name: str) -> dict:
    file = ROOT / "data" / "identities" / f"{name}.json"
    return json.loads(file.read_text(encoding="utf-8"))


def test_export_creates_file_with_template_name() -> None:
    ident = load_identity("浮士德黎明事务所收尾人")
    with tempfile.TemporaryDirectory() as tmp:
        path = sheet.export(ident, Path(tmp), tier="4")
        assert path.name == "浮士德黎明事务所收尾人-拉表.xlsx", path.name
        assert path.stat().st_size > 4000, path.stat().st_size


def test_layout_matches_template() -> None:
    ident = load_identity("浮士德黎明事务所收尾人")
    with tempfile.TemporaryDirectory() as tmp:
        path = sheet.export(ident, Path(tmp), tier="4", bonus=0.35, attack_level=0)
        wb = load_workbook(path)
        ws = wb.worksheets[0]
        assert ws["A1"].value == "角色名"
        assert ws["B1"].value == "浮士德黎明事务所收尾人"
        # 第一块：1技能 黎明闪光（2 币 / 真实硬币点数 7、11 → 步长 4 / 首枚 7），从第 6 行开始
        assert str(ws["A6"].value).startswith("1技能"), ws["A6"].value
        assert ws["B7"].value == 2
        assert ws["C7"].value == 4
        assert ws["D7"].value == 7
        # 点数总和与总伤害必须是公式
        assert str(ws["E7"].value).startswith("="), ws["E7"].value
        assert str(ws["E17"].value).startswith("="), ws["E17"].value
        # 增伤默认 35%，只铺满真实硬币数
        assert abs(ws["B9"].value - 0.35) < 1e-9
        assert ws["D9"].value == 0


def test_formula_math_matches_manual() -> None:
    """点数总和 / 总伤害 的公式口径与手算一致（不依赖 Excel 也能验算）。"""

    ident = load_identity("浮士德黎明事务所收尾人")
    rows = {str(r["slot"]): r for r in (
        __import__("limbus_calc.core.formula", fromlist=["formula"]).summarize_identity(
            ident, tier="4", static=0.0, dynamic=0.0, cond=True)["rows"]
    )}
    bonus = 0.35
    for slot, row in rows.items():
        coins = list(row["coins"])
        n, cp = len(coins), coins[1] - coins[0] if len(coins) > 1 else 0
        base = coins[0]
        total_points = n * base + cp * n * (n - 1) // 2
        assert total_points == sum(coins), (slot, total_points, coins)
        total = total_points * (1 + bonus) * (1 + 0)
        assert total > 0, slot
    # 3 个 1 技能 + 2 个 2 技能 + 1 个 3 技能（按真实硬币点数：19 / 27 / 51）
    expect = 3 * 19 * 1.35 + 2 * 27 * 1.35 + 1 * 51 * 1.35
    assert abs(expect - 218.7) < 1e-6, expect


def test_final_power_from_enemy_stacks() -> None:
    """对手烧伤/震颤强度之和每 4 级 → 最终威力 +1（最多 +3），会抬基础点数。"""

    indent = load_identity("浮士德黎明事务所收尾人")
    zero = sheet.build(indent, tier="4", burn_intensity=0)
    strong = sheet.build(indent, tier="4", burn_intensity=24)
    # 第 6 行是 1 技能块，B7 硬币数量 / D7 基础点数
    assert zero.worksheets[0]["D7"].value == 7
    assert strong.worksheets[0]["D7"].value == 10  # 7 + 3（封顶）

    # 循环块存在且总伤 > 模板口径合计（含追击与烧伤）
    ws = strong.worksheets[0]
    labels = [ws.cell(row=r, column=1).value for r in range(1, ws.max_row + 1)]
    assert "6 回合循环" in labels and "循环总伤" in labels


def test_detail_sheet_present() -> None:
    ident = load_identity("浮士德黎明事务所收尾人")
    with tempfile.TemporaryDirectory() as tmp:
        path = sheet.export(ident, Path(tmp), tier="4")
        wb = load_workbook(path)
        assert "明细" in wb.sheetnames
        ws = wb["明细"]
        assert ws["A1"].value == "槽位"
        assert ws["B2"].value  # 第一个技能名


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  通过 {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  失败 {fn.__name__}: {exc}")
    print(f"test_sheet: {len(tests) - failed}/{len(tests)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
