"""数据迁移：把 1 阶（以及残留的 2 阶）从人格 JSON 里摘掉。

背景（用户 2026-11-29 口径）：拉表只算 4 阶，3 阶留作对照；1/2 阶不进计算，
留着只会让「缺阶段」判断变成「悄悄拿 1 阶顶替」，所以直接从数据里删干净。
wiki 侧本来也没维护 1 阶（S3、S4 全 188 张都缺），删掉不损失信息。

用法：
    python tools/migrate_tiers.py           # 预览
    python tools/migrate_tiers.py --apply   # 真删
    python tools/migrate_tiers.py --apply --backup   # 先备份再删
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

DROP = ("1", "2")
ROOT = Path(__file__).resolve().parent.parent
IDENTITIES = ROOT / "data" / "identities"


def migrate(apply: bool = False, backup: bool = False) -> dict[str, int]:
    files = sorted(IDENTITIES.glob("*.json"))
    touched = 0
    dropped: dict[str, int] = {}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = ROOT / "_参考" / f"identities-{stamp}"

    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        changed = False
        for skill in data.get("skills") or []:
            tiers = skill.get("tiers") or {}
            for key in list(tiers):
                if key in DROP:
                    del tiers[key]
                    dropped[key] = dropped.get(key, 0) + 1
                    changed = True
        if not changed:
            continue
        touched += 1
        if not apply:
            continue
        if backup:
            backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, backup_dir / file.name)
        file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return {"files": len(files), "touched": touched, "dropped": dropped, "apply": apply}


def main() -> None:
    parser = argparse.ArgumentParser(description="删掉 1/2 阶数据")
    parser.add_argument("--apply", action="store_true", help="真正写回文件")
    parser.add_argument("--backup", action="store_true", help="写回前备份到 _参考/")
    args = parser.parse_args()
    result = migrate(apply=args.apply, backup=args.backup)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not args.apply:
        print("（预览模式，加 --apply 才会改文件）")


if __name__ == "__main__":
    main()
