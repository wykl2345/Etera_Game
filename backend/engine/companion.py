"""同行者（Companion）—— 邀约同行、打招呼台词库、同寝规则。

规则数值的**唯一定义处**（ADR-0013）：

- `COMPANION_MIN_RELATION = 350`（友人档）：低于此不能邀请同行。
- `SLEEP_TOGETHER_MIN_RELATION = 1050`（恋爱档）：可以「同寝」；
  第二天早晨由她叫醒（引擎写 `daily.wake_target` / `daily.wake_day`，
  剧本据此跳过概率判定，见 `Data/scenarios/characters/*/morning.lua`）。

剧本引用这两个数时用 `data.get_relation()` 比较，注释里标注「ADR-0013」即可 ——
Lua 侧读不到 Python 常量，故脚本里出现字面值；改数值时两处一起改
（`backend/tests/test_companion.py::TestThresholdsSync` 会盯着）。

台词（点同行者头像的气泡）：优先级 **剧本 companion 表 > 本文件的占位库**。
占位句只是让机制先跑通，文本线接管后请把台词写进剧本
`companion = { char = "reimu", greetings = { … } }`，本文件对应条目可删。
"""
from __future__ import annotations

import logging
import random
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.protocol import COMPANION_MIN_RELATION, SLEEP_TOGETHER_MIN_RELATION

logger = logging.getLogger(__name__)

# 好感门槛来自唯一事实来源 protocol/ws_schema.json（与 ADR-0013、两个 morning.lua 保持一致）

# 同寝后第二天早晨的强制叫醒：引擎写入这两个 flag，剧本读取
WAKE_TARGET_KEY = "wake_target"
WAKE_DAY_KEY = "wake_day"

# 角色间容忍度与关系状态阶段（TASK-013：多人同行/同时入寝）
PAIR_TOLERANT_MIN = 100
PAIR_HARMONIOUS_MIN = 250
PAIR_STATES = ("wary", "tolerant", "harmonious")
PAIR_STATE_LABELS = {
    "wary": "警惕",
    "tolerant": "默许",
    "harmonious": "融洽",
}


def pair_state_for_tolerance(tolerance: int) -> str:
    """根据容忍度数值推算默认角色间关系状态。"""
    if tolerance >= PAIR_HARMONIOUS_MIN:
        return "harmonious"
    if tolerance >= PAIR_TOLERANT_MIN:
        return "tolerant"
    return "wary"


class CompanionBook:
    """打招呼台词库：剧本提供优先，配置占位兜底，随机且尽量不连续重复。"""

    def __init__(self, config_path: Any = None) -> None:
        self._scenario: Dict[str, List[str]] = {}
        self._config: Dict[str, List[str]] = {}
        self._last: Dict[str, str] = {}
        self._sleep_scenario: Dict[str, List[str]] = {}
        self._sleep_config: Dict[str, List[str]] = {}
        self._last_sleep: Dict[str, str] = {}
        self.config_path = Path(config_path) if config_path else None
        if self.config_path is not None:
            self.load_config(self.config_path)

    # ── 加载 ──────────────────────────────────────────────────
    def load_config(self, path: Path) -> int:
        """读 Data/config/companion.yaml 的 greet 与 sleep_parting 段（缺失/损坏不阻断启动）。"""
        path = Path(path)
        if not path.exists():
            logger.info("同行者台词配置不存在（点头像不会有气泡）: %s", path)
            return 0
        try:
            import yaml

            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as exc:  # noqa: BLE001
            logger.warning("同行者台词配置解析失败 %s: %s", path, exc)
            return 0
        if not isinstance(raw, dict):
            return 0
        count = 0
        greet = raw.get("greet")
        if isinstance(greet, dict):
            for char_id, lines in greet.items():
                texts = _clean_lines(lines)
                if texts:
                    self._config[str(char_id)] = texts
                    count += len(texts)
        parting = raw.get("sleep_parting")
        if isinstance(parting, dict):
            for char_id, lines in parting.items():
                texts = _clean_lines(lines)
                if texts:
                    self._sleep_config[str(char_id)] = texts
                    count += len(texts)
        logger.info("同行者台词已加载: %d 条（%s）", count, list(self._config))
        return count

    def add_scenario_lines(self, char_id: str, lines: Any) -> int:
        """剧本声明的打招呼台词（覆盖配置占位）。"""
        texts = _clean_lines(lines)
        if not texts:
            return 0
        self._scenario[str(char_id)] = texts
        logger.info("剧本提供 %s 的同行者台词 %d 条", char_id, len(texts))
        return len(texts)

    def add_scenario_sleep_lines(self, char_id: str, lines: Any) -> int:
        """剧本声明的睡前道别台词（覆盖配置占位）。"""
        texts = _clean_lines(lines)
        if not texts:
            return 0
        self._sleep_scenario[str(char_id)] = texts
        logger.info("剧本提供 %s 的同行道别台词 %d 条", char_id, len(texts))
        return len(texts)

    # ── 查询 ──────────────────────────────────────────────────
    def lines_for(self, char_id: str) -> List[str]:
        return list(self._scenario.get(char_id) or self._config.get(char_id) or [])

    def sleep_lines_for(self, char_id: str) -> List[str]:
        return list(self._sleep_scenario.get(char_id) or self._sleep_config.get(char_id) or [])

    def source_of(self, char_id: str) -> str:
        """台词来源：scenario / config / none（供调试面板与测试）。"""
        if self._scenario.get(char_id):
            return "scenario"
        if self._config.get(char_id):
            return "config"
        return "none"

    def has_lines(self, char_id: str) -> bool:
        return bool(self.lines_for(char_id))

    def pick(self, char_id: str) -> Optional[str]:
        """随机挑一句；有多句时避免与上一次重复。没有台词返回 None。"""
        lines = self.lines_for(char_id)
        if not lines:
            return None
        if len(lines) == 1:
            choice = lines[0]
        else:
            pool = [x for x in lines if x != self._last.get(char_id)] or lines
            choice = random.choice(pool)
        self._last[char_id] = choice
        return choice

    def pick_sleep_parting(self, char_id: str) -> Optional[str]:
        """随机挑一句普通睡觉前的同行道别台词（尽量不连续重复）。"""
        lines = self.sleep_lines_for(char_id)
        if not lines:
            return None
        if len(lines) == 1:
            choice = lines[0]
        else:
            pool = [x for x in lines if x != self._last_sleep.get(char_id)] or lines
            choice = random.choice(pool)
        self._last_sleep[char_id] = choice
        return choice


def _clean_lines(lines: Any) -> List[str]:
    """Lua table / list / 字符串 → 去空白后的台词列表。"""
    if lines is None:
        return []
    values = getattr(lines, "values", None)
    seq = list(values()) if callable(values) else (lines if isinstance(lines, (list, tuple)) else [lines])
    out: List[str] = []
    for item in seq:
        text = str(item).strip()
        if text:
            out.append(text)
    return out
