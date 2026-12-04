# tools/ — 开发工具

不属于游戏内容的开发辅助脚本。

## 工程门禁与工作流工具（推荐首选）

```bash
python tools/resume.py                                    # 新对话冷恢复（只读状态与建议下一步）
python tools/resume.py --task TASK-xxx                    # 查看单个工单的接力摘要
python tools/verify.py --profile all                      # 一键全量工程门禁
python tools/verify.py --profile engine --emit-evidence TASK-xxx  # 跑门禁并产出验收证据
python tools/check_data.py                                # YAML 严格重复键 / 跨表引用 / Hub / ADR-0011/0012
python tools/check_workflow.py --check-board              # 工单协议校验 + board.md 同步校验
python tools/check_workflow.py --render-board             # 从 docs/workflow/tasks/*.yaml 重新生成 board.md
```

> **美术出图已改用 ChatGPT Plus**（2026-11），提示词见 `docs/美术提示词.md`。
> `comfyui_generate.py` / `process_assets.py` 是本地 ComfyUI 时期的遗留脚本，保留备查、不再作为主流程。
> 当前立绘后处理用 `process_sprite.py`（见下）。

> **⚠ 铁律：生成出来的资源属于「生成它的那个号」。**
> 站点「换号」或额度到期后，图会显示「This image was deleted」，接口回 `403 user_mismatch` ——
> 到时候再回来捞，一张都捞不到（2026-11-14 实测：旧会话里的原图全失效）。
> 所以每轮生成完就三件事：**筛选 → 立刻下载 → 按规格落位**，别攒。
> 只有归档进 `resources/` 的才在 git 里，那才是安全的。

## 取生成物：`gpt_fetch.py`

ChatGPT 网页版生成完的图 / wav，不用手点「下载」——直接从会话里按 id 抓：

```bash
.venv/bin/python tools/gpt_fetch.py list                       # 最近会话 id / 标题
.venv/bin/python tools/gpt_fetch.py assets last                # 这个会话里有什么：图（尺寸/大小）+ sandbox wav
.venv/bin/python tools/gpt_fetch.py get last --images          # 下载全部图 → incoming/gpt-raw/<cid>/
.venv/bin/python tools/gpt_fetch.py get <cid> --files          # 下载全部 wav
.venv/bin/python tools/gpt_fetch.py get last --image file_xxx  # 只要某一张
```

下载完直接交给后处理（内部调用 `process_scene.py` / `process_sprite.py` / `bgm.py`，规格不符会被拒）：

```bash
.venv/bin/python tools/gpt_fetch.py place image --src incoming/gpt-raw/x/a.png \
    --kind background --name shrine                # → resources/images/backgrounds/shrine.png
.venv/bin/python tools/gpt_fetch.py place image --src .../a.png \
    --kind character --char reimu --expr normal    # → resources/images/characters/reimu/normal.png
.venv/bin/python tools/gpt_fetch.py place audio --src .../x.wav --id shrine_day
#   → resources/audio/music/shrine_day.wav（prepare 归一化 + 无缝循环，随后自动 analyze 复检）
```

- cookie 自动从 `~/.dsh/browser-profile/Default/Cookies` 解（headless 下 v10 = AES-128-CBC +
  PBKDF2('peanuts')，明文前 32 字节是 host 摘要）；也可 `--profile` / `--cookie-file` 指定。
- 零第三方依赖：HTTP 用 urllib，解密用系统 openssl（装了 cryptography 则优先用它）。
- 实测（2026-11-14）：`get` 重取 72s 森林神社 BGM → `place audio` 产出与仓库里
  `resources/audio/music/shrine_day.wav` **sha256 完全一致**；图片 1536×1024 → 1920×1080 与手工流程一致。
- `--dry-run` 先看要执行什么；`--json` 给脚本用；单测在 `backend/tests/test_gpt_fetch.py`。

## 立绘去背 / 规范化

`process_sprite.py` 把 ChatGPT 产出的立绘处理成引擎规格：

- **RGB / 全不透明**（常见白底或“棋盘格透明”被烘焙进图）→ rembg `isnet-anime` 去背
- **已有 alpha** → 跳过 rembg，只清低 alpha 噪点
- 统一缩放到 `1200×1800` RGBA，输出到 `resources/images/characters/{char}/{expr}.png`
- 比例不是 2:3 会直接拒绝，避免拉伸

```bash
.venv/bin/python tools/process_sprite.py \
  --char reimu --expr serious \
  --src incoming/art/characters/reimu/serious.png --force
```

头像用同一脚本，指定输出目录、尺寸和安全区：

```bash
.venv/bin/python tools/process_sprite.py \
  --char marisa --expr normal \
  --src incoming/art/avatars/marisa/normal.png \
  --out resources/images/avatars/marisa --size 512x512 --padding 8 --force
```

首次运行会把 `isnet-anime` 模型（约 176MB）下载到 `.rembg-models/`（已 gitignore）。
验收与归档走 `docs/美术素材待办.md`。

## 背景 / CG 规范化

`process_scene.py` 把背景和 CG 裁成 16:9 并缩放到 1920×1080，**不做去背**：

```bash
# 背景
.venv/bin/python tools/process_scene.py \
  --kind background --name shrine \
  --src incoming/art/backgrounds/shrine.png --force

# CG（--check-only 只检查分辨率/比例，不写文件）
.venv/bin/python tools/process_scene.py \
  --kind cg --name reimu_01_afternoon \
  --src incoming/art/cg/reimu_01_afternoon.png --check-only
```

输出到 `resources/images/backgrounds/{name}.png` / `resources/images/cg/{name}.png`。
裁剪保留上半部（下缘会被文本框遮住），统一不透明 PNG。

## DSL 全指令自检

把覆盖全部 DSL 指令的剧本跑一遍，逐条断言返回值，输出 `[OK]/[NG]` 报告。**两种触发方式，跑的是同一个剧本、同一条事件**：

### 方式一：游戏内按钮（推荐）

Hub 系统栏 → **「自检」** 按钮。

前端先切到叙事界面，再发 `game.emit_event{event:"custom:run_selftest"}` → 后端 `bus.emit(...)` → 剧本响应。
（自检剧本会先弹选项，Hub 不渲染 ChoiceMenu，所以必须先切界面。）

对话进行中点击会提示「请先完成当前对话」（与存读档同一套 `canPersist` 判定），因为自检会连续输出大段文本，中途插入会打乱节奏。

点击后剧本先弹一个前置选择（灵梦问「怎么了，有事吗？」），选「帮我检查一下修行成果」才进入检查，选别的直接退出 —— 所以是在正常对话里主动进入，不是强行插入。

### 方式二：命令行（不需要浏览器）

```bash
.venv/bin/python tools/run_dsl_selftest.py
```

退出码 `0` = 全部通过；非 0 = 有失败项（明细直接打印）。用内存 output 驱动，不启动 WS/浏览器，适合改完 DSL 后快速回归。

## 剧本在哪、为什么这么挂

剧本：`Data/scenarios/system/dsl_selftest.lua`，监听 **`custom:run_selftest`**。

**不挂 `on_game_start`** —— 对话应由玩家主动触发，而不是开局强行插入。挂在自定义事件上后：

- 正常游玩完全不受影响（没人 emit 这个事件）
- 后端测试不受影响（测试只 emit 系统事件，不碰 `custom:run_selftest`）
- 想跑就跑，可重复触发（剧本自己会把改动的状态恢复原值）

> 上一版曾挂 `on_game_start`、放 `Data/scenarios/`，结果开局强制刷一屏检查输出，且让后端测试
> 从 14s 变成超时。改成自定义事件后两个问题都消失。

## 覆盖范围

52 条指令（= 55 − `minigame.start` − `ui.cg` / `ui.cg_off`；这三条要前端配合，自检覆盖不了）：

| 组 | 数量 | 指令 |
|---|---|---|
| `ui.*` | 13 | text / clear / show_image / hide_image / play_sound / stop_sound / play_music / stop_music / set_background / show_character / hide_character / ask_choice / ask_input |
| `data.*` | 15 | get_chara / **list_characters** / get_stat / set_stat / **modify_stat** / get_relation / set_relation / modify_relation / get_flag / set_flag / has_flag / get_inventory / add_item / remove_item / get_item_count |
| `world.*` | 6 | get_day / set_day / get_time / set_time / get_location / set_location |
| `event.*` | 3 | emit / listen / after_days |
| `util.*` | 5 | random / random_range / log / debug / sleep |

断言覆盖正常路径 + 边界：属性钳制（hp/mp/stamina 钳到 0~max）、好感度**无上下限**（ADR-0011）、`core` 命名空间拒写、`modify_stat` 增量语义、`list_characters` 返回真 Lua table（`#`/`ipairs`）、
`char:` 命名空间隔离、不存在角色/物品的返回约定、`random_range` 反序自动交换、`get_stat`
未知键走默认值等。

## 新增 DSL 指令时

1. 在 `Data/scenarios/system/dsl_selftest.lua` 对应段落加 `call(...)`（无返回值）或 `check(...)`（有返回值）
2. 跑 `run_dsl_selftest.py` 确认全绿
3. 同步更新 `DSL.txt` 与 `docs/progress.md`

## 已知偏差（剧本会打印，不判失败）

- `event.after_days` **尚未实现**：只把回调登记进 `temp`（不入存档），调用时引擎打 WARNING；
  「几天后再说」请用 `data.set_flag` 记日期 + Hub `require_day_min` / 剧本内天数比较
- 系统动作（Hub 移动 / 回家 / 睡觉 / 下一天）**不** emit `on_location_change` / `on_time_change`
  —— 它们跑在 asyncio 主循环，同步跑 Lua 监听者会死锁；只有剧本调 `world.set_time` /
  `world.set_location` 才发（payload `{old,new}`）。原因与待办见
  `docs/planning/2026-11-14-引擎一致性审计.md` 第二节 / T4
