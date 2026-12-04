"""WS 协议与共享常量契约测试（NFR-3 / TASK-006）。

确保 protocol/ws_schema.json 是前后端消息类型与核心数值常量的唯一事实来源：
1. 后端所有发送的 WS type 都在 server_to_client 中登记，无漂移、无遗漏
2. 后端所有接收的 WS type 都在 client_to_server 中登记，无漂移、无遗漏
3. 运行时常量（阶段门槛、礼物上限、时段顺序、同行者门槛）与 schema 一致
"""
from __future__ import annotations

import re
from pathlib import Path

from engine import companion
from engine.protocol import (
    COMPANION_MIN_RELATION,
    GIFT_DAILY_CAP,
    RELATION_STAGES,
    SLEEP_TOGETHER_MIN_RELATION,
    TIME_ORDER,
    load_ws_schema,
)
import ws_gateway

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_backend_sent_ws_types_match_schema():
    schema_s2c = set(load_ws_schema()["server_to_client"].keys())
    found: set[str] = set()
    for rel in (
        "backend/ws_gateway.py",
        "backend/engine/api_bridge.py",
        "backend/engine/scenes.py",
        "backend/engine/script_runner.py",
    ):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        found |= set(re.findall(r'["\']type["\']\s*:\s*["\']([a-z0-9_]+\.[a-z0-9_]+)["\']', src))

    assert found == schema_s2c, (
        f"后端发送消息与 ws_schema.json 不一致：\n"
        f"  未登记: {sorted(found - schema_s2c)}\n"
        f"  多余登记: {sorted(schema_s2c - found)}"
    )


def test_backend_received_ws_types_match_schema():
    schema_c2s = set(load_ws_schema()["client_to_server"].keys())
    src = (REPO_ROOT / "backend/ws_gateway.py").read_text(encoding="utf-8")
    found = set(re.findall(r'\bmtype\s*==\s*["\']([a-z0-9_]+\.[a-z0-9_]+)["\']', src))

    assert found == schema_c2s, (
        f"后端接收消息与 ws_schema.json 不一致：\n"
        f"  未登记: {sorted(found - schema_c2s)}\n"
        f"  多余登记: {sorted(schema_c2s - found)}"
    )


def test_shared_constants_match_schema():
    schema = load_ws_schema()
    c = schema["constants"]
    assert ws_gateway._RELATION_STAGES == RELATION_STAGES
    assert ws_gateway.GIFT_DAILY_CAP == GIFT_DAILY_CAP == c["gift_daily_cap"]
    assert ws_gateway.TIME_ORDER == TIME_ORDER == c["time_order"]
    assert companion.COMPANION_MIN_RELATION == COMPANION_MIN_RELATION == c["companion_min_relation"]
    assert companion.SLEEP_TOGETHER_MIN_RELATION == SLEEP_TOGETHER_MIN_RELATION == c["sleep_together_min_relation"]
