---
name: etera-story-writer
description: 编写、修改或审查 Etera_Game 的 Lua 剧情剧本、日常事件、约会场景与话题库时使用。确保遵守文本层规范 v2、ADR-0011 数值体系、ADR-0013 同行者/约会口径以及 check_text + check_data 双门禁。
---

# Etera_Game 剧情写作与审核规范

## 1. 动笔前必读（按需读取，不靠猜测）

1. 行级格式、篇幅分档、角色色表与结算规则：`docs/文本规范.md`
2. Lua 可用指令（55 条）：`DSL.txt`
3. 灵梦线结构、人物声音、阈值与 Hub order：`docs/灵梦线剧本创作包.md`（写手预设在 `wenfeng-linmeng/`；通用文风在 `wenfeng-build/` 与 `文风提取.md`）
4. 约会场景骨架与口径：`docs/约会场景设计.md`
5. 共享好感阶段与门槛数值：`protocol/ws_schema.json`（禁止参考已标 `SUPERSEDED` 的旧规划文档）

## 2. 硬红线

- 严禁修改 `story_01` ~ `story_04` 的事件名、flag 名与阶段门槛。
- 关系阶段只能由主线突破事件调用 `data.set_stage` 推进，日常/约会事件不得调用 `set_stage`。
- 好感阈值遵循 ADR-0011 新制（每档 350：友人 350 / 亲密 700 / 恋爱 1050 / 伴侣 1400），1→2 档事件必须配 `require_flag = "reimu.story_01_done"` 且 `require_relation >= 350`。
- 角色色表：灵梦 `pink`、魔理沙 `orange`；`gray` 仅用于结算行，`yellow` 仅用于盖章/强调，`cyan` 仅用于自动事件标题。
- 禁止空行 `ui.text("")`，单行 ≤ 50 字，选项 2~12 字且必须有真实后果。

## 3. 交付前必跑验证

```bash
python tools/verify.py --profile story --emit-evidence TASK-xxx
```

所有剧情文本工单默认 `human_acceptance_required: true`，机检通过后进入 `ACCEPTANCE` 等待用户人工审核人物声音与剧情质量。
