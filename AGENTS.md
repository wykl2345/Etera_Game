# AGENTS.md — Etera_Game 工程驱动开发规则

> 本文件是任意新会话 / Agent 接入 `Etera_Game` 的**唯一入口**。
> 仓库已内置可自动发现的工作流 Skill：`.agents/skills/project-development-workflow/SKILL.md` 与 `.agents/skills/etera-story-writer/SKILL.md`。
> 主开发环境为 **Windows 原生目录**（直接运行 `python` / `npm` / `.\dev.ps1`，不再依赖 WSL）。

## 0. 新对话接手速查（第一步，只读）

任何新会话或上下文压缩后，**先执行一条只读命令恢复全局状态，不要盲猜或通读全部文档**：

```bash
python tools/resume.py                  # 查看当前阶段、活跃/待验收工单、阻塞与建议下一步
python tools/resume.py --task TASK-xxx  # 查看单个工单的完整范围、上下文与验收标准
```

- **默认模式为 `DISCUSS`（只读）**：无用户明确实施授权时，只汇报现状、比较方案或回答问题，**禁止改代码、改数据、改工单或执行 Git 写入**。
- **收到明确实施授权后**（`IMPLEMENT`）：
  1. 核对工单 `scope.allowed_paths` 与 `protected_paths`，按需加载 `required_skills` 与 `context_refs`。
  2. 实施修改并补充回归测试，不得顺手处理工单范围外任务。
  3. 跑统一门禁并落盘证据：`python tools/verify.py --profile all --emit-evidence TASK-xxx`。
  4. 更新工单 YAML 并重生成只读看板：`python tools/check_workflow.py --render-board`。
  5. 如实标注 `review.independence`（`SELF_REVIEW` 或 `INDEPENDENT`），按约定汇报交付摘要等待验收。

---

## 1. 行动权限（最高约束）

默认模式为 **DISCUSS（只读）**。每轮先判断用户意图；**未获明确实施授权，不得修改代码、数据、工单状态、依赖或 Git 历史**。

| 模式 | 允许操作 | 禁止事项 |
|---|---|---|
| `DISCUSS` | 需求讨论、方案比较、风险质疑 | 写入仓库、创建/修改工单 |
| `EXPLORE` | 只读源码、文档、Git 历史、只读诊断 | 修改实现、安装依赖 |
| `DESIGN` | 产出规格/契约/验收条件；经授权写草案 | 实施正式代码 |
| `PLAN` | 拆解工单与依赖；经授权写 `DRAFT` YAML | 自动批准或开工 |
| `IMPLEMENT` | 仅在已批准工单的 `allowed_paths` / `allowed_actions` 内实施与验证 | 越界修改、改动 `protected_paths`、顺手做下一单 |
| `REVIEW` | 读 diff、执行验证命令、记录问题 | 自动修复、降低验收标准 |
| `CLOSE` | 按授权登记验收证据、同步文档、提交/合并并置 `DONE` | 未经授权 commit/push/merge |

- 批准绑定 `task_id + spec_revision + scope_snapshot`。需求/契约/范围变化时暂停并回 `DRAFT` 重批。
- 禁止用自审冒充独立审查；无法独立审查时必须标记 `SELF_REVIEW`，高风险变更须人工或独立审查。

---

## 2. 唯一事实来源矩阵（避免多处手抄与漂移）

| 主题 | 唯一权威来源 | 禁止行为 |
|---|---|---|
| 任务状态与待办 | `docs/workflow/tasks/TASK-*.yaml` | 禁止手改 `docs/workflow/board.md`（由脚本派生）；禁止在进度报告/审计文档另建待办池 |
| 验收与测试数字 | `docs/workflow/evidence/TASK-*.yaml` + `tools/verify.py` 实跑输出 | 禁止在多篇 Markdown 中手抄测试数/剧本数 |
| Lua Mod 契约 | `DSL.txt` ↔ `backend/engine/api_bridge.py`（55 指令） | 改引擎行为必须同提交更新 `DSL.txt` 与 `tools/run_dsl_selftest.py` |
| WS 协议与共享常量 | `protocol/ws_schema.json`（消息清单 + 关系阶段 + 礼物上限 + 时段 + 同行者门槛） | 禁止在前端组件或 YAML 中复制第二份阈值常量 |
| 文本层格式与篇幅 | `docs/文本规范.md` + `tools/check_text.py` | 禁止跳过机检交付剧情文本 |
| 剧情结构与人物声音 | `docs/灵梦线剧本创作包.md` + `docs/约会场景设计.md` | 不得擅改 `story_01~04` 的事件名、flag 名与阶段门槛 |
| 配置文件边界 | `docs/adr/0012-config-authority.md` + `tools/check_data.py` | 禁止在 YAML 中保留无加载器读取的死字段 |
| 架构决策 | `docs/adr/0001~0013+` | 重大取舍与「判定不做」必须落 ADR 或工单 `CANCELLED` 记录 |
| 领域术语 | `CONTEXT.md` | 新增核心概念先登记术语 |

---

## 3. 统一验证入口（Evidence-Based Acceptance）

所有交付以真实命令退出码与 `docs/workflow/evidence/TASK-xxx.yaml` 证据为准，**严禁把未运行写成通过**。

```bash
# 一键全量门禁（引擎 + 文本 + 数据 + DSL 自检 + 工作流 + 前端类型与单测）
python tools/verify.py --profile all

# 按产线执行并生成结构化验收证据
python tools/verify.py --profile engine --emit-evidence TASK-xxx
python tools/verify.py --profile story  --emit-evidence TASK-xxx
python tools/verify.py --profile docs   --emit-evidence TASK-xxx

# 单独检查命令
python -m pytest -q
python tools/check_text.py
python tools/check_data.py
python tools/run_dsl_selftest.py
python tools/check_workflow.py --check-board
python tools/check_workflow.py --render-board   # 仅在工单变更且获授权时更新派生看板
cd frontend && npx vue-tsc --noEmit && npm test
```

专项附加验收：
- **文本线**：`check_text.py` + `check_data.py` 全绿 + **用户人工验收**（`human_acceptance_required: true`）。
- **音频线**：`python tools/bgm.py analyze <file>` 无告警 + 实机试听。
- **美术线**：`docs/美术素材待办.md` §3.1 尺寸与透明通道检查。

---

## 4. 保护路径与产线范围（工单默认边界）

**默认保护路径（`protected_paths`，未在工单 `allowed_paths` 显式授权禁止改动）**：
- `DSL.txt`（Mod 契约基准）
- `protocol/ws_schema.json`（前后端协议契约）
- `CONTEXT.md`（统一领域词汇）
- `AGENTS.md`（项目开发规则）
- `docs/灵梦线剧本创作包.md`（剧情结构契约）
- `Data/scenarios/characters/reimu/story_*.lua`（已定稿主线突破）

**各线常规工作区（`allowed_paths` 参考）**：
- 引擎线：`backend/**`、`Data/config/**`、`protocol/**`、`docs/adr/**`、`docs/architecture.md`、`tools/check_*.py`、`tools/verify.py`
- 前端线：`frontend/**`
- 文本线：`Data/scenarios/**`、`docs/文本规范.md`、`docs/约会场景设计.md`
- 美术线：`resources/images/**`、`docs/美术资源规范.md`、`docs/美术素材待办.md`、`tools/process_*.py`
- 音频线：`resources/audio/**`、`docs/音频规范.md`、`tools/bgm.py`

---

## 5. 专精 Skill / 预设索引

工单通过 `required_skills` 显式声明所需专精能力，并在执行记录中注明实际加载项：

| 名称 | 位置 | 用途 |
|---|---|---|
| `project-development-workflow` | `.agents/skills/project-development-workflow/SKILL.md` | 通用讨论、工单、审查、验收与跨会话恢复（自动发现） |
| `etera-story-writer` | `.agents/skills/etera-story-writer/SKILL.md` | 剧情剧本编写、文本规范与双门禁验收（自动发现） |
| `wenfeng-build` | `wenfeng-build/` + `文风提取.md` | 通用「文风织者」写手预设 |
| `wenfeng-linmeng` | `wenfeng-linmeng/` + `docs/灵梦线剧本创作包.md` | 灵梦线专用 Lua 剧本写手预设 |

---

## 6. 跨会话冷恢复流程

新会话或上下文压缩后，按以下顺序**只读恢复**：
1. 直接运行 `python tools/resume.py`（自动汇总 Git 状态、工单校验结果、活跃/待验收工单与推荐下一步）。
2. 如需聚焦某个工单，运行 `python tools/resume.py --task <TASK-ID>` 并按其 `context_refs` 按需读取相关源码与 ADR。
3. 输出恢复摘要（当前阶段 / 活跃任务 / 阻塞 / 可领取任务 / 建议下一步）；**无明确执行指令时停在汇报，不自动开工**。

---

## 7. 规则演进原则

每次里程碑回顾返工来源（需求误解、契约漂移、配置死字段、测试盲区）：**优先把可重复出现的问题转化为 `tools/check_data.py` / `check_text.py` / 契约测试中的机器检查**，不以堆叠新文档为目标。
