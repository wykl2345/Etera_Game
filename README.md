# Etera_Game (EE1)

Emuera/ERA 风格叙事文字冒险游戏引擎，前后端分离架构。

- **后端**: Python 3.11+ + asyncio（Lua 沙箱 + 事件总线 + 状态管理）
- **前端**: Vue 3 + Vite + TypeScript（浏览器渲染）
- **通信**: WebSocket (JSON)，55 个 Lua 指令为 Mod 契约（DSL.txt），前后端消息与共享常量唯一事实来源为 `protocol/ws_schema.json`
- **开发环境**: **Windows 原生优先**（直接运行 `.\dev.ps1` / `python` / `npm`，避免 WSL 跨系统性能损耗；Linux/WSL 仍兼容 `dev.sh`）

## 文档体系（agent 开发的事实来源）

| 文档 | 内容 |
|---|---|
| `AGENTS.md` | ★ **工程驱动唯一入口**：行动模式、验证命令、保护路径、事实来源表、Skill 索引 |
| `protocol/ws_schema.json` | ★ **前后端唯一协议契约（NFR-3）**：WS 消息清单 + 共享数值常量 |
| `docs/workflow/` | ★ **权威工单与验收证据**：`tasks/*.yaml`、`evidence/*.yaml`、自动派生 `board.md` |
| `CONTEXT.md` | 领域词汇表（Event/Scenario/Scene、叙事/系统界面等统一语言） |
| `docs/architecture.md` | 架构设计 + WS 通信协议（requestId 机制、asyncio 调度） |
| `docs/requirements.md` | ★ 正式 PRD：Phase 1-4 需求条目 + 验收标准（开发按此逐条实现） |
| `docs/references.md` | 官方文档链接 + 版本坑位 + v1 源码查阅方法 |
| `docs/progress.md` | 开发进度：完成度评估 + 踩坑记录 + git 留档版本 |
| `docs/项目进度报告_2026-11-14.md` | ★ **项目进度报告**：现状盘点 + 文档驱动情况 + 风险与下一步（给人看的版本） |
| `docs/灵梦线剧本创作包.md` | ★ 灵梦线结构/条件/关系节奏 + 交给写作 AI 的完整简报与 Lua 契约 |
| `docs/文本规范.md` | ★ 行级规范：行类型/角色色表/分档篇幅/结算与盖章规则（写稿前必读，可机检） |
| `docs/约会场景设计.md` | ★ 约会场景（5 篇）的设计口径/数值/位置副作用 + 批量生成流程 |
| `文风提取.md` | 文风原典（《Izumi 1020》预设提取的写作手册，写正文与对白的文风底稿） |
| `wenfeng-build/` · `wenfeng-linmeng/` | 写手预设：通用「文风织者」/ 灵梦线专用写手（直接交遵守规范的 Lua） |
| `docs/美术资源规范.md` | 美术资源规格：目录/命名/尺寸/表情清单 + ChatGPT 出图流程 |
| `docs/美术提示词.md` | ★ 可直接粘贴的 ChatGPT Plus 提示词包（角色设定/立绘/背景/CG） |
| `docs/美术素材待办.md` | ★ 图片素材待办/验收/归档表（唯一状态表） |
| `docs/音频规范.md` | ★ BGM/音效规格与循环规则 + `tools/bgm.py` 体检/预处理流程 |
| `docs/planning/` | 阶段性设计共识 + UI 空壳 Bug 研究 + **2026-11-12 下一步开发方向**（当前路线图）+ **2026-11-14 引擎一致性审计**（引擎侧交接表：改了什么/待办池/协作约定） |
| `docs/planning/开发流程.md` | 历史并行协作规则（现由根目录 `AGENTS.md` + `docs/workflow/protocol.md` 接管） |
| `docs/planning/任务板.md` | 历史手工任务板（已由 `docs/workflow/tasks/*.yaml` + `docs/workflow/board.md` 取代） |
| `docs/adr/` | 决策记录 0001-0013（0012 = 配置事实来源边界，0013 = 同行者与约会入口） |
| `DSL.txt` | Mod 契约：55 个 Lua 指令（协议基准，不得变更语义） |
| `docs/archive/v1/` | v1 文档归档（含 UI 模式栈 PRD；完整源码见 git tag `pre-web-refactor`） |

> 规则：开发长任务以文档驱动——先读 `requirements.md` 对应条目，再实现；新决策写入 `docs/adr/`，新术语写入 `CONTEXT.md`，新坑位写入 `references.md`。
> 写剧情文本：先读 `docs/文本规范.md` + `docs/灵梦线剧本创作包.md`，交稿后跑 `python tools/check_text.py`。

## 环境速查（Windows 原生为主）

```powershell
# 新会话冷恢复（只读查看项目与工单状态）
python tools/resume.py

# 一键启动 / 停止前后端开发服务（Windows 原生）
.\dev.ps1
.\stop.ps1

# 安装依赖
pip install -r backend/requirements.txt
cd frontend; npm ci

# 工程门禁（推荐每次交付必跑）
python tools/verify.py --profile all             # 一键全量工程门禁
python -m pytest -q                              # 后端测试
python tools/check_text.py                       # 文本规范检查（写剧本后必跑）
python tools/check_data.py                       # 数据/配置/Hub 交叉完整性检查
python tools/check_workflow.py --check-board     # 工单协议与看板一致性
cd frontend; npx vue-tsc --noEmit; npm test      # 前端类型与 store 回归（Vitest）

# 美术/音频生成物取回（ChatGPT 会话 → incoming/gpt-raw/ → resources/）
python tools/gpt_fetch.py list
python tools/gpt_fetch.py get last --images

# 端口被占用时的开发覆盖（后端换到 8767/8768 后）：
# http://127.0.0.1:5173/?wsPort=8767&assetPort=8768
```

## 迁移状态

- ✅ 环境迁移 WSL（Ubuntu 24.04.4 LTS，系统已更新）
- ✅ 文档体系 v2 定稿（架构/PRD/参考/ADR/词汇表）
- ✅ **Phase 1 后端引擎完成**：沙箱(lupa54)/API 白名单(40)/调度器/事件总线/状态/剧本加载 + WS 网关，88 测试全绿（commit 3a828d8）
- ✅ **Phase 2 最小前端完成**：Vue3+TS（主菜单/文本流/选项/立绘背景/输入），3 剧本全跑 + 日常事件循环，联调验收通过（commit 9c62de2；Phase 4 后剧本增至 4 个）
- ✅ **Phase 3 完成**：存档系统（迁移链/备份/20 槽）+ 状态栏（status.sync）+ 存档界面 + UI 模式栈（commit 3ed2335）
- ✅ **Phase 4 完成**：逐字打印 + 设置面板 + WebAudio 音频 + 小游戏 Canvas 原型（史莱姆回合制，commit 25acf53）
- 🎯 路线图 4 个 Phase 全部完成，进入内容创作阶段（Lua 剧本 / 美术素材）
- 🎨 美术生产改为 ChatGPT Plus + 提示词包（`docs/美术提示词.md`），本地 ComfyUI 流水线归档（ADR-0007）
- 🧭 UI 状态机加固：根界面 + 覆盖层，空栈 pop / 迟到消息等空壳路径已修复（ADR-0008）
- 🪟 P3 Overlay Host：小游戏迁为覆盖层模块，主界面不卸载，结果/取消可回传（ADR-0009）
- 🧩 引擎一致性审计第 1 批（2026-11-14）：`game_settings.yaml` 接入 `game.start_*`（ADR-0012）、`on_time_change`/`on_location_change` 补触发点、`DSL.txt` 对齐实现 —— 见 `docs/planning/2026-11-14-引擎一致性审计.md`

