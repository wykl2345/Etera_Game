# ADR-0013: 同行者、约会入口与早晨叫醒

> 2026-11-14。适用范围：`world.companion`（同行者）、Hub 的「同行者」横条与气泡、
> 约会入口（主角行动栏）、早晨叫醒与同寝。

## 背景

约会 5 篇（`date_*`）交付后，Hub 仍然是「选角色 → 点该角色卡下的按钮」。玩家想要的是：

1. 好感到位后能**把角色带在身边**（一起走、有反应），而不是每次都在原地约；
2. 约会在**特殊地点**才出现，并且在主角行动栏里**跳出来**让人看见，而不是埋在角色卡里；
3. 关系推进到恋爱档后，早晨叫醒应该与「同寝」挂钩（现在早晨叫醒是纯概率，与关系无关）。

同时暴露出两个引擎侧问题：

- 剧本里 `world.set_location` 内部换地点时，**BGM 不跟着换**（约会从神社走到森林，还在放神社的曲子）；
- 剧本 `hub` 里没有任何字段能表达「这是约会、从哪个地点发起」，前端也就没法把它挪到主角栏。

## 决策

### 1. 同行者状态放 `world.companion`（随存档保存）

- `GameContext.get_companion()/set_companion()`；`world.companion` 为空串表示独自行动。
- 老存档没有该字段 → `deserialize` 显式归零（否则会把读档前的同行者"带进"新读的档）。
- **跟随规则**：移动 / 回家 / 读档 / 剧本 `world.set_location` 后，同行者的 `location` 同步为玩家位置
  （`bootstrap.sync_companion_location`）—— 不跟随的话她会瞬间从所有同场景列表里消失。
- **解除**：普通睡觉会让同行者回自己的 `base_location`（`release_companion`）；
  同寝则留下过夜。

### 2. 邀请门槛 = 友人档（350），数值只在代码

`engine/companion.py`：

| 常量 | 值 | 用途 |
|---|---|---|
| `COMPANION_MIN_RELATION` | 350（友人档） | 邀请同行的门槛；也是「偶尔来叫醒」的门槛 |
| `SLEEP_TOGETHER_MIN_RELATION` | 1050（恋爱档） | 「与她同寝」的门槛 |

Lua 侧读不到 Python 常量，所以两个 `morning.lua` 里出现字面值 350；
`backend/tests/test_companion.py::TestInvite::test_thresholds_match_scripts` 会盯着两边是否一致。

### 3. 打招呼：气泡 + 台词归属

- 点 Hub「同行者」横条的头像 → 后端 `game.greet` 随机回一句 → 前端**气泡**（不进入叙事界面、不占时段）。
- 台词优先级：**剧本 `companion = { char, greetings }` > `Data/config/companion.yaml` 占位库**。
  占位句不是正式文案，文本线接管后写进剧本、删掉配置条目即可。
- 无台词时不弹空气泡，给一条 toast。

### 4. 气泡防文字层叠（前端 `CompanionBar.vue`）

同行者横条夹在「角色卡」和「行动栏」之间，气泡随便放就会盖住正文：

| 手段 | 说明 |
|---|---|
| 独立层 | `position: fixed`（**不** Teleport），脱离 Hub 文档流、不推挤布局 |
| 位置优先级 | ① 头像右侧（横排右边本来就是空白，不会盖住卡/行动栏）→ ② 左侧 → ③ 窄屏才上下翻 |
| 钳位 | 四边 12px 安全边距，按视口实时钳 |
| 单例 | 同时只有一个气泡（store 单例 + seq），新消息覆盖旧的 |
| 尺寸兜底 | `max-width` ≤ 320px，正文 `line-clamp: 2`，尾巴朝向用 class（tail-right/left/up/down） |
| 不挡点击 | 气泡 `pointer-events: none`，并自动 4.2s 消失 |
| 跟随视口 | 滚动/缩放时按头像重新测量；打开任意面板/覆盖层、切界面立即清除 |
| 卸载安全 | 模板里**不许写 `companion!.xxx`**：卸载时函数式 `:ref` 回调也会求值，`companion` 已为 null 会抛错并打断 Vue 的 patch，整块 DOM 残留（`frontend/src/stores/game.test.ts` 有源码守卫） |

### 5. 约会入口：剧本声明 `date_scene`，主角行动栏高亮（**必须同行**）

- `hub.date_scene = "<scene id>"`：**约会发生的场景**（= 发起地点）。玩家必须先邀请她同行、
  带她走到这个场景，主角栏才会出现这条约会。
- Hub 数据新增 `dates`（= `buttons` 里 `date_scene` 等于当前地点、**且同行者就是该角色**的那些，
  结构同 `HubButton` + `scene`）；前端把这类按钮从「角色行动」里摘掉，统一渲染为主角行动栏的
  `.date-btn.ready`（accent 描边 + 呼吸动画）。
- 判定语义：**只是"她在场"不算**，必须同行 —— 约会是同行之后的动作。
- 条件、文案、体力消耗、每日次数仍然只写在剧本 `hub` 里 —— 配置/前端不复制第二份。

现有 5 篇的 `date_scene` 与开篇口径（2026-11-14 返修后）：

| 剧本 | `date_scene` | 开篇 |
|---|---|---|
| `date_market` 带她赶庙会 | `market` | 已到庙会街口，她嘴硬跟着走 |
| `date_forest` 陪她去采菌子 | `magic_forest` | 森林边缘，她把布袋塞给你 |
| `date_rain` 雨天去看她 | `hakurei_shrine` | 上山躲雨（原样） |
| `date_home` 请她到家坐坐 | `home` | 她一路把布包送到你家门口 |
| `date_stars` 陪她夜巡后山 | `hakurei_shrine` | 夜里从神社出发（后山无独立场景） |

剧本内仍保留一次 `world.set_location(目的地)`：同地点时无副作用（值未变不发事件、
不推 BGM），从别处被触发（自检 / 直接 `event.emit`）时也能落在正确的场景。

### 6. 同寝 → 次日 100% 叫醒；随机叫醒需要友人档

- Hub 主角栏出现「与她同寝」（同行者 + 能睡觉 + 恋爱档）→ `game.sleep{together:true}`。
- 睡觉时引擎写 `daily.wake_target = 角色`、`daily.wake_day = 明天`（`_mark_wake_target`），
  剧本读这两个 flag：命中就跳过概率与好感门槛，**且只由该角色叫醒**
  （否则注册顺序在前的角色会抢走这次叫醒——这是个真踩到的 bug，见审计文档）。
- 没有同寝票时：早晨叫醒改为「好感 ≥ 350 才来」，仍然每天最多一次（`daily.morning_done`）。

### 7. 剧本移动地点时补推 BGM

`world.set_location` 值变化后，`location_hook` 做两件事：同行者跟随 + `scenes.push_scene_music`
（与 `game.move` / `game.home` 共用同一实现）。**背景仍由剧本自己 `set_background`**，
引擎不替剧本换画面（沿用审计文档 §二 的结论）。

## Consequences

- 存档多了一个 `world.companion`；老档读入自动归零，不需要版本迁移。
- 约会按钮的位置变了（角色卡 → 主角栏）：剧本文件只需加一行 `date_scene`；
  2026-11-14 返修后已按「目的地开篇」口径分别指向 `market` / `magic_forest` / `home` / `hakurei_shrine`（见 §5 表格）。
- 早晨叫醒与关系的绑定变了：好感 < 350 的早期日子不会再被叫醒，
  这也意味着**开局前几天的日常感变弱** —— 若需要补偿，走「序章/固定事件」而不是再放宽门槛。
- 同寝次日只复用现有叫醒分支（另加两行开场），「同床醒来的正式文案」留给文本线。
- 引擎侧新增待办：多同行者、同行者参与剧本判定（如 `hub.require_companion`）尚未做。

## 相关

- 协议与数据形状：`docs/architecture.md` §4.6.2
- 踩坑与待办：`docs/planning/2026-11-14-引擎一致性审计.md`
- 回归：`backend/tests/test_companion.py`（29 项）、`frontend/src/stores/game.test.ts`（同行者 9 项）
