# docs/workflow — 工程驱动任务与证据目录

本目录承接 `Etera_Game` 的权威任务状态与机器验收证据，取代历史上分散在 `docs/planning/任务板.md`、`docs/planning/2026-11-14-引擎一致性审计.md` 与 `docs/progress.md` 的多份手工待办列表。

## 目录结构

- `tasks/TASK-*.yaml`：**唯一权威工单**（每个任务一个文件，遵循 `protocol.md`）
- `evidence/TASK-*.yaml`：机器验证与人工验收证据（由 `python tools/verify.py --emit-evidence TASK-xxx` 自动生成）
- `specs/`：高风险或跨模块功能的详细设计规格（可选）
- `board.md`：**只读派生看板**，由 `python tools/check_workflow.py --render-board` 自动生成，禁止手改
- `protocol.md`：状态机、字段与门禁规则
- `task-template.yaml`：新建工单复制模板

## 常用命令

```bash
# 校验全部工单合法性，并核对 board.md 是否同步
python tools/check_workflow.py --check-board

# 根据 tasks/*.yaml 重新生成 board.md
python tools/check_workflow.py --render-board
```
