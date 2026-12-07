"""引擎初始化（bootstrap）—— 组装全部核心模块（对齐 v1 bootstrap 职责）。

流程：角色加载 → 沙箱构建 → API 注入 → 剧本注册。
返回 EngineBundle 供测试与 ws_gateway/main 共用。
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from engine.api_bridge import LuaAPI
from engine.character_model import CharacterModel
from engine.event_bus import EventBus
from engine.game_context import GameContext, StatBlock
from engine.loader import ScenarioLoader
from engine.catalog import Catalog
from engine.companion import CompanionBook
from engine.scenes import SceneRegistry, push_scene_music
from engine.sandbox import LuaSandbox
from engine.settings import GameSettings
from engine.script_runner import ScriptScheduler, UIOutput

logger = logging.getLogger(__name__)


@dataclass
class EngineBundle:
    bus: EventBus
    ctx: GameContext
    sandbox: LuaSandbox
    scheduler: ScriptScheduler
    api: LuaAPI
    output: UIOutput
    character_model: CharacterModel
    save_manager: Any = None
    hub_buttons: Any = None
    scenes: Any = None
    catalog: Any = None
    settings: Any = None
    companions: Any = None


def _apply_characters(ctx: GameContext, cm: CharacterModel) -> None:
    for template in cm.load_all().values():
        data = cm.apply_template(template)
        ch = ctx.add_character(data["id"], data["name"])
        ch.title = data.get("title", "")
        ch.tags = list(data.get("tags", []))
        ch.favorite_items = list(data.get("favorite_items", []))
        ch.stats = StatBlock.from_dict(data["stats"])
        ch.relation = data["relation"]
        ch.location = data["location"]
        for key, value in data["flags"].items():
            ctx.set_character_flag(data["id"], key, value)


def sync_companion_location(bundle: "EngineBundle") -> None:
    """让所有同行者跟着玩家走（移动 / 回家 / 读档 / 剧本改地点都要调）。"""
    valid: list[str] = []
    loc = bundle.ctx.get_location()
    for cid in bundle.ctx.get_companions():
        ch = bundle.ctx.get_character(cid)
        if ch is None:
            continue
        ch.location = loc
        valid.append(cid)
    if valid != bundle.ctx.get_companions():
        bundle.ctx.set_companions(valid)


def release_one_companion(bundle: "EngineBundle", char_id: str) -> str:
    """结束指定角色的同行：她回自己的 base_location，返回被放开的角色 id。"""
    cid = str(char_id or "").strip()
    if not cid or not bundle.ctx.is_companion(cid):
        return ""
    ch = bundle.ctx.get_character(cid)
    if ch is not None:
        template = bundle.character_model.get_template(cid)
        home = getattr(template, "base_location", "") if template else ""
        ch.location = home or ch.location
    bundle.ctx.remove_companion(cid)
    return cid


def release_companion(bundle: "EngineBundle") -> str:
    """结束全部同行：各自回 base_location，返回首个被放开的角色 id。"""
    companions = bundle.ctx.get_companions()
    if not companions:
        return ""
    first = companions[0]
    for cid in companions:
        release_one_companion(bundle, cid)
    bundle.ctx.set_companions([])
    return first


def _apply_start_state(ctx: GameContext, settings: Optional[GameSettings]) -> None:
    """把配置里的新游戏初始状态写到 ctx（缺省与旧硬编码一致：day1/morning/home）。"""
    if settings is None:
        return
    ctx.set_day(settings.start_day)
    ctx.set_time_of_day(settings.start_time_of_day)
    ctx.set_location(settings.start_location)


def reset_game(bundle: "EngineBundle") -> None:
    """开始新游戏：重置全部状态 + 重载角色 + 解除中止标志。

    单连接可能多次 game.start，必须重置否则 flag 残留导致剧本不再触发。
    初始天数/时段/地点来自 Data/config/game_settings.yaml 的 game.start_*
    （没配就用 1 / morning / home，与接入配置前完全一致）。
    """
    bundle.scheduler.stop_all()  # 中止上一局残留的挂起脚本（若有）
    bundle.ctx.reset()
    _apply_start_state(bundle.ctx, getattr(bundle, "settings", None))
    _apply_characters(bundle.ctx, bundle.character_model)
    bundle.scheduler.reset_abort()
    logger.info(
        "新游戏：状态已重置（day=%s time=%s location=%s）",
        bundle.ctx.get_day(), bundle.ctx.get_time_of_day().value, bundle.ctx.get_location(),
    )


def init_engine(
    output: UIOutput,
    scripts_dir: Any = "data/scenarios",
    characters_dir: Any = "data/characters",
    saves_dir: Any = "saves",
    debug_mode: bool = False,
    scenes_config: Any = None,
    settings_config: Any = None,
) -> EngineBundle:
    """构建完整引擎（不含 WS/网络，output 由调用方注入）。"""
    bus = EventBus()
    ctx = GameContext()
    cm = CharacterModel(Path(characters_dir))
    _apply_characters(ctx, cm)
    logger.info("角色已加载: %s", list(ctx.get_all_characters().keys()))

    sandbox = LuaSandbox()
    scheduler = ScriptScheduler(bus, sandbox, ctx, output, scripts_dir=Path(scripts_dir))
    api = LuaAPI(scheduler, ctx, bus, debug_mode=debug_mode, sandbox=sandbox)
    sandbox.inject_api(api.build_env())

    loader = ScenarioLoader(sandbox, bus, Path(scripts_dir))
    loaded = loader.load_all()
    logger.info("剧本已注册: %s", loaded)

    from engine.save_manager import SaveManager

    save_manager = SaveManager(bus, ctx, base_dir=Path(saves_dir))

    # 场景配置默认跟随 characters_dir 推导（scripts/characters 都是绝对路径，
    # 不能依赖当前工作目录 —— 生产里工作目录是 backend/）。
    config_dir = Path(characters_dir).parent / "config"
    if scenes_config is None:
        scenes_config = config_dir / "scenes.yaml"
    if settings_config is None:
        settings_config = config_dir / "game_settings.yaml"

    settings = GameSettings.load(Path(settings_config))
    _apply_start_state(ctx, settings)

    bundle = EngineBundle(
        bus=bus, ctx=ctx, sandbox=sandbox,
        scheduler=scheduler, api=api, output=output,
        character_model=cm, save_manager=save_manager,
        hub_buttons=loader.hub_buttons,
        scenes=SceneRegistry(Path(scenes_config)),
        catalog=Catalog(
            Path(characters_dir).parent / "items" / "items.yaml",
            Path(characters_dir).parent / "shops" / "shops.yaml",
        ),
        settings=settings,
    )
    # 同行者台词库：剧本提供优先，Data/config/companion.yaml 占位兜底（ADR-0013）
    bundle.companions = CompanionBook(config_dir / "companion.yaml")
    for char_id, lines in loader.companion_greetings.items():
        bundle.companions.add_scenario_lines(char_id, lines)
    for char_id, lines in loader.companion_sleep_partings.items():
        bundle.companions.add_scenario_sleep_lines(char_id, lines)

    # 剧本里 world.set_location 之后要做两件系统动作：
    #   ① 同行者跟着走；② 按新地点推 BGM（剧本不必自己播歌）
    def _on_script_location(old: str, new: str) -> None:
        sync_companion_location(bundle)
        push_scene_music(output, bundle.scenes, new)

    api.location_hook = _on_script_location

    # status.sync 用中文地点名（存档/状态栏不再显示 hakurei_shrine 这种 id）
    bundle.api.scene_names = bundle.scenes.name_of
    # 互动历史记录用中文物品名（glowing_mushroom → 发光蘑菇）
    bundle.api.item_names = bundle.catalog.item_name
    if not bundle.scenes.exists(settings.start_location):
        # 配置写错地点时明确报出来，否则玩家会落在"未知地点"（Hub 无角色/无移动）
        logger.warning(
            "game.start_location=%s 不在场景表里（可用: %s）",
            settings.start_location, bundle.scenes.all_ids(),
        )
    # on_day_begin 动态调度：偏好/好感/留宿优先级排序 + 离地早停 + 当天多次触发防重入
    def _day_begin_pre(ev_ctx: Any) -> None:
        ev_ctx.data["start_location"] = ctx.get_location()
        api.morning_pause_on_clear = True

    def _day_begin_sort(subs: list, ev_ctx: Any) -> list:
        day = ctx.get_day()
        wake_set: set[str] = set()
        if ctx.get_global_flag("daily", "wake_day", 0) == day:
            wt_single = str(ctx.get_global_flag("daily", "wake_target", "") or "").strip()
            if wt_single:
                wake_set.add(wt_single)
            wt_multi = str(ctx.get_global_flag("daily", "wake_targets", "") or "").strip()
            if wt_multi:
                for x in wt_multi.split(","):
                    sx = x.strip()
                    if sx:
                        wake_set.add(sx)
        mode = str(ctx.get_global_flag("pref", "event_priority_mode", "preference") or "preference")
        pref_char = str(ctx.get_global_flag("pref", "preferred_char", "") or "")

        def _sort_key(idx: int, sub: Any) -> tuple:
            if not sub.meta.get("is_morning"):
                return (sub.priority.value, 0, 0, 0, 0, -idx)
            cid = str(sub.meta.get("char", "") or "")
            in_wake = 1 if cid in wake_set else 0
            rel = ctx.get_character_relation(cid) if cid else 0
            raw_w = ctx.get_global_flag("pref", f"weight_{cid}", 0) if cid else 0
            try:
                weight = int(raw_w or 0)
            except (ValueError, TypeError):
                weight = 0
            if mode == "relation":
                primary, secondary = rel + weight, 0
            elif mode == "random":
                primary, secondary = 0, 0
            else:
                primary = 1 if (pref_char and cid == pref_char) else 0
                secondary = rel + weight
            return (sub.priority.value, 1, in_wake, primary, secondary, random.random())

        pairs = [(_sort_key(i, s), s) for i, s in enumerate(subs)]
        pairs.sort(key=lambda item: item[0], reverse=True)
        return [s for _, s in pairs]

    def _day_begin_post(_sub: Any, ev_ctx: Any) -> None:
        start_loc = ev_ctx.data.get("start_location")
        if start_loc and ctx.get_location() != start_loc:
            ev_ctx.stop_propagation()

    def _day_begin_finish(ev_ctx: Any) -> None:
        api.morning_pause_on_clear = False
        if getattr(ev_ctx, "_aborted", False):
            return
        day = ctx.get_day()
        if (
            ctx.get_global_flag("daily", "morning_count_day", 0) == day
            and int(ctx.get_global_flag("daily", "morning_count", 0) or 0) > 0
        ):
            ctx.set_global_flag("daily", "morning_done", day)

    bus.set_event_hooks(
        "on_day_begin",
        pre_fn=_day_begin_pre,
        sort_fn=_day_begin_sort,
        post_fn=_day_begin_post,
        finish_fn=_day_begin_finish,
    )

    logger.info("全局配置: %s", settings.to_dict())
    return bundle
