# Etera_Game 开发进度记录

> 更新: 2026-11-14 | 状态: 引擎平台完成（Phase 1-4 全达成），内容创作中——文本层规范 v2 落地（ADR-0010）；引擎一致性审计第 1 批完成（`docs/planning/2026-11-14-引擎一致性审计.md`）

---

## 一、项目概览

Etera_Game 前后端分离重构：Python 引擎核心（Lua 沙箱 + 事件总线 + 状态 + 存档）经 WebSocket 对接 Vue 3 前端（浏览器渲染）。Emuera/ERA 风格叙事文字冒险游戏。

```
✅ Phase 1 后端引擎     ✅ Phase 2 最小前端     ✅ Phase 3 存档/状态栏     ✅ Phase 4 打磨/小游戏
✅ 后端 233 测试全绿    ✅ 前端 type-check + build    ✅ 联调验收（dev.sh 一键启动）
```

## 二、完成度评估

| 模块 | 完成度 | 说明 |
|---|---|---|
| 后端引擎核心 | **97%** | 两级场景（区域→地点）+ 数据驱动物品/商店目录， Lua 沙箱（lupa54 + 安全限制 + Mock 降级）、55 指令 API 白名单、线程池调度器（Future 挂起/恢复）、事件总线（支持剧本声明 priority）、分层状态（core 保护）、剧本加载、GameContext 序列化、全局配置读取（`engine/settings.py`，仅新游戏初始状态，ADR-0012） |
| 后端存档系统 | **94%** | 版本化 JSON（2.0.0）+ 迁移链（1.0→2.0）+ 原子写入 + 备份 + 20 槽 + 快速存档 + **对话快照**（读档还原文本/背景/立绘）；断线恢复未做（记录意图） |
| WS 网关/协议 | **94%** | 场景移动（`game.move`）/ 睡觉（`game.sleep`）/ 行动成本判定， 单连接单会话、queue 串行发送、requestId 机制、status.sync 推送、存档/小游戏消息、`game.emit_event`（前端主动触发剧本）、**移动/回家时立即推 `ui.background_set`**、存读档一致性校验（对话中拒绝存读档）；无断线重连 |
| 前端叙事界面 | **93%** | 全屏 CG 特写（ui.cg）、行间停顿节奏控制， 文本流（逐字打印 + 段落点击推进 + 快进）、选项、真实立绘/背景（**靠右半身、裁大腿以下**）、**文本/视觉指令时序队列**、输入、小游戏覆盖层触发 |
| 前端系统界面 | **92%** | **Hub 行动枢纽**（角色卡片 + 剧本注册的行动按钮 + 数值条件锁定）、主菜单、状态栏、存档界面（**覆盖已有槽位需确认**）、设置面板（localStorage）；**UI 状态机**（根界面 + Overlay Host + panel + 空壳防护，ADR-0008/0009）；后端断线显示恢复遮罩 |
| 小游戏 | **60%** | Canvas 独立层架构验证（注册表 + MinigameHost + 结果回传）；仅 1 个原型（史莱姆回合制） |
| 内容资产 | **55%** | 24 个 Lua 剧本：灵梦完整主线（4 段突破 + 送礼 + 修行/早晨 + **5 篇日常小事件** + **5 篇约会**）、**灵梦日常对话扩写为 6 阶段 / 90 话题 / 354 行**、魔理沙基础互动、日常事件、序章、自检：序章 / 咖啡店 / 蘑菇事件 / **早晨问候（每日）** / 演示 + DSL 自检；日常事件链已跑通（day 2 起每天早晨 + day≥3 蘑菇 + day≥5 咖啡店）；**图片素材 16/16 已重制**（立绘/头像/背景/CG + 1 张额外 CG，2026-11-03）；音频：`music/shrine_day.wav` 已入库（归一化 + 无缝循环），其余全空。**2026-11-11**：文本层规范 v2（ADR-0010）+ 存量回修（morning 分支结算、gray 归位、魔理沙 `orange`）；神社留宿门控（`story_03` 后 `can_sleep`）；新物品「博丽神社的御守」。**2026-11-14**：约会场景 5 篇（庙会/魔法森林/雨/自宅/后山，Hub order 34~38，口径见 `docs/约会场景设计.md`）+ 11 项回归测试。**2026-11-14 第二批**：同行者/约会入口/同寝叫醒（ADR-0013）+ 5 篇日常小事件（`daily_*`）|
| 测试 | **98%** | 后端 265 项（事件/状态/调度/存档/WS 端到端 + event payload 回归 + 存读档一致性 + 对话快照 + 日常事件链 + 场景背景映射 + 道具概率效果 + 留宿门控 + **文本规范检查 7 项**：`backend/tests/test_text_spec.py` + **礼物预算 4 项** + **同行者 31 项**）；前端 37 项 store 测试（Vitest：Overlay 生命周期/迟到实例/迟到消息/事件匹配/Hub 背景/视觉指令时序/读档面板/转移日志）；e2e-check.mjs 仍为手工联调 |
| 文档体系 | **95%** | CONTEXT（词汇，含文本层 4 术语 + 礼物预算）/ architecture / requirements（PRD）/ references（坑位）/ ADR×13（+0012 配置事实来源 / +0013 同行者与早晨）/ DSL 契约（55 指令，全项目口径已统一，2026-11-14 对齐实现）/ 美术提示词包 / 美术素材待办 / 灵梦线创作包 / **文本规范 v2**（行级 + 分档篇幅 + 角色色表）/ 文风原典 / 写手预设 / planning |

**总体评估**：引擎平台 ~86%，内容创作 ~15%。开发阶段（Phase 1-4）结束，进入内容阶段（写剧本 / 补音频 / 加小游戏）。

**2026-11-14 引擎一致性审计（第 1 批）**：`docs/planning/2026-11-14-引擎一致性审计.md`
- `Data/config/game_settings.yaml` 从「没人读的死配置」变成真配置（只接 `game.start_*`，默认值与旧硬编码一致）→ ADR-0012
- `world.set_time` / `world.set_location` 现在真的 emit `on_time_change` / `on_location_change`（值变化才发，payload `{old,new}`）
- `event.after_days` 调用会打 WARNING（仍未实现，不再静默假装成功）
- 去掉测试里的 `coroutine 'Queue.put' was never awaited` 噪音
- `DSL.txt` 按实现重写：场景两级结构、Hub 的 `require_time`/`require_day_min`、relation 无上下限、`set_stat` 钳制语义

## 三、踩坑记录（开发全过程的坑）

### 环境类
| 坑 | 现象 | 解决 |
|---|---|---|
| WSL 大小写敏感 | `data/` vs `Data/`，v1 在 Windows 能跑、WSL 找不到目录 | main.py 默认参数改大写；WSL 开发必须以 ext4 实际目录为准 |
| Node `latest-v2x.x` 目录退役 | v22 目录 404（旧版本线被移除） | 用仍在维护的 LTS 线并写死版本号（v24.19.0） |
| TypeScript 7 与 vue-tsc 不兼容 | `ERR_PACKAGE_PATH_NOT_EXPORTED`（TS7 原生编译器无 ./lib/tsc） | 降 TS 到 5.9.3 |
| create-vite 交互取消 | 非交互终端 "Operation cancelled" | 手工搭建 Vite 工程（模板文件反正要重写） |
| lupa 需 venv | PEP 668 externally-managed 阻止系统级 pip | `.venv` 虚拟环境 |

### lupa / Lua 绑定类
| 坑 | 现象 | 解决 |
|---|---|---|
| LuaTable 无 `.get()` | `globals_.get("math")` 返回 None（在查 Lua 的 "get" 键），安全限制静默失效 | 改用下标 `globals_["math"]` |
| LuaTable 迭代产出键 | `list(table)` 得到 `['1','2','3']` 而非值 | `_to_list` 用 `.values()` |
| Lua table 参数转 dict | `minigame.start(..., {hp=30})` 收到 `{}` | `_to_dict`（keys()/values() 配对） |
| `event.emit` payload 丢失 | Lua handler 读 `ctx.data["score"]` 抛 KeyError，整个剧本中断（后续指令全部不执行） | `_event_emit` 也要用 `_to_dict` —— 此前只修了 `minigame.start`，漏了这一处；已补回归测试 |
| Lua 版本漂移风险 | lupa wheel 内置到 5.5，默认导入跟随升级 | ADR-0004：固定 `import lupa.lua54` |

### 后端 / asyncio 类
| 坑 | 现象 | 解决 |
|---|---|---|
| `asyncio.get_event_loop()` 3.12 弃用 | DeprecationWarning（v1 event_bus 遗留） | v2 用 `get_running_loop()` / `loop.create_future()` |
| websockets 14+ API 变更 | 旧 `(ws, path)` 回调移除、新 asyncio 命名空间 | `from websockets.asyncio.server import serve`，单参数回调 |
| WS 网关 `game.start` await 死锁 | `asyncio.to_thread` 阻塞消息循环，收不到 choice.made | 改为 fire-and-forget 提交 executor（不 await） |
| 单 worker executor 被挂起脚本占用 | 回主菜单后再次 game.start 排队永不执行 → 空对话 | `game.abort` 消息：stop_all 中止挂起脚本释放线程 |
| 挂起中重启/断开 → 日志 ERROR `Future exception was never retrieved` | 选项界面点「开始新游戏」或直接关标签页时后端打印 `ScriptAbortedError` 堆栈（功能正常，纯噪音） | 已修：executor 提交处统一挂 `_drain_future`，`ScriptAbortedError` 降为 info（restart/断线属预期）；**文档此前一直记为未修，2026-11-14 审计纠正** |
| 测试输出 `RuntimeWarning: coroutine 'Queue.put' was never awaited` | `WSOutput.send` 在事件循环已关闭/未运行时仍 `run_coroutine_threadsafe`，协程永不 await，GC 时刷警告 | `send()` 先判 `loop is None / is_closed() / not is_running()`，不满足直接丢弃（2026-11-14） |
| 新游戏不重置状态 | 二次 game.start 时 intro_completed 残留 → 序章不触发 | `reset_game`（stop_all + ctx.reset + 重载角色） |

### 前端 / Vue 类
| 坑 | 现象 | 解决 |
|---|---|---|
| watch 非 deep 数组 push 不触发 | 逐字打印只启动一次，文本全空白（开场剧情"缺失"） | `watch(..., { deep: true })` |
| 段落 confirmed 下标 | 最后一段被 `displayText` 隐藏（`i < confirmed` 判断） | 段完成时计入 confirmed（`confirmed = activeIdx + 1`） |
| 段落等待与逐条到达文本 | 中间有 sleep 的文本段自动跳过点击 | 段完成总是显示 ▼ 等点击（不依赖后续行是否已到） |
| 选项与文本时序 | 选项先弹出 / 选项不出现 | `textIdle` 门控（选项等文本确认后出现）+ activeIdx 完成时重置 |
| 点击区域过窄 | 只能在文本区点击推进 | 全画面点击委托（GameScreen advanceText）+ 交互组件 .stop 防误触 |
| Pinia 泛型索引赋值 | `this[key] = value` TS 报错 | 用 `$patch` |
| 存档界面白色滚动条/横条 | 白底粗轨道 + 不该有的横滚条 | 自定义细线滚动条（透明 track）+ `overflow-x: hidden` |
| 对话中途存档存出半截画面 | 存档只序列化后端 GameContext，对话/立绘/选项在前端 store，读档后数据对不上画面 | 服务端 `_persist_blocked` 强制拒绝 + 前端按钮按 `canPersist` 置灰，只在脚本空闲时可存读档 |
| 读档后只剩 `——` 空屏 | 空文本区占位符（`TextFlow.vue`）+ 读档只 `deserialize` 数据，画面从未存过 | 存档增加 `dialogue` 段（DialogueRecorder 记录画面类消息），读档后前端 `restoreDialogue` 重放；`restoring` 标志让文本直接铺满不重播逐字 |
| 模式栈空栈 pop 回退 `game` | 小游戏重复 finish / 额外 pop 后进入只有 `——` 的空壳 | 空栈 pop 改 no-op；`finishMinigame` 幂等；P3 进一步把小游戏迁到 Overlay Host、删除模式栈（ADR-0008/0009） |
| 小游戏切换整页导致主菜单卸载 | `uiMode='minigame'` 时 MainMenu/Hub 被替换，关闭依赖 pop | P3 Overlay Host：根界面保持挂载，`overlay` 管理模块生命周期 |
| 迟到的 WS 结果覆盖新界面 | 睡觉/读档/`event.done`/`minigame.start` 在回主菜单后到达，把界面切进空 game | 模式与代际校验（`pendingLoadEpoch`/`uiEpoch`），迟到消息丢弃 |
| Hub 行动被后端拒绝后停在空 game | `chooseHubButton` 已清空内容并切到 game，`event.result` 失败只弹 toast | 失败且无内容时回收 `enterHub()` |
| 读档成功后面板不关闭 | load 面板继续盖在游戏/Hub 上 | `load.result` 成功后清 `panel` / `detailChar` |
| 未知 UI 模式渲染空白页 | `App.vue` 的 `v-else` 落到 GameScreen，内部无匹配分支 | 未知模式渲染「界面状态异常」恢复页 + 状态转移日志 |
| 自检从 Hub 触发后选项不可见 | 剧本先弹选项，但 Hub 不渲染 ChoiceMenu，uiMode 仍是 hub | `runSelftest()` 先切到 game 并清空叙事区 |
| 旧事件的 event.done 结束新事件 | 只校验了 uiMode，没校验是哪个事件 | `pendingEvent`（名称 + 代际）匹配后才接受 |
| CG/立绘在最后一行还没读完时提前消失 | 脚本 `cg_off` / `hide_character` 紧跟文本下发，前端立即执行 | `pendingVisuals` 队列按 `seq`/`textAck` 排队；destructive 指令等玩家推进 `userAdvance` 后才执行，并阻塞后续指令保持顺序 |
| 存档/状态栏地点显示英文 id | `SaveMeta` / `status.sync` 只带 `location` id | 后端补 `location_name`（`scenes.name_of`）；前端优先显示中文名，旧存档回退 id |
| 使用概率道具后后端断开/游戏卡死 | `game.use_item` 的 chance 分支引用 `random` 但 ws_gateway 没 import，NameError 直接关闭 WS | 补 `import random`；效果应用抽成 `_apply_use_effects()` + 回归测试；前端连接断开显示「刷新页面」遮罩 |
| 背景出现一瞬间就被盖住 | `BackgroundLayer` 的渐变占位层始终渲染在图片之上 | 只在无背景/图片加载失败时渲染占位；图片改为 `v-if` |
| 立绘旁多出一个虚线框 | `.char-fallback` 与 `<img>` 同时渲染，加载成功也不消失 | 用 `failed` 记录按 `{char}/{expr}` 判断，仅失败时显示占位 |
| 切换地图不换背景 | 背景只由剧本 `ui.set_background` 设置，Hub 也没有背景层 | `scenes.yaml` 增加 `background`；移动/回家推 `ui.background_set`；Hub 渲染 BackgroundLayer + 暗色 scrim |
| 立绘太小、全身显示 | 容器固定 260×380 + `object-fit: contain` | 靠右、容器宽度随视口自适应（约 522~779px），`overflow:hidden` 裁掉大腿以下，半身显示 |

### 剧本 / DSL 类
| 坑 | 现象 | 解决 |
|---|---|---|
| `set_stat` 当增量用 | `data.set_stat("player","money",-30)` 把钱**设成** -30；`set_stat("reimu","relation",5)` 把好感从 20+ 覆写成 5 | 新增 `data.modify_stat(target, stat, delta)`（与 modify_relation 对称），修全部 4 处误用；DSL.txt 明确标注两者语义差异 |
| Python list 传给 Lua 是 userdata | `#ids` 报 "attempt to get length of a POBJECT value"，下标还是 0-based | 新 DSL 一律用 `runtime.table_from()` 返回真 Lua table；`data.list_characters()` 即此模式 |
| 剧本无法声明事件优先级 | 早晨问候与随机事件同挂 `on_day_begin`，执行顺序只能靠文件名 | 剧本返回表支持 `priority = "high"`，loader 映射到 EventPriority |
| 测试里重复 `loader.load_all()` | 每个剧本注册两次 → 早晨问候连弹两个选项 | env fixture 的 `init_engine` 已注册全部剧本，测试内不得重复 load；同时给 morning_call 加当天门控（`daily.last_morning_day`） |

### 剧本 / Hub 类
| 坑 | 现象 | 解决 |
|---|---|---|
| 好感度与关系阶段混在一起 | 好感满了就自动"恋爱"，剧情推进不受控 | 阶段独立为 `CharacterState.stage`，只由 `data.set_stage`（突破事件）改写；好感度可继续累积，阶段不变 |

| 坑 | 现象 | 解决 |
|---|---|---|
| `_send_hub` 在 `game.start` 时立即推 | Hub 角色列表为空 —— `reset_game` 还在 executor 里异步跑，角色尚未载入 | 改由序章播完的 `add_done_callback`（`event.done`）统一推送；前端 `enterHub()` 也会主动 `game.hub` 拉取 |
| 事件与对话混在一个剧本 | 早晨问候做成"每天必弹 + 强制选项"，玩家没有主动权 | 拆两类：自动事件（`on_day_begin`）vs 玩家主动对话（Hub 按钮 → `dialogue:<char>`） |
| 多角色早晨事件重复打扰 | 每个角色都注册 `on_day_begin`，一天被叫醒多次 | 共用当天占坑旗标 `daily.morning_done = day`，第一个成功触发的角色占位，其余跳过 |

| 好感度 2~3 天刷满 | 礼物无每日限制 + 上限 100 + 阈值贴太近；蘑菇→卖钱→团子→送礼是一条 40 钱/点的兑换管道 | 去掉上下限、阈值改 350 一段、送礼每日预算 75（ADR-0011） |
| `favorite_items` 从未加载 | `CharacterTemplate` 少一个字段 → 「喜欢的礼物好感 ×1.5」是死代码，喜好从来没生效 | 补字段并在 `_parse` 读取；加 `TestGiftBudget` 回归 |
| 好感度下限钳制的自检 | 去掉 clamp 后 `dsl_selftest.lua` 的「下限钳制到 -100」断言失效 | 自检改为「无上下限」语义 |

| 同寝次日被别的角色抢了叫醒 | 早晨叫醒是「谁先触发谁占坑」（`daily.morning_done`），同寝次日却要 100% 由该角色叫 | 引擎提前写 `daily.wake_target` / `daily.wake_day`，剧本读到就跳过概率与占坑逻辑（ADR-0013） |
| 同行者气泡把正文顶下去 | 气泡用绝对定位但没限高，长句会压住对话区两行以上 | 单句 ≤30 字（文本规范）+ 气泡限两行、右侧留白；`companion.yaml` 注释写明硬规则 |

### 音频类

| 坑 | 现象 | 解决 |
|---|---|---|
| 加了 BGM 文件却没有声音 | 浏览器无播放图标、控制台无报错 | 根因是**完全没有触发点**：没有任何剧本或引擎推送 `audio.music_play`。改为地点驱动（`scenes.yaml` 的 `music`/`default_music`），在新游戏/移动/回家/读档时推 |
| 改了后端行为却没生效 | 音乐还是不播，但代码看着没问题 | Python 进程不热重载，旧 `dev.sh` 仍在跑老逻辑；改 `ws_gateway.py`/`scenes.py` 后必须重启 |
| 生成曲峰值 -20 dBFS、尾部淡出 | 进游戏几乎听不见，循环点有静音空档 | `tools/bgm.py analyze/prepare`：归一化到 -3 dBFS + 尾部 0.5s 交叉淡化做无缝循环 |
| 自动播放策略 | 首次 `play()` 被浏览器拦下，静默失败 | `audio.ts` 捕获 `NotAllowedError`，挂到下一次点击/按键重试 |
| 生成曲只给了个网页下载按钮 | 没法在流水线里自动取文件 | 会话 JSON 里有 `sandbox:/mnt/data/xxx.wav`；`/backend-api/conversation/{cid}/interpreter/download` 换签名地址，带 cookie `curl` 取。已工具化：`tools/gpt_fetch.py get --files` / `place audio`；实测重取 + `prepare` 与 `shrine_day.wav` sha256 一致（见 `音频规范.md` §5） |

### 文本层类

| 坑 | 现象 | 解决 |
|---|---|---|
| 篇幅三个数字 | 创作包写 10~20 条、文本规范写 12~18 行、实际主线 25~27 行，写手无所适从 | 按事件类型分档：话题 2~9 / 日常 6~14 / 主线 20~28 + 2 选项点，分支事件按分支计（ADR-0010） |
| `gray` 语义漂移 | 「结算色」被拿去写情绪旁白（`coffee_shop.lua`「你假装没看见」、`marisa_mushroom.lua`「似乎有点失落」） | `gray` 收窄为结算专用；情绪/旁白改 `white` |
| 两套编码，规范只写一套 | 剧本内联 `ui.text("灵梦：…")`，话题库用 `{"R"/"N"/"H"}` 表；90 话题（354 行）落在规范之外 | 规范按**语义**定义行类型，再给两种合法编码；话题表 `R` 行不重复写名字前缀 |
| 结算位置写不出来 | 「事件末尾一处」在话题库外壳（三选项收益各异）不成立 | 改成「跟随收益分支，同一分支一次」；主线突破改用盖章行代替结算 |
| 魔理沙颜色两处不一致 | `dialogue.lua` 用 `pink`（灵梦色）、`marisa_mushroom.lua` 用 `yellow`（盖章色） | 固定角色色表：灵梦 `pink` / 魔理沙 `orange`，功能色不许当角色色 |
| 指令数四处不一致 | README 53 / requirements 53 / CONTEXT 37 / progress 41 / 代码与 DSL.txt 55 | 全项目统一 55（`api_bridge.py` docstring 一并修） |
| 规范靠人审必漏 | 文本规范 §7 清单存在，但存量里已积了空行、超档篇幅、gray 误用 | 新增 `tools/check_text.py` + 一条 pytest，机械可判定的全部交给脚本 |

### 配置 / 契约类

| 坑 | 现象 | 解决 |
|---|---|---|
| `game_settings.yaml` 是死配置 | 写着 `max_relation: 100` / `actions_per_day: 3` / `start_location: hakurei_shrine` / `auto_save_interval: 300`，全都没有代码读取；改它不生效，读它的人却以为规则如此 | 新增 `engine/settings.py` 只接 `game.start_*`（默认值等于旧硬编码），其余字段改成注释说明；新增 ADR-0012「配置事实来源」：加字段必须三件套（读取代码 + 测试 + 文档） |
| 事件名声明了但没有触发点 | `EventBus` 预注册 `on_time_change` / `on_location_change`，DSL 也写着，实际 `world.set_time/set_location` 一个都不发 | 两个 API 在值变化时 emit（payload `{old,new}`）；**系统动作（移动/回家/睡觉/下一天）故意不发** —— 它们跑在主循环，同步跑 Lua 监听者会死锁（登记为待办 T4） |
| `event.after_days` 静默假成功 | 只写进 `temp` 就返回，写手以为三天后会自动触发；`temp` 还不入存档 | 调用时打 WARNING（已登记、不触发、不入存档），DSL/selftest/tools 文档同步写明未实现 |
| DSL 与实现漂移（先写文档后加功能留下的） | 场景表文档写成单层 `adjacent`（真实是 region→scene 两级）；`require_time`/`require_day_min` 已实现却没写进 DSL；`set_relation` 还写着 -100~100 | 2026-11-14 按代码重写 DSL 对应章节，并把「改引擎行为 = 改 DSL」写进审计文档的协作约定 |

### 文档 / 流程类
| 坑 | 现象 | 解决 |
|---|---|---|
| "37 指令"是笔误 | 实测 40（后加 minigame.start 变 41，再追加道具/场景指令后**现为 55**） | 文档全量修正（README/requirements/CONTEXT/architecture/api_bridge 统一为 55），DSL.txt 一直是权威 |
| 多剧本干扰测试 | minigame_demo 无条件触发，卡住 coffee 测试的脚本线程 | 测试里显式设置 flag 阻止干扰剧本 |
| 自检剧本放进 `Data/scenarios` | 后端测试从 14s 变成超时（>2 分钟不结束） | 自检剧本含阻塞 `ask_choice`，且测试直接用真实剧本目录；改放 `tools/scenarios/`，用独立 `scripts_dir` 驱动 |
| e2e 脚本端口漂移 | 测试用 8799，dev.sh 用 8765 | 统一 8765（dev.sh 默认端口） |
| PowerShell heredoc 转义 | `cat <<'EOF'` 传参被 PowerShell 吃掉 | write_file（Windows 侧）+ cp 同步 WSL |
| 本地 ComfyUI 出图质量不足 | RTX 3050 Ti 4GB 只能稳定出 624×912 / 768×432；人物一致性靠 seed 漂移，CG 构图崩 | 改用 ChatGPT Plus + 角色设定图参考；提示词包 `docs/美术提示词.md`；本地脚本归档（ADR-0007） |
| 历史上生成过的图取不回来 | 旧会话里图片显示「This image was deleted」，`/backend-api/files/{id}/download` 回 `403 user_mismatch` | 生成图属于**生成它的那个账号**，站点「换号」后即失效 → 生成后当轮就下载归档（`tools/gpt_fetch.py get`，通道见 `美术素材待办.md`）；已归档的 17 张在 git 里，不受影响 |

## 四、Git 留档版本

| 版本 | 说明 |
|---|---|
| **`pre-web-refactor`**（tag） | ⭐ **完整 v1 源码快照**（PySide6 桌面版，含全部代码/测试），重构后随时可回退查阅 |
| `b4db242` | 迁移 WSL 前完整快照（含未提交改动） |
| `ca2d29b` | 移除 PySide6 源码，转向前后端分离 |
| `bdb34ce` | 架构 v2 定稿 + backend/frontend 骨架 |
| `3a828d8` | **Phase 1**：后端引擎（沙箱/41 API/调度器/事件/状态/加载）+ WS 网关，88 测试 |
| `9c62de2` | **Phase 2**：Vue3+TS 最小前端 + day_advance 协议，89 测试 |
| `3ed2335` | **Phase 3**：存档系统 + 状态栏 + 存档界面 + 模式栈，102 测试 |
| `25acf53` | **Phase 4**：逐字打印/设置面板/音频 + 小游戏 Canvas 原型 |
| `f7094e9` | 小游戏模块化（注册表 + DSL minigame.start 阻塞触发）+ UI 模式栈修复 |
| `efe6e1e` → `f20dd05` | 交互打磨系列（共 12 提交）：小游戏协议 41 指令回写 / 逐字打印 deep watch 修复 / 段落点击推进(▼) / textIdle 门控 / autoAdvance 连续播放 / game.abort 释放线程 / 存档删除 / 立绘路径对齐 / stop.sh |

查看 v1 源码示例：
```bash
git show pre-web-refactor:Core/engine/script_runner.py
git show pre-web-refactor:tests/test_event_bus.py
```

## 五、当前已知未完成 / 待办

- **内容**：19 个 Lua 剧本（灵梦线完整 4 段 + 5 篇约会 + 90 话题，魔理沙仅基础互动）；**好感经济已重做**（无上下限 / 阶段 350 一段 / 送礼每日 75，ADR-0011）、图片素材 16/16 已重制、音频仅 1 首（神社/全图默认，其余待补）；1→2 与 2→3 档已由约会场景覆盖一部分，仍缺日常小事件
- **存档断线恢复**：记录意图未实现（体验优化，`docs/requirements.md` §5.6）
- **对话中途存档**：当前禁止（Lua 栈无法序列化），只能在事件边界存；已实现对话快照（`dialogue` 段）让读档还原画面，见 `docs/architecture.md` §4.6
- ~~日常事件在真实游玩中无法触发~~：已补工具条「下一天」按钮（`game.day_advance`），
  并新增每日早晨问候剧本；door 见 `docs/architecture.md`
- **前端自动化测试**：store 层 27 项（`cd frontend && npm test`）；组件/E2E 仍以 `e2e-check.mjs` 手工联调为主
- **小游戏**：仅 1 个原型；肉鸽（杀戮尖塔式）未开始
- **P4 未做**：Overlay Host 已支持小游戏，但还没有非小游戏模块 + 独立最小 Mod 复用同一份契约
- **设置面板**：音频音量已接（WebAudio），但无真实素材验证
- **性能预留**：小游戏 Canvas 独立层已验证（ADR-0005），大规模场景未压测

## 六、下一步建议

> 协作规则见 `docs/planning/开发流程.md`，当前任务与 owner 见 `docs/planning/任务板.md`。

> 详细的下一步方向（A 文本填充 / B 可玩性闭环 / C 工程质量 + 待拍板事项）见
> `docs/planning/2026-11-12-下一步开发方向.md`；引擎侧待办池见
> `docs/planning/2026-11-14-引擎一致性审计.md` 第三节（T1 after_days / T2 断线恢复 /
> T3 属性默认值合并 / T4 系统动作事件 / T5 check_text 校验 Hub 字段）。

1. **文本填充（当前主线）**：先回修存量（已完成）→ 再按好感档位逐档写新事件，**每档 2 个**：
   - 1→2（好感 10~29）：一起喝茶、赛钱箱、扫落叶前传
   - 2→3（30~59）：灵梦的过去、神社的冷清、第一次被依赖
   - 3→4（60~79）：庙会/雨夜、确认关系后的不安
   - 4 之后（soulmate）：伴侣日常、季节事件
   每篇：读 `文本规范.md` + `灵梦线剧本创作包.md` → 3 个提案 → 一篇完整 Lua → `tools/check_text.py`
2. **魔理沙线扩写**：本轮只做合规回修，扩写前需先补一份魔理沙创作包（阶段线/条件/Hub 按钮）
3. **音频素材**：`resources/audio/` 全空，需按场景/事件配乐清单补齐
4. **P4 架构验证**：注册一个非小游戏 Overlay 模块 + 独立最小 Mod，复用 `input/complete/cancel` 契约
5. **打磨**：文字特效（震动/渐变）、音频素材接入验证、断线恢复评估
