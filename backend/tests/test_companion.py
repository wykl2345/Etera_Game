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

    def test_repo_config_is_readable(self, tmp_path):
        """仓库里的 companion.yaml 必须可解析，且灵梦/魔理沙台词由各自剧本提供（scenario 优先）。"""
        book = CompanionBook(DATA_DIR / "config" / "companion.yaml")
        # 剧本覆盖时优先使用剧本的打招呼与睡前道别台词
        book.add_scenario_lines("reimu", ["走吧。"])
        book.add_scenario_sleep_lines("reimu", ["明天见。"])
        assert book.lines_for("reimu") == ["走吧。"]
        assert book.sleep_lines_for("reimu") == ["明天见。"]
        assert book.source_of("reimu") == "scenario"

        bundle, _ = _bundle(tmp_path)
        assert bundle.companions.source_of("reimu") == "scenario"
        assert bundle.companions.source_of("marisa") == "scenario"
        assert bundle.companions.sleep_lines_for("reimu")
        assert bundle.companions.sleep_lines_for("marisa")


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
        data["world"].pop("companions", None)
        bundle.ctx.deserialize(data)
        assert bundle.ctx.get_companion() == ""
        assert bundle.ctx.get_companions() == []

        # 兼容 2.1 单同行者老档（仅含 world.companion，无 world.companions）
        data["world"]["companion"] = "reimu"
        bundle.ctx.deserialize(data)
        assert bundle.ctx.get_companions() == ["reimu"]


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


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
class TestSceneActionsAndContextualDialogue:
    """TASK-018 / TASK-019 / TASK-020 回归：DSL、scene_actions、睡前道别与选项 A 聊天。"""

    def test_world_get_companion_dsl(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        assert bundle.api._world_get_companion() == ""
        bundle.ctx.set_companion("reimu")
        assert bundle.sandbox.execute('return world.get_companion()') == "reimu"

    def test_require_scene_and_scene_actions_in_hub(self, tmp_path):
        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_character_relation("reimu", 100)

        # 神社：灵梦在场，可见「一起修行」，无采集/打工/锻炼
        bundle.ctx.set_location("hakurei_shrine")
        shrine_hub = _hub_payload(bundle)
        assert any(b["event"] == "action:reimu_training" for b in shrine_hub["buttons"])
        assert shrine_hub["scene_actions"] == []

        # 带灵梦来到魔法森林：「一起修行」必须隐藏；地点动作只见「采集」
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location("magic_forest")
        sync_companion_location(bundle)
        forest_hub = _hub_payload(bundle)
        assert not any(b["event"] == "action:reimu_training" for b in forest_hub["buttons"])
        assert [a["event"] for a in forest_hub["scene_actions"]] == ["action:scene_forage_forest"]

        # 自宅：地点动作只有「自主锻炼」
        bundle.ctx.set_location("home")
        home_hub = _hub_payload(bundle)
        assert [a["event"] for a in home_hub["scene_actions"]] == ["action:scene_train_home"]

        # 市集：地点动作含「打零工」与「恋爱仙人」
        bundle.ctx.set_location("market")
        market_hub = _hub_payload(bundle)
        assert [a["event"] for a in market_hub["scene_actions"]] == [
            "action:scene_work_market",
            "action:scene_love_fairy",
        ]

    def test_reimu_option_a_contextual_and_crossover_dialogue(self, tmp_path):
        bundle, out = _bundle(tmp_path)
        sched = bundle.scheduler

        # 1. 带灵梦到魔法森林（魔理沙也常驻于此）→ 隐藏「帮忙做事」，出现「聊聊这儿」且可触发双人立绘
        bundle.ctx.set_companion("reimu")
        bundle.ctx.set_location("magic_forest")
        sync_companion_location(bundle)
        out.messages.clear()

        t = threading.Thread(target=lambda: bundle.bus.emit("dialogue:reimu"), daemon=True)
        t.start()
        deadline = time.time() + 5
        ask = None
        while time.time() < deadline and t.is_alive():
            for m in out.messages:
                if m["type"] == "ui.ask_choice":
                    ask = m
                    break
            if ask:
                break
            time.sleep(0.02)
        assert ask is not None
        assert ask["payload"]["options"] == ["随便聊聊", "聊聊这儿", "告辞"]
        sched.resolve_wait(ask["requestId"], choice_index=2)
        t.join(timeout=5)
        assert not t.is_alive()

        bgs = [m["payload"]["name"] for m in out.messages if m["type"] == "ui.background_set"]
        assert bgs and bgs[0] == "forest"

    def test_marisa_dialogue_no_longer_grants_mushroom(self, tmp_path):
        bundle, out = _bundle(tmp_path)
        sched = bundle.scheduler
        bundle.ctx.set_location("magic_forest")
        before = bundle.ctx.get_item_count("glowing_mushroom")

        t = threading.Thread(target=lambda: bundle.bus.emit("dialogue:marisa"), daemon=True)
        t.start()
        deadline = time.time() + 5
        ask = None
        while time.time() < deadline and t.is_alive():
            for m in out.messages:
                if m["type"] == "ui.ask_choice":
                    ask = m
                    break
            if ask:
                break
            time.sleep(0.02)
        assert ask is not None
        assert ask["payload"]["options"] == ["聊聊魔法", "翻看她的收藏", "告辞"]
        sched.resolve_wait(ask["requestId"], choice_index=2)
        t.join(timeout=5)
        assert not t.is_alive()
        assert bundle.ctx.get_item_count("glowing_mushroom") == before

    def test_companion_sleep_parting_over_websocket(self, tmp_path):
        import asyncio
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve
        from ws_gateway import handle_connection

        # 预先写入一个带同行者灵梦（友人档 < 1050）的存档
        pre, _ = _bundle(tmp_path)
        pre.ctx.set_location("home")
        pre.ctx.set_companion("reimu")
        pre.ctx.set_character_location("reimu", "home")
        pre.ctx.set_character_relation("reimu", 500)
        pre.ctx.set_global_flag("story", "intro_completed", True)
        pre.ctx.set_global_flag("daily", "morning_done", 2)
        pre.ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        pre.ctx.set_global_flag("mushroom_test", "triggered", True)
        pre.ctx.set_global_flag("demo", "minigame_done", True)
        assert pre.save_manager.save(1)

        async def _run():
            async def handler(ws):
                await handle_connection(
                    ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
                )

            server = await serve(handler, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(server.serve_forever())
            seen = []

            async def recv_until(mtype, timeout=8.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    msg = json.loads(raw)
                    seen.append(msg)
                    if msg.get("type") == mtype:
                        return msg
                raise TimeoutError(mtype)

            try:
                async with connect(f"ws://127.0.0.1:{port}") as ws:
                    await ws.send(json.dumps({"type": "game.start"}))
                    await recv_until("ui.ask_choice")
                    await ws.send(json.dumps({"type": "game.abort"}))
                    await asyncio.sleep(0.2)

                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                    res = await recv_until("load.result")
                    assert res["payload"]["ok"] is True

                    seen.clear()
                    await ws.send(json.dumps({"type": "game.sleep", "payload": {"together": False}}))
                    sres = await recv_until("sleep.result")
                    assert sres["payload"]["ok"] is True
                    assert sres["payload"]["together"] is False

                    ask = await recv_until("ui.ask_choice")
                    assert ask["payload"]["options"] == ["道别入睡"]
                    shows = [m for m in seen if m["type"] == "ui.character_show"]
                    texts = [m["payload"]["text"] for m in seen if m["type"] == "ui.text"]
                    assert any(m["payload"]["char_id"] == "reimu" for m in shows)
                    assert any(t.startswith("博丽灵梦：") for t in texts)

                    await ws.send(json.dumps({
                        "type": "choice.made",
                        "requestId": ask["requestId"],
                        "payload": {"index": 1},
                    }))
                    await recv_until("ui.clear")
                    await recv_until("ui.character_hide")
                    await recv_until("event.done")

                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub = await recv_until("hub.buttons")
                    assert hub["payload"]["companion"] is None
            finally:
                server.close()
                await server.wait_closed()
                task.cancel()

        asyncio.run(_run())

    def test_multi_companion_pair_tolerance_and_require_companion(self, tmp_path):
        """TASK-013：多同行者跟随/单独离队、require_companion 声明条件、角色间容忍度存档与 DSL。"""
        from engine.loader import HubButton

        bundle, _ = _bundle(tmp_path)
        ctx = bundle.ctx

        # 1. 多同行者添加与同步跟随、单独离队
        ctx.set_location("home")
        assert ctx.add_companion("reimu") is True
        assert ctx.add_companion("marisa") is True
        assert ctx.add_companion("reimu") is False  # 去重
        assert ctx.get_companions() == ["reimu", "marisa"]
        assert bundle.sandbox.execute("return #world.get_companions()") == 2

        sync_companion_location(bundle)
        assert ctx.get_character("reimu").location == "home"
        assert ctx.get_character("marisa").location == "home"

        # 2. hub.require_companion 声明式过滤
        bundle.hub_buttons.append(
            HubButton(char="", label="双人测试", event="custom:pair_test",
                      require_scene=["home"], require_companion=["reimu", "marisa"])
        )
        bundle.hub_buttons.append(
            HubButton(char="", label="独行测试", event="custom:solo_test",
                      require_scene=["home"], require_companion=False)
        )
        hub1 = _hub_payload(bundle)
        scene_events1 = [b["event"] for b in hub1["scene_actions"]]
        assert "custom:pair_test" in scene_events1
        assert "custom:solo_test" not in scene_events1

        # 单独送走灵梦，魔理沙仍在同行
        from engine.bootstrap import release_one_companion
        assert release_one_companion(bundle, "reimu") == "reimu"
        assert ctx.get_companions() == ["marisa"]
        assert ctx.get_character("reimu").location == "hakurei_shrine"
        hub2 = _hub_payload(bundle)
        assert "custom:pair_test" not in [b["event"] for b in hub2["scene_actions"]]

        # 3. 角色间容忍度与状态迁移 + 存读档持久化
        assert bundle.api._data_get_pair_state("reimu", "marisa") == "wary"
        assert bundle.api._data_modify_pair_tolerance("reimu", "marisa", 120) == 120
        assert bundle.api._data_get_pair_state("marisa", "reimu") == "tolerant"
        assert bundle.api._data_modify_pair_tolerance("reimu", "marisa", 140) == 260
        assert bundle.api._data_get_pair_state("reimu", "marisa") == "harmonious"

        assert bundle.save_manager.save(1)
        ctx.reset()
        assert bundle.save_manager.load(1)
        assert ctx.get_companions() == ["marisa"]
        assert ctx.get_pair_tolerance("reimu", "marisa") == 260
        assert ctx.get_pair_state("reimu", "marisa") == "harmonious"

    def test_simultaneous_sleep_qte_outcomes_over_websocket(self, tmp_path):
        """TASK-013：同时入寝 QTE 裁决（答错扣体力全走 / 偏心留一人 / 融洽直接共寝）。"""
        import asyncio
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve
        from ws_gateway import handle_connection

        # 准备存档 1（wary 状态，用于测 QTE 失误全走 + 扣体力）与存档 2（wary，用于测偏心单留）与存档 3（harmonious）
        for slot, tol in ((1, 0), (2, 0), (3, 260)):
            pre, _ = _bundle(tmp_path)
            pre.ctx.set_location("home")
            pre.ctx.set_companions(["reimu", "marisa"])
            pre.ctx.set_character_location("reimu", "home")
            pre.ctx.set_character_location("marisa", "home")
            pre.ctx.set_character_relation("reimu", 1200)
            pre.ctx.set_character_relation("marisa", 1200)
            pre.ctx.set_player_stat("stamina", 100)
            if tol:
                pre.ctx.modify_pair_tolerance("reimu", "marisa", tol)
            pre.ctx.set_global_flag("story", "intro_completed", True)
            pre.ctx.set_global_flag("daily", "morning_done", 2)
            pre.ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
            pre.ctx.set_global_flag("mushroom_test", "triggered", True)
            pre.ctx.set_global_flag("demo", "minigame_done", True)
            assert pre.save_manager.save(slot)

        async def _run():
            async def handler(ws):
                await handle_connection(
                    ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
                )

            server = await serve(handler, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(server.serve_forever())

            async def recv_until(ws, mtype, timeout=8.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    msg = json.loads(raw)
                    if msg.get("type") == mtype:
                        return msg
                raise TimeoutError(mtype)

            try:
                async with connect(f"ws://127.0.0.1:{port}") as ws:
                    # 场景 A：答错 → 两人全走，主角次日体力惩罚
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                    assert (await recv_until(ws, "load.result"))["payload"]["ok"] is True

                    await ws.send(json.dumps({"type": "game.sleep", "payload": {"together": True}}))
                    assert (await recv_until(ws, "sleep.result"))["payload"]["ok"] is True
                    pre_qte = await recv_until(ws, "ui.ask_choice")
                    assert pre_qte["payload"]["options"] == ["深吸一口气，开口圆场"]
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": pre_qte["requestId"], "payload": {"index": 1},
                    }))
                    mg = await recv_until(ws, "minigame.start")
                    assert mg["payload"]["game_id"] == "sleep_qte"
                    await ws.send(json.dumps({
                        "type": "minigame.result",
                        "requestId": mg["requestId"],
                        "payload": {"result": {"won": False, "wrong": 2, "bias_a": 0, "bias_b": 0}},
                    }))
                    ask = await recv_until(ws, "ui.ask_choice")
                    assert ask["payload"]["options"] == ["独自入睡"]
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": ask["requestId"], "payload": {"index": 1},
                    }))
                    await recv_until(ws, "event.done")
                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub_a = await recv_until(ws, "hub.buttons")
                    assert hub_a["payload"]["companions"] == []

                    # 场景 B：明显偏向灵梦 → 灵梦留下，魔理沙回去
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 2}}))
                    assert (await recv_until(ws, "load.result"))["payload"]["ok"] is True
                    await ws.send(json.dumps({"type": "game.sleep", "payload": {"together": True}}))
                    pre_qte2 = await recv_until(ws, "ui.ask_choice")
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": pre_qte2["requestId"], "payload": {"index": 1},
                    }))
                    mg2 = await recv_until(ws, "minigame.start")
                    await ws.send(json.dumps({
                        "type": "minigame.result",
                        "requestId": mg2["requestId"],
                        "payload": {"result": {"won": True, "wrong": 0, "bias_a": 2, "bias_b": 1}},
                    }))
                    ask2 = await recv_until(ws, "ui.ask_choice")
                    assert ask2["payload"]["options"] == ["熄灯入睡"]
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": ask2["requestId"], "payload": {"index": 1},
                    }))
                    await recv_until(ws, "event.done")
                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub_b = await recv_until(ws, "hub.buttons")
                    assert [c["char_id"] for c in hub_b["payload"]["companions"]] == ["reimu"]

                    # 场景 C：harmonious 状态 → 不弹 QTE 直接一起入寝
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 3}}))
                    assert (await recv_until(ws, "load.result"))["payload"]["ok"] is True
                    await ws.send(json.dumps({"type": "game.sleep", "payload": {"together": True}}))
                    ask3 = await recv_until(ws, "ui.ask_choice")
                    assert ask3["payload"]["options"] == ["一起入睡"]
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": ask3["requestId"], "payload": {"index": 1},
                    }))
                    await recv_until(ws, "event.done")
                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub_c = await recv_until(ws, "hub.buttons")
                    assert [c["char_id"] for c in hub_c["payload"]["companions"]] == ["reimu", "marisa"]
            finally:
                server.close()
                await server.wait_closed()
                task.cancel()

        asyncio.run(_run())

    def test_partial_eligible_sleep_together_parts_ineligible_companion(self, tmp_path):
        """TASK-013 返工：部分同行者达标时仍可同寝，未达标者先道别离队。"""
        import asyncio
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve
        from ws_gateway import handle_connection

        bundle, _ = _bundle(tmp_path)
        bundle.ctx.set_location("home")
        bundle.ctx.set_companions(["reimu", "marisa"])
        bundle.ctx.set_character_location("reimu", "home")
        bundle.ctx.set_character_location("marisa", "home")
        bundle.ctx.set_character_relation("reimu", 1200)
        bundle.ctx.set_character_relation("marisa", 500)
        st = _sleep_together_state(bundle)
        assert st["ok"] is True
        assert st["multi"] is False
        assert st["chars"] == ["reimu"]
        assert st["ineligible"] == ["marisa"]

        bundle.ctx.set_global_flag("daily", "morning_done", 2)
        bundle.ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        bundle.ctx.set_global_flag("mushroom_test", "triggered", True)
        bundle.ctx.set_global_flag("demo", "minigame_done", True)
        assert bundle.save_manager.save(1)

        async def _run():
            async def handler(ws):
                await handle_connection(
                    ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
                )

            server = await serve(handler, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(server.serve_forever())

            async def recv_until(ws, mtype, timeout=8.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    msg = json.loads(raw)
                    if msg.get("type") == mtype:
                        return msg
                raise TimeoutError(mtype)

            try:
                async with connect(f"ws://127.0.0.1:{port}") as ws:
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                    assert (await recv_until(ws, "load.result"))["payload"]["ok"] is True

                    await ws.send(json.dumps({"type": "game.sleep", "payload": {"together": True}}))
                    assert (await recv_until(ws, "sleep.result"))["payload"]["ok"] is True
                    ask = await recv_until(ws, "ui.ask_choice")
                    assert ask["payload"]["options"] == ["目送道别"]
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": ask["requestId"], "payload": {"index": 1},
                    }))
                    await recv_until(ws, "event.done")
                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub = await recv_until(ws, "hub.buttons")
                    assert [c["char_id"] for c in hub["payload"]["companions"]] == ["reimu"]
            finally:
                server.close()
                await server.wait_closed()
                task.cancel()

        asyncio.run(_run())

    def test_sleep_recovery_40_percent_and_penalty_order(self, tmp_path):
        """TASK-024：睡觉按最大值 40% 恢复生命与体力；惩罚先扣后回。"""
        from ws_gateway import _apply_sleep_recovery

        bundle, _ = _bundle(tmp_path)
        ctx = bundle.ctx
        ctx.set_player_stat("max_hp", 100)
        ctx.set_player_stat("hp", 50)
        ctx.set_player_stat("max_stamina", 100)
        ctx.set_player_stat("stamina", 20)
        hp, st = _apply_sleep_recovery(ctx)
        assert (hp, st) == (90, 60)

        # 接近上限时封顶于最大值
        hp2, st2 = _apply_sleep_recovery(ctx)
        assert (hp2, st2) == (100, 100)

        # QTE 失利：先扣 30 体力（最低 0），再按最大值 40% 恢复
        ctx.set_player_stat("hp", 50)
        ctx.set_player_stat("stamina", 60)
        hp3, st3 = _apply_sleep_recovery(ctx, stamina_penalty=30)
        assert (hp3, st3) == (90, 70)

        ctx.set_player_stat("hp", 40)
        ctx.set_player_stat("stamina", 15)
        hp4, st4 = _apply_sleep_recovery(ctx, stamina_penalty=30)
        assert (hp4, st4) == (80, 40)

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_morning_multi_trigger_priority_and_leave_location_short_circuit(self, tmp_path):
        """TASK-025：多留宿按偏好顺位与上限触发；离地事件会阻断后续早安触发。"""
        bundle, out = _bundle(tmp_path)
        ctx = bundle.ctx
        ctx.set_location("home")
        ctx.set_day(5)
        ctx.set_global_flag("daily", "wake_day", 5)
        ctx.set_global_flag("daily", "wake_targets", "reimu,marisa")
        ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        ctx.set_global_flag("mushroom_test", "triggered", True)
        ctx.set_global_flag("demo", "minigame_done", True)
        ctx.set_global_flag("pref", "event_priority_mode", "preference")
        ctx.set_global_flag("pref", "preferred_char", "marisa")
        ctx.set_global_flag("pref", "max_morning_events", 2)

        def _run_day_begin():
            handled = set()
            t = threading.Thread(target=lambda: bundle.bus.emit("on_day_begin"), daemon=True)
            t.start()
            deadline = time.time() + 6
            while time.time() < deadline and t.is_alive():
                for m in out.messages:
                    if m["type"] == "ui.ask_choice" and m["requestId"] not in handled:
                        handled.add(m["requestId"])
                        bundle.scheduler.resolve_wait(m["requestId"], choice_index=1)
                time.sleep(0.05)
            t.join(timeout=3)

        _run_day_begin()
        shown = [m["payload"]["char_id"] for m in out.messages if m["type"] == "ui.character_show"]
        assert shown == ["marisa", "reimu"], f"偏好魔理沙且上限 2 时应按 marisa→reimu 触发，实际: {shown}"
        # 连续多场早安之间：先弹出「继续清晨」再发 ui.clear，避免抹掉上一位未读台词
        choices = [m["payload"]["options"] for m in out.messages if m["type"] == "ui.ask_choice"]
        assert ["继续清晨"] in choices
        pause_idx = next(
            i for i, m in enumerate(out.messages)
            if m["type"] == "ui.ask_choice" and m["payload"]["options"] == ["继续清晨"]
        )
        clear_idx = next(i for i, m in enumerate(out.messages) if m["type"] == "ui.clear")
        assert pause_idx < clear_idx

        # 上限改为 1 时只触发最优先的一位，且不弹出多余的「继续清晨」
        out.messages.clear()
        ctx.set_day(6)
        ctx.set_global_flag("daily", "wake_day", 6)
        ctx.set_global_flag("daily", "wake_targets", "reimu,marisa")
        ctx.set_global_flag("pref", "max_morning_events", 1)
        _run_day_begin()
        shown1 = [m["payload"]["char_id"] for m in out.messages if m["type"] == "ui.character_show"]
        assert shown1 == ["marisa"]
        assert ["继续清晨"] not in [
            m["payload"]["options"] for m in out.messages if m["type"] == "ui.ask_choice"
        ]

        # 若前序事件把玩家带离起始地点，后续 on_day_begin 不应继续触发
        out.messages.clear()
        ctx.set_day(7)
        ctx.set_location("home")
        ctx.set_global_flag("daily", "wake_day", 7)
        ctx.set_global_flag("daily", "wake_targets", "reimu,marisa")
        ctx.set_global_flag("pref", "max_morning_events", 2)
        from engine.event_bus import EventPriority

        bundle.bus.subscribe(
            "on_day_begin",
            lambda _ev: ctx.set_location("magic_forest"),
            priority=EventPriority.CRITICAL,
        )
        _run_day_begin()
        shown_after_leave = [m["payload"]["char_id"] for m in out.messages if m["type"] == "ui.character_show"]
        assert shown_after_leave == []

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_love_fairy_market_action_no_time_cost(self, tmp_path):
        """TASK-025：市集「恋爱仙人」入口可见且执行后能写入偏好、不消耗时段。"""
        import asyncio
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve
        from ws_gateway import handle_connection

        bundle, _out = _bundle(tmp_path)
        bundle.ctx.set_location("market")
        bundle.ctx.set_time_of_day("morning")
        hub = _hub_payload(bundle)
        fairy_btns = [b for b in hub["scene_actions"] if b["event"] == "action:scene_love_fairy"]
        assert len(fairy_btns) == 1
        assert fairy_btns[0]["no_time_cost"] is True
        assert fairy_btns[0]["stamina_cost"] == 0
        assert bundle.save_manager.save(1)

        async def _run():
            async def handler(ws):
                await handle_connection(
                    ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
                )

            server = await serve(handler, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(server.serve_forever())

            async def recv_until(ws, mtype, timeout=8.0):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    msg = json.loads(raw)
                    if msg.get("type") == mtype:
                        return msg
                raise TimeoutError(mtype)

            try:
                async with connect(f"ws://127.0.0.1:{port}") as ws:
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                    assert (await recv_until(ws, "load.result"))["payload"]["ok"] is True

                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "action:scene_love_fairy"}}))
                    ask = await recv_until(ws, "ui.ask_choice")
                    assert "偏爱魔理沙并加权" in ask["payload"]["options"]
                    await ws.send(json.dumps({
                        "type": "choice.made", "requestId": ask["requestId"], "payload": {"index": 2},
                    }))
                    await recv_until(ws, "event.done")
                    # 执行恋爱仙人后保存并读取，核对时段未推进且偏好/权重已写入
                    await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 2}}))
                    assert (await recv_until(ws, "save.result"))["payload"]["ok"] is True
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 2}}))
                    assert (await recv_until(ws, "load.result"))["payload"]["ok"] is True
                    st = await recv_until(ws, "status.sync")
                    assert st["payload"]["time_of_day"] == "morning"
            finally:
                server.close()
                await server.wait_closed()
                task.cancel()

        asyncio.run(_run())
        verify_bundle, _ = _bundle(tmp_path)
        assert verify_bundle.save_manager.load(2)
        assert verify_bundle.ctx.get_global_flag("pref", "preferred_char", "") == "marisa"
        assert verify_bundle.ctx.get_global_flag("pref", "weight_marisa", 0) == 100

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_reimu_glimmer_arc_and_task012_timers_end_to_end(self, tmp_path):
        """TASK-028 + TASK-012：完整跑通《神社的无名微光》五幕、after_events 余波、after_days 存读档持久化与碎片隐藏选项。"""
        import asyncio
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve
        from ws_gateway import handle_connection

        pre, _ = _bundle(tmp_path)
        pre.ctx.set_location("hakurei_shrine")
        pre.ctx.set_day(2)
        pre.ctx.set_time_of_day("night")
        pre.ctx.set_character_relation("reimu", 950)
        pre.ctx.set_global_flag("reimu", "story_01_done", True)
        pre.ctx.set_global_flag("reimu", "story_02_done", True)
        pre.ctx.set_global_flag("reimu", "story_03_done", True)
        pre.ctx.set_global_flag("daily", "morning_done", 2)
        pre.ctx.set_global_flag("coffee_mod", "met_at_cafe", True)
        pre.ctx.set_global_flag("mushroom_test", "triggered", True)
        pre.ctx.set_global_flag("demo", "minigame_done", True)
        pre.ctx.add_item("frag_warmth_of_glimmer", 1)
        assert pre.save_manager.save(1)

        async def _run():
            async def handler(ws):
                await handle_connection(
                    ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
                )

            server = await serve(handler, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(server.serve_forever())

            async def drain_until_done(ws, pick_map=None, seen_texts=None):
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=8.0)
                    msg = json.loads(raw)
                    mt = msg.get("type")
                    pl = msg.get("payload") or {}
                    if mt == "ui.text" and seen_texts is not None:
                        seen_texts.append(pl.get("text", ""))
                    elif mt == "ui.ask_choice":
                        opts = pl.get("options") or []
                        idx = 1
                        if pick_map is not None:
                            for k, v in pick_map.items():
                                if k in opts:
                                    idx = v
                                    break
                        await ws.send(json.dumps({
                            "type": "choice.made",
                            "requestId": msg["requestId"],
                            "payload": {"index": idx},
                        }))
                    elif mt == "event.done":
                        return pl.get("event")

            async def recv_type(ws, target):
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=8.0)
                    msg = json.loads(raw)
                    if msg.get("type") == target:
                        return msg
                raise TimeoutError(target)

            try:
                async with connect(f"ws://127.0.0.1:{port}") as ws:
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                    assert (await recv_type(ws, "load.result"))["payload"]["ok"] is True

                    # 1. 第一幕（启动 12d timer_arc + 2d timer_echo + 2次行动后 after_events 余波）
                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_01"}}))
                    assert await drain_until_done(ws, {"帮她烧水扫院子": 1}) == "story:reimu_glimmer_01"

                    # 1.5 独立碎片①在 Hub 作为 arc_story 入口亮起，领取后自动隐藏（TASK-030）
                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub1 = await recv_type(ws, "hub.buttons")
                    assert "story:reimu_glimmer_pickup_1" in [b["event"] for b in hub1["payload"]["buttons"]]
                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_pickup_1"}}))
                    assert await drain_until_done(ws) == "story:reimu_glimmer_pickup_1"

                    # 2. 执行 2 次主动事件 → 第 2 次结束自动触发 after_events 余波（TASK-012）
                    ripple_texts = []
                    for _ in range(2):
                        await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "dialogue:reimu"}}))
                        await drain_until_done(ws, {"随便聊聊": 1}, seen_texts=ripple_texts)
                    assert any("微光" in t for t in ripple_texts)

                    # 3. 存读档后跨越 2 天 → after_days 持久化定时器解锁 node_2_echo1（TASK-012）
                    await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 2}}))
                    assert (await recv_type(ws, "save.result"))["payload"]["ok"] is True
                    await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 2}}))
                    assert (await recv_type(ws, "load.result"))["payload"]["ok"] is True

                    for _ in range(2):
                        await ws.send(json.dumps({"type": "game.day_advance"}))
                        await drain_until_done(ws)

                    await ws.send(json.dumps({"type": "game.hub"}))
                    hub2 = await recv_type(ws, "hub.buttons")
                    assert "story:reimu_glimmer_02" in [b["event"] for b in hub2["payload"]["buttons"]]

                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_02"}}))
                    assert await drain_until_done(ws) == "story:reimu_glimmer_02"

                    # 3.5 独立碎片②解锁并领取
                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_pickup_2"}}))
                    assert await drain_until_done(ws) == "story:reimu_glimmer_pickup_2"

                    # 4. 推 3 天解锁第二幕 → 选「留下陪她一起扛」
                    for _ in range(3):
                        await ws.send(json.dumps({"type": "game.day_advance"}))
                        await drain_until_done(ws)
                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_03"}}))
                    assert await drain_until_done(ws, {"留下陪她一起扛": 1}) == "story:reimu_glimmer_03"

                    # 4.5 独立碎片③解锁并领取
                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_pickup_3"}}))
                    assert await drain_until_done(ws) == "story:reimu_glimmer_pickup_3"

                    # 5. 使用记忆碎片③，推 2 天进入第三幕并验证第 3 项隐藏选项「陪微光也陪你喝茶」
                    await ws.send(json.dumps({"type": "game.use_item", "payload": {"item": "frag_warmth_of_glimmer"}}))
                    assert await drain_until_done(ws) == "custom:reimu_glimmer_frag_3"
                    for _ in range(2):
                        await ws.send(json.dumps({"type": "game.day_advance"}))
                        await drain_until_done(ws)

                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_04_stay"}}))
                    assert await drain_until_done(ws, {"陪微光也陪你喝茶": 3}) == "story:reimu_glimmer_04_stay"

                    # 6. 推到 Day 14 到期 → 解锁并通关完美结局，清理过程旗标
                    for _ in range(6):
                        await ws.send(json.dumps({"type": "game.day_advance"}))
                        await drain_until_done(ws)
                    await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "story:reimu_glimmer_05"}}))
                    assert await drain_until_done(ws) == "story:reimu_glimmer_05"

                    await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 3}}))
                    assert (await recv_type(ws, "save.result"))["payload"]["ok"] is True
            finally:
                server.close()
                await server.wait_closed()
                task.cancel()

        asyncio.run(_run())
        ver, _ = _bundle(tmp_path)
        assert ver.save_manager.load(3)
        assert ver.ctx.get_global_flag("reimu", "glimmer_ending") == "perfect"
        assert ver.ctx.get_global_flag("reimu", "glimmer_love_daily_unlocked") is True
        assert ver.ctx.get_global_flag("reimu", "glimmer_done") is True
        assert ver.ctx.get_global_flag("reimu", "glimmer_active") is False
