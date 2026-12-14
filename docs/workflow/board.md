# Etera_Game 任务看板（自动派生 · 只读）

> ⚠ **禁止手改本文件**。唯一权威来源为 `docs/workflow/tasks/TASK-*.yaml`。
> 更新命令：`python tools/check_workflow.py --render-board`。

## 总览

| 状态 | 数量 |
|---|---|
| 待人工验收（ACCEPTANCE） | 5 |
| 草案 / 待拍板（DRAFT） | 5 |
| 已完成（DONE） | 20 |
| **合计** | **30** |

## 待人工验收（ACCEPTANCE）

| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |
|---|---|---|---|---|---|---|
| [TASK-012](tasks/TASK-012.yaml) | 实现 event.after_days 真实定时触发与存档恢复（原 T-06 / 审计 T1） | `feature` | `high` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-012.yaml` |
| [TASK-027](tasks/TASK-027.yaml) | 物品 use_event 叙事触发与重要纪念物防误送保护 | `feature` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-027.yaml` |
| [TASK-028](tasks/TASK-028.yaml) | 灵梦线中篇连续弧《神社的无名微光》与双 CG 生成接入 | `content` | `normal` | `high` | TASK-027 | antigravity-agent / `docs/workflow/evidence/TASK-028.yaml` |
| [TASK-029](tasks/TASK-029.yaml) | 角色对话每日软上限（前3次正常、后续+1）与属性锻炼解除每日硬上限 | `feature` | `low` | `normal` | — | antigravity-agent / `docs/workflow/evidence/TASK-029.yaml` |
| [TASK-030](tasks/TASK-030.yaml) | 剧情与对话入口独立、统一RGB语义提示框、不耗时边界与主角休息行动 | `feature` | `normal` | `high` | TASK-028, TASK-029 | antigravity-agent / `docs/workflow/evidence/TASK-030.yaml` |

## 草案 / 待拍板（DRAFT）

| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |
|---|---|---|---|---|---|---|
| [TASK-010](tasks/TASK-010.yaml) | 灵梦话题库扩写：每 tier chat 7~8 条扩至 10~12 条（原 T-03） | `content` | `low` | `normal` | — | — |
| [TASK-014](tasks/TASK-014.yaml) | 补写同床醒来正式文案与魔理沙 companion.greetings（原 T-15） | `content` | `low` | `normal` | — | — |
| [TASK-015](tasks/TASK-015.yaml) | 可选 UI 美术素材：ui/heart.png 与 ui/frame_char.png（原 T-09） | `content` | `low` | `low` | — | — |
| [TASK-022](tasks/TASK-022.yaml) | 扩写同行分区域专属与多角色在场联动话题库（承接 TASK-020 预留位） | `content` | `low` | `normal` | — | — |
| [TASK-026](tasks/TASK-026.yaml) | 角色间容忍度变动显示修复与高容忍度跨角色联动加成 | `feature` | `low` | `normal` | — | — |

## 已完成（DONE）

| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |
|---|---|---|---|---|---|---|
| [TASK-001](tasks/TASK-001.yaml) | 修复审计确认的数据、数值与跨平台缺陷（M1/M2/M3/M5/M6） | `bug` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-001.yaml` |
| [TASK-002](tasks/TASK-002.yaml) | 人工审核已交付文本（原任务板 R-01~R-04） | `content` | `normal` | `high` | — | user |
| [TASK-003](tasks/TASK-003.yaml) | 建立工程驱动开发规则与 YAML 工单体系（AGENTS.md + docs/workflow/） | `docs` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-003.yaml` |
| [TASK-004](tasks/TASK-004.yaml) | 迁移既有待办至权威工单并修复文档交叉矛盾（M7~M10） | `docs` | `low` | `high` | TASK-003 | antigravity-agent / `docs/workflow/evidence/TASK-004.yaml` |
| [TASK-005](tasks/TASK-005.yaml) | 实现数据、配置与剧本 Hub 交叉完整性检查器（tools/check_data.py，覆盖原 T-08） | `feature` | `normal` | `high` | TASK-001 | antigravity-agent / `docs/workflow/evidence/TASK-005.yaml` |
| [TASK-006](tasks/TASK-006.yaml) | 落地 WS 协议单一事实来源与前后端双向契约测试（NFR-3 / 原 T-10） | `refactor` | `high` | `high` | TASK-001 | antigravity-agent / `docs/workflow/evidence/TASK-006.yaml` |
| [TASK-007](tasks/TASK-007.yaml) | 实现统一门禁脚本 tools/verify.py 与 GitHub Actions CI | `feature` | `normal` | `high` | TASK-003, TASK-005, TASK-006 | antigravity-agent / `docs/workflow/evidence/TASK-007.yaml` |
| [TASK-008](tasks/TASK-008.yaml) | 补齐 6 首场景 BGM 并按 scenes.yaml 挂载（原 T-04） | `content` | `low` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-008.yaml` |
| [TASK-009](tasks/TASK-009.yaml) | 制作首批 4 类基础音效：click / page / door / step（原 T-05） | `content` | `low` | `normal` | — | antigravity-agent / `docs/workflow/evidence/TASK-009.yaml` |
| [TASK-011](tasks/TASK-011.yaml) | 实现 WS 断线恢复机制（原 T-07 / 审计 T2） | `feature` | `high` | `normal` | — | antigravity-agent / `docs/workflow/evidence/TASK-011.yaml` |
| [TASK-013](tasks/TASK-013.yaml) | 多同行者与 hub.require_companion 声明式条件（原 T-13 / ADR-0013） | `feature` | `normal` | `low` | — | antigravity-agent / `docs/workflow/evidence/TASK-013.yaml` |
| [TASK-016](tasks/TASK-016.yaml) | 新对话 Agent 自举引导与 Windows 原生开发闭环（仓库内置 Skill / resume.py / dev.ps1） | `feature` | `normal` | `high` | TASK-003, TASK-007 | antigravity-agent / `docs/workflow/evidence/TASK-016.yaml` |
| [TASK-017](tasks/TASK-017.yaml) | 修复音乐播放全链路缺陷（clearHandlers 清空音频 / 实时音量 / 幽灵回退 / 静音配置 / HTTP 206） | `bug` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-017.yaml` |
| [TASK-018](tasks/TASK-018.yaml) | 引擎与前端：场景动作框架、require_scene、普通睡觉同行道别与 world.get_companion | `feature` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-018.yaml` |
| [TASK-019](tasks/TASK-019.yaml) | 场景动作与经济拆分：限定修行地点，拆出森林采集与自宅/市集基础动作 | `feature` | `low` | `high` | TASK-018 | antigravity-agent / `docs/workflow/evidence/TASK-019.yaml` |
| [TASK-020](tasks/TASK-020.yaml) | 同行交互与选项A情境化聊天：动态背景、区域专属与在场角色联动话题 | `content` | `low` | `high` | TASK-018, TASK-019 | antigravity-agent / `docs/workflow/evidence/TASK-020.yaml` |
| [TASK-021](tasks/TASK-021.yaml) | 修复卖出、购买、送礼与互动历史中物品显示英文 ID 而非中文名的问题 | `bug` | `low` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-021.yaml` |
| [TASK-023](tasks/TASK-023.yaml) | 角色情报界面地点与标签中文化 | `bug` | `low` | `normal` | — | antigravity-agent / `docs/workflow/evidence/TASK-023.yaml` |
| [TASK-024](tasks/TASK-024.yaml) | 睡觉改为按最大值 40% 恢复生命与体力 | `feature` | `normal` | `normal` | — | antigravity-agent / `docs/workflow/evidence/TASK-024.yaml` |
| [TASK-025](tasks/TASK-025.yaml) | 早安多触发上限、事件优先级排序与人里恋爱仙人 | `feature` | `normal` | `normal` | — | antigravity-agent / `docs/workflow/evidence/TASK-025.yaml` |
