# PROJECT_BRIEF

> 唯一的项目状态看板。**每次工作完成后更新「进度」与「待办」**，其余章节改动注明原因。

## 1. 目标与进度

**目标**：《边狱巴士》人格强度体检工具。选一个人格，出 4 阶（3 阶对照）的硬币点数、拼点、
伤害、七状态收支，再把它排进 6 回合战斗，看直伤 / 持续伤害 / 挂层速度，最后给「输出手 / 叠层手」定位。
定位练手 + 作品集，不挤占考研时间。

**当前能力（v0.5.0，2026-11-29）**

- 「人格体检信息」页：人格被动原文 → 状态体系规则表（七状态叠加/损失口径）→ 每技能逐枚硬币
  （SVG 硬币图 + 罪孽配色）/ 拼点 / 点数和 / 伤害 / 状态收支 → **6 回合战斗模拟**（直伤 vs 持续、
  逐回合挂层、敌人状态快照）→ **定位徽章**。守备单列、不计入攻击合计。
- 「全人格定位榜」页：188 张卡按**综合分**（伤害 50% + 达成率 20% + 起爆 15% + 稳定性 15%）排序，
  同时给理论上限 / 现实 / 压力 / 达成率 / 起爆 / 判定标签与定位徽章；可选阶段 / 静态修正 / 条件满足 / 关键词过滤。
- 「实战演练」页：技能拖到回合轴，逐回合拼点结算、HP 递减、击杀回合、敌人状态累计；
  新增「敌方每回合硬币数」（决定流血触发次数）。方案存 `labs\*.json`。
- 数值口径：只算 4 阶（3 阶对照）；基础点数 = 技能威力；硬币威力为正时第 i 枚 = 基础 + i×硬币威力，
  为负时首枚 = 威力本身、逐枚递减；拼点取最高枚；伤害逐枚取整、下限 1。
- 七状态：呼吸法 / 充能 / 震颤 / 破裂 / 沉沦 / 烧伤 / 流血。沉沦按 DOT 计入持续伤害。

- [x] 架构骨架 + 桌面壳 pywebview 6.2.1 + WebView2；exe 与 `_internal/` 同级，双击可启动
- [x] 界面上线：侧栏 + 四个页面；设置页由 JSON schema 生成
- [x] 前后端桥全通（app_info / settings / identities / calc / simulate / status_rules / rank / labs / open_*）
- [x] 更名 **霍恩海姆研究所** + 自绘 logo（`assets/icon.ico`）+ 桌面快捷方式
- [x] 数据来源：`tools/fetch_wiki.py` 抓灰机 wiki → **12 罪人 / 188 个人格**
- [x] 公式内核 `core/formula.py` + 与用户实测对拍（余香 1 技 10/16 → 拼点 16、伤害 26）
- [x] 负硬币威力支持（狐雨 −2、准执柄者 −12，已用 gacha-data 交叉验证不是抓错）
- [x] 排轴 `core/rotation.py` + 实战演练页 + 方案存档
- [x] 三层增伤体系 `core/damage.py` + 单测 11 条
- [x] 被动接入：183 组 / 461 条，**173/188 命中**（15 个 wiki 未收录，界面直说未收录）
- [x] **v0.4.0 状态体系**：`core/statuses.py` 规则表 + `core/effects.py` 双模板解析 +
  `core/battle.py` 回合级模拟 + `battle.classify()` 定位判定
- [x] **v0.4.0 只算 3/4 阶**：数据删 1 阶（387 个 tier）、抓取脚本 `TIERS=(3,4)`、前端下拉同步
- [x] **v0.4.0 定位榜页**：188 张卡排名 + 过滤
- [x] **v0.5.0 实用价值模型**：core/value.py 四场景（理论 0 拼点 / 常规 14 / 压力 18 / 短战 3 回合 14）
  + 四指标（达成率、起爆、稳定性、条件负载）+ 池内百分位加权综合分 + 判定标签（稳吃满 / 吃拼点 / 要铺场 /
  慢热 / 常规）；188 张画像 0.19s
- [x] 被动追击（余香·孤独：弹药 + 「砰。砰。」每回合 1 次）—— 规则表见 `battle.FOLLOWUP`
- [ ] 技能转化（守备转强化三 / 反击转普攻）—— 缺「条件是否满足」的判定规则
- [ ] 期望值模式（硬币 50% 正面）+ 蒙特卡洛
- [ ] 导出 xlsx / 图片
- [ ] 敌人真实数据（`Data:Abnormality-*-unit.json` 字段待确认）
- [ ] 补 15 个人格被动 + 11 个技能的 3 阶数值

## 2. 技术选型

| 层 | 选择 | 理由 |
|---|---|---|
| 桌面壳 | pywebview + WebView2 | Win 自带内核，包小，能用 HTML 写界面 |
| 桥接 | `js_api` 双向调用 | 一个类暴露方法给 JS，不起 HTTP 服务 |
| 前端 | 原生 HTML/CSS/JS，无框架无构建 | 改完刷新即生效，不碰 node |
| 后端 | Python 3.13（项目内 `.venv`） | 与 akshare 的 3.10 环境隔离 |
| 打包 | PyInstaller onedir | 启动快；onefile 每次解压两万文件 |
| 配置 | JSON schema 自描述 | 加设置项零前端改动 |
| 内核 | 纯函数 + 标准库 | 可脱环境单测 |

**否决过（含原因）**

- **Vue3 + Vite** —— 改一行 CSS 要等编译；FaustLauncher 用 85 KB CSS 撑 6 个窗口，原生够用。
- **Electron** —— 同是 Chromium，包体 200 MB+，比 WebView2 重一个量级。
- **Tkinter** —— 观感差，排版撑不住拉表。
- **本地 HTTP + 浏览器** —— 要手动起服务、端口冲突、关窗即断。
- **onefile 打包** —— 冷启动解压 3~5 秒，杀软扫描更重。
- **`data/` `report/` `api/` `cli.py` 分层** —— 数据就是 JSON、排版在前端、入口是桌面壳，
  再套几层只是多跳转（v0.4.0 已删）。

## 3. 文件结构与命名

```
霍恩海姆研究所.exe     成品入口（双击即开，与 _internal/ 同级）
_internal/            打包运行时（PyInstaller onedir，不能挪走）
assets/               logo 源稿 + icon.ico
main.py               入口（--window=xxx 选窗口，--debug 开 F12）
html/app/             index.html + css/style.css + js/app.js（改完重启即生效）
config/settings.json  配置 schema（键即字段名）
src/limbus_calc/
  app/                桌面层：api.py（唯一对外接口）/ bootstrap / paths / settings
  core/               内核：statuses（七状态规则）/ effects（效果文本解析）/
                      formula（点数·拼点·伤害·收支）/ damage（三层增伤）/
                      battle（回合级模拟·定位）/ rotation（排轴适配）/ passives（被动匹配）
data/identities/      188 个人格 JSON（只含 3/4 阶）
data/passives.json    被动库（183 组）
labs/                 实战演练方案存档（*json，运行期生成）
tools/fetch_wiki.py   抓人格数值；fetch_passives.py 抓被动
tools/migrate_tiers.py 删/迁移同步阶段；ui_check.py headless 界面自检截图
docs/                 01 架构 / 02 伤害公式 / 03 数据格式 / 04 路线 / 05 状态体系 / 伤害计算体系
tests/                test_damage / test_statuses / test_battle + run_all.py
build/LimbusCalc.spec PyInstaller 配置
```

**命名**：Python `snake_case.py`；窗口目录 `小写下划线`；文档 `两位数字-中文.md`；JS `camelCase`。
**依赖单向**：`app → core`；`core` 内部 `statuses/effects/formula/damage → battle → rotation`。

## 4. 已知坑点

1. **pythonnet 必装** —— pywebview 的 Edge 后端靠它加载 `WebView2Loader.dll`，缺了退回 IE 内核，界面全乱。
2. **打包后资源路径 ≠ 源码路径** —— 三级回退：exe 同级 → `_MEIPASS` → 源码根，改 HTML 不必重打包。
3. **js_api 参数必须 JSON 可序列化** —— Path / datetime 会抛异常，统一转 str。
4. **中文字体** —— 显式写 `font-family:"Microsoft YaHei"`。
5. **WebView2 的 CSS 视口小于窗口物理像素** —— 表单用 `minmax(150px,1fr)`，`.main` 加 `overflow-x:hidden`。
6. **PowerShell 管道改含中文的文件会乱码** —— 用 write/edit 工具或 python `encoding="utf-8"`。
7. **`Get-ChildItem -Include` 不带 `-Recurse` 返回 0 个** —— 用 `-Recurse -File | Where Extension`。
8. **验证界面别抢真窗口** —— `TOPMOST+CopyFromScreen` 会盖住用户的窗口；WebView2 窗口 `PrintWindow`
   也抓不到内容（子 HWND 不响应 WM_PRINT）。用 `tools/ui_check.py`：Edge headless 渲染同一份 HTML +
   真实 `JsApi` 输出的 mock 数据。
9. **灰机 wiki 会 403** —— 只有 UA 或 UA+Accept 都 403；要凑齐 `Accept-Language`+`Referer`+`Sec-Fetch-*`+`Upgrade-Insecure-Requests`。
10. **onedir 的 exe 必须与 `_internal` 同级** —— 只拷 exe 会 `ModuleNotFoundError`。
11. **中文 wiki 重定向写 `#重定向`** —— 只判 `#REDIRECT` 会漏；单冒号标题页会抓成 0 技能空壳。
12. **`action=raw` 对 `Data:` 页只给 362 字节空壳** —— 必须 `action=parse&prop=wikitext`；Referer 里的中文要百分号编码。
13. **按钮文案会被 JS 覆盖** —— 改了 HTML 里的按钮字，还要搜 `app.js` 里的 `textContent = '...'`。
14. **headless 预览的假桥要把所有方法都实现** —— 少一个 `list_identities` 人格下拉就永远是空的；
    `identity_detail` 要直接返回 `{ok,data}`，套一层就变成「技能 0 个」。
15. **PyInstaller 必须显式给 `--distpath`** —— 否则 `dist/` 落在当前工作目录。
16. **被动匹配要归一化** —— 去掉非字母数字后再比，且取最长匹配（防 LCB 抢 LCCB）。
17. **wiki 状态效果有两套模板** —— `{{状态2|沉沦|4=负面}}`（7354 次）和 `{{BuffPro|Sinking}}`（2478 次），
    只认后者会有 1415 个阶段解析不出状态。做法是**先渲染成纯中文再跑正则**。
18. **同一个数字有两种语序** —— 「施加 3 层 破裂」和「施加 破裂 3 层」都存在，正则要两向都写。
19. **硬币威力可以是负数** —— 首枚就是威力本身、逐枚递减；用 `base + (i+1)*cp` 会算出负点数、伤害全 0。
20. **`Get-Content` 读 UTF-8 中文会花屏** —— 终端默认 GBK；读文件用 read 工具，跑 python 前设
    `$env:PYTHONIOENCODING='utf-8'`。

## 5. 待办

**下一步（从这里接）**

1. **定「条件触发」规则**：给每个人格一张 `triggers` 表（条件名 → 判定方式：常驻 / 共鸣数 / 层数阈值 /
   回合数），前端给勾选框，不满足就不计入。追击、反击转强化三、被动增伤都依赖它。
2. 把被动里的「伤害 +N%」「硬币威力 +N」抽成结构化字段，接进 `damage.py` 的第二类增伤。
3. 期望值模式：硬币正面 50%，按枚枚举（3 枚内精确，再多用 DP）。
4. 导出 xlsx / PNG。
5. 补 15 个人格被动 + 11 个技能的 3 阶数值。

**环境备忘**

- 运行：`.venv\Scripts\python.exe main.py`
- 单测：`.venv\Scripts\python.exe tests\run_all.py`（venv 里没装 pytest）
- 界面自检：`.venv\Scripts\python.exe tools\ui_check.py --shot`（出图到 `docs/img/`，`--clean` 清生成物）
- 打包：`.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath dist --workpath build\tmp build\LimbusCalc.spec`
- 出成品：把 `dist\霍恩海姆研究所\*` 全部覆盖到项目根，再删 `dist`、`build\tmp`
- 改界面不重打包：项目根的 `html/` 就是运行时目录（exe 同级优先），改完重启程序即可

## 5.5 已验算的数字（改口径前先看这里）

| 场景 | 结果 |
|---|---|
| 余香 4 阶 1 技「砰。砰。」 | 硬币 10 / 16 → 拼点 **16**、伤害 **26**（与用户手算一致） |
| 余香 4 阶 表内合计（static=0.15） | 攻击合计 **172**（守备不计入，含 S5 的 +30% 条件加伤） |
| 余香 4 阶 战斗模拟（敌方拼点 10 / HP 2000 / 硬币 1） | 总伤 **500**（直伤 448 + 持续 52）、挂层 **11.33 层/回合**、峰值 14、被动追击 **6 次**、装填 3 次、拼点失败 0 |
| 余香 4 阶 关掉「条件默认满足」 | 总伤 **231**（追击与 +% 加伤都不触发），这就是 0.4.0 的裸口径 |
| 狐雨 4 阶 | 硬币 6/4/2、10/7/4/1、18/11/4、10/5（负硬币递减）；6 回合 91 |
| 准执柄者 S3 4 阶 | 硬币 **30 / 18 / 6**（硬币威力 −12） |
| 李箱LCB 4 阶 伤转 | 13 / 23 / 35 → **120** |
| 呼吸法验证 | 以实玛利し协会南部5科 4 阶总伤 **168**、`crit_used 7`、`crit_damage 4`（强度 8 → 40% 暴击率） |
| 全人格榜（按综合分）前三 | 鸿璐S公司推奴人 93.7（431）、鸿璐鸿园的君主 91.1（438）、奥提斯LCA瓦吉特先锋三队队长 84.7 |
| 余香在榜上的位置 | 综合分 83.1（现实 500 / 压力 266 / 达成 53% / 拼点上限 23） |
| 类型分布（188 张） | 输出手 74 / 拼点手 80 / dot 手 3 / 辅助C 31；标签叠加 83 / 76 / 3 / 73 |
| 单测 | `test_damage` 11 + `test_statuses` 11 + `test_battle` 13 + `test_value` 32 = **67 条全过** |

## 6. 代码风格

- 标识符英文，注释文档中文；模块开头一句 docstring 说明唯一职责。
- 全部函数带类型注解，对外函数必须有 docstring。
- `core/` 只 import 标准库；禁止 `print`，调试用日志或返回值。
- 单文件超 400 行就拆，单函数超 40 行就拆。
- 魔法数字命名成常量并注明出处（如 `THRESHOLD = {"damage": 0.70, ...}`）。
- 异常信息写清「哪个文件 + 哪个字段 + 期望什么」，不抛裸 `KeyError`。
- 提交前缀：`feat:` `fix:` `docs:` `refactor:` `test:`。

## 7. v0.4.0 改造记录（2026-11-29）

用户给了 8 条要求，逐条落地情况：

| # | 要求 | 落地 |
|---|---|---|
| 1 | 只算 4 阶，1/2 阶删掉 | `tools/migrate_tiers.py` 删掉 387 个 1 阶 tier；`fetch_wiki.TIERS=(3,4)`；前端两处下拉只留 4/3；`pick_tier` 不再向下回退 |
| 2 | 摸清七状态叠加/损失逻辑，改数据来源，模拟一场战斗的 debuff 施加量判输出手/叠层手 | 规则表来自 `Data:Buff.tabx` 原文 → `core/statuses.py`；解析改为「模板渲染成中文再跑正则」（含两向语序）→ `core/effects.py`；`core/battle.py` 回合级模拟 + `classify()` 百分位判定；界面加状态体系卡、战斗模拟卡、定位徽章、全人格定位榜 |
| 3 | 沉沦算 DOT | `is_dot("沉沦")=True`；旧 typo「沉水」已从代码里消失；`test_statuses.test_dot_membership` 锁住 |
| 4 | 暂不建模技能转化（守备→3技） | `battle.py` docstring 与界面 hint 都明写「未建模：追击 / 反击转强化三 / 被动条件增伤 / 技能转化」 |
| 5 | 改文案 | calc 表尾与 lab 表尾两处口径说明重写；状态表「强度/层数」按状态分别解释；lab 说明补「拼点负 = 空过但敌人照样行动」 |
| 6 | 版本号按我的方案 | 单一来源 `app/api.py: APP_VERSION="0.4.0"`，前端品牌栏读它；`pyproject` 同步 0.4.0 |
| 7 | 删空壳 | 删 `cli.py`、`data/`、`report/`、`api/`、`core/timeline.py`、`core/rng.py`、`web/` |
| 8 | 提交到 GitHub + 报告 | 见第 8 节 |

**审计遗留项的处理**

| 审计发现（旧） | 处理 |
|---|---|
| 1 阶静默回退（formula.py:55） | ✅ `pick_tier` 精确匹配，新增 `tier_info()` 说明缺哪阶 |
| 状态收支大面积空（只认 BuffPro） | ✅ 改为渲染后解析，两套模板 + 两向语序 |
| 沉水 / 沉沦 typo | ✅ 统一到 `statuses.canonical()`，旧写法「出血」「呼吸」也认 |
| 版本号三处不一致 | ✅ 0.4.0 单一来源 |
| 前端文案与内核冲突（app.js:491） | ✅ 改成「基础点数 = 技能威力，修正值只影响拼点」 |
| 守备脏值被算进攻击合计 | ✅ `formula._is_guard()` 兜住 + 修数据文件 |
| 空壳模块 | ✅ 已删 |
| 文档滞后 | ✅ docs/01、04、05 重写，02、03、伤害计算体系就地更正 |
| 无版本控制 | ✅ `git init` + 首次提交（见第 8 节） |
| 2 阶其实有数据 | ⏸ 按用户口径不做 2 阶，数据源仍在 `fetch_wiki.py` 里可随时打开 |

## 7.5 v0.4.1 被动追击与条件加伤（2026-11-29）

用户拿 B 站测评（老红白《追击新王！一个视频教你余香良多动追追爆！》）对账，指出
「6 回合只有 200 多」跟实战体感对不上，问有没有算被动加伤。核对结论：**确实没算**。

补上的三块：

1. **`formula.pct_multiplier()`** —— 技能自带的「造成的伤害 +N%」真正生效。
   固定加伤（S5 攻击容量 +30%）直接乘；按层数的（S2/S3「目标芬芳层数每有 1 层 +1%」）
   用战斗模拟里当下的芬芳层数，没有层数就是 0%，不凭空编。
2. **`formula.final_power_bonus()`** —— 「最终威力 +N」只加在最后一枚硬币（拼点值）上；
   「每 5 层 +1（最多 +6）」按芬芳层数分档并封顶。
3. **`battle.FOLLOWUP` 规则表** —— 被动按人格一条条写死，不做通用推断。
   余香·孤独「未曾满足的空虚」：开局 6 发弹药-孤独；弹药 ≥ 1 且敌方混乱/理智 < −40 时
   每回合 1 次「砰。砰。」单方面追击；弹药打空后「无尽的故事」+ 装填只记账
   （wiki 没有该技能数值，所以不计伤害，界面标「装填」）。
   受界面「条件默认满足」勾选控制：不勾就整块不触发。

顺带修的：`effects` 现在把七状态之外的记账项（芬芳 / 余香 / 花瓣 / 弹药-孤独）放进
`extras` 桶，`effect.render` 的 `{{状态|X}}` 取名字的 bug 一并处理；守备回合也会结算
「回合结束时」的自身资源（余香 +10、脆弱 +2）。

实测（static=0.15 / 敌方拼点 10 / HP 2000 / 每回合 1 币）：

| 口径 | 总伤 | 直伤 | 持续 | 追击 |
|---|---|---|---|---|
| 0.4.0 裸技能（cond 关闭） | 231 | 203 | 28 | 0 |
| 0.4.1 只有条件加伤、不开追击 | 296 | 268 | 28 | 0 |
| 0.4.1 全开（当前默认） | **500** | 448 | 52 | 6 |

> 差距解释：UP 主的「600+ 真实一击」是**单体单击**含暴击/队友增益的实战数字，
> 不是 6 回合期望值；本项目给的是可复现的期望值，两个数本来就不同量纲。
> 但「追击占了三成以上伤害」这点，补完模型后对上了——这就是他说的「多动追追爆」。

## 7.8 v0.5.0 实用价值模型（2026-11-29）

**问题**：默认「条件全满足」拉出来的是上限，但上限高不等于好用（拼点崩、慢热、要队友喂条件）。用户要的是「能不能打出理论值」的判断。

**做法**：不调伤害公式，而是把上限与现实之间的差拆成四项可测指标，按池内百分位加权。

| 指标 | 口径 | 权重 |
|---|---|---|
| 现实伤害 | 敌方拼点 14 / 6 回合标准轴 / 条件全开 | 50% |
| 达成率 | 压力伤害（拼点 18）÷ 理论上限（拼点 0） | 20% |
| 起爆速度 | 短战（3 回合 / HP900 / 拼点 14）每回合 ÷ 常规每回合 | 15% |
| 稳定性 | 常规 6 回合逐回合伤害均衡度 | 15% |

- 代码：`src/limbus_calc/core/value.py`（SCENARIOS / WEIGHTS / FEATURES / profile() / verdict() / score_rows()）
- 接口：`JsApi.value_report({identity,...})`；`rank_identities()` 排序改为综合分并附 theory/stress/reach/burst/score/verdict；`calc()` 附带 value
- 界面：榜单列改为「综合分 / 判定 / 现实 / 压力 / 达成率 / 起爆 / 持续 / 挂层」，判定用彩色小标签；calc 摘要多「压力达成 / 综合分」
- 文档：`docs/06-实用价值模型.md`
- 判定标签：稳吃满 / 吃拼点 / 要铺场 / 慢热 / 常规 —— 由四项百分位组合得出，note 里写清「差多少、失败率、条件负载」

**已知局限（写清楚比藏起来强）**：敌方只有拼点值 / 血量 / 硬币数三个参数；没算队友增益（共鸣/支援型被低估）；条件一律按满足算（条件负载只提示不扣分）；短战只取 3 回合一个点；多动连锁只到每回合 1 次追击。

## 7.9 v0.6.0 呼吸法暴击 / 四类结论 / 更名研究所（2026-11-29）

用户提了 5 条，逐条落点：

| 要求 | 处理 |
|---|---|
| 队友增益不算，但**呼吸法必须算** | `battle._with_breath()`：每枚硬币命中前按 `min(1, 强度×5%)` 的概率折算 `伤害×0.2` 的期望增伤，消耗 1 层；层数耗尽即止。输出里多 `crit_used` / `crit_damage` |
| 敌方抗性 / 混乱条暂不考虑 | 仍然只有拼点值 / 血量 / 硬币数。`docs/06` 局限一节写明 |
| 问「短战只取 3 回合一个点」 | 就是只量了一个长度：3 回合 / HP 900。起爆 = 短战每回合 ÷ 常规每回合。想扩展成 1/2/3 三个点，改 `value.SCENARIOS` 即可 |
| 追击一回合一次就够 | 规则表 `FOLLOWUP[..]["per_turn"] = 1`，已经是一回合一次，不改 |
| 体检所 → **霍恩海姆研究所**，导航按数据模型重做 | `APP_NAME`、`LimbusCalc.spec`、`<title>`、README、brief 全改；导航顺序变为 人格档案 → 实战演练 → 结论榜 → 设置 → 关于 |

**四类结论**（`value.classify_types`）：输出手（伤害分位，已扣持续占比）/ 拼点手（`clash_ceiling` 分位）/
dot 手（持续分位与占比取大）/ 辅助 C（被动里给友方加伤害·威力·攻击容量·暴击，命中即 0.80）。
主类型只从伤害向三维里取最高，只有最高分位 < 0.45 且命中辅助时，主类型才落到「辅助C」。

- 辅助判定实现：按「罪人|代号」取被动组，把 desc / desc2 / condition / trigger 按句切开，
  同句里同时出现「友方·队友·我方·全体·其他罪人」+「伤害·威力·攻击容量·暴击」+「提升·增加·提高·额外·+」才算，
  避免「使自身获得」这种自 buff 被误判。命中 73/188 张。
- 呼吸法实测：以实玛利し协会南部5科（带呼吸法）4 阶 168 伤、`crit_used 7`、`crit_damage 4`；
  余香 / 李箱LCB / 浮士德Seven 没有呼吸法，数值不变（500 / 135 / 391）。

## 7.10 v0.7.0 启动速度 / 折叠与体系总览 / 回合轴事件流（2026-11-29）

用户第 7 轮 5 条，逐条落点：

| 要求 | 处理 |
|---|---|
| 「起爆速度」改名**启动速度**：达到巅峰要多久 | `value.STARTUP_RATIO = 0.7`、`startup_turn_of()`；用常规场景逐回合「直伤+持续」曲线找第一个 ≥ 70% 峰值的回合，`startup = (6-turn)/5`。`burst` 字段整体删除 |
| 人格档案每栏可收缩；状态体系挪成「体系总览」按钮 | `.card.folded > *:not(.card-title){display:none}` + `bindFolds()` 自动注入「收起/展开」；`#status-card` 从页面删除，改成右上角 `#btn-status-overview` 打开的 `#status-modal` 弹层（ESC / 点遮罩关闭） |
| 静态修正 / 动态修正有什么用 | 它们是伤害公式两个乘区 `(1+static)`、`(1+dynamic)`：静态=抗性+暴击+等级差汇总，动态=脆弱/拼点加成。对所有人**同比例缩放**，只改绝对值不改排序，做人格比较时是噪声 → 输入框删除，后端常量 `DEFAULT_STATIC = 0.15`、`DEFAULT_DYNAMIC = 0.0` 兜底 |
| 回合轴要像卡牌游戏一样实时结算，要设计思路 | 新增事件流：`battle.simulate()` 逐条记 `{seq, kind, turn, …}`，`kind ∈ clash/coin/status/ammo/dot/followup/refill/turn_end`；`rotation` 透传，前端 `renderEvents()` 按 `seq` 渲染成「结算流水」。设计文档：`docs/07-回合轴实时预演.md` |
| 方案存档删掉，简化为一个「保存」按钮 | 删除存档卡与 `lab-name/lab-load/lab-del`、`refreshLabList()`；保存按钮进「我方」卡，自动命名 `人格-回合数`，同名覆盖 |

- 事件流实测（余香 R1）：clash 16 vs 10 胜 → coin1 10 点 12 伤 → 施加 2 层沉沦 → 弹药剩 5 → coin2 16 点 18 伤 → +3 级震颤 → 弹药 4 → 追击 2 枚 30 伤 → 回合末（震颤 0/6、沉沦 4/0）。
- 踩坑：把 `_end_of_turn(...)` 全局替换成 `end_turn(detail, turn)` 时连函数体自身也被替换 → `RecursionError`；改回函数体内原调用即可。
- 版本 0.7.0（`pyproject.toml` / `api.APP_VERSION` / `index.html` `v0.7.0` + `?v=14`）；测试 74 条（新增事件流串序 + 启动速度）。

## 7.11 v0.8.0 拉表导出（Excel）（2026-11-29）

用户第 8 轮：要一个「一键导出 Excel」的按钮，格式照社区硬币增伤模板来算，按钮叫「导入人格能力表」、放实战演练页，文件命名 `人格名称-拉表`。

- 新增 `src/limbus_calc/core/sheet.py`：`build()` 生成工作簿、`export()` 落盘 `<人格名>-拉表.xlsx`。
  - 每技能 8 行块：`N技能` 头（硬币数量/硬币数值/基础点数/点数总和）→ `增伤`（第 1…5 硬币，黄底可改）→ `第一乘区`（攻击等级 / 第一乘区合计 / 其他乘区增伤）→ `合计`（每枚增加伤害）→ `总伤害`；
  - **公式全部写成 Excel 公式**：点数总和 `=B5*D5+C5*B5*(B5-1)/2`、第一乘区 `=B10/(ABS(B10)+25)`、合计 `=($D$5+i*$C$5)*B$7`、总伤害 `=E5*(1+B7)*(1+C10)`；
  - 底部「最终伤害合计」默认 `3 个 1 技能 + 2 个 2 技能 + 1 个 3 技能`，改数字就换轴；
  - 第二个工作表「明细」：槽位/技能/类型/罪孽/硬币/拼点/点数总和/伤害/状态收支/特殊效果。
- `src/limbus_calc/app/api.py`：新增 `export_sheet(payload)`（identity / tier / out_dir / bonus=0.35 / attack_level=0 / cond），默认落 `paths.writable_dir("output")`。
- 前端：实战演练「我方」卡 `#btn-sheet`「导入人格能力表」，点击后 `call('export_sheet')` → toast 路径 + 自动 `open_folder('output')`；按钮期间禁用防连点。
- 验证：`浮士德黎明事务所收尾人` 4 阶 → 1技能 24.30 / 2技能 35.10 / 3技能 52.65 / 4技能 29.70 / 5技能 52.65，最终 195.75；用 Excel COM 打开重算核对一致（与社区模板 29 点 × 1.35 × 1.074 = 42.05 的算法同构）。
- 依赖：`openpyxl>=3.1` 进 `[project] dependencies`（venv 里装了 3.1.5）。
- 文档：新增 `docs/08-拉表导出.md`（用法、表结构、公式口径、验证例子、与其它口径的关系）。
- 额外给 `main.py` 加了 `--export-sheet <人格ID> --out <目录> --tier 4`：不开窗口直接导表，打包后的 exe 同样可用（顺手把 stdout 重设为 UTF-8，否则中文路径在 GBK 控制台里是乱码）。
- 版本 0.8.0（`pyproject.toml` / `api.APP_VERSION` / `index.html` `v0.8.0` + `?v=15`）；测试 78 条（新增 `tests/test_sheet.py` 4 条：文件名、模板结构、公式数学习、明细页）。

## 8. 仓库

- GitHub：<https://github.com/GZM-STAR/limbus-calc>（账号 GZM-STAR）
- 本地：`git init` 于 2026-11-29，`master → main`；`data/identities/`、`docs/img/` 一并入库
- 忽略：`.venv/`、`_internal/`、`*.exe`、`build/tmp/`、`dist/`、`labs/*.json`、`html/app/_check_*.html`、
  `html/app/_mock*.js`、`__pycache__/`
