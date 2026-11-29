# data 目录：人格与敌人数据

界面启动后，「人格」下拉读的是 `data/identities/*.json`。目前是空目录，所以下拉显示「（暂无数据）」。

## 一个人格文件长什么样（M1 要用的格式）

`data/identities/LCB_李箱.json`

```json
{
  "id": "lcb_yisang",
  "name": "李箱",
  "identity": "LCB 罪人",
  "rarity": "0",
  "level": 40,
  "uptie": 4,
  "speed": [3, 7],
  "skills": [
    {
      "slot": 1,
      "name": "知识的探求者",
      "sin": "sloth",
      "type": "blunt",
      "coins": [4, 6, 8],
      "coin_count": 3,
      "power": 3,
      "effects": []
    }
  ],
  "passives": [],
  "resist": { "sloth": 0.5 }
}
```

字段说明见 `docs/03-数据格式.md`。没把握的字段先留空，代码要做的是「缺字段按 0 处理」而不是崩。

## 目录约定

```
data/
├── identities/     每个人格一份 JSON，文件名随意，id 字段唯一
├── enemies/        敌人（抗性、防御等级、硬直条）
└── statuses/       状态效果（脆弱、拼点加成、E.G.O 增益等）
```

`data/` 与 `output/`、`logs/` 一起由程序在首次运行时自动创建；打包后它们位于 exe 同级目录，可直接打开编辑。
