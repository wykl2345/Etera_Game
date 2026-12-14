"""WebSocket 网关 —— 前后端桥梁（ADR-0001 / 协议见 docs/architecture.md §四）。

- 单连接单会话（无断线恢复，断线即结束本局）
- 引擎 → 前端：scheduler.output 经 asyncio.Queue 串行推送（脚本线程安全）
- 前端 → 引擎：game.start / choice.made / input.submit（requestId 匹配）
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from engine.api_bridge import STAT_LABELS
from engine.bootstrap import (
    init_engine,
    release_companion,
    release_one_companion,
    sync_companion_location,
)
from engine.companion import (
    COMPANION_MIN_RELATION,
    PAIR_STATE_LABELS,
    SLEEP_TOGETHER_MIN_RELATION,
    WAKE_DAY_KEY,
    WAKE_TARGET_KEY,
)
from engine.scenes import push_scene_music
from engine.script_runner import ScriptAbortedError, UIOutput

logger = logging.getLogger(__name__)

# 角色标签英文 ID → 中文显示名（未登记标签回退原文本）
CHARACTER_TAG_LABELS: Dict[str, str] = {
    "main": "主要角色",
    "playable": "可交互",
    "shrine_maiden": "巫女",
    "magician": "魔法使",
    "human": "人类",
    "youkai": "妖怪",
    "fairy": "妖精",
}

# 睡觉恢复比例：生命与体力按各自最大值的 40% 恢复并封顶
SLEEP_RECOVERY_RATIO = 0.4
# 休息恢复比例：跳过当前时段，按最大值的 13% 向上取整恢复生命与体力
REST_RECOVERY_RATIO = 0.13
# 剧情提示优先级与分类集合（主线 > 中篇 > 日常剧情）
STORY_PRIORITY: Dict[str, int] = {
    "main_story": 0,
    "arc_story": 1,
    "daily_story": 2,
}


def _flags_satisfied(ctx: Any, req_flag: Any) -> bool:
    """校验单条或多条全局 flag（\"ns.key\" 或 [\"ns.key\", ...]）是否全部满足。"""
    if not req_flag:
        return True
    reqs = req_flag if isinstance(req_flag, (list, tuple, set)) else [req_flag]
    for item in reqs:
        ns, _, key = str(item).partition(".")
        if not ctx.get_global_flag(ns, key, False):
            return False
    return True


def _apply_sleep_recovery(ctx: Any, stamina_penalty: int = 0) -> Tuple[int, int]:
    """睡觉恢复：若存在惩罚先扣除体力（最低为 0），再按最大值 40% 恢复生命与体力。"""
    max_hp = ctx.get_player_stat("max_hp", 100)
    cur_hp = ctx.get_player_stat("hp", max_hp)
    max_stamina = ctx.get_player_stat("max_stamina", 100)
    cur_stamina = ctx.get_player_stat("stamina", max_stamina)
    if stamina_penalty > 0:
        cur_stamina = max(0, cur_stamina - stamina_penalty)
    next_hp = min(max_hp, cur_hp + round(max_hp * SLEEP_RECOVERY_RATIO))
    next_stamina = min(max_stamina, cur_stamina + round(max_stamina * SLEEP_RECOVERY_RATIO))
    ctx.set_player_stat("hp", next_hp)
    ctx.set_player_stat("stamina", next_stamina)
    return next_hp, next_stamina


class WSOutput(UIOutput):
    """线程安全的 UI 输出通道：脚本线程 put 队列，asyncio 主循环串行发送。"""

    def __init__(self) -> None:
        self._target: Optional[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = None

    def attach(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
        self._target = (loop, queue)

    def detach(self) -> None:
        self._target = None

    def send(self, msg: Dict[str, Any]) -> None:
        target = self._target
        if target is None:
            return
        loop, queue = target
        if loop.is_closed() or not loop.is_running():
            # 未挂载 / 循环已停机（测试替身、连接收尾）：直接丢弃。
            # 不能无脑 run_coroutine_threadsafe —— 循环不跑时那个 queue.put
            # 协程永远不会被 await，GC 时刷 RuntimeWarning: coroutine was never awaited。
            return
        asyncio.run_coroutine_threadsafe(queue.put(msg), loop)


def _nonneg_int(val: Any) -> int:
    try:
        return max(0, int(val))
    except (ValueError, TypeError):
        return 0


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
        "ui.cg",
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
from engine.protocol import (
    GIFT_DAILY_CAP,
    RELATION_STAGES as _RELATION_STAGES,
    TIME_ORDER,
)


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
    all_chars = bundle.ctx.get_all_characters()
    scenes = getattr(bundle, "scenes", None)
    items = []
    for cid, ch in all_chars.items():
        auto_stage = _relation_stage(ch.relation)
        stage = ch.stage or auto_stage["key"]
        stage_label = next(
            (label for _lo, _hi, label, key in _RELATION_STAGES if key == stage),
            auto_stage["label"],
        )
        pair_map = bundle.ctx.get_pair_relations_for(cid)
        pair_relations = [
            {
                "char_id": oid,
                "name": all_chars[oid].name if oid in all_chars else oid,
                "tolerance": int(pdata["tolerance"]),
                "state": pdata["state"],
                "state_label": PAIR_STATE_LABELS.get(pdata["state"], pdata["state"]),
            }
            for oid, pdata in sorted(pair_map.items())
        ]
        loc_name = scenes.name_of(ch.location) if (scenes and ch.location) else ch.location
        tag_labels = [CHARACTER_TAG_LABELS.get(t, t) for t in ch.tags]
        items.append({
            "char_id": cid,
            "name": ch.name,
            "title": ch.title,
            "tags": list(ch.tags),
            "tag_labels": tag_labels,
            "relation": ch.relation,
            "relation_stage": {
                "key": stage,
                "label": stage_label,
                # 是否由突破事件显式设定（前端可据此显示"已突破"）
                "explicit": bool(ch.stage),
                "auto_label": auto_stage["label"],
            },
            "pair_relations": pair_relations,
            "location": ch.location,
            "location_name": loc_name,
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
    if ctx.is_companion(char_id):
        return "已经同行"
    ch = ctx.get_character(char_id)
    if ch is None:
        return "没有这个角色"
    if ch.location != ctx.get_location():
        return "她不在这里"
    if ctx.get_character_relation(char_id) < COMPANION_MIN_RELATION:
        return f"好感不足（{ctx.get_character_relation(char_id)}/{COMPANION_MIN_RELATION}）"
    return None


def _companion_entry(bundle: Any, cid: str) -> Optional[Dict[str, Any]]:
    ch = bundle.ctx.get_character(cid)
    if ch is None:
        return None
    book = getattr(bundle, "companions", None)
    return {
        "char_id": cid,
        "name": ch.name,
        "relation": ch.relation,
        "location": ch.location,
        "has_greetings": bool(book.has_lines(cid)) if book else False,
    }


def _companions_payload(bundle: Any) -> list[Dict[str, Any]]:
    out: list[Dict[str, Any]] = []
    for cid in bundle.ctx.get_companions():
        entry = _companion_entry(bundle, cid)
        if entry is not None:
            out.append(entry)
    return out


def _companion_payload(bundle: Any) -> Optional[Dict[str, Any]]:
    """主同行者信息（向后兼容旧字段 `companion`）；没有同行者返回 None。"""
    items = _companions_payload(bundle)
    return items[0] if items else None


def _mark_wake_targets(bundle: Any, char_ids: list[str]) -> None:
    """同寝后给「第二天早晨」记录留宿名单（兼容单角色 wake_target 与多人 wake_targets）。"""
    unique: list[str] = []
    for cid in char_ids:
        s = str(cid or "").strip()
        if s and s not in unique:
            unique.append(s)
    if not unique:
        return
    bundle.ctx.set_global_flag("daily", WAKE_DAY_KEY, bundle.ctx.get_day() + 1)
    bundle.ctx.set_global_flag("daily", "wake_targets", ",".join(unique))
    bundle.ctx.set_global_flag("daily", WAKE_TARGET_KEY, unique[0] if len(unique) == 1 else "")


def _mark_wake_target(bundle: Any, char_id: str) -> None:
    """单人同寝兼容入口，转发到 _mark_wake_targets。"""
    _mark_wake_targets(bundle, [char_id])


def _sleep_together_state(bundle: Any) -> Dict[str, Any]:
    """「与她同寝 / 同时入寝」是否可用：需至少 1 名同行者达到恋爱档好感 + 当前地点可睡觉。"""
    ctx = bundle.ctx
    companions = ctx.get_companions()
    scenes = getattr(bundle, "scenes", None)
    if not companions:
        return {"ok": False, "char": None, "chars": [], "multi": False, "reason": "没有同行者"}
    current = ctx.get_location()
    if scenes is None or not scenes.can_sleep(current, ctx):
        return {
            "ok": False,
            "char": companions[0],
            "chars": companions,
            "multi": len(companions) >= 2,
            "reason": f"{scenes.name_of(current) if scenes else '这里'}睡不着",
        }
    eligible: list[str] = []
    ineligible: list[str] = []
    eligible_names: list[str] = []
    for cid in companions:
        ch = ctx.get_character(cid)
        cname = ch.name if ch else cid
        relation = ctx.get_character_relation(cid)
        if relation >= SLEEP_TOGETHER_MIN_RELATION:
            eligible.append(cid)
            eligible_names.append(cname)
        else:
            ineligible.append(cid)

    if not eligible:
        first_cid = companions[0]
        first_ch = ctx.get_character(first_cid)
        first_name = first_ch.name if first_ch else first_cid
        first_rel = ctx.get_character_relation(first_cid)
        prefix = f"{first_name}" if len(companions) >= 2 else ""
        return {
            "ok": False,
            "char": first_cid,
            "chars": companions,
            "multi": len(companions) >= 2,
            "reason": f"{prefix}好感不足（{first_rel}/{SLEEP_TOGETHER_MIN_RELATION}）",
        }

    if len(eligible) >= 2:
        c1, c2 = eligible[0], eligible[1]
        p_state = ctx.get_pair_state(c1, c2)
        p_tol = ctx.get_pair_tolerance(c1, c2)
        return {
            "ok": True,
            "char": c1,
            "chars": eligible,
            "ineligible": ineligible,
            "multi": True,
            "name": "、".join(eligible_names),
            "pair_state": p_state,
            "pair_tolerance": p_tol,
            "reason": None,
        }
    return {
        "ok": True,
        "char": eligible[0],
        "chars": eligible,
        "ineligible": ineligible,
        "multi": False,
        "name": eligible_names[0],
        "reason": None,
    }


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
        "can_rest": scenes.can_rest(scene_id) if scenes else True,
        # 当前地点的背景 id；Hub 也渲染背景，移动时立即切换
        "background": scenes.background_of(scene_id) if scenes else "",
        "music": scenes.music_of(scene_id) if scenes else "",
        # 有商店的地点才有值，前端据此显示「购物」
        "shop": {"id": scene.shop, "name": catalog.shop(scene.shop).name}
        if (scene and scene.shop and catalog and catalog.shop(scene.shop)) else None,
        # 可达地点（带 same_region 标记，前端分「本区域内 / 前往其他区域」）
        "adjacent": scenes.reachable(scene_id) if scenes else [],
    }

    companions = bundle.ctx.get_companions()

    # 只显示与玩家同场景的角色
    chars = []
    for cid, ch in bundle.ctx.get_all_characters().items():
        if ch.location != scene_id:
            continue
        is_comp = cid in companions
        chars.append({
            "char_id": cid, "name": ch.name, "relation": ch.relation,
            "location": ch.location,
            "companion": is_comp,
            # None = 可以邀请；字符串 = 为什么不能邀请（前端置灰提示）
            "invite_reason": None if is_comp else _invite_blocked(bundle, cid),
        })

    stamina = bundle.ctx.get_player_stat("stamina", 0)
    items = []
    scene_actions = []
    story_alerts = []
    for btn in getattr(bundle, "hub_buttons", None) or []:
        # ── 隐藏类条件（除地点外，供跨地点剧情提示框复用） ──
        hide_flag = getattr(btn, "hide_flag", None)
        if hide_flag:
            hns, _, hkey = str(hide_flag).partition(".")
            if bundle.ctx.get_global_flag(hns, hkey, False):
                continue
        if not _flags_satisfied(bundle.ctx, getattr(btn, "require_flag", None)):
            continue
        req_comp = getattr(btn, "require_companion", None)
        if req_comp is False and companions:
            continue
        if req_comp is True:
            if btn.char:
                if btn.char not in companions:
                    continue
            elif not companions:
                continue
        if isinstance(req_comp, list) and any(rc not in companions for rc in req_comp):
            continue
        # 时段 / 天数条件（不满足同样隐藏）
        req_time = getattr(btn, "require_time", "")
        if req_time and bundle.ctx.get_time_of_day().value != req_time:
            continue
        req_day = getattr(btn, "require_day_min", 0) or 0
        if req_day and bundle.ctx.get_day() < req_day:
            continue

        char_state = None
        if btn.char:
            if btn.require_relation is not None:
                if bundle.ctx.get_character_relation(btn.char) < btn.require_relation:
                    continue
            char_state = bundle.ctx.get_character(btn.char)
            if char_state is None:
                continue

        # ── 变灰类条件 ──
        available, reason = _button_state(bundle, btn, stamina)

        req_scenes = getattr(btn, "require_scene", None) or []
        scene_ok = (not req_scenes) or (scene_id in req_scenes)
        char_here = (not btn.char) or (char_state is not None and char_state.location == scene_id)
        category = getattr(btn, "category", "") or ""

        if category in STORY_PRIORITY and not btn.date_scene:
            target_scene = (
                req_scenes[0]
                if req_scenes
                else (char_state.location if char_state is not None else scene_id)
            )
            story_alerts.append({
                "event": btn.event,
                "label": btn.label,
                "category": category,
                "arc_title": getattr(btn, "arc_title", "") or "",
                "char": btn.char,
                "char_name": char_state.name if char_state is not None else "",
                "scene": target_scene,
                "scene_name": scenes.name_of(target_scene) if scenes else target_scene,
                "here": bool(scene_ok and char_here),
                "available": available,
                "reason": reason,
                "order": btn.order,
            })

        if not scene_ok or not char_here:
            continue

        d = btn.to_dict()
        d["available"] = available
        d["reason"] = reason
        d["used_today"] = _action_used(bundle, btn.event) if btn.daily_limit else None
        # 约会按钮：她是否就在你身边（前端在主角行动栏加「同行」标记）
        d["with_companion"] = bool(btn.char) and (btn.char in companions)
        if btn.char:
            items.append(d)
        else:
            scene_actions.append(d)

    items.sort(key=lambda b: (b["char"], b["order"]))
    scene_actions.sort(key=lambda b: (b["order"], b["event"]))
    story_alerts.sort(
        key=lambda a: (STORY_PRIORITY.get(a["category"], 99), not a["here"], a["order"], a["event"])
    )
    chars.sort(key=lambda c: c["char_id"])
    for c in chars:
        best_cat = None
        best_pri = 99
        for b in items:
            if b["char"] == c["char_id"] and b.get("category") in STORY_PRIORITY and b["available"]:
                pri = STORY_PRIORITY[b["category"]]
                if pri < best_pri:
                    best_pri = pri
                    best_cat = b["category"]
        c["story_badge"] = best_cat

    # 本地点可发起的约会：**必须带着她**（同行者）+ date_scene 指向当前地点。
    # 只"在场"不算——约会是同行之后的动作（ADR-0013 §5）。
    dates = [
        {**b, "scene": b["date_scene"]}
        for b in items
        if b.get("date_scene")
        and b["date_scene"] == scene_id
        and b["char"] in companions
    ]
    dates.sort(key=lambda b: b["order"])

    return {
        "scene": scene_info,
        "characters": chars,
        "buttons": items,
        "scene_actions": scene_actions,
        "dates": dates,
        "story_alerts": story_alerts,
        "companion": _companion_payload(bundle),
        "companions": _companions_payload(bundle),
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
    """按地点与时段推 BGM（实现见 scenes.push_scene_music，剧本移动/进 Hub 也走同一处）。"""
    tod = bundle.ctx.get_time_of_day().value if getattr(bundle, "ctx", None) else None
    push_scene_music(output, getattr(bundle, "scenes", None), scene_id, time_of_day=tod)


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
    if item is not None and not item.giftable:
        output.send({"type": "gift.result",
                     "payload": {"ok": False, "item": item_id, "name": item_name,
                                 "reason": f"{item_name}是重要纪念物，不能送出"}})
        return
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
        "ok": True, "char": char_id, "item": item_id, "name": item_name,
        "gain": gain, "relation": new_rel, "liked": liked,
        "gift_used": used + gain if budgeted else used,
        "gift_cap": GIFT_DAILY_CAP,
    }})
    _send_characters(bundle, output)
    _send_hub(bundle, output)


# 断线重连暂存会话（session_id → _SessionState）；未发送 session.hello 的连接退化为旧行为。
SESSION_TTL_SEC = 1800.0


@dataclass
class _SessionState:
    session_id: str
    saves_dir: str
    bundle: Any
    recorder: DialogueRecorder
    output: WSOutput
    executor: ThreadPoolExecutor
    persistent: bool = False
    started: bool = False
    in_narrative: bool = False
    active_event: str = ""
    event_finished: bool = False
    sender_task: Optional[asyncio.Task] = None
    disconnected_at: Optional[float] = None
    active_conn: str = ""
    max_morning_events: int = 2


_SESSIONS: Dict[str, _SessionState] = {}


def _session_key(saves_dir: str, session_id: str) -> str:
    return f"{Path(saves_dir).resolve()}::{session_id}"


def _prune_expired_sessions() -> None:
    now = time.monotonic()
    expired = [
        k for k, st in _SESSIONS.items()
        if st.disconnected_at is not None and (now - st.disconnected_at) > SESSION_TTL_SEC
    ]
    for k in expired:
        st = _SESSIONS.pop(k, None)
        if st is not None:
            st.bundle.scheduler.stop_all()
            st.executor.shutdown(wait=False)


async def handle_connection(
    websocket: Any,
    scripts_dir: str,
    characters_dir: str,
    saves_dir: str = "saves",
    debug_mode: bool = False,
) -> None:
    """单个 WS 连接的会话生命周期（支持 session.hello 断线/刷新重连恢复）。"""
    loop = asyncio.get_running_loop()
    output = WSOutput()
    queue: asyncio.Queue = asyncio.Queue()
    output.attach(loop, queue)
    sender_task = asyncio.create_task(_sender(websocket, queue))

    # 对话快照记录器（包装 output；控制类消息不进快照）
    recorder = DialogueRecorder(output)

    # 每连接初始实例（若 session.hello 命中已暂存的活跃会话，会无缝接管旧实例并销毁此临时实例）
    bundle = init_engine(recorder, scripts_dir=scripts_dir,
                         characters_dir=characters_dir, saves_dir=saves_dir,
                         debug_mode=debug_mode)

    # 每连接专属游戏线程池（单 worker）：脚本执行不可阻塞消息循环。
    # 关键：不 await —— 脚本会在 ask_choice 挂起等待输入，主循环必须继续
    # 接收 choice.made 才能 resolve_wait 恢复脚本。
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="game")
    conn_token = uuid.uuid4().hex
    session = _SessionState(
        session_id="",
        saves_dir=saves_dir,
        bundle=bundle,
        recorder=recorder,
        output=output,
        executor=executor,
        sender_task=sender_task,
        active_conn=conn_token,
    )
    active_game: Optional[Any] = None

    async for raw in websocket:
        try:
            msg = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("非法消息: %r", raw)
            continue
        mtype = msg.get("type", "")
        payload = msg.get("payload") or {}

        if mtype == "session.hello":
            _prune_expired_sessions()
            req_sid = str(payload.get("session_id", "") or "").strip()[:64]
            if not req_sid:
                req_sid = uuid.uuid4().hex
            skey = _session_key(saves_dir, req_sid)
            existing = _SESSIONS.get(skey)
            if existing is not None and existing is not session and existing.started:
                # 丢弃新连接刚建的空白实例，恢复先前的局内实例
                bundle.scheduler.stop_all()
                executor.shutdown(wait=False)
                if existing.sender_task is not None and not existing.sender_task.done():
                    existing.sender_task.cancel()
                session = existing
                bundle = existing.bundle
                recorder = existing.recorder
                output = existing.output
                executor = existing.executor
                session.active_conn = conn_token
                session.persistent = True
                session.disconnected_at = None
                session.sender_task = sender_task
                output.attach(loop, queue)

                pending_prompt = bundle.scheduler.get_pending_prompt()
                mode = "game" if (session.in_narrative or pending_prompt is not None) else "hub"
                output.send({
                    "type": "session.ready",
                    "payload": {
                        "session_id": req_sid,
                        "resumed": True,
                        "mode": mode,
                        "dialogue": recorder.snapshot() if mode == "game" else [],
                        "pending_prompt": pending_prompt,
                        "active_event": session.active_event,
                        "event_finished": session.event_finished,
                    },
                })
                _send_saves_list(bundle, output)
                bundle.api._push_status()
                _send_characters(bundle, output)
                _send_hub(bundle, output)
                if mode == "hub":
                    _send_background(bundle, output, bundle.ctx.get_location())
            else:
                session.session_id = req_sid
                session.active_conn = conn_token
                session.persistent = True
                session.disconnected_at = None
                _SESSIONS[skey] = session
                output.send({
                    "type": "session.ready",
                    "payload": {
                        "session_id": req_sid,
                        "resumed": False,
                        "mode": "main_menu",
                    },
                })
        elif mtype == "game.start":
            # 总是硬重置：reset_game 内部 stop_all 中止上一局挂起脚本
            from engine.bootstrap import reset_game

            session.started = True
            session.in_narrative = True
            session.active_event = "on_game_start"
            session.event_finished = False
            cur_session = session

            def start_new() -> None:
                reset_game(bundle)
                bundle.ctx.set_global_flag("pref", "max_morning_events", session.max_morning_events)
                recorder.begin()
                bundle.bus.emit("on_game_start")

            active_game = loop.run_in_executor(executor, start_new)

            def _on_intro_done(_fut: Any) -> None:
                # 序章（on_game_start）播完 → 通知前端回 Hub
                cur_session.event_finished = True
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
            # 返回主菜单或从对话退回 Hub：中止挂起脚本，释放单 worker executor。
            # 注意：enterHub() 也会发 game.abort，此处不得推 audio.music_stop（否则返回 Hub 会把音乐关掉）；
            # 返回主菜单的 BGM 切换由前端 returnToMainMenu() 负责。
            if payload.get("to_menu"):
                session.started = False
            session.in_narrative = False
            session.active_event = ""
            session.event_finished = False
            bundle.scheduler.stop_all()
            bundle.scheduler.reset_abort()
        elif mtype == "game.day_advance":
            # 日循环：day+1 → on_day_end → on_day_begin（日常事件触发点）
            blocked = _persist_blocked(bundle)
            if blocked:
                output.send({"type": "day.result",
                             "payload": {"ok": False, "reason": blocked}})
            else:
                session.started = True
                session.in_narrative = True
                session.active_event = "day_advance"
                session.event_finished = False
                cur_session = session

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
                    bundle.api.flush_due_days()
                    # 日常事件全部结束 → 通知前端回 Hub 并刷新
                    cur_session.event_finished = True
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
                    # 角色行动消耗一个时段（移动/购物/查看信息或声明 no_time_cost 不耗时）
                    if not getattr(btn, "no_time_cost", False):
                        _spend_time(bundle)
                    bundle.api._push_status()
                recorder.begin()
                session.started = True
                session.in_narrative = True
                session.active_event = event_name
                session.event_finished = False
                cur_session = session

                def run_event() -> None:
                    try:
                        if event_name == "custom:run_selftest":
                            bundle.bus.emit(event_name)
                        else:
                            ep = bundle.api.begin_event_step()
                            bundle.bus.emit(event_name)
                            bundle.api.flush_after_events(ep)
                    finally:
                        # 剧本（含阻塞交互）结束 → 通知前端回 Hub 并刷新按钮可用性
                        cur_session.event_finished = True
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
                    session.started = True
                    session.in_narrative = bool(bundle.save_manager._last_dialogue)
                    session.active_event = ""
                    session.event_finished = True
                    bundle.ctx.set_global_flag("pref", "max_morning_events", session.max_morning_events)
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
                    session.started = True
                    session.in_narrative = bool(bundle.save_manager._last_dialogue)
                    session.active_event = ""
                    session.event_finished = True
                    bundle.ctx.set_global_flag("pref", "max_morning_events", session.max_morning_events)
                    sync_companion_location(bundle)
                    _send_background(bundle, output, bundle.ctx.get_location())
                    bundle.api._push_status()
        elif mtype == "game.hub":
            # 前端进入 Hub 时拉取：角色卡片 + 行动按钮 + 可用性，并恢复当前地点 BGM
            # （事件专用曲结束后回 Hub 自动切回地点曲；同名曲目由前端去重，不会重头播）。
            # 同时清空对话快照 —— Hub 是"没有对话"的状态，此时存档不应
            # 记录上一个事件的对话（否则读档会莫名重放旧剧情）。
            session.started = True
            session.in_narrative = False
            session.active_event = ""
            session.event_finished = False
            recorder.begin()
            _send_hub(bundle, output)
            _send_scene_music(bundle, output, bundle.ctx.get_location())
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
            together_chars: list[str] = []
            # 「与她同寝 / 同时入寝」：需全员达到恋爱档好感 + 当前地点可睡觉
            if payload.get("together"):
                state = _sleep_together_state(bundle)
                if not state["ok"]:
                    output.send({"type": "sleep.result",
                                 "payload": {"ok": False, "together": True,
                                             "reason": state["reason"]}})
                    continue
                together_chars = list(state.get("chars") or [])
            if scenes is None or not scenes.can_sleep(current, bundle.ctx):
                output.send({"type": "sleep.result",
                             "payload": {"ok": False,
                                         "reason": f"{scenes.name_of(current) if scenes else '这里'}睡不着"}})
            else:
                session.started = True
                session.in_narrative = True
                session.active_event = "day_advance"
                session.event_finished = False
                cur_session = session

                def _char_color(cid: str) -> str:
                    return "pink" if cid == "reimu" else ("orange" if cid == "marisa" else "white")

                def _do_sleep_body(together_list: list[str]) -> None:
                    recorder.begin()
                    all_comps = bundle.ctx.get_companions()
                    parted_ids = [cid for cid in all_comps if cid not in together_list]
                    bg = scenes.background_of(current) if scenes else ""
                    # 先回执：前端据此切到叙事界面
                    output.send({"type": "sleep.result",
                                 "payload": {"ok": True, "together": bool(together_list)}})

                    stamina_penalty = 0

                    if parted_ids:
                        if bg:
                            output.send({"type": "ui.background_set",
                                         "payload": {"name": bg, "transition": "fade"}})
                        book = getattr(bundle, "companions", None)
                        cm = getattr(bundle, "character_model", None)
                        all_home = True
                        positions = ["center"] if len(parted_ids) == 1 else ["left", "right"]
                        for idx, pid in enumerate(parted_ids):
                            pch = bundle.ctx.get_character(pid)
                            pname = pch.name if pch else pid
                            tpl = cm.get_template(pid) if cm else None
                            phome = getattr(tpl, "base_location", "") if tpl else ""
                            if phome != current:
                                all_home = False
                            output.send({"type": "ui.character_show",
                                         "payload": {"char_id": pid,
                                                     "expression": "normal",
                                                     "position": positions[idx] if idx < len(positions) else "center"}})
                            parting = book.pick_sleep_parting(pid) if book else None
                            line = parting or "那我先回去了，明天见。"
                            output.send({"type": "ui.text",
                                         "payload": {"text": f"{pname}：{line}",
                                                     "color": _char_color(pid), "bold": False}})
                        if together_list:
                            narration = (
                                "目送暂时不便留宿的她离开后，屋里只剩下陪你过夜的人。"
                                if len(parted_ids) == 1
                                else "目送她们各自回去后，屋里只剩下留下来陪你的人。"
                            )
                            choice_label = "目送道别"
                        else:
                            narration = ("目送她们回屋歇下后，你也熄灯入睡。"
                                         if (len(parted_ids) > 1 and all_home)
                                         else ("目送她回屋歇下后，你也熄灯入睡。"
                                               if all_home
                                               else "目送她们离开后，你关好门熄灯睡下。"
                                               if len(parted_ids) > 1
                                               else "目送她离开后，你关好门熄灯睡下。"))
                            choice_label = "道别入睡"
                        output.send({"type": "ui.text",
                                     "payload": {"text": narration,
                                                 "color": "white", "bold": False}})
                        bundle.scheduler.ask_choice([choice_label])
                        output.send({"type": "ui.clear", "payload": {}})
                        for pid in parted_ids:
                            output.send({"type": "ui.character_hide",
                                         "payload": {"char_id": pid}})
                            release_one_companion(bundle, pid)

                    if len(together_list) == 1:
                        # 单人同寝：她留下过夜，第二天早晨强制叫醒
                        _mark_wake_targets(bundle, [together_list[0]])
                    elif len(together_list) >= 2:
                        # 多人同时入寝：按角色间容忍度/关系状态决定走直接共寝还是修罗场 QTE
                        c1, c2 = together_list[0], together_list[1]
                        ch1 = bundle.ctx.get_character(c1)
                        ch2 = bundle.ctx.get_character(c2)
                        n1 = ch1.name if ch1 else c1
                        n2 = ch2.name if ch2 else c2
                        p_state = bundle.ctx.get_pair_state(c1, c2)
                        p_tol = bundle.ctx.get_pair_tolerance(c1, c2)
                        if bg:
                            output.send({"type": "ui.background_set",
                                         "payload": {"name": bg, "transition": "fade"}})
                        output.send({"type": "ui.character_show",
                                     "payload": {"char_id": c1, "expression": "normal", "position": "left"}})
                        output.send({"type": "ui.character_show",
                                     "payload": {"char_id": c2, "expression": "normal", "position": "right"}})

                        if p_state == "harmonious":
                            output.send({"type": "ui.text",
                                         "payload": {"text": f"{n1}：今晚挤一挤倒也暖和，别抢被子就行。",
                                                     "color": _char_color(c1), "bold": False}})
                            output.send({"type": "ui.text",
                                         "payload": {"text": f"{n2}：少啰嗦啦，快躺下吧！",
                                                     "color": _char_color(c2), "bold": False}})
                            output.send({"type": "ui.text",
                                         "payload": {"text": "灯灭之后屋里安静下来，两边的呼吸都近在咫尺。",
                                                     "color": "white", "bold": False}})
                            bundle.scheduler.ask_choice(["一起入睡"])
                            _mark_wake_targets(bundle, together_list)
                        else:
                            output.send({"type": "ui.text",
                                         "payload": {"text": f"{n1}：等一下——她怎么也站在这儿？",
                                                     "color": _char_color(c1), "bold": False}})
                            output.send({"type": "ui.text",
                                         "payload": {"text": f"{n2}：喂，今晚到底留谁啊？",
                                                     "color": _char_color(c2), "bold": False}})
                            output.send({"type": "ui.text",
                                         "payload": {"text": "屋里的空气瞬间绷紧，必须立刻妥善作答。",
                                                     "color": "white", "bold": False}})
                            bundle.scheduler.ask_choice(["深吸一口气，开口圆场"])
                            qte_res = bundle.scheduler.ask_minigame("sleep_qte", {
                                "chars": [{"id": c1, "name": n1}, {"id": c2, "name": n2}],
                                "state": p_state,
                                "tolerance": p_tol,
                                "time_limit_ms": 5500 if p_state == "wary" else 9500,
                            })
                            if not isinstance(qte_res, dict):
                                qte_res = {}
                            wrong = _nonneg_int(qte_res.get("wrong", 0))
                            bias_a = _nonneg_int(qte_res.get("bias_a", 0))
                            bias_b = _nonneg_int(qte_res.get("bias_b", 0))
                            cancelled = bool(qte_res.get("cancelled", False))

                            is_penalty = cancelled or wrong >= 2 or (
                                p_state == "wary" and wrong >= 1 and bias_a == bias_b
                            )
                            if is_penalty:
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{n1}：……行了，你自己睡吧。",
                                                         "color": _char_color(c1), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{n2}：切，真没意思，我也走了！",
                                                         "color": _char_color(c2), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": "两扇门先后被合上，折腾一通后你疲惫地倒在床上。",
                                                         "color": "white", "bold": False}})
                                bundle.ctx.modify_pair_tolerance(c1, c2, -5)
                                stamina_penalty = 30
                                output.send({"type": "ui.text",
                                             "payload": {"text": "（安抚体力 -30　默契 -5；随眠恢复 40% 生命与体力）",
                                                         "color": "gray", "bold": False}})
                                release_companion(bundle)
                                bundle.scheduler.ask_choice(["独自入睡"])
                            elif bias_a != bias_b:
                                stay_id, leave_id = (c1, c2) if bias_a > bias_b else (c2, c1)
                                stay_name = n1 if stay_id == c1 else n2
                                leave_name = n2 if stay_id == c1 else n1
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{leave_name}：算了，我不在这儿碍眼，明天见。",
                                                         "color": _char_color(leave_id), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{stay_name}：……别管她了。关灯吧。",
                                                         "color": _char_color(stay_id), "bold": False}})
                                bundle.ctx.modify_character_relation(stay_id, 10)
                                new_tol = bundle.ctx.modify_pair_tolerance(c1, c2, 10)
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"（{stay_name}好感 +10　角色间容忍度 {new_tol}）",
                                                         "color": "gray", "bold": False}})
                                for cid in list(together_list):
                                    if cid != stay_id:
                                        release_one_companion(bundle, cid)
                                _mark_wake_targets(bundle, [stay_id])
                                bundle.scheduler.ask_choice(["熄灯入睡"])
                            elif p_state == "tolerant":
                                new_tol = bundle.ctx.modify_pair_tolerance(c1, c2, 45)
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{n1}：……只此一次，别乱动。",
                                                         "color": _char_color(c1), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{n2}：哼，那我就勉强留下来看着你吧。",
                                                         "color": _char_color(c2), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"（双方容忍度 +45 → {new_tol}）",
                                                         "color": "gray", "bold": False}})
                                _mark_wake_targets(bundle, together_list)
                                bundle.scheduler.ask_choice(["熄灯入睡"])
                            else:
                                new_tol = bundle.ctx.modify_pair_tolerance(c1, c2, 40)
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{n1}：今晚就算了，各自回去休息吧。",
                                                         "color": _char_color(c1), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"{n2}：行吧，看在你好好圆场的份上，明天见。",
                                                         "color": _char_color(c2), "bold": False}})
                                output.send({"type": "ui.text",
                                             "payload": {"text": f"（双方容忍度 +40 → {new_tol}）",
                                                         "color": "gray", "bold": False}})
                                release_companion(bundle)
                                bundle.scheduler.ask_choice(["道别入睡"])

                        output.send({"type": "ui.clear", "payload": {}})
                        output.send({"type": "ui.character_hide", "payload": {"char_id": c1}})
                        output.send({"type": "ui.character_hide", "payload": {"char_id": c2}})

                    # 睡觉结算：若存在惩罚先扣体力再恢复最大值的 40%（生命与体力同步恢复）
                    _apply_sleep_recovery(bundle.ctx, stamina_penalty=stamina_penalty)
                    bundle.api._push_status()
                    bundle.bus.emit("on_day_end")
                    # 推进一天 + 重置时段
                    bundle.ctx.set_day(bundle.ctx.get_day() + 1)
                    bundle.ctx.set_time_of_day("morning")
                    bundle.api._push_status()

                    # on_day_begin 会同步跑所有日常剧本，其中可能有 ask_choice 阻塞；
                    # 因此 event.done 必须放在后面 —— 玩家答完才会执行到这里，
                    # 前端才知道"这一天的事件播完了，可以返回 Hub"。
                    bundle.bus.emit("on_day_begin")
                    bundle.api.flush_due_days()
                    cur_session.event_finished = True
                    output.send({"type": "event.done",
                                 "payload": {"event": "day_advance"}})
                    # 不在这里推 hub：前端返回 Hub 时会主动拉（此刻数据可能已变）

                def do_sleep(together_list: list[str]) -> None:
                    try:
                        _do_sleep_body(together_list)
                    except ScriptAbortedError:
                        raise
                    except Exception:  # noqa: BLE001
                        logger.exception("睡觉流程异常")
                        if not cur_session.event_finished:
                            cur_session.event_finished = True
                            output.send({"type": "event.done",
                                         "payload": {"event": "day_advance"}})

                sleep_fut = loop.run_in_executor(executor, do_sleep, together_chars)
                sleep_fut.add_done_callback(_drain_future)
        elif mtype == "game.rest":
            scenes = getattr(bundle, "scenes", None)
            current = bundle.ctx.get_location()
            if scenes is not None and not scenes.can_rest(current):
                output.send({"type": "rest.result",
                             "payload": {"ok": False, "reason": "这里不适合休息"}})
            elif bundle.ctx.get_time_of_day().value == "night":
                output.send({"type": "rest.result",
                             "payload": {"ok": False, "reason": "已入夜，请睡觉进入明天"}})
            else:
                max_hp = bundle.ctx.get_player_stat("max_hp", 100)
                cur_hp = bundle.ctx.get_player_stat("hp", max_hp)
                max_stamina = bundle.ctx.get_player_stat("max_stamina", 100)
                cur_stamina = bundle.ctx.get_player_stat("stamina", max_stamina)
                next_hp = min(max_hp, cur_hp + math.ceil(max_hp * REST_RECOVERY_RATIO))
                next_stamina = min(max_stamina, cur_stamina + math.ceil(max_stamina * REST_RECOVERY_RATIO))
                bundle.ctx.set_player_stat("hp", next_hp)
                bundle.ctx.set_player_stat("stamina", next_stamina)
                nxt = _spend_time(bundle)
                bundle.api._push_status()
                output.send({"type": "rest.result", "payload": {
                    "ok": True,
                    "time_of_day": nxt,
                    "hp_delta": next_hp - cur_hp,
                    "stamina_delta": next_stamina - cur_stamina,
                }})
                _send_hub(bundle, output)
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
                    "giftable": bool(it.giftable) if it else True,
                    "usable": bool(it.usable) if it else False,
                    "use_event": it.use_event if it else "",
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
                item_name = it.name if it else item_id
                income = int((it.price if it else 0) * SELL_RATIO) * qty
                bundle.ctx.remove_item(item_id, qty)
                bundle.ctx.modify_player_stat("money", income)
                bundle.api._push_status()
                output.send({"type": "sell.result",
                             "payload": {"ok": True, "item": item_id, "name": item_name,
                                         "count": qty, "income": income,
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
            elif getattr(it, "use_event", ""):
                use_ev = it.use_event
                blocked = _persist_blocked(bundle)
                if blocked:
                    output.send({"type": "use.result",
                                 "payload": {"ok": False, "item": item_id,
                                             "name": it.name, "reason": blocked}})
                else:
                    applied = _apply_use_effects(bundle, it)
                    bundle.ctx.remove_item(item_id, 1)
                    bundle.api._push_status()
                    recorder.begin()
                    session.started = True
                    session.in_narrative = True
                    session.active_event = use_ev
                    session.event_finished = False
                    cur_session = session

                    def run_item_event() -> None:
                        try:
                            ep = bundle.api.begin_event_step()
                            bundle.bus.emit(use_ev)
                            bundle.api.flush_after_events(ep)
                        finally:
                            cur_session.event_finished = True
                            output.send({"type": "event.done",
                                         "payload": {"event": use_ev}})
                            _send_hub(bundle, output)
                            _send_characters(bundle, output)

                    output.send({"type": "use.result",
                                 "payload": {"ok": True, "item": item_id,
                                             "name": it.name,
                                             "changes": "，".join(applied) if applied else "展开记忆片段",
                                             "event": use_ev}})
                    item_fut = loop.run_in_executor(executor, run_item_event)
                    item_fut.add_done_callback(_drain_future)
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
                                 "payload": {"ok": True, "item": item_id, "name": it.name,
                                             "count": qty, "cost": total,
                                             "money": bundle.ctx.get_player_stat("money", 0)}})
                    _send_characters(bundle, output)
        elif mtype == "game.gift":
            handle_gift(bundle, output, payload)
        elif mtype == "game.companion_invite":
            # 邀请同行（ADR-0013 / TASK-013 多同行）：门槛 / 同场景 / 已在同行 都在 _invite_blocked 里判
            char_id = str(payload.get("char", ""))
            blocked = _invite_blocked(bundle, char_id)
            if blocked:
                output.send({"type": "companion.result",
                             "payload": {"ok": False, "action": "invite",
                                         "char": char_id, "reason": blocked}})
            else:
                bundle.ctx.add_companion(char_id)
                bundle.ctx.set_character_location(char_id, bundle.ctx.get_location())
                ch = bundle.ctx.get_character(char_id)
                output.send({"type": "companion.result", "payload": {
                    "ok": True, "action": "invite", "char": char_id,
                    "name": ch.name if ch else char_id,
                    "companion": _companion_payload(bundle),
                    "companions": _companions_payload(bundle),
                }})
                _send_hub(bundle, output)
                _send_characters(bundle, output)
        elif mtype == "game.companion_leave":
            # 结束同行：传 char 时只放回指定角色，不传时全员回各自 base_location
            target_char = str(payload.get("char", "") or "").strip()
            if target_char:
                if not bundle.ctx.is_companion(target_char):
                    output.send({"type": "companion.result",
                                 "payload": {"ok": False, "action": "leave",
                                             "char": target_char, "reason": "她没跟你在一起"}})
                else:
                    ch = bundle.ctx.get_character(target_char)
                    released = release_one_companion(bundle, target_char)
                    output.send({"type": "companion.result", "payload": {
                        "ok": True, "action": "leave", "char": released,
                        "name": ch.name if ch else released,
                        "companion": _companion_payload(bundle),
                        "companions": _companions_payload(bundle),
                    }})
                    _send_hub(bundle, output)
                    _send_characters(bundle, output)
            elif not bundle.ctx.get_companions():
                output.send({"type": "companion.result",
                             "payload": {"ok": False, "action": "leave",
                                         "reason": "现在没有同行者"}})
            else:
                released = release_companion(bundle)
                output.send({"type": "companion.result", "payload": {
                    "ok": True, "action": "leave", "char": released,
                    "companion": _companion_payload(bundle),
                    "companions": _companions_payload(bundle),
                }})
                _send_hub(bundle, output)
                _send_characters(bundle, output)
        elif mtype == "game.greet":
            # 点同行者头像 → 随机一句招呼（气泡）；台词由剧本/配置提供
            char_id = str(payload.get("char", ""))
            if not bundle.ctx.is_companion(char_id):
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
        elif mtype == "game.settings":
            raw_m = payload.get("max_morning_events", 2)
            try:
                val = int(raw_m)
            except (ValueError, TypeError):
                val = 2
            if val < 0:
                val = 0
            elif val > 10:
                val = 10
            session.max_morning_events = val
            bundle.ctx.set_global_flag("pref", "max_morning_events", val)
        else:
            logger.debug("未处理消息类型: %s", mtype)

    # 连接关闭：仅在当前连接仍是会话所有者时暂存或清理，防止旧连接误摘除已接管的新连接
    owns = session.active_conn == conn_token
    if owns and session.persistent and session.started:
        output.detach()
        session.disconnected_at = time.monotonic()
    elif owns:
        if session.session_id:
            close_key = _session_key(saves_dir, session.session_id)
            if _SESSIONS.get(close_key) is session:
                _SESSIONS.pop(close_key, None)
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
