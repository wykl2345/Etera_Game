"""游戏全局配置（Data/config/game_settings.yaml）—— 只接「引擎真正消费」的字段。

背景：这份 YAML 长期没有任何代码读取，却写着 `max_relation: 100`、
`time.actions_per_day: 3`、`start_location: hakurei_shrine` 等与实现不符的值 ——
改它不会生效，反而会让读文档的人误判规则（详见 ADR-0012 与
`docs/planning/2026-11-14-引擎一致性审计.md`）。

现在只接入三项新游戏初始状态，且**缺省值与接入前的硬编码完全一致**
（day=1 / morning / home），所以行为零变化，只是把常量搬到数据文件：

    game:
      start_day: 1
      start_time_of_day: morning
      start_location: home

文件里其余字段（标题、描述、time_points 展示名等）引擎不读取；要接新字段时，
必须同时改本模块 + 在 ADR/审计文档里登记，否则不许留"看起来能配"的死配置。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from engine.game_context import TimeOfDay

logger = logging.getLogger(__name__)

# 与接入前的 GameContext.reset() 硬编码保持一致（改这里等于改"新游戏从哪开始"）
DEFAULT_START_DAY = 1
DEFAULT_START_TIME_OF_DAY = TimeOfDay.MORNING.value
DEFAULT_START_LOCATION = "home"

_VALID_TIMES = {t.value for t in TimeOfDay}


@dataclass
class GameSettings:
    """引擎读取的全局配置子集（全部有安全默认值）。"""

    start_day: int = DEFAULT_START_DAY
    start_time_of_day: str = DEFAULT_START_TIME_OF_DAY
    start_location: str = DEFAULT_START_LOCATION

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "GameSettings":
        """读配置；文件缺失或解析失败时整体退回默认值（不阻断启动）。"""
        defaults = cls()
        if path is None:
            return defaults
        path = Path(path)
        if not path.exists():
            logger.info("全局配置不存在，使用默认值: %s", path)
            return defaults
        try:
            import yaml

            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as exc:  # noqa: BLE001 - 坏配置不该拦启动
            logger.warning("全局配置解析失败，使用默认值 %s: %s", path, exc)
            return defaults
        if not isinstance(raw, dict):
            logger.warning("全局配置格式错误（应为字典），使用默认值: %s", path)
            return defaults

        game = raw.get("game")
        if not isinstance(game, dict):
            return defaults

        start_day = _as_day(game.get("start_day"), defaults.start_day, path)
        start_time = _as_time(game.get("start_time_of_day"), defaults.start_time_of_day, path)
        start_location = _as_location(game.get("start_location"), defaults.start_location, path)
        return cls(
            start_day=start_day,
            start_time_of_day=start_time,
            start_location=start_location,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "start_day": self.start_day,
            "start_time_of_day": self.start_time_of_day,
            "start_location": self.start_location,
        }


def _as_day(value: Any, fallback: int, path: Path) -> int:
    if value is None:
        return fallback
    try:
        day = int(value)
    except (TypeError, ValueError):
        logger.warning("game.start_day 非法（%r），回退 %d: %s", value, fallback, path)
        return fallback
    if day < 1:
        logger.warning("game.start_day 必须 ≥ 1（收到 %d），回退 %d: %s", day, fallback, path)
        return fallback
    return day


def _as_time(value: Any, fallback: str, path: Path) -> str:
    if value is None:
        return fallback
    text = str(value).strip().lower()
    if text not in _VALID_TIMES:
        logger.warning(
            "game.start_time_of_day 非法（%r，可选 %s），回退 %s: %s",
            value, "/".join(sorted(_VALID_TIMES)), fallback, path,
        )
        return fallback
    return text


def _as_location(value: Any, fallback: str, path: Path) -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    if not text:
        logger.warning("game.start_location 为空，回退 %s: %s", fallback, path)
        return fallback
    return text
