"""WebSocket 网关 —— 前后端桥梁（ADR-0001 / 协议见 docs/architecture.md §四）。

- 单连接单会话（无断线恢复，断线即结束本局）
- 引擎 → 前端：scheduler.output 经 asyncio.Queue 串行推送（脚本线程安全）
- 前端 → 引擎：game.start / choice.made / input.submit（requestId 匹配）
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Optional

from engine.api_bridge import STAT_LABELS
from engine.bootstrap import init_engine, release_companion, sync_companion_location
from engine.companion import (
    COMPANION_MIN_RELATION,
    SLEEP_TOGETHER_MIN_RELATION,
    WAKE_DAY_KEY,
    WAKE_TARGET_KEY,
)
from engine.scenes import push_scene_music
from engine.script_runner import ScriptAbortedError, UIOutput

logger = logging.getLogger(__name__)


class WSOutput(UIOutput):
    """线程安全的 UI 输出通道：脚本线程 put 队列，asyncio 主循环串行发送。"""

    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._queue: Optional[asyncio.Queue] = None

    def attach(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
        self._loop = loop
        self._queue = queue

    def send(self, msg: Dict[str, Any]) -> None:
        loop, queue = self._loop, self._queue
        if loop is None or queue is None or loop.is_closed() or not loop.is_running():
            # 未挂载 / 循环已停机（测试替身、连接收尾）：直接丢弃。
            # 不能无脑 run_coroutine_threadsafe —— 循环不跑时那个 queue.put
            # 协程永远不会被 await，GC 时刷 RuntimeWarning: coroutine was never awaited。
            return
        asyncio.run_coroutine_threadsafe(queue.put(msg), loop)


class DialogueRecorder(UIOutput):
    """记录显示类消息，供存档写入对话快照。

    包装真实 output：所有消息照常转发，只旁路保存"画面类"消息
    （文本/背景/立绘/图片/清屏）。控制类消息（save.result 等）不记录。

    生命周期：每次触发事件前调用 begin() 清空 —— 因此快照内容 = 最近一个
    事件产生的完整对话，与"存档点在事件边界"的约束一致。
    """

    KEEP_TYPES = frozenset({
        "ui.text", "ui.clear",
        "ui.background_set",
        "ui.character_show", "ui.character_hide",
        "ui.image_show", "ui.image_hide",
    })

    def __init__(self, inner: UIOutput) -> None:
        self._inner = inner
        self._entries: list = []
        self._lock = threading.Lock()

    def send(self, msg: Dict[str, Any]) -> None:
        self._inner.send(msg)
        if msg.get("type") in self.KEEP_TYPES:
            with self._lock:
                self._entries.append(msg)

    def begin(self) -> None:
        """新事件开始：清空快照。"""
        with self._lock:
            self._entries.clear()

    def snapshot(self) -> list:
        with self._lock:
            return list(self._entries)


async def _sender(websocket: Any, queue: asyncio.Queue) -> None:
    """单一发送任务：串行取队列消息发送，避免并发 send。"""
    while True:
        msg = await queue.get()
        try:
            await websocket.send(json.dumps(msg, ensure_ascii=False))
        except Exception as exc:  # noqa: BLE001 - 连接关闭即结束
            logger.debug("发送失败（连接已关闭）: %s", exc)
            return


# 商店回收价 = 基准价 × 该比例
SELL_RATIO = 0.5

# 一天内的时段顺序（dawn 是剧本专用时刻，不参与日常推进）
TIME_ORDER = ["morning", "afternoon", "evening", "night"]


def _spend_time(bundle: Any) -> str:
    """执行一次 Hub 行动消耗一个时段，返回推进后的时段。

    已到 night 就不再推进（夜里可以继续行动，但时间停住），
    由「睡觉」推进到第二天。
    """
    cur = bundle.ctx.get_time_of_day().value
    idx = TIME_ORDER.index(cur) if cur in TIME_ORDER else 0
    if idx < len(TIME_ORDER) - 1:
        nxt = TIME_ORDER[idx + 1]
        bundle.ctx.set_time_of_day(nxt)
        bundle.api._push_status()
        return nxt
    return cur

# 关系阶段门槛（无上下限：好感度一直累积，阶段按阈值推进）
# 每段 350 点，配合每日约 50 点的中位收益 → 单角色约 4 周通关（28 天）。
_RELATION_STAGES = [
    (-10**9, -150, "敌视", "hostile"),
    (-149, -1, "疏远", "distant"),
    (0, 349, "中立", "neutral"),
    (350, 699, "友人", "friendly"),
    (700, 1049, "亲密", "close"),
    (1050, 1399, "恋爱", "love"),
    (1400, 10**9, "伴侣", "soulmate"),
]

# 每角色每天通过「礼物」能涨的好感上限（≈ 两件普通礼物）；剧情道具（category: key）
# 与不涨好感的道具不占预算。数字与 docs/adr/0011-relationship-economy.md 的节奏表配套。
GIFT_DAILY_CAP = 75


def _relation_stage(relation: int) -> Dict[str, str]:
    for lo, hi, label, key in _RELATION_STAGES:
        if lo <= relation <= hi:
            return {"label": label, "key": key}
    return {"label": "中立", "key": "neutral"}


def _characters_payload(bundle: Any) -> Dict[str, Any]:
    """角色一览 / 详情共用的数据（角色数量少，一次给全前端算排序）。

    关系阶段：剧本用 data.set_stage 显式设置过就以它为准（突破事件推进），
    否则回退到按好感度推算，兼容还没做突破事件的角色。
    """
    items = []
    for cid, ch in bundle.ctx.get_all_characters().items():
        auto_stage = _relation_stage(ch.relation)
        stage = ch.stage or auto_stage["key"]
        stage_label = next(
            (label for _lo, _hi, label, key in _RELATION_STAGES if key == stage),
            auto_stage["label"],
        )
        items.append({
            "char_id": cid,
            "name": ch.name,
            "title": ch.title,
            "tags": list(ch.tags),
            "relation": ch.relation,
            "relation_stage": {
                "key": stage,
                "label": stage_label,
                # 是否由突破事件显式设定（前端可据此显示"已突破"）
                "explicit": bool(ch.stage),
                "auto_label": auto_stage["label"],
            },
            "location": ch.location,
            "stats": ch.stats.to_dict(),
            "flags": ch.flags.to_dict(),
            "extra": dict(ch.extra),
            "extra_labels": dict(ch.extra_labels),
            "history": list(ch.history),
        })
    return {"characters": items}


def _action_used(bundle: Any, action_key: str) -> int:
    """当天某行动已用次数（键里带天数，跨天自动归零）。"""
    day = bundle.ctx.get_day()
    return int(bundle.ctx.get_global_flag("_action", f"{action_key}:{day}", 0))


def _mark_action_used(bundle: Any, action_key: str) -> None:
    day = bundle.ctx.get_day()
    key = f"{action_key}:{day}"
    cur = int(bundle.ctx.get_global_flag("_action", key, 0))
    bundle.ctx.set_global_flag("_action", key, cur + 1)


def _find_button(bundle: Any, event_name: str) -> Any:
    for btn in getattr(bundle, "hub_buttons", None) or []:
        if btn.event == event_name:
            return btn
    return None


def _button_state(bundle: Any, btn: Any, stamina: int) -> tuple:
    """按钮的「变灰」判定（可用性 + 原因）。条件类隐藏在外层处理。"""
    available, reason = True, None
    daily_limit = getattr(btn, "daily_limit", 0) or 0
    if daily_limit > 0:
        used = _action_used(bundle, btn.event)
        if used >= daily_limit:
            available, reason = False, f"今天已用 {used}/{daily_limit} 次"
    stamina_cost = getattr(btn, "stamina_cost", 0) or 0
    if available and stamina_cost > 0 and stamina < stamina_cost:
        available, reason = False, f"体力不足（需要 {stamina_cost}）"
    return available, reason


def _invite_blocked(bundle: Any, char_id: str) -> Optional[str]:
    """能否邀请该角色同行：None = 可以，否则返回原因（前端置灰文案）。"""
    if not char_id:
        return "没有指定角色"
    ctx = bundle.ctx
    if ctx.get_companion() == char_id:
        return "已经同行"
    ch = ctx.get_character(char_id)
    if ch is None:
        return "没有这个角色"
    if ch.location != ctx.get_location():
        return "她不在这里"
    if ctx.get_character_relation(char_id) < COMPANION_MIN_RELATION:
        return f"好感不足（{ctx.get_character_relation(char_id)}/{COMPANION_MIN_RELATION}）"
    return None


def _companion_payload(bundle: Any) -> Optional[Dict[str, Any]]:
    """同行者信息（Hub 的「同行者」横条用）；没有同行者返回 None。"""
    ctx = bundle.ctx
    companion_id = ctx.get_companion()
    if not companion_id:
        return None
    ch = ctx.get_character(companion_id)
    if ch is None:
        return None
    book = getattr(bundle, "companions", None)
    return {
        "char_id": companion_id,
        "name": ch.name,
        "relation": ch.relation,
        "location": ch.location,
        # 没有台词时前端不弹气泡（点击给提示），避免空白气泡
        "has_greetings": bool(book.has_lines(companion_id)) if book else False,
    }


def _mark_wake_target(bundle: Any, char_id: str) -> None:
    """同寝后给「第二天早晨」开一张强制叫醒票（ADR-0013）。

    剧本读 daily.wake_target / wake_day：命中就跳过概率判定与好感门槛。
    天数写死为"明天"，所以票过期自动失效，不需要清理逻辑。
    """
    bundle.ctx.set_global_flag("daily", WAKE_TARGET_KEY, char_id)
    bundle.ctx.set_global_flag("daily", WAKE_DAY_KEY, bundle.ctx.get_day() + 1)


def _sleep_together_state(bundle: Any) -> Dict[str, Any]:
    """「与她同寝」是否可用：需要同行者 + 能睡觉 + 恋爱档好感。"""
    ctx = bundle.ctx
    companion_id = ctx.get_companion()
    scenes = getattr(bundle, "scenes", None)
    if not companion_id:
        return {"ok": False, "char": None, "reason": "没有同行者"}
    current = ctx.get_location()
    if scenes is None or not scenes.can_sleep(current, ctx):
        return {"ok": False, "char": companion_id,
                "reason": f"{scenes.name_of(current) if scenes else '这里'}睡不着"}
    relation = ctx.get_character_relation(companion_id)
    if relation < SLEEP_TOGETHER_MIN_RELATION:
        return {"ok": False, "char": companion_id,
                "reason": f"好感不足（{relation}/{SLEEP_TOGETHER_MIN_RELATION}）"}
    ch = ctx.get_character(companion_id)
    return {"ok": True, "char": companion_id, "name": ch.name if ch else companion_id,
            "reason": None}


def _hub_payload(bundle: Any) -> Dict[str, Any]:
    """Hub 数据：当前场景 + 该场景下的角色 + 可用行动按钮 + 同行者 + 约会入口。

    过滤规则（与玩家约定一致）：
      - **条件不满足 → 隐藏**：好感门槛、前置 flag、hide_flag、角色不在本场景
      - **暂时不可用 → 变灰**：体力不足、当天次数用完

    除既有的 `buttons`（全部可见按钮，保持向后兼容）外，额外给：
      - `companion`：同行者（无则 null）
      - `dates`：本地点可发起的约会（= buttons 里 date_scene 等于当前地点的那些）
      - `sleep_together`：同寝可用性
      - `rules`：两项好感门槛（前端不硬编码数字）
    """
    scenes = getattr(bundle, "scenes", None)
    catalog = getattr(bundle, "catalog", None)
    scene_id = bundle.ctx.get_location()
    scene = scenes.get(scene_id) if scenes else None
    scene_info = {
        "id": scene_id,
        "name": scenes.name_of(scene_id) if scenes else (scene_id or "未知地点"),
        "region_name": scenes.region_name(scene.region) if scene else "",
        "desc": scene.desc if scene else "",
        "can_sleep": scenes.can_sleep(scene_id, bundle.ctx) if scenes else False,
        # 当前地点的背景 id；Hub 也渲染背景，移动时立即切换
        "background": scenes.background_of(scene_id) if scenes else "",
        "music": scenes.music_of(scene_id) if scenes else "",
        # 有商店的地点才有值，前端据此显示「购物」
        "shop": {"id": scene.shop, "name": catalog.shop(scene.shop).name}
        if (scene and scene.shop and catalog and catalog.shop(scene.shop)) else None,
        # 可达地点（带 same_region 标记，前端分「本区域内 / 前往其他区域」）
        "adjacent": scenes.reachable(scene_id) if scenes else [],
    }

    companion_id = bundle.ctx.get_companion()

    # 只显示与玩家同场景的角色
    chars = []
    for cid, ch in bundle.ctx.get_all_characters().items():
        if ch.location != scene_id:
            continue
        chars.append({
            "char_id": cid, "name": ch.name, "relation": ch.relation,
            "location": ch.location,
            "companion": cid == companion_id,
            # None = 可以邀请；字符串 = 为什么不能邀请（前端置灰提示）
            "invite_reason": None if cid == companion_id else _invite_blocked(bundle, cid),
        })

    stamina = bundle.ctx.get_player_stat("stamina", 0)
    items = []
    for btn in getattr(bundle, "hub_buttons", None) or []:
        # ── 隐藏类条件 ──
        hide_flag = getattr(btn, "hide_flag", None)
        if hide_flag:
            hns, _, hkey = str(hide_flag).partition(".")
            if bundle.ctx.get_global_flag(hns, hkey, False):
                continue
        if btn.require_flag:
            ns, _, key = str(btn.require_flag).partition(".")
            if not bundle.ctx.get_global_flag(ns, key, False):
                continue
        if btn.require_relation is not None:
            if bundle.ctx.get_character_relation(btn.char) < btn.require_relation:
                continue
        # 时段 / 天数条件（不满足同样隐藏）
        req_time = getattr(btn, "require_time", "")
        if req_time and bundle.ctx.get_time_of_day().value != req_time:
            continue
        req_day = getattr(btn, "require_day_min", 0) or 0
        if req_day and bundle.ctx.get_day() < req_day:
            continue

        # 角色必须在当前场景
        char_state = bundle.ctx.get_character(btn.char)
        if char_state is None or char_state.location != scene_id:
            continue

        # ── 变灰类条件 ──
        available, reason = _button_state(bundle, btn, stamina)

        d = btn.to_dict()
        d["available"] = available
        d["reason"] = reason
        d["used_today"] = _action_used(bundle, btn.event) if btn.daily_limit else None
        # 约会按钮：她是否就在你身边（前端在主角行动栏加「同行」标记）
        d["with_companion"] = bool(companion_id) and companion_id == btn.char
        items.append(d)

    items.sort(key=lambda b: (b["char"], b["order"]))
    chars.sort(key=lambda c: c["char_id"])

    # 本地点可发起的约会：**必须带着她**（同行者）+ date_scene 指向当前地点。
    # 只"在场"不算——约会是同行之后的动作（ADR-0013 §5）。
    dates = [
        {**b, "scene": b["date_scene"]}
        for b in items
        if b.get("date_scene")
        and b["date_scene"] == scene_id
        and companion_id == b["char"]
    ]
    dates.sort(key=lambda b: b["order"])

    return {
        "scene": scene_info,
        "characters": chars,
        "buttons": items,
        "dates": dates,
        "companion": _companion_payload(bundle),
        "sleep_together": _sleep_together_state(bundle),
        "rules": {
            "companion_min_relation": COMPANION_MIN_RELATION,
            "sleep_together_min_relation": SLEEP_TOGETHER_MIN_RELATION,
        },
    }


def _send_characters(bundle: Any, output: UIOutput) -> None:
    output.send({"type": "characters.list", "payload": _characters_payload(bundle)})


def _send_hub(bundle: Any, output: UIOutput) -> None:
    output.send({"type": "hub.buttons", "payload": _hub_payload(bundle)})


def _send_background(bundle: Any, output: UIOutput, scene_id: str) -> None:
    """地点变化时立即推背景 + BGM，前端无需等进入对话/剧本。"""
    scenes = getattr(bundle, "scenes", None)
    if scenes is None:
        return
    background = scenes.background_of(scene_id)
    if background:
        output.send({"type": "ui.background_set", "payload": {"name": background}})
    _send_scene_music(bundle, output, scene_id)


def _send_scene_music(bundle: Any, output: UIOutput, scene_id: str) -> None:
    """按地点推 BGM（实现见 scenes.push_scene_music，剧本移动时也走同一处）。"""
    push_scene_music(output, getattr(bundle, "scenes", None), scene_id)


def _apply_use_effects(bundle: Any, item: Any) -> list[str]:
    """应用物品效果（含 chance 概率副作用），返回给前端展示的变化文本。"""
    applied: list[str] = []
    for eff in getattr(item, "use_effects", None) or []:
        chance = float(eff.get("chance", 1.0))
        if chance < 1.0 and random.random() > chance:
            continue
        stat = eff.get("stat")
        delta = eff.get("delta")
        if stat and delta is not None:
            bundle.ctx.modify_player_stat(str(stat), int(delta))
            label = STAT_LABELS.get(str(stat), str(stat))
            applied.append(f"{label}{int(delta):+d}")
        flag_ns = eff.get("flag")
        if flag_ns:
            ns, _, key = str(flag_ns).partition(".")
            bundle.ctx.set_global_flag(ns, key, eff.get("value", True))
            applied.append(f"标记 {flag_ns}")
    return applied


def _send_saves_list(bundle: Any, output: UIOutput) -> None:
    """推送存档槽位列表（saves.list）。"""
    slots = []
    for s in bundle.save_manager.get_save_slots():
        meta = None
        if s.metadata is not None:
            scenes = getattr(bundle, "scenes", None)
            meta = {
                "version": s.metadata.version,
                "save_time": s.metadata.save_time,
                "day": s.metadata.day,
                "location": s.metadata.location,
                "location_name": scenes.name_of(s.metadata.location)
                if scenes else s.metadata.location,
                "description": s.metadata.description,
                "playtime": s.metadata.playtime,
            }
        slots.append({"slot_id": s.slot_id, "exists": s.exists, "metadata": meta})
    output.send({"type": "saves.list", "payload": {"slots": slots}})


def _drain_future(fut: Any) -> None:
    """取走 executor Future 的异常，避免 asyncio 报 "never retrieved"。

    restart / 断线时 stop_all 会中止挂起脚本，ScriptAbortedError 是预期行为，
    不应当成错误刷日志 —— 其余异常照常记录。
    """
    if fut is None:
        return
    try:
        fut.result()
    except ScriptAbortedError:
        logger.info("脚本已中止（restart / disconnect），属预期行为")
    except Exception:  # noqa: BLE001
        logger.exception("事件执行异常")


def _persist_blocked(bundle: Any) -> Optional[str]:
    """对话/交互进行中禁止存读档。

    原因：存档只序列化 GameContext（world/player/characters/flags），而对话
    文本、立绘、选项全在前端 store 里，后端不知道。此时存档会存出"数据在新
    位置、画面在半截"的不一致档，读回来也无法对齐。所以要求脚本空闲时才能
    存读档 —— 即"在触发对话前使用"。
    """
    if bundle.scheduler.is_waiting():
        return "对话进行中（等待选择/输入），请先完成当前对话"
    return None


def handle_gift(bundle: Any, output: UIOutput, payload: Dict[str, Any]) -> None:
    """送礼：好感增益 + 每日礼物好感预算（剧情道具豁免）。

    预算是「每角色每天通过送礼能涨的好感上限」，只针对会涨好感的普通道具；
    category 为 key 的剧情道具与 gift_value 为 0 的道具不占预算。
    """
    catalog = getattr(bundle, "catalog", None)
    char_id = str(payload.get("char", ""))
    item_id = str(payload.get("item", ""))
    if bundle.ctx.get_character(char_id) is None:
        output.send({"type": "gift.result", "payload": {"ok": False, "reason": "没有这个角色"}})
        return
    if bundle.ctx.get_item_count(item_id) < 1:
        output.send({"type": "gift.result",
                     "payload": {"ok": False, "reason": "背包里没有这件东西"}})
        return

    gain = catalog.gift_value(item_id) if catalog else 0
    item_name = catalog.item_name(item_id) if catalog else item_id
    item = catalog.item(item_id) if catalog else None
    ch_state = bundle.ctx.get_character(char_id)
    liked = bool(ch_state and item_id in ch_state.favorite_items)
    if liked:  # 对方喜欢的物品 → 好感加成 50%
        gain = int(round(gain * 1.5))

    budgeted = gain > 0 and (item is None or item.category != "key")
    day = bundle.ctx.get_day()
    used_key = f"gift_{char_id}_{day}"
    used = int(bundle.ctx.get_global_flag("gift", used_key, 0) or 0)
    if budgeted and used + gain > GIFT_DAILY_CAP:
        output.send({"type": "gift.result", "payload": {
            "ok": False,
            "reason": f"今天已经收过太多了（每日礼物好感上限 +{GIFT_DAILY_CAP}，已用 +{used}）",
            "used": used, "cap": GIFT_DAILY_CAP,
            "gain": gain,
        }})
        return
    if budgeted:
        bundle.ctx.set_global_flag("gift", used_key, used + gain)

    bundle.ctx.remove_item(item_id, 1)
    new_rel = bundle.ctx.modify_character_relation(char_id, gain)
    bundle.ctx.add_character_history(char_id, {
        "day": day,
        "title": f"收到{item_name}",
        "changes": f"好感度{gain:+d}",
    })
    bundle.api._push_status()
    output.send({"type": "gift.result", "payload": {
        "ok": True, "char": char_id, "item": item_id,
        "gain": gain, "relation": new_rel, "liked": liked,
        "gift_used": used + gain if budgeted else used,
        "gift_cap": GIFT_DAILY_CAP,
    }})
    _send_characters(bundle, output)
    _send_hub(bundle, output)


async def handle_connection(
    websocket: Any,
    scripts_dir: str,
    characters_dir: str,
    saves_dir: str = "saves",
    debug_mode: bool = False,
) -> None:
    """单个 WS 连接的会话生命周期。"""
    loop = asyncio.get_running_loop()
    output = WSOutput()
    queue: asyncio.Queue = asyncio.Queue()
    output.attach(loop, queue)
    sender_task = asyncio.create_task(_sender(websocket, queue))

    # 对话快照记录器（包装 output；控制类消息不进快照）
    recorder = DialogueRecorder(output)

    # 每连接独立引擎实例（会话隔离）
    bundle = init_engine(recorder, scripts_dir=scripts_dir,
                         characters_dir=characters_dir, saves_dir=saves_dir,
                         debug_mode=debug_mode)

    # 每连接专属游戏线程池（单 worker）：脚本执行不可阻塞消息循环。
    # 关键：不 await —— 脚本会在 ask_choice 挂起等待输入，主循环必须继续
    # 接收 choice.made 才能 resolve_wait 恢复脚本。
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="game")
    active_game: Optional[Any] = None

    async for raw in websocket:
        try:
            msg = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("非法消息: %r", raw)
            continue
        mtype = msg.get("type", "")
        payload = msg.get("payload") or {}

        if mtype == "game.start":
            # 总是硬重置：reset_game 内部 stop_all 中止上一局挂起脚本
            from engine.bootstrap import reset_game

            def start_new() -> None:
                reset_game(bundle)
                recorder.begin()
                bundle.bus.emit("on_game_start")

            active_game = loop.run_in_executor(executor, start_new)

            def _on_intro_done(_fut: Any) -> None:
                # 序章（on_game_start）播完 → 通知前端回 Hub
                output.send({"type": "event.done", "payload": {"event": "on_game_start"}})
                _send_hub(bundle, output)

            if active_game is not None:
                active_game.add_done_callback(_on_intro_done)
                active_game.add_done_callback(_drain_future)
            # 序章开播前就把地点背景/BGM 推下去（玩家刚点过按钮，浏览器允许出声）
            _send_background(bundle, output, bundle.ctx.get_location())
            # 注意：此处不推 hub —— reset_game 还在 executor 里跑，角色尚未载入，
            # 现在推会得到空角色列表。由 _on_intro_done（序章播完）统一推送。
        elif mtype == "game.abort":
            # 返回主菜单：中止挂起脚本，释放单 worker executor（否则下次 game.start 排队卡死）
            bundle.scheduler.stop_all()
            bundle.scheduler.reset_abort()
        elif mtype == "game.day_advance":
            # 日循环：day+1 → on_day_end → on_day_begin（日常事件触发点）
            blocked = _persist_blocked(bundle)
            if blocked:
                output.send({"type": "day.result",
                             "payload": {"ok": False, "reason": blocked}})
            else:
                def advance() -> None:
                    recorder.begin()
                    bundle.ctx.set_day(bundle.ctx.get_day() + 1)
                    # 新的一天从早晨开始（时间系统框架规则，不交给剧本）
                    bundle.ctx.set_time_of_day("morning")
                    bundle.api._push_status()
                    # 回执先发：日常剧本可能阻塞在 ask_choice，不能等它跑完
                    output.send({"type": "day.result",
                                 "payload": {"ok": True, "day": bundle.ctx.get_day()}})
                    bundle.bus.emit("on_day_end")
                    bundle.bus.emit("on_day_begin")
                    # 日常事件全部结束 → 通知前端回 Hub 并刷新
                    output.send({"type": "event.done", "payload": {"event": "day_advance"}})
                    _send_hub(bundle, output)
                    _send_characters(bundle, output)

                adv_fut = loop.run_in_executor(executor, advance)
                adv_fut.add_done_callback(_drain_future)
        elif mtype == "game.emit_event":
            # 前端主动触发自定义事件（如工具条「自检」→ custom:run_selftest）。
            # 与 game.start 同理不 await：剧本可能阻塞在 ask_choice。
            event_name = str(payload.get("event", "")).strip()
            blocked = _persist_blocked(bundle)
            if not event_name:
                output.send({"type": "event.result",
                             "payload": {"ok": False, "reason": "缺少 event 名"}})
            elif blocked:
                output.send({"type": "event.result",
                             "payload": {"ok": False, "event": event_name, "reason": blocked}})
            else:
                # Hub 行动：按声明扣体力 / 记次数（剧本不必自己再扣）
                btn = _find_button(bundle, event_name)
                if btn is not None:
                    if getattr(btn, "stamina_cost", 0):
                        bundle.ctx.modify_player_stat("stamina", -btn.stamina_cost)
                    if getattr(btn, "daily_limit", 0):
                        _mark_action_used(bundle, event_name)
                    # 角色行动消耗一个时段（移动/购物/查看信息不耗时）
                    _spend_time(bundle)
                    bundle.api._push_status()
                recorder.begin()

                def run_event() -> None:
                    try:
                        bundle.bus.emit(event_name)
                    finally:
                        # 剧本（含阻塞交互）结束 → 通知前端回 Hub 并刷新按钮可用性
                        output.send({"type": "event.done",
                                     "payload": {"event": event_name}})
                        _send_hub(bundle, output)
                        _send_characters(bundle, output)

                ev_fut = loop.run_in_executor(executor, run_event)
                ev_fut.add_done_callback(_drain_future)
                output.send({"type": "event.result",
                             "payload": {"ok": True, "event": event_name}})
        elif mtype == "game.save":
            slot_id = int(payload.get("slot_id", 0))
            blocked = _persist_blocked(bundle)
            if blocked:
                output.send({"type": "save.result",
                             "payload": {"ok": False, "slot_id": slot_id, "reason": blocked}})
            else:
                ok = bundle.save_manager.save(
                    slot_id, description=str(payload.get("description", "")),
                    dialogue=recorder.snapshot(),
                )
                output.send({"type": "save.result",
                             "payload": {"ok": ok, "slot_id": slot_id,
                                         "reason": None if ok else "写入存档失败"}})
                _send_saves_list(bundle, output)
        elif mtype == "game.load":
            slot_id = int(payload.get("slot_id", 0))
            blocked = _persist_blocked(bundle)
            if blocked:
                output.send({"type": "load.result",
                             "payload": {"ok": False, "slot_id": slot_id, "reason": blocked}})
            else:
                ok = bundle.save_manager.load(slot_id)
                output.send({"type": "load.result",
                             "payload": {"ok": ok, "slot_id": slot_id,
                                         "reason": None if ok else "读取存档失败",
                                         "dialogue": bundle.save_manager._last_dialogue}})
                if ok:
                    # 读档可能换了地点：同行者跟着档里的位置走
                    sync_companion_location(bundle)
                    _send_background(bundle, output, bundle.ctx.get_location())
                    bundle.api._push_status()
                    # 触发 on_load 系统事件：剧本可监听恢复剧情
                    load_fut = loop.run_in_executor(executor, bundle.bus.emit, "on_load")
                    load_fut.add_done_callback(_drain_future)
        elif mtype == "game.quick_save":
            blocked = _persist_blocked(bundle)
            if blocked:
                output.send({"type": "save.result",
                             "payload": {"ok": False, "slot_id": 0, "quick": True, "reason": blocked}})
            else:
                ok = bundle.save_manager.quick_save(dialogue=recorder.snapshot())
                output.send({"type": "save.result",
                             "payload": {"ok": ok, "slot_id": 0, "quick": True,
                                         "reason": None if ok else "写入存档失败"}})
                _send_saves_list(bundle, output)
        elif mtype == "game.quick_load":
            blocked = _persist_blocked(bundle)
            if blocked:
                output.send({"type": "load.result",
                             "payload": {"ok": False, "slot_id": 0, "quick": True, "reason": blocked}})
            else:
                ok = bundle.save_manager.quick_load()
                output.send({"type": "load.result",
                             "payload": {"ok": ok, "slot_id": 0, "quick": True,
                                         "reason": None if ok else "读取存档失败",
                                         "dialogue": bundle.save_manager._last_dialogue}})
                if ok:
                    bundle.api._push_status()
        elif mtype == "game.hub":
            # 前端进入 Hub 时拉取：角色卡片 + 行动按钮 + 可用性。
            # 同时清空对话快照 —— Hub 是"没有对话"的状态，此时存档不应
            # 记录上一个事件的对话（否则读档会莫名重放旧剧情）。
            recorder.begin()
            _send_hub(bundle, output)
        elif mtype == "game.move":
            target = str(payload.get("scene", ""))
            scenes = getattr(bundle, "scenes", None)
            current = bundle.ctx.get_location()
            if scenes is None or not scenes.exists(target):
                output.send({"type": "move.result",
                             "payload": {"ok": False, "reason": "未知地点"}})
            elif not scenes.can_travel_to(current, target):
                output.send({"type": "move.result",
                             "payload": {"ok": False, "reason": "这里去不了"}})
            else:
                bundle.ctx.set_location(target)
                sync_companion_location(bundle)
                _send_background(bundle, output, target)
                bundle.api._push_status()
                output.send({"type": "move.result",
                             "payload": {"ok": True, "scene": target,
                                         "name": scenes.name_of(target)}})
                _send_hub(bundle, output)
        elif mtype == "game.home":
            # 主角功能栏的「回家」：无视相邻规则直接回自宅
            scenes = getattr(bundle, "scenes", None)
            home_scene = "home"
            if scenes is not None and scenes.exists(home_scene):
                bundle.ctx.set_location(home_scene)
                sync_companion_location(bundle)
                _send_background(bundle, output, home_scene)
                bundle.api._push_status()
                output.send({"type": "move.result",
                             "payload": {"ok": True, "scene": home_scene,
                                         "name": scenes.name_of(home_scene)}})
                _send_hub(bundle, output)
            else:
                output.send({"type": "move.result",
                             "payload": {"ok": False, "reason": "没有可回的家"}})
        elif mtype == "game.sleep":
            scenes = getattr(bundle, "scenes", None)
            current = bundle.ctx.get_location()
            together_with = ""
            # 「与她同寝」：只有同行者 + 可睡觉地点 + 恋爱档好感才允许
            if payload.get("together"):
                state = _sleep_together_state(bundle)
                if not state["ok"]:
                    output.send({"type": "sleep.result",
                                 "payload": {"ok": False, "together": True,
                                             "reason": state["reason"]}})
                    return
                together_with = str(state["char"])
            if scenes is None or not scenes.can_sleep(current, bundle.ctx):
                output.send({"type": "sleep.result",
                             "payload": {"ok": False,
                                         "reason": f"{scenes.name_of(current) if scenes else '这里'}睡不着"}})
            else:
                def do_sleep(together: str = "") -> None:
                    recorder.begin()
                    if together:
                        # 同寝：她留下过夜，并给第二天早晨开一张"百分百叫醒"的票
                        _mark_wake_target(bundle, together)
                    else:
                        # 普通睡觉：同行者各自回家（避免"永久黏着"）
                        release_companion(bundle)
                    # 睡觉恢复体力（上限封顶）
                    max_stamina = bundle.ctx.get_player_stat("max_stamina", 100)
                    bundle.ctx.set_player_stat("stamina", max_stamina)
                    bundle.api._push_status()
                    # 先回执：前端据此切到叙事界面（下一天可能有早晨事件要播）
                    output.send({"type": "sleep.result",
                                 "payload": {"ok": True, "together": bool(together)}})
                    bundle.bus.emit("on_day_end")
                    # 推进一天 + 重置时段
                    bundle.ctx.set_day(bundle.ctx.get_day() + 1)
                    bundle.ctx.set_time_of_day("morning")
                    bundle.api._push_status()

                    # on_day_begin 会同步跑所有日常剧本，其中可能有 ask_choice 阻塞；
                    # 因此 event.done 必须放在后面 —— 玩家答完才会执行到这里，
                    # 前端才知道"这一天的事件播完了，可以返回 Hub"。
                    bundle.bus.emit("on_day_begin")
                    output.send({"type": "event.done",
                                 "payload": {"event": "day_advance"}})
                    # 不在这里推 hub：前端返回 Hub 时会主动拉（此刻数据可能已变）

                sleep_fut = loop.run_in_executor(executor, do_sleep, together_with)
                sleep_fut.add_done_callback(_drain_future)
        elif mtype == "game.inventory":
            catalog = getattr(bundle, "catalog", None)
            items = []
            for iid, cnt in bundle.ctx.get_inventory().to_dict().items():
                it = catalog.item(iid) if catalog else None
                items.append({
                    "id": iid,
                    "name": it.name if it else iid,
                    "count": cnt,
                    "gift_value": it.gift_value if it else 0,
                    "desc": it.desc if it else "",
                    "category": it.category if it else "item",
                    "category_label": it.category_label if it else "未定义",
                    "usable": bool(it.usable) if it else False,
                    # 回收价：基准价的 50%（物品未定义时按 0）
                    "sell_price": int(it.price * SELL_RATIO) if it else 0,
                })
            items.sort(key=lambda x: x["id"])
            output.send({"type": "inventory.data", "payload": {"items": items}})
        elif mtype == "game.shop":
            # 当前场景的商店商品（价格已按商店 markup 换算）
            scenes = getattr(bundle, "scenes", None)
            catalog = getattr(bundle, "catalog", None)
            shop_id = (scenes.shop_of(bundle.ctx.get_location()) if scenes else "") or ""
            if not shop_id or catalog is None or catalog.shop(shop_id) is None:
                output.send({"type": "shop.data",
                             "payload": {"ok": False, "reason": "这里没有商店"}})
            else:
                goods = catalog.shop_goods(shop_id)
                money = bundle.ctx.get_player_stat("money", 0)
                for g in goods:
                    g["affordable"] = money >= g["price"]
                output.send({"type": "shop.data", "payload": {
                    "ok": True,
                    "shop": {"id": shop_id, "name": catalog.shop(shop_id).name},
                    "goods": goods,
                    "money": money,
                }})
        elif mtype == "game.sell":
            catalog = getattr(bundle, "catalog", None)
            item_id = str(payload.get("item", ""))
            qty = max(1, int(payload.get("count", 1) or 1))
            if bundle.ctx.get_item_count(item_id) < qty:
                output.send({"type": "sell.result",
                             "payload": {"ok": False, "item": item_id,
                                         "reason": "背包里没有这么多"}})
            else:
                it = catalog.item(item_id) if catalog else None
                income = int((it.price if it else 0) * SELL_RATIO) * qty
                bundle.ctx.remove_item(item_id, qty)
                bundle.ctx.modify_player_stat("money", income)
                bundle.api._push_status()
                output.send({"type": "sell.result",
                             "payload": {"ok": True, "item": item_id, "count": qty,
                                         "income": income,
                                         "money": bundle.ctx.get_player_stat("money", 0)}})
                _send_characters(bundle, output)
        elif mtype == "game.use_item":
            catalog = getattr(bundle, "catalog", None)
            item_id = str(payload.get("item", ""))
            it = catalog.item(item_id) if catalog else None
            if it is None:
                output.send({"type": "use.result",
                             "payload": {"ok": False, "reason": "没有这种物品"}})
            elif not it.usable:
                output.send({"type": "use.result",
                             "payload": {"ok": False, "item": item_id,
                                         "reason": f"{it.name}不能使用"}})
            elif bundle.ctx.get_item_count(item_id) < 1:
                output.send({"type": "use.result",
                             "payload": {"ok": False, "item": item_id,
                                         "reason": "背包里没有这件东西"}})
            else:
                # 应用效果（含概率副作用）
                applied = _apply_use_effects(bundle, it)
                bundle.ctx.remove_item(item_id, 1)
                bundle.api._push_status()
                output.send({"type": "use.result",
                             "payload": {"ok": True, "item": item_id,
                                         "name": it.name,
                                         "changes": "，".join(applied) if applied else "无特别效果"}})
                _send_characters(bundle, output)
        elif mtype == "game.buy":
            catalog = getattr(bundle, "catalog", None)
            item_id = str(payload.get("item", ""))
            qty = max(1, int(payload.get("count", 1) or 1))
            if catalog is None or catalog.item(item_id) is None:
                output.send({"type": "buy.result",
                             "payload": {"ok": False, "reason": "没有这种商品"}})
            else:
                it = catalog.item(item_id)
                total = it.price * qty
                if bundle.ctx.get_player_stat("money", 0) < total:
                    output.send({"type": "buy.result",
                                 "payload": {"ok": False, "item": item_id,
                                             "reason": f"钱不够（需要 {total}）"}})
                else:
                    bundle.ctx.modify_player_stat("money", -total)
                    bundle.ctx.add_item(item_id, qty)
                    bundle.api._push_status()
                    output.send({"type": "buy.result",
                                 "payload": {"ok": True, "item": item_id, "count": qty,
                                             "cost": total,
                                             "money": bundle.ctx.get_player_stat("money", 0)}})
                    _send_characters(bundle, output)
        elif mtype == "game.gift":
            handle_gift(bundle, output, payload)
        elif mtype == "game.companion_invite":
            # 邀请同行（ADR-0013）：门槛 / 同场景 / 已在同行 都在 _invite_blocked 里判
            char_id = str(payload.get("char", ""))
            blocked = _invite_blocked(bundle, char_id)
            if blocked:
                output.send({"type": "companion.result",
                             "payload": {"ok": False, "action": "invite",
                                         "char": char_id, "reason": blocked}})
            else:
                bundle.ctx.set_companion(char_id)
                bundle.ctx.set_character_location(char_id, bundle.ctx.get_location())
                ch = bundle.ctx.get_character(char_id)
                output.send({"type": "companion.result", "payload": {
                    "ok": True, "action": "invite", "char": char_id,
                    "name": ch.name if ch else char_id,
                    "companion": _companion_payload(bundle),
                }})
                _send_hub(bundle, output)
                _send_characters(bundle, output)
        elif mtype == "game.companion_leave":
            # 结束同行：她回 base_location
            if not bundle.ctx.get_companion():
                output.send({"type": "companion.result",
                             "payload": {"ok": False, "action": "leave",
                                         "reason": "现在没有同行者"}})
            else:
                released = release_companion(bundle)
                output.send({"type": "companion.result", "payload": {
                    "ok": True, "action": "leave", "char": released,
                    "companion": _companion_payload(bundle),
                }})
                _send_hub(bundle, output)
                _send_characters(bundle, output)
        elif mtype == "game.greet":
            # 点同行者头像 → 随机一句招呼（气泡）；台词由剧本/配置提供
            char_id = str(payload.get("char", ""))
            if bundle.ctx.get_companion() != char_id:
                output.send({"type": "companion.result", "payload": {
                    "ok": False, "action": "greet", "char": char_id,
                    "reason": "她没跟你在一起"}})
            else:
                book = getattr(bundle, "companions", None)
                line = book.pick(char_id) if book else None
                if line is None:
                    output.send({"type": "companion.result", "payload": {
                        "ok": False, "action": "greet", "char": char_id,
                        "reason": "还没有可用的招呼台词"}})
                else:
                    ch = bundle.ctx.get_character(char_id)
                    output.send({"type": "companion.say", "payload": {
                        "char": char_id, "name": ch.name if ch else char_id,
                        "text": line,
                    }})
        elif mtype == "game.characters":
            # 前端打开角色一览/详情时拉取
            _send_characters(bundle, output)
        elif mtype == "game.list_saves":
            _send_saves_list(bundle, output)
        elif mtype == "game.delete_save":
            slot_id = int(payload.get("slot_id", 0))
            ok = bundle.save_manager.delete(slot_id)
            output.send({"type": "delete.result", "payload": {"ok": ok, "slot_id": slot_id}})
            _send_saves_list(bundle, output)
        elif mtype == "choice.made":
            bundle.scheduler.resolve_wait(
                str(msg.get("requestId", "")),
                choice_index=payload.get("index"),
            )
        elif mtype == "input.submit":
            bundle.scheduler.resolve_wait(
                str(msg.get("requestId", "")),
                input_text=payload.get("text"),
            )
        elif mtype == "minigame.result":
            # 小游戏结果回传：恢复挂起的 minigame.start 协程
            bundle.scheduler.resolve_wait(
                str(msg.get("requestId", "")),
                result=payload.get("result") if isinstance(payload.get("result"), dict) else {},
            )
        else:
            logger.debug("未处理消息类型: %s", mtype)

    # 连接关闭：中止挂起的脚本，结束 sender
    bundle.scheduler.stop_all()
    executor.shutdown(wait=False)
    sender_task.cancel()
    try:
        await sender_task
    except (asyncio.CancelledError, Exception):  # noqa: BLE001
        pass


async def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    scripts_dir: str = "data/scenarios",
    characters_dir: str = "data/characters",
    saves_dir: str = "saves",
    debug_mode: bool = False,
) -> None:
    """启动 WS 服务（websockets>=14 新版 asyncio API）。"""
    from websockets.asyncio.server import serve as ws_serve

    async def handler(websocket: Any) -> None:
        await handle_connection(
            websocket, scripts_dir=scripts_dir,
            characters_dir=characters_dir, saves_dir=saves_dir,
            debug_mode=debug_mode,
        )

    async with ws_serve(handler, host, port) as server:
        logger.info("WS 服务启动: ws://%s:%s", host, port)
        await asyncio.Future()  # 永久运行
