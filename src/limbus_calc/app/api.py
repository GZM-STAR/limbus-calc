"""暴露给前端的 API（pywebview 的 js_api 桥）。

JS 侧调用方式：`await window.pywebview.api.方法名(参数)`。
**约束**：参数与返回值必须 JSON 可序列化 —— 传 Path / datetime / set 会直接报错，
所以对外一律用 str / int / float / bool / list / dict。

命名：方法名用 snake_case（与 Python 一致），前端负责适配。
以下划线开头的方法不会暴露给 JS。
"""

from __future__ import annotations

import json
import logging
import platform
import sys
import time
import traceback
import webbrowser
from functools import lru_cache
from pathlib import Path
from typing import Any

import webview

from ..core import battle, formula, passives, rotation, sheet, statuses, value
from . import paths
from .settings import Settings

APP_NAME = "霍恩海姆研究所"
#: 版本号只在这里改 —— 界面、报告、git tag 都从这读
APP_VERSION = "0.8.1"

#: 修正系数默认值：静态（抗性 + 暴击 + 等级差，按 wiki 常见值取 0.15）、动态（脆弱/拼点加成）
DEFAULT_STATIC = 0.15
DEFAULT_DYNAMIC = 0.0
#: 参与计算的同步阶段（1/2 阶按用户口径下线）
SUPPORTED_TIERS = formula.SUPPORTED_TIERS
DEFAULT_TIER = formula.DEFAULT_TIER

log = logging.getLogger(__name__)

#: 游戏里 12 名罪人的固定顺序（下拉框按这个排，不按数据量）
CANON_SINNERS = (
    "李箱", "浮士德", "堂吉诃德", "良秀", "默尔索", "鸿璐",
    "希斯克利夫", "以实玛利", "罗佳", "辛克莱", "奥提斯", "格里高尔",
)


class JsApi:
    """前端能调用的全部能力都在这一个类里。"""

    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._settings: Settings | None = None
    # ---------- 生命周期 ----------

    def bind(self, window: webview.Window) -> None:
        self._window = window

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = Settings.load()
        return self._settings

    def _safe(self, func, *args) -> dict[str, Any]:
        """所有对外方法的统一异常包装：永远返回 {ok, data|error}，不把栈抛给 JS。"""
        try:
            return {"ok": True, "data": func(*args)}
        except Exception as exc:  # noqa: BLE001 - 桥接层必须兜住一切
            log.error("API 调用失败: %s\n%s", exc, traceback.format_exc())
            return {
                "ok": False,
                "error": str(exc),
                "type": type(exc).__name__,
                "trace": traceback.format_exc(limit=3).splitlines()[-3:],
            }

    # ---------- 信息 ----------

    def app_info(self) -> dict[str, Any]:
        return self._safe(
            lambda: {
                "name": APP_NAME,
                "version": APP_VERSION,
                "python": sys.version.split()[0],
                "platform": f"{platform.system()} {platform.release()}",
                "paths": paths.describe(),
                "settings_file": str(self.settings.path),
                "webview": _webview_version(),
            }
        )

    def get_settings(self) -> dict[str, Any]:
        return self._safe(
            lambda: {
                "items": self.settings.public(),
                "pages": self.settings.pages(),
                "file": str(self.settings.path),
            }
        )

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        def _do() -> dict[str, Any]:
            self.settings.update(values or {})
            self.settings.save()
            return {"saved": len(values or {}), "file": str(self.settings.path)}

        return self._safe(_do)

    def reset_settings(self) -> dict[str, Any]:
        def _do() -> dict[str, Any]:
            self.settings.reset()
            self.settings.save()
            return {"items": self.settings.public()}

        return self._safe(_do)

    # ---------- 数据 ----------

    def list_identities(self) -> dict[str, Any]:
        """列出 data/identities 下的人格文件（M1 才有内容）。"""

        def _do() -> list[dict[str, Any]]:
            folder = paths.data_dir() / "identities"
            if not folder.is_dir():
                return []
            out: list[dict[str, Any]] = []
            for file in sorted(folder.glob("*.json")):
                try:
                    with open(file, "r", encoding="utf-8") as fh:
                        meta = json.load(fh)
                    name = meta.get("name", file.stem)
                    sinner = meta.get("sinner", "")
                    # 名字形如「李箱蜘蛛巢食指父辈」，前缀是罪人名，下拉里去掉更好读
                    short = name[len(sinner):] if sinner and name.startswith(sinner) else name
                    out.append(
                        {
                            "id": meta.get("id", file.stem),
                            "name": name,
                            "short": short or name,
                            "sinner": sinner,
                            "identity": meta.get("identity", ""),
                            "rarity": meta.get("rarity", ""),
                            "skills": len(meta.get("skills") or []),
                        }
                    )
                except (OSError, json.JSONDecodeError) as exc:
                    out.append(
                        {"id": file.stem, "name": f"（读取失败：{exc}）", "short": file.stem, "sinner": "", "identity": "", "rarity": "", "skills": 0}
                    )
            return out

        return self._safe(_do)

    def list_sinners(self) -> dict[str, Any]:
        """12 名罪人 + 各自人格数，供前端做两级下拉。"""

        def _do() -> list[dict[str, Any]]:
            folder = paths.data_dir() / "identities"
            if not folder.is_dir():
                return []
            counter: dict[str, int] = {}
            for file in folder.glob("*.json"):
                try:
                    with open(file, "r", encoding="utf-8") as fh:
                        meta = json.load(fh)
                except (OSError, json.JSONDecodeError):
                    continue
                sinner = meta.get("sinner") or ""
                if sinner:
                    counter[sinner] = counter.get(sinner, 0) + 1
            order = {n: i for i, n in enumerate(CANON_SINNERS)}
            items = [{"sinner": k, "count": v} for k, v in counter.items()]
            items.sort(key=lambda it: (order.get(it["sinner"], 99), it["sinner"]))
            return items

        return self._safe(_do)

    def identity_detail(self, identity_id: str) -> dict[str, Any]:
        """读单个人格完整 JSON（含技能/阶段/效果文本）+ 被动。"""

        def _do() -> dict[str, Any]:
            file = paths.data_dir() / "identities" / f"{identity_id}.json"
            if not file.is_file():
                raise FileNotFoundError(f"找不到人格文件：{file.name}")
            with open(file, "r", encoding="utf-8") as fh:
                identity = json.load(fh)
            identity["passives"] = passives.for_identity(
                identity, passives.load(paths.data_dir()).get("groups") or {}
            )
            return identity

        return self._safe(_do)

    def calc(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """算一张人格的伤害表 + 6 回合战斗模拟 + 定位判定。

        payload: {identity, tier, static, dynamic, cond, enemy_clash, enemy_hp}
            identity  人格 id（文件名，不含 .json）
            tier      同步阶段，只认 "4" / "3"，其它值一律按 4 阶
            static    静态修正（抗性/暴击/等级差之和），0.15 = +15%
            dynamic   动态修正（脆弱/拼点加成之和）
        """

        def _do() -> dict[str, Any]:
            payload_ = payload or {}
            identity_id = str(payload_.get("identity") or "")
            if not identity_id:
                raise ValueError("没有选择人格")
            identity = _load_identity(identity_id)

            tier = _tier_of(payload_.get("tier"))
            static = float(payload_.get("static") if payload_.get("static") is not None else DEFAULT_STATIC)
            dynamic = float(payload_.get("dynamic") if payload_.get("dynamic") is not None else DEFAULT_DYNAMIC)
            cond = bool(payload_.get("cond", True))

            report = formula.summarize_identity(
                identity, tier=tier, static=static, dynamic=dynamic, cond=cond
            )
            sim = battle.simulate(
                identity,
                tier=tier,
                static=static,
                dynamic=dynamic,
                cond=cond,
                enemy_clash=int(payload_.get("enemy_clash") or 10),
                enemy_hp=int(payload_.get("enemy_hp") or 2000),
            )
            report["battle"] = _slim(sim)
            report["role"] = battle.classify(
                battle.metrics(identity, tier=tier, static=static, dynamic=dynamic, cond=cond),
                _pool(tier, static, dynamic, cond),
            )
            for prof in _value_pool(tier, static, dynamic, cond):
                if prof["id"] == identity_id:
                    report["value"] = {
                        "theory": prof.get("theory"),
                        "stress": prof.get("stress"),
                        "reach": prof.get("reach"),
                        "startup": prof.get("startup"),
            "startup_turn": prof.get("startup_turn"),
            "peak_turn_damage": prof.get("peak_turn_damage"),
                        "clash_risk": prof.get("clash_risk"),
                        "cond_load": prof.get("cond_load"),
                        "score": prof.get("score"),
                        "verdict": prof.get("verdict"),
                        "type": prof.get("type"),
                        "type_note": prof.get("type_note"),
                        "tags": prof.get("tags") or [],
                        "clash": prof.get("clash"),
                        "support": prof.get("support"),
                        "support_names": prof.get("support_names") or [],
                    }
                    break
            report["passives"] = passives.for_identity(
                identity, passives.load(paths.data_dir()).get("groups") or {}
            )
            report["stub"] = False
            report["ready"] = True
            return report

        return self._safe(_do)

    def status_rules(self) -> dict[str, Any]:
        """七种状态的叠加 / 损失 / 触发规则（界面「状态体系」卡片用它）。"""

        def _do() -> dict[str, Any]:
            return {
                "order": list(statuses.ORDER),
                "debuffs": list(statuses.DEBUFFS),
                "buffs": list(statuses.SELF_BUFFS),
                "dot": [n for n in statuses.ORDER if statuses.is_dot(n)],
                "rules": statuses.public(),
            }

        return self._safe(_do)

    def rank_identities(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """全体人格一张表：6 回合直伤 / 持续伤害 / 挂层速度 / 定位。

        payload: {tier, static, dynamic, cond}
        排序按总伤害从高到低，同时给出百分位，方便看「谁该当输出手」。
        """

        def _do() -> dict[str, Any]:
            payload_ = payload or {}
            tier = _tier_of(payload_.get("tier"))
            static = float(payload_.get("static") if payload_.get("static") is not None else DEFAULT_STATIC)
            dynamic = float(payload_.get("dynamic") if payload_.get("dynamic") is not None else DEFAULT_DYNAMIC)
            cond = bool(payload_.get("cond", True))
            pool = _pool(tier, static, dynamic, cond)
            values = {r["id"]: r for r in _value_pool(tier, static, dynamic, cond)}
            rows = []
            for item in pool:
                identity = _load_identity(str(item["id"]))
                role = battle.classify(item, pool)
                prof = values.get(str(item["id"])) or {}
                rows.append({
                    "id": item["id"],
                    "name": item["name"],
                    "sinner": identity.get("sinner", ""),
                    "damage": item["damage"],
                    "direct": item["direct"],
                    "dot": item["dot"],
                    "dot_share": item["dot_share"],
                    "layers_per_turn": item["layers_per_turn"],
                    "peak_layers": item["peak_layers"],
                    "role": role["kind"],
                    "role_label": role["label"],
                    "theory": prof.get("theory"),
                    "stress": prof.get("stress"),
                    "reach": prof.get("reach"),
                    "startup": prof.get("startup"),
            "startup_turn": prof.get("startup_turn"),
            "peak_turn_damage": prof.get("peak_turn_damage"),
                    "clash_risk": prof.get("clash_risk"),
                    "cond_load": prof.get("cond_load"),
                    "score": prof.get("score"),
                    "verdict": prof.get("verdict"),
                    "type": prof.get("type"),
                    "type_note": prof.get("type_note"),
                    "tags": prof.get("tags") or [],
                    "clash": prof.get("clash"),
                    "support": prof.get("support"),
                    "support_names": prof.get("support_names") or [],
                    "crit_used": prof.get("crit_used"),
                })
            rows.sort(key=lambda r: (r["score"] or 0, r["damage"]), reverse=True)
            return {
                "tier": tier,
                "tier_note": formula.TIER_NOTE.get(tier, ""),
                "count": len(rows),
                "rows": rows,
                "rules": statuses.public(),
                "weights": value.WEIGHTS,
                "features": list(value.FEATURES),
                "scenarios": {k: dict(v) for k, v in value.SCENARIOS.items()},
            }

        return self._safe(_do)

    def value_report(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """单个人格的实用价值画像：理论上限 / 现实 / 压力 / 达成率 / 起爆 / 条件负载。"""

        def _do() -> dict[str, Any]:
            payload_ = payload or {}
            identity_id = str(payload_.get("identity") or "")
            if not identity_id:
                raise ValueError("没有选择人格")
            identity = _load_identity(identity_id)
            tier = _tier_of(payload_.get("tier"))
            static = float(payload_.get("static") if payload_.get("static") is not None else DEFAULT_STATIC)
            dynamic = float(payload_.get("dynamic") if payload_.get("dynamic") is not None else DEFAULT_DYNAMIC)
            cond = bool(payload_.get("cond", True))
            prof = value.profile(identity, tier=tier, static=static,
                                 dynamic=dynamic, cond=cond)
            for row in _value_pool(tier, static, dynamic, cond):
                if row["id"] == identity_id:
                    prof["score"] = row.get("score")
                    prof["score_parts"] = row.get("score_parts")
                    prof["verdict"] = row.get("verdict")
                    break
            else:
                prof["verdict"] = value.verdict(prof)
            prof["weights"] = value.WEIGHTS
            prof["scenarios"] = {k: dict(v) for k, v in value.SCENARIOS.items()}
            return prof

        return self._safe(_do)

    def simulate(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """排轴模拟：把技能按回合排好，逐回合结算。

        payload: {identity, tier, static, dynamic, sequence:[槽号或null...],
                  enemy_clash, enemy_hp, cond, decay}
        """

        def _do() -> dict[str, Any]:
            payload_ = payload or {}
            identity_id = str(payload_.get("identity") or "")
            if not identity_id:
                raise ValueError("没有选择人格")
            identity = _load_identity(identity_id)

            sequence = payload_.get("sequence") or []
            result = rotation.simulate(
                identity,
                sequence=list(sequence),
                tier=_tier_of(payload_.get("tier")),
                static=float(payload_.get("static") or 0.0),
                dynamic=float(payload_.get("dynamic") or 0.0),
                enemy_clash=int(payload_.get("enemy_clash") or 10),
                enemy_hp=int(payload_.get("enemy_hp") or 2000),
                enemy_coins=int(payload_.get("enemy_coins") or 1),
                cond=bool(payload_.get("cond", True)),
                decay=bool(payload_.get("decay", True)),
            )
            result["role"] = battle.classify(                battle.metrics(
                    identity,
                    tier=_tier_of(payload_.get("tier")),
                    static=float(payload_.get("static") or 0.0),
                    dynamic=float(payload_.get("dynamic") or 0.0),
                    cond=bool(payload_.get("cond", True)),
                ),
                _pool(
                    _tier_of(payload_.get("tier")),
                    float(payload_.get("static") or 0.0),
                    float(payload_.get("dynamic") or 0.0),
                    bool(payload_.get("cond", True)),
                ),
            )
            return result

        return self._safe(_do)

    # ---------- 排轴存档 ----------

    def _labs_dir(self) -> Path:
        folder = paths.writable_dir("labs")
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def list_labs(self) -> dict[str, Any]:
        """列出已保存的排轴方案。"""

        def _do() -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            for file in sorted(self._labs_dir().glob("*.json")):
                try:
                    with open(file, "r", encoding="utf-8") as fh:
                        data = json.load(fh)
                except (OSError, json.JSONDecodeError):
                    continue
                out.append(
                    {
                        "id": file.stem,
                        "title": data.get("title") or file.stem,
                        "identity": data.get("identity", ""),
                        "identity_name": data.get("identity_name", ""),
                        "tier": data.get("tier", "4"),
                        "turns": len(data.get("sequence") or []),
                        "saved_at": data.get("saved_at", ""),
                    }
                )
            out.sort(key=lambda it: it["saved_at"], reverse=True)
            return out

        return self._safe(_do)

    def save_lab(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """保存一份排轴方案（同名覆盖）。

        payload: {name, identity, identity_name, tier, static, dynamic,
                  cond, decay, enemy_clash, enemy_hp, sequence}
        """

        def _do() -> dict[str, Any]:
            data = dict(payload or {})
            title = str(data.get("name") or "").strip()
            if not title:
                raise ValueError("请先给方案起个名字")
            if not data.get("identity"):
                raise ValueError("还没有选择人格")
            safe = "".join(c for c in title if c not in '\\/:*?"<>|').strip() or "方案"
            data["title"] = title
            data["saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            file = self._labs_dir() / f"{safe}.json"
            with open(file, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            return {"id": safe, "file": str(file), "saved_at": data["saved_at"]}

        return self._safe(_do)

    def load_lab(self, lab_id: str) -> dict[str, Any]:
        """读一份排轴方案。"""

        def _do() -> dict[str, Any]:
            file = self._labs_dir() / f"{lab_id}.json"
            if not file.is_file():
                raise FileNotFoundError(f"找不到方案：{lab_id}")
            with open(file, "r", encoding="utf-8") as fh:
                return json.load(fh)

        return self._safe(_do)

    def delete_lab(self, lab_id: str) -> dict[str, Any]:
        """删一份排轴方案。"""

        def _do() -> dict[str, Any]:
            file = self._labs_dir() / f"{lab_id}.json"
            if file.is_file():
                file.unlink()
            return {"removed": not file.is_file()}

        return self._safe(_do)

    # ---------- 拉表导出 ----------

    def export_sheet(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """把一个人格导成「拉表」Excel（硬币增伤模板），返回文件路径。"""

        def _do() -> dict[str, Any]:
            payload_ = payload or {}
            identity = _load_identity(str(payload_.get("identity") or ""))
            tier = _tier_of(payload_.get("tier"))
            out_dir = Path(str(payload_.get("out_dir") or paths.writable_dir("output")))
            bonus = float(payload_.get("bonus") if payload_.get("bonus") is not None else 0.35)
            attack_level = float(payload_.get("attack_level") or 0.0)
            cond = bool(payload_.get("cond", True))
            file = sheet.export(
                identity, out_dir, tier=tier, bonus=bonus,
                attack_level=attack_level, cond=cond,
                static=DEFAULT_STATIC, dynamic=DEFAULT_DYNAMIC,
                burn_intensity=int(payload_.get("burn_intensity") if payload_.get("burn_intensity") is not None else 15),
                tremor_intensity=int(payload_.get("tremor_intensity") or 0),
                burn_layers=int(payload_.get("burn_layers") if payload_.get("burn_layers") is not None else 3),
                chase=int(payload_.get("chase") if payload_.get("chase") is not None else 3),
                reflip=int(payload_.get("reflip") or 0),
            )
            return {"file": str(file), "dir": str(file.parent), "name": identity["name"]}

        return self._safe(_do)

    # ---------- 系统交互 ----------

    def pick_directory(self, initial: str = "") -> dict[str, Any]:
        """弹出文件夹选择框，返回绝对路径。"""

        def _do() -> str:
            if self._window is None:
                raise RuntimeError("窗口尚未就绪")
            result = self._window.create_file_dialog(
                webview.FOLDER_DIALOG,
                directory=initial or str(paths.exe_dir()),
            )
            if not result:
                return ""
            first = result[0]
            return str(first) if not isinstance(first, str) else first

        return self._safe(_do)

    def open_folder(self, which: str = "data") -> dict[str, Any]:
        """在资源管理器里打开 data / output / config 等目录。"""

        def _do() -> str:
            target = {
                "data": lambda: paths.data_dir(),
                "output": lambda: paths.writable_dir("output"),
                "config": lambda: paths.settings_path().parent,
                "logs": lambda: paths.writable_dir("logs"),
                "root": paths.exe_dir,
            }.get(which)
            if target is None:
                raise ValueError(f"不支持的目录：{which}")
            folder = Path(target())
            if sys.platform.startswith("win"):
                import os

                os.startfile(str(folder))  # noqa: S606 - 打开资源管理器
            return str(folder)

        return self._safe(_do)

    def open_url(self, url: str) -> dict[str, Any]:
        return self._safe(lambda: webbrowser.open(url) or url)

    def window_action(self, action: str) -> dict[str, Any]:
        """窗口控制：minimize / maximize / close。"""

        def _do() -> str:
            if self._window is None:
                raise RuntimeError("窗口尚未就绪")
            if action == "minimize":
                self._window.minimize()
            elif action == "maximize":
                self._window.maximize()
            elif action == "close":
                self._window.destroy()
            else:
                raise ValueError(f"未知窗口操作：{action}")
            return action

        return self._safe(_do)


def _tier_of(raw: Any) -> str:
    """归一化同步阶段：只认 3 / 4，其它（含老的 1、2 阶）一律落到 4 阶。"""
    text = str(raw or "").strip()
    return text if text in SUPPORTED_TIERS else DEFAULT_TIER


@lru_cache(maxsize=1)
def _identity_cache() -> dict[str, dict[str, Any]]:
    """一次性把 data/identities 全部读进内存（188 个文件，约 4 MB）。"""
    folder = paths.data_dir() / "identities"
    cache: dict[str, dict[str, Any]] = {}
    if not folder.is_dir():
        return cache
    for file in sorted(folder.glob("*.json")):
        try:
            with open(file, "r", encoding="utf-8") as fh:
                cache[file.stem] = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
    return cache


def _load_identity(identity_id: str) -> dict[str, Any]:
    cache = _identity_cache()
    identity = cache.get(identity_id)
    if identity is None:
        raise FileNotFoundError(f"找不到人格文件：{identity_id}.json")
    return identity


@lru_cache(maxsize=16)
def _pool(tier: str, static: float, dynamic: float, cond: bool) -> list[dict[str, Any]]:
    """全体人格的定位指标 —— 算百分位用的「池子」，同一组参数只算一次。"""
    out: list[dict[str, Any]] = []
    for identity_id, identity in _identity_cache().items():
        try:
            item = battle.metrics(identity, tier=tier, static=static, dynamic=dynamic, cond=cond)
        except Exception:  # noqa: BLE001 - 单张数据有问题不该拖垮整张榜
            continue
        item["id"] = identity_id
        out.append(item)
    return out


@lru_cache(maxsize=8)
def _value_pool(tier: str, static: float, dynamic: float, cond: bool) -> list[dict[str, Any]]:
    """全体人格的「实用价值」画像（含综合分与四类判定）—— 同参数只算一次。"""
    groups = passives.load(paths.data_dir()).get("groups") or {}
    profiled: list[dict[str, Any]] = []
    for identity in _identity_cache().values():
        try:
            profiled.append(
                value.profile(identity, tier=tier, static=static, dynamic=dynamic,
                              cond=cond, groups=groups)
            )
        except Exception:  # noqa: BLE001 - 单张数据有问题不该拖垮整张榜
            continue
    return value.classify_types(value.score_rows(profiled))


def _slim(sim: dict[str, Any]) -> dict[str, Any]:
    """战斗模拟结果瘦身送给前端（去掉逐币明细里用不到的键）。"""
    keep = (
        "tier", "axis", "turns", "direct_damage", "dot_damage", "total_damage",
        "dot_share", "avg_per_turn", "hp_left", "kill_turn", "clash_lost",
        "unclashable", "applied_layers", "applied_intensity", "layers_per_turn",
        "peak_layers", "confusion_shift", "crit_chance", "crit_used", "crit_damage",
        "enemy_final", "self_final",
        "followups", "refills", "ammo_left", "followup_note",
    )
    out = {k: sim.get(k) for k in keep}
    out["rows"] = [
        {
            "turn": r["turn"],
            "slot": r["slot"],
            "name": r["name"],
            "win": r["win"],
            "clash": r["clash"],
            "direct": r["direct"],
            "dot": r["dot"],
            "delta": r.get("status_delta") or {},
            "snapshot": r.get("snapshot") or {},
            "skip": r.get("skip") or "",
            "followup": bool(r.get("followup")),
            "followup_damage": r.get("followup_damage") or 0,
            "followup_name": r.get("followup_name") or "",
            "refill": r.get("refill") or "",
            "crit_extra": r.get("crit_extra") or 0,
        }
        for r in sim.get("rows") or []
    ]
    return out


def _webview_version() -> str:
    try:
        from importlib.metadata import version

        return version("pywebview")
    except Exception:  # noqa: BLE001
        return "unknown"
