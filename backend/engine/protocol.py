"""前后端共享协议与常量加载器 —— 唯一事实来源：protocol/ws_schema.json（NFR-3）。"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = _REPO_ROOT / "protocol" / "ws_schema.json"
_INF = 10**9


@lru_cache(maxsize=1)
def load_ws_schema() -> Dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _build_relation_stages() -> List[Tuple[int, int, str, str]]:
    raw = load_ws_schema()["constants"]["relation_stages"]
    out: List[Tuple[int, int, str, str]] = []
    for entry in raw:
        lo = -_INF if entry["lo"] is None else int(entry["lo"])
        hi = _INF if entry["hi"] is None else int(entry["hi"])
        out.append((lo, hi, str(entry["label"]), str(entry["key"])))
    return out


_CONSTANTS = load_ws_schema()["constants"]

RELATION_STAGES: List[Tuple[int, int, str, str]] = _build_relation_stages()
GIFT_DAILY_CAP: int = int(_CONSTANTS["gift_daily_cap"])
TIME_ORDER: List[str] = list(_CONSTANTS["time_order"])
VALID_TIMES: List[str] = list(_CONSTANTS["valid_times"])
COMPANION_MIN_RELATION: int = int(_CONSTANTS["companion_min_relation"])
SLEEP_TOGETHER_MIN_RELATION: int = int(_CONSTANTS["sleep_together_min_relation"])
