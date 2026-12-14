"""Scenario 加载器 —— 扫描 Data/scenarios/ 递归注册剧本（对齐 v1 机制）。

每个 .lua 文件执行顶层代码（注册 Event.on 回调到事件总线），
剧情体在事件触发时由游戏线程执行。
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.event_bus import EventPriority
from engine.sandbox import ScriptValidator

logger = logging.getLogger(__name__)


@dataclass
class HubButton:
    """剧本在 Hub（行动枢纽）上注册的入口按钮。

    剧本返回表声明：
        hub = {
            char = "reimu",                      -- 归属角色（决定显示在哪张角色卡下）
            label = "聊聊",                       -- 按钮文案
            order = 10,                          -- 排序（小在前，默认 100）
            require_flag = "story.intro_completed",  -- 可选：需要某 flag（"ns.key"）
            require_relation = 10,               -- 可选：需要该角色好感 ≥ N
        }
    event 由剧本的 on_event 决定（点按钮即 emit 该事件）。
    """

    char: str = ""
    label: str = ""
    event: str = ""
    order: int = 100
    source: str = ""
    require_flag: Any = None
    require_relation: Optional[int] = None
    # 该 flag 为真时按钮直接隐藏（一次性剧情用：做完就不再显示入口）
    hide_flag: Optional[str] = None
    # 消耗体力：不足则按钮变灰；执行后由引擎扣除（剧本不必再扣）
    stamina_cost: int = 0
    # 每天可用次数上限（0 = 不限）；用完变灰，跨天自动重置
    daily_limit: int = 0
    # 条件：仅在指定时段出现（morning/afternoon/evening/night/dawn，空 = 不限）
    require_time: str = ""
    # 条件：天数下限（0 = 不限）
    require_day_min: int = 0
    # 条件：仅在指定地点出现（空列表 = 不限；配合无 char 声明可注册地点动作）
    require_scene: List[str] = field(default_factory=list)
    # 条件：同行者声明式门槛（None = 不限；true = 需同行；false = 需未同行；"reimu"/{"reimu"} = 需指定角色同行）
    require_companion: Any = None
    # 约会入口：脚本开场所在的地点 id（不是目的地）。非空表示"这是一个约会"，
    # 前端会把它从角色行动列表移到主角行动栏的「约会」高亮按钮上（ADR-0013）。
    date_scene: str = ""
    # 是否跳过时段推进（对话与剧情默认不耗时，行动与约会默认耗时；显式声明优先）
    no_time_cost: bool = False
    # Hub 语义分类（main_story/arc_story/daily_story/date/dialogue/action/system 等）
    category: str = ""
    # 所属中长篇名称（用于提示框与按钮分组副标题）
    arc_title: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "char": self.char,
            "label": self.label,
            "event": self.event,
            "order": self.order,
            "require_flag": (
                list(self.require_flag)
                if isinstance(self.require_flag, list)
                else self.require_flag
            ),
            "require_relation": self.require_relation,
            "hide_flag": self.hide_flag,
            "stamina_cost": self.stamina_cost,
            "daily_limit": self.daily_limit,
            "require_time": self.require_time,
            "require_day_min": self.require_day_min,
            "require_scene": list(self.require_scene),
            "require_companion": (
                list(self.require_companion)
                if isinstance(self.require_companion, list)
                else self.require_companion
            ),
            "date_scene": self.date_scene,
            "no_time_cost": self.no_time_cost,
            "category": self.category,
            "arc_title": self.arc_title,
        }


class ScenarioLoader:
    def __init__(self, sandbox: Any, event_bus: Any, scripts_dir: Path) -> None:
        self._sandbox = sandbox
        self._bus = event_bus
        self.scripts_dir = Path(scripts_dir)
        # 剧本注册的 Hub 按钮（按 order 排序后供前端使用）
        self.hub_buttons: List[HubButton] = []
        # 剧本提供的同行者打招呼与睡前道别台词：{char_id: [line, ...]}（ADR-0013）
        self.companion_greetings: Dict[str, List[str]] = {}
        self.companion_sleep_partings: Dict[str, List[str]] = {}

    def load_all(self) -> List[str]:
        """扫描并注册全部剧本，返回成功注册的相对路径列表。"""
        if not self.scripts_dir.exists():
            logger.warning("剧本目录不存在: %s", self.scripts_dir)
            return []
        loaded: List[str] = []
        for path in sorted(self.scripts_dir.rglob("*.lua")):
            rel = path.relative_to(self.scripts_dir).as_posix()
            try:
                code = path.read_text(encoding="utf-8")
            except OSError as exc:
                logger.warning("读取剧本失败 %s: %s", rel, exc)
                continue
            ok, err = ScriptValidator.validate(code)
            if not ok:
                logger.warning("剧本被安全校验拒绝 %s: %s", rel, err)
                continue
            try:
                result = self._sandbox.execute(code)
            except Exception as exc:  # noqa: BLE001
                logger.warning("剧本注册失败 %s: %s", rel, exc)
                continue
            # 剧本返回表结构：{ on_event = "...", execute = function() ... end }
            if result is None:
                logger.warning("剧本未返回 table，跳过: %s", rel)
                continue
            try:
                on_event = result["on_event"]
                execute_fn = result["execute"]
            except (KeyError, TypeError):
                try:
                    on_event = result.on_event
                    execute_fn = result.execute
                except AttributeError:
                    logger.warning("剧本返回格式无效（缺少 on_event/execute）: %s", rel)
                    continue
            if not on_event or not execute_fn:
                logger.warning("剧本缺少 on_event/execute: %s", rel)
                continue
            priority = self._read_priority(result, rel)
            parts = rel.split("/")
            is_morning = (
                len(parts) == 3
                and parts[0] == "characters"
                and parts[2] == "morning.lua"
            )
            meta = {
                "script": rel,
                "char": parts[1] if is_morning else "",
                "is_morning": is_morning,
            }
            self._bus.subscribe(str(on_event), execute_fn, priority=priority, meta=meta)

            hub = self._read_hub(result, str(on_event), rel)
            if hub is not None:
                self.hub_buttons.append(hub)
                logger.info("  Hub 按钮: [%s] %s → %s", hub.char, hub.label, hub.event)
            self._read_companion(result, rel)
            loaded.append(rel)
            logger.info("[✓] 已注册剧本: %s → %s", rel, on_event)
        return loaded

    @staticmethod
    def _read_priority(result: Any, rel: str) -> EventPriority:
        """读取剧本可选的 priority 字段（low/normal/high/critical）。

        同一事件有多个剧本时按优先级降序执行，同优先级保持注册（文件名）顺序。
        用途：早晨问候这类"每天开场"的剧本要排在随机事件之前。
        """
        raw = None
        try:
            raw = result["priority"]
        except (KeyError, TypeError):
            raw = getattr(result, "priority", None)
        if not raw:
            return EventPriority.NORMAL
        name = str(raw).strip().lower()
        mapping = {
            "low": EventPriority.LOW,
            "normal": EventPriority.NORMAL,
            "high": EventPriority.HIGH,
            "critical": EventPriority.CRITICAL,
        }
        if name not in mapping:
            logger.warning("剧本 priority 非法（%s）: %s，按 normal 处理", name, rel)
            return EventPriority.NORMAL
        return mapping[name]

    @staticmethod
    def _hub_get(hub: Any, key: str, default: Any = None) -> Any:
        """从 Lua table / dict 读字段（lupa 两种访问都支持，按需回退）。"""
        try:
            value = hub[key]
            if value is not None:
                return value
        except (KeyError, TypeError, IndexError):
            pass
        return getattr(hub, key, default)

    def _read_hub(self, result: Any, on_event: str, rel: str) -> Optional[HubButton]:
        """读取剧本可选的 hub 字段；未声明则返回 None。"""
        try:
            hub = result["hub"]
        except (KeyError, TypeError):
            hub = getattr(result, "hub", None)
        if not hub:
            return None

        char = self._hub_get(hub, "char") or ""
        label = self._hub_get(hub, "label")
        require_scene = self._parse_scene_list(self._hub_get(hub, "require_scene", None))
        if not label:
            logger.warning("剧本 hub 声明缺少 label: %s", rel)
            return None
        if not char and not require_scene:
            logger.warning("剧本 hub 声明缺少 char（且未声明 require_scene）: %s", rel)
            return None

        order = self._hub_get(hub, "order", 100)
        try:
            order = int(order)
        except (TypeError, ValueError):
            order = 100

        hide_flag = self._hub_get(hub, "hide_flag")
        date_scene = self._hub_get(hub, "date_scene", "") or ""

        def _int_field(key: str) -> int:
            raw = self._hub_get(hub, key, 0)
            try:
                return max(0, int(raw or 0))
            except (TypeError, ValueError):
                return 0

        stamina_cost = _int_field("stamina_cost")
        daily_limit = _int_field("daily_limit")
        require_day_min = _int_field("require_day_min")
        require_time = self._hub_get(hub, "require_time", "") or ""
        require_flag = self._parse_flag_req(self._hub_get(hub, "require_flag"))
        require_companion = self._parse_companion_req(self._hub_get(hub, "require_companion", None))
        raw_cat = str(self._hub_get(hub, "category", "") or "").strip()
        category = raw_cat or self._infer_category(on_event, str(date_scene))
        arc_title = str(self._hub_get(hub, "arc_title", "") or "").strip()
        raw_ntc = self._hub_get(hub, "no_time_cost", None)
        if raw_ntc is not None:
            no_time_cost = bool(raw_ntc)
        else:
            no_time_cost = category in {
                "dialogue", "main_story", "arc_story", "daily_story", "system",
            }
        require_relation = self._hub_get(hub, "require_relation")
        try:
            require_relation = (
                int(require_relation) if require_relation is not None else None
            )
        except (TypeError, ValueError):
            require_relation = None

        return HubButton(
            char=str(char),
            label=str(label),
            event=on_event,
            order=order,
            source=rel,
            require_flag=require_flag,
            require_relation=require_relation,
            hide_flag=str(hide_flag) if hide_flag else None,
            stamina_cost=stamina_cost,
            daily_limit=daily_limit,
            require_time=str(require_time),
            require_day_min=require_day_min,
            require_scene=require_scene,
            require_companion=require_companion,
            date_scene=str(date_scene),
            no_time_cost=no_time_cost,
            category=category,
            arc_title=arc_title,
        )

    @staticmethod
    def _infer_category(on_event: str, date_scene: str) -> str:
        """按约定事件名自动归类（不改受保护 story_01~04 文件也能准确识别主线与不耗时）。"""
        if date_scene:
            return "date"
        if on_event.startswith("dialogue:"):
            return "dialogue"
        if re.match(r"^story:[a-z0-9_]+_0[1-4]$", on_event):
            return "main_story"
        if on_event.startswith("story:"):
            return "daily_story"
        if on_event == "action:scene_love_fairy":
            return "system"
        return "action"

    @staticmethod
    def _parse_flag_req(raw: Any) -> Any:
        if not raw:
            return None
        if isinstance(raw, str):
            s = raw.strip()
            return s or None
        values = getattr(raw, "values", None)
        seq = list(values()) if callable(values) else (raw if isinstance(raw, (list, tuple, set)) else [raw])
        out = [str(x).strip() for x in seq if str(x).strip()]
        if not out:
            return None
        return out[0] if len(out) == 1 else out

    @staticmethod
    def _parse_companion_req(raw: Any) -> Any:
        if raw is None:
            return None
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            s = raw.strip()
            return [s] if s else None
        values = getattr(raw, "values", None)
        seq = list(values()) if callable(values) else (raw if isinstance(raw, (list, tuple, set)) else [raw])
        out = [str(x).strip() for x in seq if str(x).strip()]
        return out or None

    @staticmethod
    def _parse_scene_list(raw: Any) -> List[str]:
        if not raw:
            return []
        if isinstance(raw, str):
            s = raw.strip()
            return [s] if s else []
        values = getattr(raw, "values", None)
        seq = list(values()) if callable(values) else (raw if isinstance(raw, (list, tuple, set)) else [raw])
        return [str(x).strip() for x in seq if str(x).strip()]

    def _read_companion(self, result: Any, rel: str) -> None:
        """读取剧本可选的 companion 表，收集同行者打招呼与睡前道别台词（ADR-0013）。

            companion = {
                char = "reimu",
                greetings = { "……有事？", "走快点。" },
                sleep_partings = { "早点睡。我先回去了。" },
            }

        台词属剧情文本，由文本线写在剧本里；引擎侧 `Data/config/companion.yaml`
        只是占位兜底。
        """
        try:
            spec = result["companion"]
        except (KeyError, TypeError):
            spec = getattr(result, "companion", None)
        if not spec:
            return
        char_id = self._hub_get(spec, "char")
        if not char_id:
            logger.warning("剧本 companion 声明缺少 char: %s", rel)
            return

        def _extract_lines(field_name: str) -> List[str]:
            raw_lines = self._hub_get(spec, field_name, None)
            if not raw_lines:
                return []
            values = getattr(raw_lines, "values", None)
            texts = list(values()) if callable(values) else list(raw_lines)
            return [str(x).strip() for x in texts if str(x).strip()]

        cleaned = _extract_lines("greetings")
        if cleaned:
            self.companion_greetings[str(char_id)] = cleaned
            logger.info("  %s 的同行者台词 %d 条（%s）", char_id, len(cleaned), rel)

        partings = _extract_lines("sleep_partings")
        if partings:
            self.companion_sleep_partings[str(char_id)] = partings
            logger.info("  %s 的同行道别台词 %d 条（%s）", char_id, len(partings), rel)

    def list_scripts(self) -> List[str]:
        if not self.scripts_dir.exists():
            return []
        return [str(p.relative_to(self.scripts_dir)) for p in self.scripts_dir.rglob("*.lua")]
