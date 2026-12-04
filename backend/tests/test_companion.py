"""同行者（Companion）回归：邀请门槛、跟随、打招呼、约会入口、同寝次日叫醒。

契约见 ADR-0013；Hub 数据的形状见 `ws_gateway._hub_payload`。
"""
import json
import re
import threading
import time
from pathlib import Path

import pytest

from engine.bootstrap import init_engine, release_companion, sync_companion_location
from engine.companion import (
    COMPANION_MIN_RELATION,
    SLEEP_TOGETHER_MIN_RELATION,
    CompanionBook,
)
from engine.game_context import GameContext
from engine.sandbox import LUPA_AVAILABLE
from engine.script_runner import UIOutput
from ws_gateway import _hub_payload, _invite_blocked, _mark_wake_target, _sleep_together_state

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "Data"
SCRIPTS_DIR = DATA_DIR / "scenarios"
CHARACTERS_DIR = DATA_DIR / "characters"


class _Out(UIOutput):
    def __init__(self) -> None:
        self.messages = []

    def send(self, msg):
        self.messages.append(msg)


def _bundle(tmp_path):
    out = _Out()
    bundle = init_engine(
        out,
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
        debug_mode=True,
    )
    return bundle, out


class TestCompanionBook:
    def _book(self, tmp_path, yaml_text: str) -> CompanionBook:
        path = tmp_path / "companion.yaml"
        path.write_text(yaml_text, encoding="utf-8")
        return CompanionBook(path)

    def test_loads_config_lines(self, tmp_path):
        book = self._book(tmp_path, """
greet:
  reimu: ["甲", "乙"]
  marisa: []
""")
        assert book.lines_for("reimu") == ["甲", "乙"]
        assert book.source_of("reimu") == "config"
        assert book.source_of("marisa") == "none"
        assert book.pick("marisa") is None

    def test_scenario_lines_override_config(self, tmp_path):
        book = self._book(tmp_path, """
greet:
  reimu: ["配置句"]
""")
        book.add_scenario_lines("reimu", ["剧本句一", "剧本句二"])
        assert book.lines_for("reimu") == ["剧本句一", "剧本句二"]
        assert book.source_of("reimu") == "scenario"

    def test_pick_does_not_repeat_until_pool_exhausted(self, tmp_path):
        book = self._book(tmp_path, """
greet:
  reimu: ["甲", "乙"]
""")
        picks = [book.pick("reimu") for _ in range(20)]
        # 相邻两次不相同（两句池子时轮换）
        assert all(a != b for a, b in zip(picks, picks[1:]))
        assert set(picks) == {"甲", "乙"}

    def test_missing_config_is_silent(self, tmp_path):
        book = CompanionBook(tmp_path / "nope.yaml")
        assert book.lines_for("reimu") == []

    def test_repo_config_is_readable(self):
        """仓库里的占位台词必须可解析（防止点头像永远没气泡）。

        reimu 的台词由剧本 `dialogue.lua` 的 `companion` 表提供（剧本优先），
        配置里不再留占位；marisa 尚未写剧本表，仍靠配置兜底。
        """
        book = CompanionBook(DATA_DIR / "config" / "companion.yaml")
        assert book.lines_for("marisa")
        # 剧本覆盖时就该用剧本的句子，而不是配置里的旧占位
        book.add_scenario_lines("reimu", ["走吧。"])
        assert book.lines_for("reimu") == ["走吧。"]
        assert book.source_of("marisa") == "config"


class TestInvite:
    def test_invite_reasons(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        ctx = bundle.ctx
        ctx.set_location("home")
        # 她不在这个地点
        assert "不在这里" in (_invite_blocked(bundle, "reimu") or "")
        # 同场景但好感不够
        ctx.set_location("hakurei_shrine")
        assert "好感不足" in (_invite_blocked(bundle, "reimu") or "")
        # 好感够了
        ctx.set_character_relation("reimu", COMPANION_MIN_RELATION)
        assert _invite_blocked(bundle, "reimu") is None
        # 已在同行
        ctx.set_companion("reimu")
        assert _invite_blocked(bundle, "reimu") == "已经同行"

    def test_threshold_is_friend_tier(self):
        assert COMPANION_MIN_RELATION == 350, "友人档门槛变了要同步 ADR-0013 与 morning.lua"
        assert SLEEP_TOGETHER_MIN_RELATION == 1050, "恋爱档门槛变了要同步 ADR-0013"

    def test_thresholds_match_scripts(self):
        """两个 morning 剧本里的好感门槛字面值必须与常量一致（跨语言一致性守卫）。"""
        for path in (SCRIPTS_DIR / "characters" / "reimu" / "morning.lua",
                     SCRIPTS_DIR / "characters" / "marisa" / "morning.lua"):
            code = path.read_text(encoding="utf-8")
            values = {int(x) for x in re.findall(r"get_relation\([^)]*\)\s*<\s*(\d+)", code)}
            assert COMPANION_MIN_RELATION in values, f"{path.name} 的好感门槛与常量不一致: {values}"

    def test_hub_reports_invite_state(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_location("hakurei_shrine")
        bundle.ctx.set_character_relation("reimu", 400)
        rows = {c["char_id"]: c for c in _hub_payload(bundle)["characters"]}
        assert rows["reimu"]["invite_reason"] is None
        bundle.ctx.set_companion("reimu")
        rows = {c["char_id"]: c for c in _hub_payload(bundle)["characters"]}
        assert rows["reimu"]["companion"] is True
        assert rows["reimu"]["invite_reason"] is None   # 同行中不提示"能邀请"


class TestFollow:
    def test_companion_follows_location(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location("market")
        sync_companion_location(bundle)
        assert bundle.ctx.get_character("reimu").location == "market"

    def test_release_sends_her_home(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location("market")
        sync_companion_location(bundle)
        released = release_companion(bundle)
        assert released == "reimu"
        assert bundle.ctx.get_companion() == ""
        # 回到 YAML 里的 base_location（博丽神社）
        assert bundle.ctx.get_character("reimu").location == "hakurei_shrine"

    def test_script_location_change_moves_companion_and_switches_bgm(self, tmp_path):
        """剧本 world.set_location → 同行者跟随 + 按新地点推 BGM（location_hook）。"""
        bundle, out = _bundle(tmp_path)
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location("hakurei_shrine")
        out.messages.clear()

        bundle.api._world_set_location("market")

        assert bundle.ctx.get_character("reimu").location == "market"
        music = [m for m in out.messages if m["type"] in ("audio.music_play", "audio.music_stop")]
        assert music, "剧本换地点后应推送 BGM 变化"

    def test_companion_survives_save_roundtrip(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location("market")
        sync_companion_location(bundle)

        assert bundle.save_manager.save(1)
        bundle.ctx.set_companion("")
        bundle.ctx.set_location("home")
        assert bundle.save_manager.load(1)

        assert bundle.ctx.get_companion() == "reimu"
        assert bundle.ctx.get_location() == "market"

    def test_old_save_without_companion_clears_state(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_companion("reimu")
        data = bundle.ctx.serialize()
        data["world"].pop("companion", None)     # 模拟 2.1 之前的老档
        bundle.ctx.deserialize(data)
        assert bundle.ctx.get_companion() == ""


class TestHubDates:
    """约会入口：**必须同行** + 发起地点 = 约会发生的场景（ADR-0013 §5）。"""

    def _ready(self, tmp_path, relation=1500, flags=True):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_character_relation("reimu", relation)
        if flags:
            bundle.ctx.set_global_flag("reimu", "story_02_done", True)
            bundle.ctx.set_global_flag("reimu", "story_03_done", True)
        return bundle

    def _go_together(self, bundle, scene):
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location(scene)
        bundle.ctx.set_character_location("reimu", scene)

    def test_no_companion_no_dates(self, tmp_path):
        """她在场但没同行 → 主角栏不出现任何约会（玩家报障的那一条）。"""
        bundle = self._ready(tmp_path)
        bundle.ctx.set_location("hakurei_shrine")   # 与她同场景
        assert _hub_payload(bundle)["dates"] == []

    def test_dates_require_companion(self, tmp_path):
        bundle = self._ready(tmp_path)
        bundle.ctx.set_location("hakurei_shrine")
        assert _hub_payload(bundle)["dates"] == []

        self._go_together(bundle, "hakurei_shrine")
        events = {d["event"] for d in _hub_payload(bundle)["dates"]}
        assert events == {"story:reimu_date_rain", "story:reimu_date_stars"}

    def test_date_anchor_is_destination_scene(self, tmp_path):
        """每篇约会只在自己的目的地场景出现（采菌子 → 魔法森林 等）。"""
        expected = {
            "market": {"story:reimu_date_market"},
            "magic_forest": {"story:reimu_date_forest"},
            "home": {"story:reimu_date_home"},
            "hakurei_shrine": {"story:reimu_date_rain", "story:reimu_date_stars"},
        }
        for scene, events in expected.items():
            bundle = self._ready(tmp_path)
            self._go_together(bundle, scene)
            got = {d["event"] for d in _hub_payload(bundle)["dates"]}
            assert got == events, f"{scene} 的约会应为 {events}，实际 {got}"

    def test_dates_honor_script_conditions(self, tmp_path):
        bundle = self._ready(tmp_path, relation=700, flags=False)
        self._go_together(bundle, "magic_forest")
        assert _hub_payload(bundle)["dates"] == [], "未完成 2/4 不该出现采菌子"

        bundle.ctx.set_global_flag("reimu", "story_02_done", True)
        events = {d["event"] for d in _hub_payload(bundle)["dates"]}
        assert events == {"story:reimu_date_forest"}

    def test_date_button_marks_companion(self, tmp_path):
        bundle = self._ready(tmp_path)
        self._go_together(bundle, "hakurei_shrine")
        dates = _hub_payload(bundle)["dates"]
        assert dates and all(d["with_companion"] for d in dates)

    def test_rules_exposed_without_duplication(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        rules = _hub_payload(bundle)["rules"]
        assert rules["companion_min_relation"] == COMPANION_MIN_RELATION
        assert rules["sleep_together_min_relation"] == SLEEP_TOGETHER_MIN_RELATION


class TestSleepTogether:
    def test_blocked_without_companion(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        state = _sleep_together_state(bundle)
        assert state["ok"] is False and state["reason"] == "没有同行者"

    def test_blocked_below_love_tier(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_location("home")          # 可睡觉
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_character_relation("reimu", 1049)
        state = _sleep_together_state(bundle)
        assert state["ok"] is False and "好感不足" in state["reason"]

    def test_blocked_where_you_cannot_sleep(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_location("market")
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_character_relation("reimu", 1500)
        state = _sleep_together_state(bundle)
        assert state["ok"] is False and "睡不着" in state["reason"]

    def test_ok_at_home_when_loved(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_location("home")
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_character_relation("reimu", SLEEP_TOGETHER_MIN_RELATION)
        assert _sleep_together_state(bundle)["ok"] is True

    def test_wake_target_marks_next_day(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_day(6)
        _mark_wake_target(bundle, "reimu")
        assert bundle.ctx.get_global_flag("daily", "wake_target") == "reimu"
        assert bundle.ctx.get_global_flag("daily", "wake_day") == 7

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_together_wake_ignores_relation_gate(self, tmp_path):
        """同寝次日：好感 0 也一定被叫醒（跳过概率与友人档门槛）。"""
        bundle, out = _bundle(tmp_path)
        ctx = bundle.ctx
        ctx.set_location("home")
        ctx.set_day(5)
        ctx.set_character_relation("reimu", 0)
        ctx.set_character_relation("marisa", 0)
        ctx.set_global_flag("daily", "wake_target", "reimu")
        ctx.set_global_flag("daily", "wake_day", 5)
        # 隔离其它日常剧本
        ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        ctx.set_global_flag("mushroom_test", "triggered", True)
        ctx.set_global_flag("demo", "minigame_done", True)

        handled = set()
        fired = False
        t = threading.Thread(target=lambda: bundle.bus.emit("on_day_begin"), daemon=True)
        t.start()
        deadline = time.time() + 5
        while time.time() < deadline and t.is_alive():
            for m in out.messages:
                if m["type"] == "ui.ask_choice" and m["requestId"] not in handled:
                    handled.add(m["requestId"])
                    if m["payload"]["options"][0] == "起来了":
                        fired = True
                    bundle.scheduler.resolve_wait(m["requestId"], choice_index=1)
            time.sleep(0.05)
        t.join(timeout=3)
        assert fired, "同寝次日应被强制叫醒"

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_together_wake_is_not_preempted_by_other_character(self, tmp_path):
        """同寝对象是灵梦时，别的角色（魔理沙）不能抢走这次叫醒。

        两个 morning 剧本都挂 on_day_begin；没有这道"只由同寝对象叫醒"的
        判断时，注册顺序在前的魔理沙会先占掉 daily.morning_done。
        """
        bundle, out = _bundle(tmp_path)
        ctx = bundle.ctx
        ctx.set_location("home")
        ctx.set_day(5)
        ctx.set_character_relation("reimu", 1500)
        ctx.set_character_relation("marisa", 1500)
        ctx.set_global_flag("daily", "wake_target", "reimu")
        ctx.set_global_flag("daily", "wake_day", 5)
        ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        ctx.set_global_flag("mushroom_test", "triggered", True)
        ctx.set_global_flag("demo", "minigame_done", True)

        handled = set()
        t = threading.Thread(target=lambda: bundle.bus.emit("on_day_begin"), daemon=True)
        t.start()
        deadline = time.time() + 5
        while time.time() < deadline and t.is_alive():
            for m in out.messages:
                if m["type"] == "ui.ask_choice" and m["requestId"] not in handled:
                    handled.add(m["requestId"])
                    bundle.scheduler.resolve_wait(m["requestId"], choice_index=1)
            time.sleep(0.05)
        t.join(timeout=3)

        shown = [m["payload"]["char_id"] for m in out.messages
                 if m["type"] == "ui.character_show"]
        assert shown == ["reimu"], f"应由灵梦叫醒，实际出场: {shown}"

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_wake_ticket_expires_after_next_day(self, tmp_path):
        """票只对「第二天」有效；过期后回到概率 + 好感门槛。"""
        bundle, out = _bundle(tmp_path)
        ctx = bundle.ctx
        ctx.set_location("home")
        ctx.set_day(9)
        ctx.set_character_relation("reimu", 0)
        ctx.set_character_relation("marisa", 0)
        ctx.set_global_flag("daily", "wake_target", "reimu")
        ctx.set_global_flag("daily", "wake_day", 5)     # 已经过期
        ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        ctx.set_global_flag("mushroom_test", "triggered", True)
        ctx.set_global_flag("demo", "minigame_done", True)

        fired = []
        t = threading.Thread(target=lambda: bundle.bus.emit("on_day_begin"), daemon=True)
        t.start()
        deadline = time.time() + 3
        while time.time() < deadline and t.is_alive():
            for m in out.messages:
                if m["type"] == "ui.ask_choice":
                    if m["payload"]["options"][0] == "起来了":
                        fired.append(m)
                    bundle.scheduler.resolve_wait(m["requestId"], choice_index=1)
            time.sleep(0.05)
        t.join(timeout=3)
        assert fired == [], "过期的票不应强制叫醒"


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
class TestCompanionOverWebSocket:
    """真实 WS：移动 → 邀请同行 → 打招呼 → 结束同行。"""

    def test_invite_greet_leave(self, tmp_path):
        import asyncio

        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve

        from ws_gateway import handle_connection

        async def _run():
            async def handler(ws):
                await handle_connection(
                    ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
                )

            server = await serve(handler, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(server.serve_forever())

            async def recv_until(mtype, timeout=8.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    msg = json.loads(raw)
                    if msg.get("type") == mtype:
                        return msg
                raise TimeoutError(mtype)

            try:
                async with connect(f"ws://127.0.0.1:{port}") as ws:
                    # 走到神社（灵梦常驻），把好感抬到友人档
                    await ws.send(json.dumps({"type": "game.start"}))
                    await recv_until("ui.ask_choice")
                    await ws.send(json.dumps({"type": "game.abort"}))
                    await asyncio.sleep(0.2)
                    await ws.send(json.dumps({"type": "game.emit_event",
                                              "payload": {"event": "noop"}}))
                    # 直接改状态不方便走 WS，这里只验协议通路的错误分支
                    await ws.send(json.dumps({"type": "game.companion_invite",
                                              "payload": {"char": "reimu"}}))
                    res = await recv_until("companion.result")
                    assert res["payload"]["ok"] is False
                    assert res["payload"]["reason"]

                    await ws.send(json.dumps({"type": "game.greet",
                                              "payload": {"char": "reimu"}}))
                    res = await recv_until("companion.result")
                    assert res["payload"]["ok"] is False
                    assert "没跟你在一起" in res["payload"]["reason"]

                    await ws.send(json.dumps({"type": "game.companion_leave"}))
                    res = await recv_until("companion.result")
                    assert res["payload"]["ok"] is False
            finally:
                server.close()
                await server.wait_closed()
                task.cancel()

        asyncio.run(_run())


class TestContext:
    def test_companion_defaults_empty(self):
        assert GameContext().get_companion() == ""

    def test_set_and_clear(self):
        ctx = GameContext()
        ctx.set_companion("reimu")
        assert ctx.get_companion() == "reimu"
        ctx.set_companion("")
        assert ctx.get_companion() == ""
