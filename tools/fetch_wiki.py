"""从边狱巴士中文维基抓人格数据，落成本地 JSON。

数据源：limbuscompany.huijiwiki.com（MediaWiki 1.38 + 语义扩展）。
用官方 api.php，不解析 HTML 页面 —— wikitext 里的模板参数是结构化的，
比从渲染后的 DOM 里抠数字稳得多。

接口（两个都免登录，但**必须带浏览器 UA**，否则 403）：
    /api.php?action=query&list=allpages&apprefix=李箱   → 列出某人名下全部页面
    /api.php?action=parse&page=李箱蜘蛛巢食指父辈&prop=wikitext → 取模板参数

用法：
    python tools/fetch_wiki.py --sinner 李箱
    python tools/fetch_wiki.py --page 李箱蜘蛛巢食指父辈
    python tools/fetch_wiki.py --sinner 李箱 --dry     # 只打印不落盘
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API = "https://limbuscompany.huijiwiki.com/api.php"
#: 站点在 Cloudflare 后面，只带 UA 会 403 —— 必须凑齐一整套「浏览器会发的头」
#: （实测：只有 Accept 不够，缺 Sec-Fetch-* 与 Referer 一律 403）
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://limbuscompany.huijiwiki.com/wiki/%E9%A6%96%E9%A1%B5",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Upgrade-Insecure-Requests": "1",
}
#: 礼节性间隔，避免把别人站点打疼
DELAY = 0.8

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "identities"

#: 这些页面是剧情/愚人节变体，不是可用人格
SKIP_PATTERNS = ("剧情", "/2026愚人节", "/2025愚人节", "的自我碎片", "高级定制")

SKILL_SLOTS = (1, 2, 3, 4, 5, 6)
#: 只抓 4 阶（主口径）和 3 阶（对照）。1/2 阶按用户口径下线：
#: 灰机 wiki 也没维护 1 阶（S3、S4 全 188 张都缺），抓了只能是空壳。
TIERS = (3, 4)


def api_get(params: dict[str, str]) -> dict[str, Any]:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "utf8": "1"})
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_pages(prefix: str) -> list[str]:
    data = api_get(
        {"action": "query", "list": "allpages", "apprefix": prefix, "aplimit": "200"}
    )
    return [p["title"] for p in data.get("query", {}).get("allpages", [])]


def get_wikitext(title: str) -> str:
    data = api_get({"action": "parse", "page": title, "prop": "wikitext"})
    if "error" in data:
        raise RuntimeError(f"{title}: {data['error'].get('info')}")
    return data["parse"]["wikitext"]["*"]


def _params(wikitext: str) -> dict[str, str]:
    """把 {{技能链接|键=值|...}} 的参数拉平成一个 dict。"""
    out: dict[str, str] = {}
    for line in wikitext.splitlines():
        line = line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        key, _, value = line[1:].partition("=")
        out[key.strip()] = value.strip()
    return out


def _int(value: str | None) -> int | None:
    if not value:
        return None
    m = re.search(r"[-+]?\d+", value)
    return int(m.group()) if m else None


STATUS_RE_LAYER = re.compile(r"(\d+)\s*层\s*\{\{状态2\|([^}|]+)")
STATUS_RE_INT = re.compile(r"(\d+)\s*级\s*\{\{状态2\|([^}|]+)")
STATUS_RE_LAYER2 = re.compile(r"\{\{状态2\|([^}|]+)\}\}\s*(\d+)\s*层")
#: 会造成持续伤害的负面状态（呼吸法/充能这类是自身增益，不算 DOT）
DOT_STATUSES = {"出血", "烧伤", "震颤", "破裂", "沉水", "中毒", "感染"}


def _statuses(text: str) -> list[dict[str, Any]]:
    """从效果文本里抽「N 层 X / N 级 X」。"""
    out: list[dict[str, Any]] = []
    for m in STATUS_RE_LAYER.finditer(text):
        out.append({"name": m.group(2), "layers": int(m.group(1)), "intensity": None})
    for m in STATUS_RE_LAYER2.finditer(text):
        out.append({"name": m.group(1), "layers": int(m.group(2)), "intensity": None})
    for m in STATUS_RE_INT.finditer(text):
        out.append({"name": m.group(2), "layers": None, "intensity": int(m.group(1))})
    return out


def parse_identity(title: str, wikitext: str, sinner: str = "") -> dict[str, Any]:
    raw = _params(wikitext)

    skills: list[dict[str, Any]] = []
    for slot in SKILL_SLOTS:
        name = raw.get(f"{slot}技能-名称")
        if not name:
            continue
        skill: dict[str, Any] = {
            "slot": slot,
            "name": name,
            # 有些页面的守备技能把类型写成不带前缀的 |类型=守备
            "type": raw.get(f"{slot}技能-类型") or raw.get("类型", ""),
            "sin": raw.get(f"{slot}技能-罪孽", "") or raw.get(f"{slot}技能-罪孽2", ""),
            "attack_weight": _int(raw.get(f"{slot}技能-攻击容量")),
            "coin_count": _int(raw.get(f"{slot}技能-硬币数")),
            "clash_mod": _int(raw.get(f"{slot}技能-修正值")),
            "tiers": {},
        }
        for tier in TIERS:
            power = _int(raw.get(f"{slot}技能-{tier}阶技能威力"))
            coin_power = _int(raw.get(f"{slot}技能-{tier}阶硬币威力"))
            effect = raw.get(f"{slot}技能-{tier}阶", "")
            if power is None and coin_power is None and not effect:
                continue
            skill["tiers"][str(tier)] = {
                "power": power,
                "coin_power": coin_power,
                "effect": effect.replace("<br>", "\n") if effect else "",
                "statuses": _statuses(effect or ""),
            }
        skills.append(skill)

    return {
        "id": slug(title),
        "name": title,
        "sinner": sinner or title[:2],
        "source": f"{API.replace('/api.php', '')}/wiki/{urllib.parse.quote(title)}",
        "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "skills": skills,
    }


def slug(title: str) -> str:
    """中文标题转文件名：保留中文，去掉路径非法字符。"""
    return re.sub(r'[\\/:*?"<>|\s]+', "_", title)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="抓取边狱巴士维基的人格数据")
    ap.add_argument("--sinner", help="角色名，如 李箱（抓该角色名下全部人格）")
    ap.add_argument("--page", help="单个页面标题，如 李箱蜘蛛巢食指父辈")
    ap.add_argument("--dry", action="store_true", help="只打印，不写文件")
    args = ap.parse_args(argv)

    if args.page:
        titles = [args.page]
    elif args.sinner:
        titles = [t for t in list_pages(args.sinner) if not any(p in t for p in SKIP_PATTERNS)]
        # 「李箱」本身是角色介绍页，不是人格；名字完全相同的跳过
        titles = [t for t in titles if t != args.sinner]
    else:
        ap.error("需要 --sinner 或 --page")

    if not titles:
        print("没有匹配到页面", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for i, title in enumerate(titles, 1):
        try:
            wikitext = get_wikitext(title)
            # 「李箱LCE E.G.O:提灯」这类单冒号标题是重定向页，跟随后取真页面
            head = wikitext.lstrip()[:12].upper()
            if head.startswith("#REDIRECT") or head.startswith("#重定向"):
                target = re.search(r"\[\[([^\]|]+)", wikitext)
                if not target:
                    raise RuntimeError("重定向页但找不到目标")
                title = target.group(1).strip()
                wikitext = get_wikitext(title)
            record = parse_identity(title, wikitext, args.sinner or "")
        except Exception as exc:  # noqa: BLE001 - 单页失败不该中断整批
            print(f"[{i}/{len(titles)}] 失败 {title}: {exc}", file=sys.stderr)
            continue

        if not record["skills"]:
            # 重定向页或纯介绍页，不落盘（顺手清掉历史脏文件）
            stale = OUT_DIR / f"{record['id']}.json"
            if stale.exists():
                stale.unlink()
            print(f"[{i}/{len(titles)}] 跳过（无技能数据）{title}")
            continue

        n_skill = len(record["skills"])
        coins = sum(s.get("coin_count") or 0 for s in record["skills"])
        print(f"[{i}/{len(titles)}] {title}  技能 {n_skill} 个 / 硬币合计 {coins}")

        if not args.dry:
            path = OUT_DIR / f"{record['id']}.json"
            path.write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        ok += 1
        time.sleep(DELAY)

    print(f"完成：{ok}/{len(titles)} 个页面" + ("" if args.dry else f"，写入 {OUT_DIR}"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
