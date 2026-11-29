# 霍恩海姆研究所 · 边狱巴士拉表工具

《边狱巴士 (Limbus Company)》人格能力研究工具。选一个人格，出它 4 阶（3 阶对照）的
硬币点数、拼点、伤害、七状态收支，再把它排进 6 回合战斗里，看直伤 / 持续伤害 / 挂层速度，
最后给出「输出手 / 拼点手 / dot 手 / 辅助 C」的类型结论与综合分。

桌面壳是 pywebview + WebView2，界面是原生 HTML/CSS/JS，计算内核是纯 Python 标准库。

![人格档案](docs/img/calc.png)

---

## 能做什么

| 页面 | 内容 |
|---|---|
| 人格档案 | 技能（逐枚硬币点数 / 拼点 / 伤害）、被动原文、七状态规则表、状态收支、6 回合战斗模拟、类型徽章 |
| 结论榜 | 188 张卡按**综合分**排序（伤害 50% + 达成率 20% + 起爆 15% + 稳定性 15%），带类型、判定、拼点上限、现实 / 压力 / 达成率 / 起爆 / 持续 / 挂层 |
| 实战演练 | 技能拖到回合轴，逐回合拼点结算，存 `labs/*.json` 方案；「导入人格能力表」一键导出 Excel 拉表 |
| 设置 / 关于 | JSON schema 驱动的设置项，程序信息与数据目录入口 |

## 口径（重要）

- **只算 4 阶**（3 阶留作对照）。1、2 阶已从数据与界面里删掉——灰机 wiki 对 S3/S4 只维护 3/4 阶，
  1 阶空着，留着只会拿别的阶段冒充。
- 基础点数 = 技能威力（wiki 的「修正值」只影响拼点，不加点数）。
- 硬币威力为正：第 i 枚 = 基础 + i × 硬币威力；硬币威力为负（如狐雨 −2、准执柄者 −12）：
  首枚就是威力本身，逐枚递减。
- 拼点取本次技能硬币点数的**最大值**；伤害 = 各枚之和 × (1+静态修正) × (1+动态修正)，逐枚四舍五入。
- 状态收支只统计五个负面状态；沉沦按 DOT 计入持续伤害。
- 被动追击与条件加伤：余香·孤独的弹药追击、技能自带「伤害 +N%」已进模型（attle.FOLLOWUP / ormula.pct_multiplier）。
- 不建模：反击转强化三、技能间转化（留到后续）。
- 判断「好不好用」看综合分：理论上限（敌方拼点 0）与现实（拼点 14 / 压力 18）的差、起爆速度、稳定性四项加权，权重是 `core/value.py:WEIGHTS` 里的常量，随时可改。
- 判断「干什么活」看类型：输出手（伤害分位，已扣持续占比）/ 拼点手（拼点上限分位）/ dot 手（持续伤害分位与占比取大）/ 辅助 C（被动给友方加伤害·威力·攻击容量）。
- 呼吸法算期望暴击：每枚硬币命中有 `强度 × 5%` 的概率多吃 `伤害 × 0.2`，消耗 1 层，层数用完即止（`battle._with_breath`）。
- 详细规则见 [docs/05-状态体系.md](docs/05-状态体系.md)，价值模型见 [docs/06-实用价值模型.md](docs/06-实用价值模型.md)。

## 跑起来

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[io,ui]"

# 抓数据（可选，data/ 已带一份 2026-11-29 的存档）
.venv\Scripts\python.exe tools\fetch_wiki.py
.venv\Scripts\python.exe tools\fetch_passives.py

# 启动
.venv\Scripts\python.exe main.py
```

## 测试

```powershell
.venv\Scripts\python.exe tests\run_all.py    # 不需要 pytest
```

## 目录

```
main.py                  入口（--window / --debug）
html/app/                界面（index.html + css/ + js/，改完重启即生效）
src/limbus_calc/
  app/                   桌面层：bootstrap / api / settings / paths
  core/                  计算内核（零第三方依赖）
    statuses.py          七状态规则表
    effects.py           wiki 效果文本 → 结构化 op
    formula.py           点数 / 拼点 / 伤害 / 状态收支
    damage.py            三层增伤体系
    battle.py            战斗级状态模拟 + 挂层/呼吸法记账
    rotation.py          排轴适配层
    passives.py          被动匹配
data/identities/         188 个人格 JSON（wiki 抓取）
data/passives.json       被动库（183 组 / 461 条）
tools/                   抓数据 / 数据迁移 / 界面自检脚本
docs/                    架构、公式、数据格式、路线、状态体系
labs/                    实战演练方案存档（运行期生成）
config/settings.json     设置 schema
```

## 数据来源

数值与效果文本来自 [灰机 wiki](https://limbuscompany.huijiwiki.com/) 的 `Data:` 命名空间
（`Buff.tabx` / `Identitypassive.tabx` 等），抓取脚本见 `tools/fetch_wiki.py`。
本仓库只存计算结果与解析后的 JSON，不含游戏素材。
