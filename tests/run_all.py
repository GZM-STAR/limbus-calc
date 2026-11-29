"""一次跑完全部单测（venv 里没装 pytest 也能用）。

    .venv\\Scripts\\python.exe tests\\run_all.py
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ["test_damage.py", "test_statuses.py", "test_battle.py", "test_value.py", "test_sheet.py"]

failed = []
for name in FILES:
    path = HERE / name
    print("=== " + name)
    proc = subprocess.run([sys.executable, str(path)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    print(out.strip())
    if proc.returncode != 0:
        failed.append(name)

print("=" * 40)
if failed:
    print("未通过：" + ", ".join(failed))
    sys.exit(1)
print("全部通过：" + " / ".join(FILES))
