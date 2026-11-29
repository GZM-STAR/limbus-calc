"""把一个人格导成「拉表」Excel（对齐社区常见的硬币增伤模板）。

表格结构（与截图一致）：

    1技能   硬币数量 | 硬币数值 | 基础点数 | 点数总和
    增伤    第 1 硬币增伤 | 第 2 硬币增伤 | ...
    第一乘区 攻击等级 | 第一乘区合计 | 其他乘区增伤
    合计    第 1 硬币增加伤害 | ...
    总伤害  = 点数总和 × (1 + 增伤) × (1 + 第一乘区)

公式全部写成 Excel 公式，用户改「增伤 / 攻击等级」就能重算。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import formula

TITLE_FILL = PatternFill("solid", fgColor="1F2933")
HEAD_FILL = PatternFill("solid", fgColor="F2C14E")
BONUS_FILL = PatternFill("solid", fgColor="F7D06C")
SUM_FILL = PatternFill("solid", fgColor="CDE6A8")
TOTAL_FILL = PatternFill("solid", fgColor="B9D9F0")

THIN = Side(style="thin", color="B0B7C3")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

PCT = "0.00%"
NUM = "0.00"

MAX_COINS = 5


def _put(ws, row: int, col: int, value: Any, *, bold: bool = False,
         fill: PatternFill | None = None, fmt: str | None = None,
         align: str = "center", size: int = 10, wrap: bool = False,
         color: str | None = None) -> None:
    cell = ws.cell(row=row, column=col, value=value)
    if color is None:
        color = "FFFFFF" if fill is TITLE_FILL else "1F2933"
    cell.font = Font(bold=bold, size=size, color=color)
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
    cell.border = BOX
    if fill is not None:
        cell.fill = fill
    if fmt:
        cell.number_format = fmt
    return None


def _skill_block(ws, top: int, slot: str, row: dict[str, Any], bonus: float,
                 attack_level: float, final_bonus: int = 0) -> dict[str, int]:
    """写一个技能的 8 行区块，返回关键单元格行号。"""

    coins = list(row.get("coins") or [])[:MAX_COINS]
    count = max(1, len(coins))
    power = int(row.get("power") or 0)
    coin_power = int(row.get("coin_power") or 0)
    name = row.get("name") or ""

    # 真实硬币点数：wiki 的条件加成会让后面的硬币多 1~2 点，只有等差时才能套模板公式
    real = [int(c) + final_bonus for c in coins] or [power + coin_power + final_bonus]
    step = real[1] - real[0] if len(real) > 1 else coin_power
    uniform = all(real[i + 1] - real[i] == step for i in range(len(real) - 1))

    # 第一行：标题 + 表头
    _put(ws, top, 1, f"{slot}技能 {name}", bold=True, fill=TITLE_FILL, align="left")
    for idx, head in enumerate(("硬币数量", "硬币数值", "基础点数", "点数总和"), start=2):
        _put(ws, top, idx, head, bold=True, fill=HEAD_FILL)

    # 第二行：数值
    tally_row = top + 1
    _put(ws, tally_row, 2, count)
    _put(ws, tally_row, 3, step)
    _put(ws, tally_row, 4, real[0])
    if uniform:
        sum_cell = f"B{tally_row}*D{tally_row}+C{tally_row}*B{tally_row}*(B{tally_row}-1)/2"
        _put(ws, tally_row, 5, f"={sum_cell}", fmt=NUM, bold=True)
    else:
        _put(ws, tally_row, 5, sum(real), fmt=NUM, bold=True)

    # 第三行：增伤
    bonus_row = top + 2
    _put(ws, bonus_row, 1, "增伤", bold=True)
    for i in range(MAX_COINS):
        _put(ws, bonus_row, 2 + i, f"第{i + 1}硬币增伤", bold=True, fill=BONUS_FILL, size=9, wrap=True)
    bonus_row += 1
    _put(ws, bonus_row, 1, "", bold=True)
    for i in range(MAX_COINS):
        _put(ws, bonus_row, 2 + i, bonus if i < count else 0, fmt=PCT)

    # 第一乘区
    zone_row = bonus_row + 2
    _put(ws, zone_row, 1, "第一乘区", bold=True)
    for idx, head in enumerate(("攻击等级", "第一乘区合计", "其他乘区增伤"), start=2):
        _put(ws, zone_row, idx, head, bold=True, fill=HEAD_FILL)
    zone_val = zone_row + 1
    _put(ws, zone_val, 2, attack_level, fmt=NUM)
    _put(ws, zone_val, 3, f"=B{zone_val}/(ABS(B{zone_val})+25)", fmt="0.000000000", bold=True)
    _put(ws, zone_val, 4, 0, fmt=PCT)

    # 合计：每枚硬币增加伤害 = 该枚点数 × 增伤
    add_row = zone_val + 2
    _put(ws, add_row, 1, "合计", bold=True)
    for i in range(MAX_COINS):
        _put(ws, add_row, 2 + i, f"第{i + 1}硬币增加伤害", bold=True, fill=SUM_FILL, size=9, wrap=True)
    add_val = add_row + 1
    _put(ws, add_val, 1, "", bold=True)
    for i in range(MAX_COINS):
        col = get_column_letter(2 + i)
        if i >= count:
            _put(ws, add_val, 2 + i, 0, fmt=NUM)
            continue
        if uniform:
            coin_pts = f"($D${tally_row}+{i}*$C${tally_row})"
        else:
            coin_pts = str(real[i])
        _put(ws, add_val, 2 + i, f"={coin_pts}*{col}${bonus_row}", fmt=NUM)

    # 总伤害（数值与标签同一行，和社区模板一致）
    total_row = add_val + 2
    _put(ws, total_row, 1, "总伤害", bold=True, fill=TOTAL_FILL)
    _put(ws, total_row, 2, "点数总和 ×（1+增伤）×（1+第一乘区）", align="left")
    _put(
        ws, total_row, 5,
        f"=E{tally_row}*(1+B{bonus_row})*(1+C{zone_val})",
        fmt=NUM, bold=True, fill=TOTAL_FILL,
    )
    return {
        "bonus_row": bonus_row,
        "zone_val": zone_val,
        "tally_row": tally_row,
        "total_val": total_row,
        "count": count,
    }


def _style_sheet(ws, last_row: int) -> None:
    ws.column_dimensions["A"].width = 20
    for idx in range(2, 2 + MAX_COINS):
        ws.column_dimensions[get_column_letter(idx)].width = 16
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A2"


def build(identity: dict[str, Any], tier: str = "4", bonus: float = 0.35,
          attack_level: float = 0.0, cond: bool = True,
          static: float = 0.0, dynamic: float = 0.0,
          burn_intensity: int = 0, tremor_intensity: int = 0,
          burn_layers: int = 3, chase: int = 0, reflip: int = 0) -> Workbook:
    """按截图模板生成一份拉表工作簿。

    `burn_intensity` / `tremor_intensity` 是对手身上的烧伤、震颤**强度**，
    用来吃「强度之和每有 N 级，最终威力 +M」这类条件加成；
    `chase` 是 6 回合里能打出的追击次数，`reflip` 是每技能的重投次数。
    """

    name = str(identity.get("name") or "人格")
    wb = Workbook()
    ws = wb.active
    ws.title = (name[:28] or "拉表")

    _put(ws, 1, 1, "角色名", bold=True, fill=HEAD_FILL)
    _put(ws, 1, 2, name, bold=True, align="left")
    ws.merge_cells("B1:C1")
    _put(ws, 1, 4, "阶段", bold=True, fill=HEAD_FILL)
    _put(ws, 1, 5, f"{tier} 阶", bold=True)
    _put(ws, 2, 1, "罪人", bold=True, fill=HEAD_FILL)
    _put(ws, 2, 2, str(identity.get("sinner") or ""), align="left")
    ws.merge_cells("B2:C2")
    _put(ws, 2, 4, "增伤口径", bold=True, fill=HEAD_FILL)
    _put(ws, 2, 5, "黄底都能改；改完 Excel 自动重算", align="left", size=9, wrap=True)

    # 对手/循环假设：驱动「最终威力 +N」与 6 回合循环
    _put(ws, 3, 1, "对手烧伤强度", bold=True, fill=HEAD_FILL, size=9)
    _put(ws, 3, 2, burn_intensity, fill=BONUS_FILL)
    _put(ws, 3, 3, "对手震颤强度", bold=True, fill=HEAD_FILL, size=9)
    _put(ws, 3, 4, tremor_intensity, fill=BONUS_FILL)
    _put(ws, 3, 5, "烧伤层数（回合末）", bold=True, fill=HEAD_FILL, size=9)
    _put(ws, 3, 6, burn_layers, fill=BONUS_FILL)
    _put(ws, 4, 1, "追击次数（6 回合）", bold=True, fill=HEAD_FILL, size=9)
    _put(ws, 4, 2, chase, fill=BONUS_FILL)
    _put(ws, 4, 3, "重投次数（每技能）", bold=True, fill=HEAD_FILL, size=9)
    _put(ws, 4, 4, reflip, fill=BONUS_FILL)
    _put(ws, 4, 5, "增伤", bold=True, fill=HEAD_FILL, size=9)
    _put(ws, 4, 6, bonus, fmt=PCT, fill=BONUS_FILL)

    rows = formula.summarize_identity(
        identity, tier=tier, static=static, dynamic=dynamic, cond=cond
    )["rows"]

    layers = {"烧伤强度": burn_intensity, "震颤强度": tremor_intensity}
    finals: dict[str, int] = {}
    for sk in identity.get("skills") or []:
        finals[str(sk.get("slot"))] = formula.final_power_bonus(sk, tier, layers, cond)

    cursor = 6
    totals: dict[str, int] = {}
    for row in rows:
        slot = str(row["slot"])
        info = _skill_block(ws, cursor, slot, row, bonus, attack_level,
                            finals.get(slot, 0))
        totals[slot] = info["total_val"]
        cursor = info["total_val"] + 2

    # 最终伤害合计（3 个 1 技能 + 2 个 2 技能 + 1 个 3 技能，与模板一致）
    combo = {"1": 3, "2": 2, "3": 1}
    parts = [f"{combo[s]}*E{totals[s]}" for s in ("1", "2", "3") if s in totals]
    label = "+".join(f"{combo[s]} 个 {s} 技能" for s in ("1", "2", "3") if s in totals)
    _put(ws, cursor, 1, "模板口径合计", bold=True, fill=SUM_FILL)
    _put(ws, cursor, 2, label, align="left")
    if parts:
        _put(ws, cursor, 5, "=" + "+".join(parts), fmt=NUM, bold=True, fill=SUM_FILL)
    template_row = cursor

    # ---- 6 回合循环（含追击 / 烧伤 / 重投），对齐实战测评的口径 ----
    cursor += 2
    _put(ws, cursor, 1, "6 回合循环", bold=True, fill=TITLE_FILL, align="left")
    for idx, head in enumerate(("回合", "技能", "本回合伤害", "累计"), start=2):
        _put(ws, cursor, idx, head, bold=True, fill=HEAD_FILL)
    head_row = cursor
    axis = ["1", "2", "3", "1", "2", "3"]
    chase_cell = "$B$4"
    reflip_cell = "$D$4"
    burn_cell = "$B$3"
    layers_cell = "$F$3"
    first_loop = head_row + 1
    for i, slot in enumerate(axis, start=1):
        r = first_loop + i - 1
        _put(ws, r, 1, i, bold=True, fill=HEAD_FILL)
        _put(ws, r, 2, int(slot), fill=BONUS_FILL)
        if slot in totals:
            dmg = f"E{totals[slot]}*(1+{reflip_cell})"
            dmg += f"+IF({i}<={chase_cell},E{totals['1']},0)"
            dmg += f"+{burn_cell}*{layers_cell}"
            _put(ws, r, 3, "=" + dmg, fmt=NUM, bold=True)
        else:
            _put(ws, r, 3, 0, fmt=NUM)
        _put(ws, r, 4, f"=SUM($C${first_loop}:C{r})", fmt=NUM)
    last_loop = first_loop + len(axis) - 1

    cursor = last_loop + 2
    _put(ws, cursor, 1, "循环总伤", bold=True, fill=SUM_FILL)
    _put(ws, cursor, 2, "6 回合 · 含追击/烧伤/重投", align="left", size=9)
    _put(ws, cursor, 5, f"=D{last_loop}", fmt=NUM, bold=True, fill=SUM_FILL)

    cursor += 2
    _put(ws, cursor, 1, "说明", bold=True, fill=HEAD_FILL)
    notes = [
        "基础点数 = 技能威力 + 硬币威力 + 最终威力加成（正硬币首枚最大；负硬币威力时首枚就是威力本身）。",
        "第一乘区 = 攻击等级 / (|攻击等级| + 25)，与项目里的等级差增伤同一公式。",
        "总伤害 = 点数总和 × (1 + 增伤) × (1 + 第一乘区)，改黄底单元格即重算。",
        "最终威力加成来自「对手烧伤/震颤强度之和每有 N 级」，改第 3 行强度即变。",
        "循环第 3 列 = 该技能总伤害 ×(1+重投) + 追击 + 烧伤回合末伤害；追击按 1 技能计。",
        "技能转化（迸射→迸射-正午、烙印→正午的解体）没自动替换，需要时把技能格改成对应行。",
        "状态收支、被动原文见「明细」页；游戏内抗性/暴击等仍按项目默认口径。",
    ]
    for idx, line in enumerate(notes, start=1):
        _put(ws, cursor + idx, 1, f"· {line}", align="left")
        ws.merge_cells(start_row=cursor + idx, start_column=1, end_row=cursor + idx, end_column=8)

    _style_sheet(ws, cursor)
    _detail_sheet(wb, identity, tier, rows, cond)
    return wb


def _detail_sheet(wb: Workbook, identity: dict[str, Any], tier: str,
                  rows: list[dict[str, Any]], cond: bool) -> None:
    ws = wb.create_sheet("明细")
    heads = ("槽位", "技能", "类型", "罪孽", "硬币", "拼点", "点数总和", "伤害", "状态收支", "特殊效果")
    for idx, head in enumerate(heads, start=1):
        _put(ws, 1, idx, head, bold=True, fill=HEAD_FILL)
    for r, row in enumerate(rows, start=2):
        _put(ws, r, 1, str(row["slot"]))
        _put(ws, r, 2, str(row["name"]), align="left")
        _put(ws, r, 3, str(row["type"]))
        _put(ws, r, 4, str(row["sin"]))
        _put(ws, r, 5, f"{','.join(str(c) for c in row.get('coins') or [])}", align="left")
        _put(ws, r, 6, int(row.get("clash") or 0))
        _put(ws, r, 7, int(row.get("sum") or 0))
        _put(ws, r, 8, int(row.get("damage") or 0))
        _put(ws, r, 9, str(row.get("flow", {}).get("label") or "—"), align="left")
        effects = "；".join(str(x) for x in (row.get("effect_notes") or [])) or "—"
        _put(ws, r, 10, effects, align="left")

    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 24
    ws.column_dimensions["C"].width = 8
    ws.column_dimensions["D"].width = 8
    ws.column_dimensions["E"].width = 20
    ws.column_dimensions["F"].width = 8
    ws.column_dimensions["G"].width = 10
    ws.column_dimensions["H"].width = 8
    ws.column_dimensions["I"].width = 26
    ws.column_dimensions["J"].width = 90
    ws.sheet_view.showGridLines = False


def export(identity: dict[str, Any], out_dir: Path, tier: str = "4",
           bonus: float = 0.35, attack_level: float = 0.0, cond: bool = True,
           static: float = 0.0, dynamic: float = 0.0,
           burn_intensity: int = 0, tremor_intensity: int = 0,
           burn_layers: int = 3, chase: int = 0, reflip: int = 0) -> Path:
    """生成并保存 `<人格名>-拉表.xlsx`，返回文件路径。"""

    safe = str(identity.get("name") or "人格")
    for ch in '\\/:*?"<>|':
        safe = safe.replace(ch, "_")
    path = Path(out_dir) / f"{safe}-拉表.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    build(identity, tier=tier, bonus=bonus, attack_level=attack_level,
          cond=cond, static=static, dynamic=dynamic,
          burn_intensity=burn_intensity, tremor_intensity=tremor_intensity,
          burn_layers=burn_layers, chase=chase, reflip=reflip).save(path)
    return path
