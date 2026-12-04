# Etera_Game 任务看板（自动派生 · 只读）

> ⚠ **禁止手改本文件**。唯一权威来源为 `docs/workflow/tasks/TASK-*.yaml`。
> 更新命令：`python tools/check_workflow.py --render-board`。

## 总览

| 状态 | 数量 |
|---|---|
| 待人工验收（ACCEPTANCE） | 1 |
| 草案 / 待拍板（DRAFT） | 8 |
| 已完成（DONE） | 7 |
| **合计** | **16** |

## 待人工验收（ACCEPTANCE）

| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |
|---|---|---|---|---|---|---|
| [TASK-002](tasks/TASK-002.yaml) | 人工审核已交付文本（原任务板 R-01~R-04） | `content` | `normal` | `high` | — | user |

## 草案 / 待拍板（DRAFT）

| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |
|---|---|---|---|---|---|---|
| [TASK-008](tasks/TASK-008.yaml) | 补齐 6 首场景 BGM 并按 scenes.yaml 挂载（原 T-04） | `content` | `low` | `high` | — | — |
| [TASK-009](tasks/TASK-009.yaml) | 制作首批 4 类基础音效：click / page / door / step（原 T-05） | `content` | `low` | `normal` | — | — |
| [TASK-010](tasks/TASK-010.yaml) | 灵梦话题库扩写：每 tier chat 7~8 条扩至 10~12 条（原 T-03） | `content` | `low` | `normal` | — | — |
| [TASK-011](tasks/TASK-011.yaml) | 实现 WS 断线恢复机制（原 T-07 / 审计 T2） | `feature` | `high` | `normal` | — | — |
| [TASK-012](tasks/TASK-012.yaml) | 实现 event.after_days 真实定时触发与存档恢复（原 T-06 / 审计 T1） | `feature` | `high` | `low` | — | — |
| [TASK-013](tasks/TASK-013.yaml) | 多同行者与 hub.require_companion 声明式条件（原 T-13 / ADR-0013） | `feature` | `normal` | `low` | — | — |
| [TASK-014](tasks/TASK-014.yaml) | 补写同床醒来正式文案与魔理沙 companion.greetings（原 T-15） | `content` | `low` | `normal` | — | — |
| [TASK-015](tasks/TASK-015.yaml) | 可选 UI 美术素材：ui/heart.png 与 ui/frame_char.png（原 T-09） | `content` | `low` | `low` | — | — |

## 已完成（DONE）

| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |
|---|---|---|---|---|---|---|
| [TASK-001](tasks/TASK-001.yaml) | 修复审计确认的数据、数值与跨平台缺陷（M1/M2/M3/M5/M6） | `bug` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-001.yaml` |
| [TASK-003](tasks/TASK-003.yaml) | 建立工程驱动开发规则与 YAML 工单体系（AGENTS.md + docs/workflow/） | `docs` | `normal` | `high` | — | antigravity-agent / `docs/workflow/evidence/TASK-003.yaml` |
| [TASK-004](tasks/TASK-004.yaml) | 迁移既有待办至权威工单并修复文档交叉矛盾（M7~M10） | `docs` | `low` | `high` | TASK-003 | antigravity-agent / `docs/workflow/evidence/TASK-004.yaml` |
| [TASK-005](tasks/TASK-005.yaml) | 实现数据、配置与剧本 Hub 交叉完整性检查器（tools/check_data.py，覆盖原 T-08） | `feature` | `normal` | `high` | TASK-001 | antigravity-agent / `docs/workflow/evidence/TASK-005.yaml` |
| [TASK-006](tasks/TASK-006.yaml) | 落地 WS 协议单一事实来源与前后端双向契约测试（NFR-3 / 原 T-10） | `refactor` | `high` | `high` | TASK-001 | antigravity-agent / `docs/workflow/evidence/TASK-006.yaml` |
| [TASK-007](tasks/TASK-007.yaml) | 实现统一门禁脚本 tools/verify.py 与 GitHub Actions CI | `feature` | `normal` | `high` | TASK-003, TASK-005, TASK-006 | antigravity-agent / `docs/workflow/evidence/TASK-007.yaml` |
| [TASK-016](tasks/TASK-016.yaml) | 新对话 Agent 自举引导与 Windows 原生开发闭环（仓库内置 Skill / resume.py / dev.ps1） | `feature` | `normal` | `high` | TASK-003, TASK-007 | antigravity-agent / `docs/workflow/evidence/TASK-016.yaml` |
