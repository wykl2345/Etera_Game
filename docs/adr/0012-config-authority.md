# ADR-0012: 配置与代码的事实来源边界

> 2026-11-14。适用范围：`Data/config/`、`Data/characters/`、`Data/items/`、`Data/shops/` 下的全部 YAML。

## 背景

`Data/config/game_settings.yaml` 从重构以来**没有任何代码读取**，但它写着与实现相反的规则：

| 文件里的值 | 实际情况 |
|---|---|
| `character.max_relation: 100` / `min_relation: -100` | ADR-0011 已经**去掉好感上下限**，阶段按 350 一段推进 |
| `time.actions_per_day: 3` | 一天四个时段（morning→night），角色行动各消耗一个时段；「下一天」只从 Hub/睡觉走 |
| `game.start_location: hakurei_shrine` | `GameContext.reset()` 硬编码 `home`，配置不生效 |
| `engine_version: "1.2.0"` | DSL.txt 头部写 2.2.0、存档版本 2.1.0 —— 三个数字互不相干却都叫「版本」 |
| `save.auto_save_interval: 300` | 自动存档**没有实现** |

同一时期还有一类问题：`backend/tests/` 里有 12 处 `init_engine` 直接依赖默认路径，
`docs/progress.md` 记录「C1 日志噪音未修」而代码里 `_drain_future` 早已修好。
多个对话并行开发时，**"看起来是规则的死配置/死文档"比 bug 更贵**——没人知道该信哪一份。

## 决策

1. **每份 YAML 的归属写清楚，没加载器的字段不许留。**
   - 有加载器的（引擎事实来源）：`characters/*.yaml`（`CharacterModel`）、
     `config/scenes.yaml`（`SceneRegistry`）、`items/items.yaml` + `shops/shops.yaml`（`Catalog`）。
   - `config/game_settings.yaml`：只接 `game.start_day` / `game.start_time_of_day` /
     `game.start_location`（`engine/settings.py`）。其余内容改为注释说明，**不再摆着能配的键**。
2. **新增配置字段必须三件套齐**：读取代码 + 回归测试 + 文档登记（本 ADR 或对应规范）。
   缺一样就不要写进 YAML —— 写了不生效比没写更误导。
3. **数值规则留在代码常量 + ADR，不在 YAML 里复制一套。**
   好感阈值 `ws_gateway._RELATION_STAGES`、礼物预算 `GIFT_DAILY_CAP`、
   时段顺序 `TIME_ORDER` 都是唯一事实来源；前端 `CharacterDetail.vue` 的 `STAGES`
   必须与前者一致（已有测试要求）。
4. **接入后行为必须与接入前等价**：`start_day=1` / `morning` / `home` 就是旧硬编码，
   所以这次是把常量搬进数据文件，不是改玩法（回归测试 `TestStartStateAppliedToEngine`）。

## Consequences

- 改 `Data/config/game_settings.yaml` 只会影响**新游戏初始状态**（`game.start` 时应用），
  不会影响阈值、行动成本、天气/季节等（这些要么在代码里，要么还没实现）。
- 想加「开局季节」「每日行动次数上限」这类真配置：先写 `engine/settings.py` 的读取与校验
  + `backend/tests/test_settings.py`，再回来改 YAML 与本 ADR。
- 配置写错不拦启动：非法值回退默认并打 WARNING（`GameSettings.load`），
  未知地点额外告警（`bootstrap.init_engine`），避免玩家落在「未知地点」的空白 Hub。
