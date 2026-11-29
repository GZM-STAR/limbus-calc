"""抓人格被动数据（Data:Identitypassive.tabx → data/passives.json）。

被动表 461 行，按 (罪人, 人格代号) 分组。人格代号是人格 id 去掉罪人名后的前缀，
例如 「李箱LCB罪人」→ 代号 LCB、「李箱Dieci协会南部4科」→ 代号 Dieci协会。

用法：
    python tools/fetch_passives.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

API = "https://limbuscompany.huijiwiki.com/api.php"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://limbuscompany.huijiwiki.com/wiki/%E9%A6%96%E9%A1%B5",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Upgrade-Insecure-Requests": "1",
}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "passives.json")


def wikitext(title: str) -> str:
    url = API + "?" + urllib.parse.urlencode(
        {"action": "parse", "page": title, "prop": "wikitext", "format": "json"}
    )
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))["parse"]["wikitext"]["*"]


def main() -> int:
    raw = wikitext("Data:Identitypassive.tabx")
    obj = json.loads(raw)
    fields = [f["name"] for f in obj["schema"]["fields"]]
    rows = [dict(zip(fields, r)) for r in obj["data"]]

    groups: dict[str, list[dict]] = {}
    for d in rows:
        key = "%s|%s" % (d.get("sinner") or "", d.get("picture") or "")
        item = {
            "name": d.get("name") or "",
            "where": d.get("where") or "",
            "trigger": d.get("trigger") or "",
            "level": d.get("level1"),
            "desc": _clean(d.get("desc1") or ""),
            "level2": d.get("level2"),
            "desc2": _clean(d.get("desc2") or ""),
            "condition": _condition(d),
        }
        groups.setdefault(key, []).append(item)

    payload = {
        "note": "来源 Data:Identitypassive.tabx（灰机 wiki），按 罪人|人格代号 分组",
        "count": len(rows),
        "groups": groups,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print("saved %s  groups=%d  passives=%d" % (OUT, len(groups), len(rows)))
    return 0


def _condition(d: dict) -> str:
    """共鸣条件：aff+num 组合成「4 忧郁共鸣」这样的一句话。"""
    parts = []
    for i in (1, 2, 3):
        aff = d.get("aff%d" % i)
        num = d.get("num%d" % i)
        if aff and num:
            parts.append("%s×%s" % (aff, num))
    return "、".join(parts)


def _clean(s: str) -> str:
    """把 {{状态2|沉沦|4=负面}} 这类模板压成纯文字，界面直接能读。"""
    out = []
    i = 0
    while i < len(s):
        if s.startswith("{{", i):
            end = s.find("}}", i)
            if end < 0:
                out.append(s[i:])
                break
            inner = s[i + 2:end]
            parts = [p for p in inner.split("|") if "=" not in p]
            out.append(parts[-1] if parts else "")
            i = end + 2
        elif s.startswith("<br>", i):
            out.append("\n")
            i += 4
        else:
            out.append(s[i])
            i += 1
    return "".join(out).strip()


if __name__ == "__main__":
    sys.exit(main())
