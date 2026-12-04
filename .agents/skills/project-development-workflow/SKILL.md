---
name: project-development-workflow
description: 管理 Etera_Game 项目的讨论、设计、工单发布、实施、审查、验收与跨会话恢复。新对话接手、需求探讨、功能迭代、缺陷修复、文档更新或任务收口时必须遵循；默认只读讨论，不把咨询视为实施授权。
---

# Etera_Game 项目开发工作流

> 本 Skill 已内置于仓库 `.agents/skills/project-development-workflow/`，并与根目录 `AGENTS.md`、`docs/workflow/protocol.md` 及 `tools/resume.py` / `tools/verify.py` / `tools/check_workflow.py` 配套运行。

## 1. 新对话冷恢复（第一步，只读）

任何新会话或上下文压缩后，**在修改任何文件之前**，先执行只读恢复：

```bash
python tools/resume.py
```

随后向用户汇报当前阶段、活跃/待验收任务、阻塞项与建议下一步。**若用户未给出明确实施授权，停在 `DISCUSS` 模式，不自动开工。**

## 2. 核心原则与行动权限（最高约束）

- **Discussion First**：先澄清目标、现状、方案与风险，再实施。用户问“能否/怎么看/为什么/有哪些方案”时仅只读调查与回答。
- **Single-Agent First & Session Independent**：任何新会话都能通过 `AGENTS.md` + `docs/workflow/tasks/*.yaml` + `docs/workflow/evidence/*.yaml` 完整接力，不依赖历史聊天记忆。
- **Evidence-Based Acceptance**：完成以 `python tools/verify.py` 的真实退出码与 `docs/workflow/evidence/<ID>.yaml` 为准，绝不把未运行写成通过。
- **Honest Review**：单 Agent 执行无法独立审查时，必须如实填写 `review.independence: SELF_REVIEW`；高风险任务（核心引擎、WS 协议、存档迁移、架构重构）须人工或独立审查。
- **Scope Control**：只改已批准工单 `scope.allowed_paths` 内文件，严格避开 `protected_paths`；`git commit / push / merge` 须获明确授权。

| 模式 | 可执行操作 | 禁止事项 |
|---|---|---|
| `DISCUSS`（默认） | 需求探索、比较方案、质疑假设 | 写仓库、改工单 |
| `EXPLORE` | 只读源码、日志、历史、`tools/resume.py` | 修改实现、装依赖 |
| `DESIGN` | 写规格/契约/验收条件草案（经授权保存） | 实现正式功能 |
| `PLAN` | 拆解工单与依赖；经授权新建 `DRAFT` YAML | 自动批准或开工 |
| `IMPLEMENT` | 在批准工单范围内实施、测试、生成验收证据 | 越界改动、改保护路径、顺手做下一单 |
| `REVIEW` | 读 diff、执行 `tools/verify.py`、提问题 | 自动修复、降标准 |
| `CLOSE` | 按授权登记验收、同步文档与看板、提交/合并并置 `DONE` | 顺手开展未授权任务 |

## 3. 标准任务执行闭环

1. **查看工单接力卡**：`python tools/resume.py --task TASK-xxx`
2. **核实批准与范围**：确认 `approval.granted == true`、`approval.spec_revision == spec_revision`、依赖全部 `DONE`，核对 `allowed_paths` 与 `protected_paths`。
3. **加载专精 Skill**：若工单 `required_skills` 包含剧情写作等专精 Skill（如 `etera-story-writer` / `wenfeng-linmeng`），先读取对应规范。
4. **受控实施**：仅在授权范围内修改并补充回归测试。发现契约冲突或超范围需求时暂停并汇报，不擅自扩权。
5. **运行门禁并落盘证据**：
   ```bash
   python tools/verify.py --profile all --emit-evidence TASK-xxx
   ```
6. **更新工单与派生看板**：更新 `docs/workflow/tasks/TASK-xxx.yaml` 的 `result` / `review` / `history`，再执行：
   ```bash
   python tools/check_workflow.py --render-board
   python tools/check_workflow.py --check-board
   ```
7. **按约定输出交付摘要**：任务 ID / 实际变更 / 验证结果 / 证据位置 / 风险 / 待验收事项。

详细状态机与字段规则见 [references/task-protocol.md](references/task-protocol.md)，新工单复制 [references/task-template.yaml](references/task-template.yaml)。
