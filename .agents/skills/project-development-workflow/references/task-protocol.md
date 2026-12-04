# Etera_Game 工单协议 v1

> 源自 `project-development-workflow` 规范，结合 Etera_Game 工程校验脚本落地。
> 唯一权威任务来源：`docs/workflow/tasks/TASK-*.yaml`；`docs/workflow/board.md` 为 `tools/check_workflow.py --render-board` 自动生成的只读视图。

## 1. 状态转换

| 起点 | 终点 | 条件 |
|---|---|---|
| `DRAFT` | `APPROVED` | 目标、范围、验收、风险已明确；负责人批准当前 `spec_revision` |
| `APPROVED` | `READY` | 全部 `dependencies` 已 `DONE`、无阻塞、执行环境就绪 |
| `READY` | `RUNNING` | 审批有效、记录 `execution.owner` / `base_commit` / `workspace` |
| `RUNNING` | `REVIEW` | 交付证据齐备，验证命令已实跑并写入 `docs/workflow/evidence/<ID>.yaml` |
| `REVIEW` | `CHANGES_REQUESTED` | 审查未通过，记录问题 |
| `CHANGES_REQUESTED` | `RUNNING` | 原批准仍有效且返工在原范围；恢复执行 |
| `REVIEW` | `ACCEPTANCE` | 审查通过、必要检查全绿、独立性要求满足 |
| `ACCEPTANCE` | `DONE` | 约定验收人批准实际成果，完成授权交付与文档同步 |
| `ACCEPTANCE` | `CHANGES_REQUESTED` | 人工验收不通过（如文本 OOC），记录批注退回 |
| 任意活跃态 | `BLOCKED` | 记录 `blocker`（原因、原状态、解除条件、负责人） |
| `BLOCKED` | 原状态或 `DRAFT` | 阻塞解除且原批准仍有效，否则回 `DRAFT` |
| 任意未关闭态 | `DRAFT` | 实质规格/范围变更：递增 `spec_revision`、重置 `approval.granted: false`、保留历史 |
| 任意未关闭态 | `CANCELLED` | 授权负责人取消，写明原因（"不做的理由"同"做了什么"一样重要） |

终态为 `DONE` 与 `CANCELLED`；后续新需求建新工单。每次状态切换必须追加 `history`。

## 2. 字段与机检门禁（由 `tools/check_workflow.py` 校验）

- `id` 与文件名一致（如 `TASK-001.yaml` 对应 `TASK-001`），全局唯一；`dependencies` 不得自指、不得成环、必须存在。
- `spec_revision` 绑定目标、非目标、范围、验收与依赖；实质变更递增版本号。
- 处于 `APPROVED` / `READY` / `RUNNING` / `REVIEW` / `ACCEPTANCE` / `DONE` 时，必须满足 `approval.granted == true` 且 `approval.spec_revision == spec_revision`，并填写 `approval.by` 与 `approval.source`。
- `scope.allowed_paths` 与 `scope.allowed_actions` 为空时不授予任何写入/操作；`protected_paths` 优先级高于 `allowed_paths`。
- 高风险任务（核心引擎、WS 协议、存档迁移、安全边界、大规模重构）设 `risk: high` 且默认 `independent_review_required: true`。
- 文本创作、美术、音频听感任务默认 `human_acceptance_required: true`。
- `review.independence` 必须诚实标注 `INDEPENDENT` 或 `SELF_REVIEW`；`SELF_REVIEW` 不满足独立审查门禁。
- 证据文件 `docs/workflow/evidence/<ID>.yaml` 由 `python tools/verify.py --emit-evidence <ID>` 生成，不得把 `NOT_RUN` 写成 `PASS`。

## 3. 证据文件格式

```yaml
task_id: TASK-001
spec_revision: 1
artifact_ref: <git commit 或 working-tree diff 摘要>
generated_at: "2026-12-05T00:00:00Z"
profile: all
checks:
  - acceptance_id: GATE-PYTEST
    method: automated
    command: python -m pytest -q
    exit_code: 0
    result: PASS # PASS | FAIL | NOT_RUN | NOT_APPLICABLE
    evidence_ref: null
    notes: "267 passed"
limitations: []
```
