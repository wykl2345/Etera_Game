"""WS 网关集成测试：真实服务器 + 客户端完整链路。"""
import asyncio
import json
import threading
import time
from http.server import HTTPServer
from pathlib import Path

import pytest

from engine.sandbox import LUPA_AVAILABLE
from ws_gateway import handle_connection

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = ROOT / "Data" / "scenarios"
CHARACTERS_DIR = ROOT / "Data" / "characters"


async def _recv_until(ws, msg_type: str, timeout: float = 10.0) -> dict:
    """接收消息直到出现指定类型（忽略其他类型）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        msg = json.loads(raw)
        if msg.get("type") == msg_type:
            return msg
    raise TimeoutError(f"未在 {timeout}s 内收到 {msg_type}")


async def _collect(ws, seconds: float) -> list:
    """收集 seconds 秒内到达的所有消息。"""
    msgs = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=0.2)
            msgs.append(json.loads(raw))
        except asyncio.TimeoutError:
            continue
    return msgs


async def _run_full_flow() -> None:
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve

    async def handler(ws):
        await handle_connection(ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR))

    server = await serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    task = asyncio.create_task(server.serve_forever())
    try:
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            # 1. 开始新游戏 → 序章启动
            await ws.send(json.dumps({"type": "game.start"}))
            choice = await _recv_until(ws, "ui.ask_choice")
            assert choice["payload"]["options"][0] == "去村里转转"
            assert "requestId" in choice

            # 2. 选择 1（去村里）→ 继续收到文本 + 完成
            await ws.send(json.dumps({
                "type": "choice.made",
                "requestId": choice["requestId"],
                "payload": {"index": 1},
            }))
            tail = await _collect(ws, 1.0)
            texts = [m["payload"]["text"] for m in tail if m["type"] == "ui.text"]
            assert any("市集" in t for t in texts), f"未收到选择分支文本: {texts}"
    finally:
        server.close()
        await server.wait_closed()
        task.cancel()


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_full_flow_over_websocket():
    """真实 WS：game.start → 序章挂起 → choice.made → 分支文本。"""
    asyncio.run(_run_full_flow())


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_restart_game_resets_state():
    """同一连接两次 game.start：第二次仍触发序章（状态必须重置）。"""

    async def _run():
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve

        async def handler(ws):
            await handle_connection(ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR))

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                # 第一次：完整跑完序章（intro_completed 置位）
                await ws.send(json.dumps({"type": "game.start"}))
                choice1 = await _recv_until(ws, "ui.ask_choice", timeout=8)
                await ws.send(json.dumps({
                    "type": "choice.made", "requestId": choice1["requestId"],
                    "payload": {"index": 1},
                }))
                await _collect(ws, 1.2)  # 等序章收尾

                # 第二次：必须再次触发序章（reset_game 清除了 flag）
                await ws.send(json.dumps({"type": "game.start"}))
                choice2 = await _recv_until(ws, "ui.ask_choice", timeout=8)
                assert choice2 is not None, "第二次 game.start 未触发序章（状态未重置）"
                assert choice2["payload"]["options"][0] == "去村里转转"
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_abort_frees_game_thread():
    """挂起中返回主菜单（game.abort）→ 再次 game.start 必须能跑（executor 释放）。"""

    async def _run():
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve

        async def handler(ws):
            await handle_connection(ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR))

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                # 第一次 start → 序章挂起在 ask_choice
                await ws.send(json.dumps({"type": "game.start"}))
                choice = await _recv_until(ws, "ui.ask_choice", timeout=8)
                assert choice is not None

                # 挂起中 abort（模拟回主菜单）→ 释放游戏线程
                await ws.send(json.dumps({"type": "game.abort"}))
                await asyncio.sleep(0.3)

                # 再次 start → 必须能触发序章（未被旧任务卡死）
                await ws.send(json.dumps({"type": "game.start"}))
                choice2 = await _recv_until(ws, "ui.ask_choice", timeout=8)
                assert choice2 is not None, "abort 后 game.start 未触发（executor 被占用）"
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_scene_registry_loads_from_data_dir(tmp_path, monkeypatch):
    """场景表必须能加载（回归：早期用相对路径 Data/config/scenes.yaml，
    生产工作目录是 backend/ → 找不到 → 移动列表为空、睡觉全灰）。"""
    from engine.bootstrap import init_engine
    from engine.script_runner import UIOutput

    class _O(UIOutput):
        def send(self, msg):
            pass

    # 模拟生产：把工作目录切到 backend/，仍应通过绝对路径正确加载
    backend_dir = Path(__file__).resolve().parent.parent
    monkeypatch.chdir(backend_dir)

    b = init_engine(
        _O(),
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
    )
    assert len(b.scenes.all_ids()) >= 4, "场景表未加载"
    assert "home" in b.scenes.all_ids()

    # 玩家初始在 home，应该能走到相邻场景且可以睡觉
    assert b.ctx.get_location() == "home"
    assert [s.id for s in b.scenes.neighbors("home")], "相邻场景不应为空"
    assert b.scenes.can_sleep("home") is True


class TestRelationStage:
    """关系阶段换算（与 v1 设计文档的 7 阶段一致）。"""

    def test_stage_boundaries(self):
        from ws_gateway import _relation_stage

        assert _relation_stage(-200)["label"] == "敌视"
        assert _relation_stage(-80)["label"] == "疏远"
        assert _relation_stage(0)["label"] == "中立"
        assert _relation_stage(350)["label"] == "友人"
        assert _relation_stage(700)["label"] == "亲密"
        assert _relation_stage(1050)["label"] == "恋爱"
        assert _relation_stage(1400)["label"] == "伴侣"
        # 边界值（无上限：数值再大仍是伴侣）
        assert _relation_stage(349)["label"] == "中立"
        assert _relation_stage(699)["label"] == "友人"
        assert _relation_stage(10000)["label"] == "伴侣"


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_characters_payload_has_meta(tmp_path):
    """characters.list 数据要带称号/标签/关系阶段/属性/Flag。"""
    from engine.bootstrap import init_engine
    from engine.script_runner import UIOutput
    from ws_gateway import _characters_payload

    class _O(UIOutput):
        def send(self, msg):
            pass

    b = init_engine(
        _O(), scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
    )
    b.ctx.set_character_relation("reimu", 400)
    payload = _characters_payload(b)

    by_id = {c["char_id"]: c for c in payload["characters"]}
    reimu = by_id["reimu"]
    assert reimu["name"] == "博丽灵梦"
    assert reimu["title"] == "幻想乡的巫女"
    assert "shrine_maiden" in reimu["tags"]
    assert reimu["relation"] == 400
    assert reimu["relation_stage"]["label"] == "友人"
    assert reimu["relation_stage"]["key"] == "friendly"
    assert reimu["stats"]["max_hp"] == 120
    assert isinstance(reimu["flags"], dict)
    assert reimu["location"] == "hakurei_shrine"


class TestHubPayload:
    """Hub 数据组装：角色卡片 + 按钮条件可用性。"""

    def _bundle(self, tmp_path):
        from engine.bootstrap import init_engine
        from engine.script_runner import UIOutput

        class _O(UIOutput):
            def send(self, msg):
                pass

        return init_engine(
            _O(), scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
        )

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_payload_hides_condition_unmet(self, tmp_path):
        """条件不满足（好感门槛/前置剧情）→ 按钮直接隐藏，不是变灰。"""
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)
        b.ctx.set_location("hakurei_shrine")          # 与灵梦同场景
        b.ctx.set_character_relation("reimu", 0)      # < 门槛 10
        payload = _hub_payload(b)

        chars = {c["char_id"] for c in payload["characters"]}
        assert "reimu" in chars, "同场景角色应出现在卡片里"
        assert "marisa" not in chars, "不同场景的角色不该出现"

        events = [x["event"] for x in payload["buttons"]]
        assert "action:reimu_training" not in events, "好感不足应隐藏"

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_payload_unlocks_when_relation_enough(self, tmp_path):
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)
        b.ctx.set_location("hakurei_shrine")
        b.ctx.set_character_relation("reimu", 100)    # ≥ 修行门槛 60
        payload = _hub_payload(b)
        training = [x for x in payload["buttons"] if x["label"] == "一起修行"][0]
        assert training["available"] is True
        assert training["reason"] is None

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_payload_greys_out_on_low_stamina(self, tmp_path):
        """体力不足 → 按钮保留但变灰（不是隐藏）。"""
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)
        b.ctx.set_location("hakurei_shrine")
        b.ctx.set_character_relation("reimu", 100)
        b.ctx.set_player_stat("stamina", 5)           # < 修行消耗 20
        payload = _hub_payload(b)
        training = [x for x in payload["buttons"] if x["event"] == "action:reimu_training"][0]
        assert training["available"] is False
        assert "体力" in (training["reason"] or "")

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_payload_greys_out_on_daily_limit(self, tmp_path):
        """打工/采集保留硬上限 → 次数用完变灰且跨天恢复；聊聊与锻炼解除硬上限。"""
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)
        b.ctx.set_day(3)

        # 打零工保留 daily_limit=2：用完后变灰，跨天恢复
        b.ctx.set_location("market")
        b.ctx.set_global_flag("_action", "action:scene_work_market:3", 2)
        market_payload = _hub_payload(b)
        work = [x for x in market_payload["scene_actions"] if x["event"] == "action:scene_work_market"][0]
        assert work["daily_limit"] == 2
        assert work["available"] is False
        assert "2/2" in (work["reason"] or "")

        b.ctx.set_day(4)
        market_payload2 = _hub_payload(b)
        work2 = [x for x in market_payload2["scene_actions"] if x["event"] == "action:scene_work_market"][0]
        assert work2["available"] is True

        # 自宅自主锻炼解除每日硬上限（保留体力消耗）
        b.ctx.set_location("home")
        home_payload = _hub_payload(b)
        train_home = [x for x in home_payload["scene_actions"] if x["event"] == "action:scene_train_home"][0]
        assert train_home["daily_limit"] == 0
        assert train_home["used_today"] is None
        assert train_home["available"] is True

        # 灵梦「聊聊」与「一起修行」解除每日硬上限（不置灰、不显示次数字段）
        b.ctx.set_location("hakurei_shrine")
        b.ctx.set_character_relation("reimu", 100)
        shrine_payload = _hub_payload(b)
        dlg = [x for x in shrine_payload["buttons"] if x["event"] == "dialogue:reimu"][0]
        training = [x for x in shrine_payload["buttons"] if x["event"] == "action:reimu_training"][0]
        assert dlg["daily_limit"] == 0
        assert dlg["used_today"] is None
        assert dlg["available"] is True
        assert training["daily_limit"] == 0
        assert training["used_today"] is None
        assert training["available"] is True

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_scene_filters_characters(self, tmp_path):
        """Hub 只显示与玩家同场景的角色。"""
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)
        b.ctx.set_location("magic_forest")            # 魔理沙所在地
        payload = _hub_payload(b)
        chars = {c["char_id"] for c in payload["characters"]}
        assert "marisa" in chars
        assert "reimu" not in chars

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_scene_info_has_neighbors_and_sleep(self, tmp_path):
        """Hub 返回场景信息；可达地点按「同区域 / 跨区域」区分。"""
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)
        b.ctx.set_location("home")
        scene = _hub_payload(b)["scene"]
        assert scene["name"] == "自宅"
        assert scene["region_name"] == "人间之里"
        assert scene["can_sleep"] is True
        assert scene["background"] == "home", "Hub 场景应带背景 id"

        ids = {s["id"] for s in scene["adjacent"]}
        # 同区域：市集；相邻区域：神社 / 魔法森林
        assert ids == {"market", "hakurei_shrine", "magic_forest"}, ids

        same = {s["id"] for s in scene["adjacent"] if s["same_region"]}
        assert same == {"market"}, "只有市集属于同一区域"

        other = {s["id"] for s in scene["adjacent"] if not s["same_region"]}
        assert other == {"hakurei_shrine", "magic_forest"}

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_shop_only_in_scene_with_shop(self, tmp_path):
        """只有配置了 shop 的地点才暴露商店。"""
        from ws_gateway import _hub_payload

        b = self._bundle(tmp_path)

        b.ctx.set_location("home")
        assert _hub_payload(b)["scene"]["shop"] is None, "自宅没有商店"

        b.ctx.set_location("market")
        shop = _hub_payload(b)["scene"]["shop"]
        assert shop is not None
        assert shop["id"] == "village_market"
        assert shop["name"] == "人间之里的市集"


    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_payload_buttons_have_event_and_order(self, tmp_path):
        from ws_gateway import _hub_payload

        payload = _hub_payload(self._bundle(tmp_path))
        for btn in payload["buttons"]:
            assert btn["event"], "每个按钮都要有可触发的事件"
            assert isinstance(btn["order"], int)
            assert btn["char"] in {c["char_id"] for c in payload["characters"]}


class TestCatalog:
    """物品/商店目录：价格换算、送礼好感。"""

    def test_items_and_shop_loaded(self, tmp_path):
        from engine.bootstrap import init_engine
        from engine.script_runner import UIOutput

        class _O(UIOutput):
            def send(self, msg):
                pass

        b = init_engine(
            _O(), scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
        )
        assert b.catalog.item("煎茶") is not None
        assert b.catalog.gift_value("煎茶") == 15
        goods = b.catalog.shop_goods("village_market")
        ids = {g["id"] for g in goods}
        assert {"煎茶", "团子"} <= ids
        assert all(g["price"] > 0 for g in goods)


class TestRegionTravel:
    """两级场景的移动规则：跨区只能落到对方区域的入口。"""

    def _registry(self):
        from engine.scenes import SceneRegistry

        return SceneRegistry(SCRIPTS_DIR.parent / "config" / "scenes.yaml")

    def test_same_region_any_scene(self):
        r = self._registry()
        assert r.can_travel_to("home", "market") is True
        assert r.can_travel_to("market", "home") is True

    def test_cross_region_only_entrance(self):
        r = self._registry()
        # 神社 → 人间之里：只允许落到入口 home
        assert r.can_travel_to("hakurei_shrine", "home") is True
        # 神社 → 市集（人间之里的非入口地点）不允许直穿
        assert r.can_travel_to("hakurei_shrine", "market") is False
        # 神社 → 魔法森林（对方入口）
        assert r.can_travel_to("hakurei_shrine", "magic_forest") is True

    def test_scene_music_mapping(self):
        """地点 BGM：各场景按 scenes.yaml 挂载专用曲，神社昼夜切换，未知地点回落 default_music。"""
        r = self._registry()
        assert r.music_of("hakurei_shrine") == "shrine_day"
        assert r.music_of("hakurei_shrine", time_of_day="night") == "shrine_night"
        assert r.music_of("home") == "village"
        assert r.music_of("market") == "village"
        assert r.music_of("magic_forest") == "forest"
        assert r.music_of("unknown_place") == r.default_music

    def test_scene_background_mapping(self):
        r = self._registry()
        assert r.background_of("home") == "home"
        assert r.background_of("market") == "market"
        assert r.background_of("hakurei_shrine") == "shrine"
        assert r.background_of("magic_forest") == "forest"
        assert r.background_of("nope") == ""

    def test_shrine_sleep_requires_story_03(self):
        """神社留宿要等主线 3/4 完成；自宅不受限。"""
        from engine.game_context import GameContext

        r = self._registry()
        ctx = GameContext()
        assert r.can_sleep("home") is True
        assert r.can_sleep("hakurei_shrine", ctx) is False

        ctx.set_global_flag("reimu", "story_03_done", True)
        assert r.can_sleep("hakurei_shrine", ctx) is True

    def test_reachable_exposes_region_not_inner_scenes(self):
        r = self._registry()
        items = r.reachable("hakurei_shrine")
        names = {x["name"] for x in items}
        # 神社同区域没有其他地点；相邻区域各暴露一个入口
        assert "人间之里" in names
        assert "魔法森林" in names
        # 不该直接暴露「市集」这种区域内部地点
        assert "市集" not in names
        assert all(x["same_region"] is False for x in items)


class TestSellAndItemCatalog:
    """卖出回收价 + 物品 id 必须能被 Catalog 命中。"""

    def test_script_item_ids_are_defined(self):
        """剧本里 add_item 用的 id 都应该在 items.yaml 里有定义。

        回归：marisa_mushroom 用 glowing_mushroom，而 items.yaml 曾写成中文
        「发光蘑菇」→ 背包显示原始 id、送礼好感为 0。
        """
        from engine.catalog import Catalog

        catalog = Catalog(
            SCRIPTS_DIR.parent / "items" / "items.yaml",
            SCRIPTS_DIR.parent / "shops" / "shops.yaml",
        )
        # 剧本里出现过的物品 id
        assert catalog.item("glowing_mushroom") is not None, "glowing_mushroom 未定义"
        assert catalog.item("glowing_mushroom").name == "发光蘑菇"
        assert catalog.gift_value("glowing_mushroom") > 0

    def test_sell_ratio_applied(self):
        from engine.catalog import Catalog
        from ws_gateway import SELL_RATIO

        catalog = Catalog(
            SCRIPTS_DIR.parent / "items" / "items.yaml",
            SCRIPTS_DIR.parent / "shops" / "shops.yaml",
        )
        tea = catalog.item("煎茶")
        assert tea is not None
        assert int(tea.price * SELL_RATIO) == 15   # 30 × 0.5
        assert SELL_RATIO == 0.5


class TestTimeFlow:
    """行动消耗时段：morning → afternoon → evening → night，夜里不再推进。"""

    def test_spend_time_advances(self, tmp_path):
        from engine.bootstrap import init_engine
        from engine.script_runner import UIOutput
        from ws_gateway import _spend_time

        class _O(UIOutput):
            def send(self, msg):
                pass

        b = init_engine(
            _O(), scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
        )
        assert b.ctx.get_time_of_day().value == "morning"
        assert _spend_time(b) == "afternoon"
        assert _spend_time(b) == "evening"
        assert _spend_time(b) == "night"
        # 夜里不再推进（由睡觉进下一天）
        assert _spend_time(b) == "night"
        assert b.ctx.get_time_of_day().value == "night"


class TestItemCategoryAndUse:
    """物品分类（item/equip/skill/key）+ 可使用物品效果。"""

    def _catalog(self):
        from engine.catalog import Catalog

        return Catalog(
            SCRIPTS_DIR.parent / "items" / "items.yaml",
            SCRIPTS_DIR.parent / "shops" / "shops.yaml",
        )

    def test_categories_loaded(self):
        c = self._catalog()
        assert c.item("煎茶").category == "item"
        assert c.item("木刀").category == "equip"
        assert c.item("灵符").category == "skill"
        assert c.item("御守").category == "key"
        assert c.item("御守").category_label == "重要物品"

    def test_usable_flags(self):
        c = self._catalog()
        assert c.item("煎茶").usable is True
        assert c.item("御守").usable is False
        assert c.item("木刀").usable is False

    def test_use_effects_defined(self):
        c = self._catalog()
        effs = c.item("glowing_mushroom").use_effects
        assert any(e.get("stat") == "stamina" and e.get("delta") == 6 for e in effs)
        # 概率副作用
        assert any(e.get("chance") is not None for e in effs)

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_use_item_applies_effect(self, tmp_path):
        """使用发光蘑菇：体力 +6（副作用按概率，可能不触发）。"""
        from engine.bootstrap import init_engine
        from engine.script_runner import UIOutput
        import engine.catalog as catalog_mod

        sent = []

        class _O(UIOutput):
            def send(self, msg):
                sent.append(msg)

        b = init_engine(
            _O(), scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
        )
        b.ctx.set_player_stat("stamina", 50)
        b.ctx.add_item("glowing_mushroom", 1)

        # 直接调 Catalog 效果解析路径：通过 API 层模拟
        it = b.catalog.item("glowing_mushroom")
        for eff in it.use_effects:
            chance = float(eff.get("chance", 1.0))
            if chance < 1.0:
                continue          # 跳过概率项，只验确定项
            b.ctx.modify_player_stat(str(eff["stat"]), int(eff["delta"]))

        assert b.ctx.get_player_stat("stamina") == 56

    @pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
    def test_apply_use_effects_handles_chance(self, tmp_path):
        """回归：概率副作用分支必须能取到 random（曾经 NameError 导致 WS 崩溃）。"""
        from engine.bootstrap import init_engine
        from engine.script_runner import UIOutput
        from ws_gateway import _apply_use_effects

        class _O(UIOutput):
            def send(self, msg):
                pass

        b = init_engine(
            _O(), scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
        )
        b.ctx.add_item("glowing_mushroom", 1)
        applied = _apply_use_effects(b, b.catalog.item("glowing_mushroom"))
        assert any("+6" in text for text in applied), applied


class TestCG:
    """CG 特写指令。"""

    def test_cg_sends_event(self, tmp_path):
        from engine.api_bridge import LuaAPI
        from engine.event_bus import EventBus
        from engine.game_context import GameContext
        from engine.script_runner import UIOutput

        sent = []

        class _O(UIOutput):
            def send(self, msg):
                sent.append(msg)

            # scheduler 需要 output 属性
            output = None

        class _Sched:
            def __init__(self, out):
                self.output = out

        out = _O()
        api = LuaAPI(scheduler=_Sched(out), context=GameContext(), event_bus=EventBus())

        api._ui_cg("reimu_breakthrough")
        assert sent[-1]["type"] == "ui.cg"
        assert sent[-1]["payload"]["name"] == "reimu_breakthrough"

        api._ui_cg_off()
        assert sent[-1]["type"] == "ui.cg"
        assert sent[-1]["payload"]["name"] is None


class TestDialogueRecorder:
    """DialogueRecorder：只记录画面类消息，控制类不进快照；begin() 清空。"""

    def _mk(self):
        from engine.script_runner import UIOutput
        from ws_gateway import DialogueRecorder

        sent = []

        class _Inner(UIOutput):
            def send(self, msg):
                sent.append(msg)

        rec = DialogueRecorder(_Inner())
        return rec, sent

    def test_records_display_messages_only(self):
        rec, sent = self._mk()
        rec.send({"type": "ui.text", "payload": {"text": "hi"}})
        rec.send({"type": "ui.background_set", "payload": {"name": "cafe"}})
        rec.send({"type": "save.result", "payload": {"ok": True}})   # 控制类
        rec.send({"type": "status.sync", "payload": {"day": 1}})     # 状态推送

        snap = rec.snapshot()
        assert [e["type"] for e in snap] == ["ui.text", "ui.background_set"]
        # 所有消息都要照常转发给真实 output
        assert len(sent) == 4

    def test_begin_clears_snapshot(self):
        rec, _ = self._mk()
        rec.send({"type": "ui.text", "payload": {"text": "上一事件"}})
        assert len(rec.snapshot()) == 1
        rec.begin()
        assert rec.snapshot() == []

    def test_snapshot_is_copy(self):
        rec, _ = self._mk()
        rec.send({"type": "ui.text", "payload": {"text": "x"}})
        snap = rec.snapshot()
        snap.clear()
        assert len(rec.snapshot()) == 1, "快照应为副本，外部修改不影响内部"


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_hub_clears_dialogue_snapshot(tmp_path):
    """进入 Hub（game.hub）后再存档，对话快照必须为空。

    回归：早期 recorder 从不清空，Hub 里存档会带上"上一个事件"的对话，
    读档时莫名重放旧剧情（例如在 Hub 存了档，读档却看到序章）。
    """

    async def _run():
        import json

        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve

        async def handler(ws):
            await handle_connection(
                ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path)
            )

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                # 跑完序章（产生对话）
                await ws.send(json.dumps({"type": "game.start"}))
                choice = await _recv_until(ws, "ui.ask_choice", timeout=10)
                await ws.send(json.dumps({
                    "type": "choice.made", "requestId": choice["requestId"],
                    "payload": {"index": 1},
                }))
                await _collect(ws, 1.5)

                # 叙事界面直接存档 → 应带对话快照
                await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 2}}))
                r1 = await _recv_until(ws, "save.result", timeout=5)
                assert r1["payload"]["ok"] is True

                await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 2}}))
                l1 = await _recv_until(ws, "load.result", timeout=5)
                assert len(l1["payload"].get("dialogue") or []) > 0, \
                    "叙事界面存档应保留对话快照"

                # 进 Hub（前端会发 game.hub）→ 快照被清空
                await ws.send(json.dumps({"type": "game.hub"}))
                await _collect(ws, 0.5)

                await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 3}}))
                r2 = await _recv_until(ws, "save.result", timeout=5)
                assert r2["payload"]["ok"] is True

                await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 3}}))
                l2 = await _recv_until(ws, "load.result", timeout=5)
                assert (l2["payload"].get("dialogue") or []) == [], \
                    "Hub 存档不该带对话快照（否则读档会重放旧剧情）"
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


class TestPersistBlocked:
    """存读档忙状态判定（对话/选项进行中禁止存读档）。"""

    def test_allows_when_idle(self):
        from ws_gateway import _persist_blocked

        class _Sched:
            def is_waiting(self):
                return False

        class _Bundle:
            scheduler = _Sched()

        assert _persist_blocked(_Bundle()) is None

    def test_blocks_when_waiting(self):
        from ws_gateway import _persist_blocked

        class _Sched:
            def is_waiting(self):
                return True

        class _Bundle:
            scheduler = _Sched()

        reason = _persist_blocked(_Bundle())
        assert reason is not None
        assert "对话进行中" in reason


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_save_rejected_while_waiting_choice(tmp_path):
    """序章挂起在选项时存档 → 必须被拒（此时存档只含数据，会存出半截画面）。"""

    async def _run():
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve

        async def handler(ws):
            await handle_connection(
                ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path)
            )

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "game.start"}))
                choice = await _recv_until(ws, "ui.ask_choice", timeout=8)
                assert choice is not None

                # 对话进行中存档 → 拒绝并给出原因
                await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 3}}))
                res = await _recv_until(ws, "save.result", timeout=5)
                assert res["payload"]["ok"] is False
                assert "对话进行中" in (res["payload"].get("reason") or "")

                # 快存同样被拒
                await ws.send(json.dumps({"type": "game.quick_save"}))
                res2 = await _recv_until(ws, "save.result", timeout=5)
                assert res2["payload"]["ok"] is False

                # 确认没有真的写出存档文件
                assert not list(tmp_path.glob("*.json"))

                # 完成序章后（脚本空闲）存档应成功
                await ws.send(json.dumps({
                    "type": "choice.made",
                    "requestId": choice["requestId"],
                    "payload": {"index": 1},
                }))
                await _collect(ws, 1.5)
                await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 3}}))
                deadline_ok = False
                for _ in range(40):
                    msg = await asyncio.wait_for(ws.recv(), timeout=5)
                    got = json.loads(msg)
                    if got.get("type") == "save.result":
                        deadline_ok = bool(got["payload"]["ok"])
                        break
                assert deadline_ok, "空闲时存档应成功"
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_emit_event_runs_selftest_scenario(tmp_path):
    """game.emit_event → custom:run_selftest → 剧本主动跑起来（不再靠 on_game_start 强插）。"""

    async def _run():
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve

        async def handler(ws):
            await handle_connection(
                ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path)
            )

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "game.start"}))
                choice = await _recv_until(ws, "ui.ask_choice", timeout=8)

                # 对话进行中触发 → 被拒
                await ws.send(json.dumps({
                    "type": "game.emit_event",
                    "payload": {"event": "custom:run_selftest"},
                }))
                rejected = await _recv_until(ws, "event.result", timeout=5)
                assert rejected["payload"]["ok"] is False

                # 结束序章 → 空闲后触发 → 成功
                await ws.send(json.dumps({
                    "type": "choice.made",
                    "requestId": choice["requestId"],
                    "payload": {"index": 1},
                }))
                await _collect(ws, 1.5)

                await ws.send(json.dumps({
                    "type": "game.emit_event",
                    "payload": {"event": "custom:run_selftest"},
                }))
                ok = await _recv_until(ws, "event.result", timeout=5)
                assert ok["payload"]["ok"] is True

                # 剧本先弹前置选择（要不要检查修行成果），选 1 才进入自检
                gate = await _recv_until(ws, "ui.ask_choice", timeout=8)
                assert gate["payload"]["options"][0] == "帮我检查一下修行成果"
                await ws.send(json.dumps({
                    "type": "choice.made",
                    "requestId": gate["requestId"],
                    "payload": {"index": 1},
                }))

                # 应答后剧本才真正开始输出自检标题
                collected = await _collect(ws, 2.5)
                texts = [m["payload"]["text"] for m in collected if m.get("type") == "ui.text"]
                assert any("修行成果检验" in t for t in texts), f"未收到自检标题: {texts[:8]}"
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


def test_static_server_404_on_empty_dir(tmp_path):
    """静态资源服务：空目录请求返回 404（不崩溃）。"""
    from main import start_static_server

    server = start_static_server(tmp_path, 0)
    port = server.server_address[1]
    try:
        import urllib.request

        with pytest.raises(Exception) as exc_info:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/missing.png", timeout=5)
        assert exc_info.value.code == 404
    finally:
        server.shutdown()


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_background_push_includes_music(tmp_path):
    """地点变化时同时推背景与 BGM（前端只认 audio.music_play）。"""
    from engine.bootstrap import init_engine
    from engine.script_runner import UIOutput
    from ws_gateway import _send_background

    class _O(UIOutput):
        def send(self, msg):
            pass

    class _Collector:
        def __init__(self):
            self.messages = []

        def send(self, msg):
            self.messages.append(msg)

    b = init_engine(
        _O(), scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
    )
    col = _Collector()
    _send_background(b, col, "hakurei_shrine")
    kinds = {m["type"] for m in col.messages}
    assert "ui.background_set" in kinds
    music = [m for m in col.messages if m["type"] == "audio.music_play"]
    assert music and music[0]["payload"]["name"] == "shrine_day"
    assert music[0]["payload"]["loop"] is True


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
class TestGiftBudget:
    """送礼每日好感预算：普通礼物占额度，剧情道具（key）豁免。"""

    def _bundle(self, tmp_path):
        from engine.bootstrap import init_engine
        from engine.script_runner import UIOutput

        class _O(UIOutput):
            def send(self, msg):
                self.last = msg

        return init_engine(
            _O(), scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR), saves_dir=str(tmp_path),
        )

    @staticmethod
    def _gift(bundle, char, item):
        from ws_gateway import handle_gift

        out = bundle.output

        class _Collector:
            def __init__(self):
                self.messages = []

            def send(self, msg):
                self.messages.append(msg)

        col = _Collector()
        handle_gift(bundle, col, {"char": char, "item": item})
        return [m for m in col.messages if m["type"] == "gift.result"][-1]["payload"]

    def test_favorite_gift_then_blocked_same_day(self, tmp_path):
        """团子（灵梦喜欢，25×1.5=38）送一次成功，第二次会超当日额度被拦。"""
        b = self._bundle(tmp_path)
        b.ctx.add_item("团子", 3)

        first = self._gift(b, "reimu", "团子")
        assert first["ok"] is True and first["gain"] == 38
        assert b.ctx.get_character_relation("reimu") == 38

        second = self._gift(b, "reimu", "团子")
        assert second["ok"] is False, "超过每日礼物好感上限应被拦下"
        assert "上限" in second["reason"]
        # 被拦下时道具不扣、好感不涨
        assert b.ctx.get_item_count("团子") == 2
        assert b.ctx.get_character_relation("reimu") == 38

    def test_budget_resets_next_day(self, tmp_path):
        b = self._bundle(tmp_path)
        b.ctx.add_item("团子", 3)
        assert self._gift(b, "reimu", "团子")["ok"] is True
        assert self._gift(b, "reimu", "团子")["ok"] is False

        b.ctx.set_day(b.ctx.get_day() + 1)
        assert self._gift(b, "reimu", "团子")["ok"] is True

    def test_story_item_exempt_from_budget(self, tmp_path):
        """御守是 key 剧情道具（60），不占每日额度，可以连着送。"""
        b = self._bundle(tmp_path)
        b.ctx.add_item("御守", 3)

        for _ in range(3):
            res = self._gift(b, "reimu", "御守")
            assert res["ok"] is True, "剧情道具不该受每日礼物好感上限限制"
            assert res["gain"] == 60
        assert b.ctx.get_character_relation("reimu") == 180
        assert b.ctx.get_global_flag("gift", f"gift_reimu_{b.ctx.get_day()}", 0) == 0

    def test_cheap_gifts_share_budget(self, tmp_path):
        """煎茶（15×1.5=22.5→22）连送：22×3=66 通过，第四件 88 超 75 被拦。"""
        b = self._bundle(tmp_path)
        b.ctx.add_item("煎茶", 5)
        for _ in range(3):
            assert self._gift(b, "reimu", "煎茶")["ok"] is True
        blocked = self._gift(b, "reimu", "煎茶")
        assert blocked["ok"] is False
        assert b.ctx.get_character_relation("reimu") == 66
        assert b.ctx.get_item_count("煎茶") == 2

    def test_marisa_favorite_glowing_mushroom(self, tmp_path):
        """魔理沙喜欢 glowing_mushroom（20×1.5=30），验证 favorite_items 使用物品 ID 正确生效。"""
        b = self._bundle(tmp_path)
        b.ctx.add_item("glowing_mushroom", 1)
        res = self._gift(b, "marisa", "glowing_mushroom")
        assert res["ok"] is True
        assert res["liked"] is True
        assert res["gain"] == 30


def test_relation_stage_negative_boundary():
    """ADR-0011 边界：敌视 < -150，疏远 -150 ~ -1，与前端一致。"""
    from ws_gateway import _relation_stage

    assert _relation_stage(-151)["key"] == "hostile"
    assert _relation_stage(-150)["key"] == "distant"
    assert _relation_stage(-1)["key"] == "distant"
    assert _relation_stage(0)["key"] == "neutral"
    assert _relation_stage(349)["key"] == "neutral"
    assert _relation_stage(350)["key"] == "friendly"
    assert _relation_stage(1400)["key"] == "soulmate"


def test_static_server_supports_range_206(tmp_path):
    """静态资源服务支持 HTTP 206 Range 请求（音频流式加载/无缝循环必需）。"""
    import urllib.request
    from main import start_static_server

    (tmp_path / "sample.wav").write_bytes(b"0123456789")
    server = start_static_server(tmp_path, 0)
    port = server.server_address[1]
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/sample.wav",
            headers={"Range": "bytes=2-5"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 206
            assert resp.read() == b"2345"
            assert resp.headers.get("Content-Range") == "bytes 2-5/10"
            assert resp.headers.get("Accept-Ranges") == "bytes"
            assert resp.headers.get("Access-Control-Allow-Origin") == "*"
    finally:
        server.shutdown()


def test_scene_explicit_empty_music_mutes_instead_of_default(tmp_path):
    """scenes.yaml 中显式 music: '' 必须静音（推 audio.music_stop），未配置才回落 default_music。"""
    from engine.scenes import SceneRegistry, push_scene_music

    cfg = tmp_path / "scenes.yaml"
    cfg.write_text(
        """default_music: shrine_day
regions:
  r1: { name: R1 }
scenes:
  normal: { name: Normal, region: r1 }
  muted:  { name: Muted, region: r1, music: "" }
""",
        encoding="utf-8",
    )
    reg = SceneRegistry(cfg)
    assert reg.music_of("normal") == "shrine_day"
    assert reg.music_of("muted") == ""

    class _Col:
        def __init__(self):
            self.msgs = []

        def send(self, m):
            self.msgs.append(m)

    col = _Col()
    push_scene_music(col, reg, "muted")
    assert col.msgs[-1]["type"] == "audio.music_stop"


def test_scene_night_music_switches_on_evening_and_night(tmp_path):
    """scenes.yaml 配置 music_night 时，evening/night 自动切换夜间 BGM，白天仍用 music。"""
    from engine.scenes import SceneRegistry

    cfg = tmp_path / "scenes.yaml"
    cfg.write_text(
        """default_music: shrine_day
regions:
  r1: { name: R1 }
scenes:
  shrine: { name: 神社, region: r1, music: shrine_day, music_night: shrine_night }
""",
        encoding="utf-8",
    )
    reg = SceneRegistry(cfg)
    assert reg.music_of("shrine", time_of_day="morning") == "shrine_day"
    assert reg.music_of("shrine", time_of_day="afternoon") == "shrine_day"
    assert reg.music_of("shrine", time_of_day="evening") == "shrine_night"
    assert reg.music_of("shrine", time_of_day="night") == "shrine_night"


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_return_to_hub_preserves_and_restores_scene_music(tmp_path):
    """从对话返回 Hub（发 game.abort + game.hub）不能关闭音乐，且应推送当前地点 BGM。"""
    from ws_gateway import handle_connection

    async def _run():
        class _FakeWS:
            def __init__(self, incoming):
                self._in = list(incoming)
                self.sent = []

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self._in:
                    await asyncio.sleep(0.05)
                    raise StopAsyncIteration
                item = self._in.pop(0)
                if isinstance(item, float):
                    await asyncio.sleep(item)
                    return await self.__anext__()
                return json.dumps(item)

            async def send(self, raw):
                self.sent.append(json.loads(raw))

        ws = _FakeWS([
            {"type": "game.abort"},
            {"type": "game.hub"},
            0.05,
        ])
        await handle_connection(
            ws,
            scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR),
            saves_dir=str(tmp_path),
        )
        types = [m["type"] for m in ws.sent]
        assert "audio.music_stop" not in types, "enterHub 发送 game.abort 时不得停掉 BGM"
        assert "audio.music_play" in types, "game.hub 必须恢复推送当前地点 BGM"

    asyncio.run(_run())


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_sell_gift_and_history_use_chinese_item_name(tmp_path):
    """TASK-021：卖出、送礼结果与互动历史对英文 ID 物品（glowing_mushroom）返回中文名。"""
    from engine.bootstrap import init_engine
    from engine.script_runner import UIOutput
    from ws_gateway import handle_connection, handle_gift

    class _Col(UIOutput):
        def __init__(self):
            self.msgs = []

        def send(self, m):
            self.msgs.append(m)

    col = _Col()
    b = init_engine(
        col,
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
    )
    b.ctx.add_item("glowing_mushroom", 2)

    # 1. 送礼回执包含中文名
    handle_gift(b, col, {"char": "marisa", "item": "glowing_mushroom"})
    gift_res = [m for m in col.msgs if m["type"] == "gift.result"][-1]["payload"]
    assert gift_res["ok"] is True
    assert gift_res["item"] == "glowing_mushroom"
    assert gift_res["name"] == "发光蘑菇"

    # 2. 剧本互动历史记录中文物品名
    assert b.api._data_log_start("marisa", "采集") is True
    assert b.api._data_add_item("glowing_mushroom", 1) is True
    assert b.api._data_log_commit() is True
    history = b.ctx.get_character("marisa").history
    assert "获得发光蘑菇×1" in history[0]["changes"]

    # 3. 真实 WS 卖出 glowing_mushroom 回执包含中文名
    b.ctx.set_location("market")
    assert b.save_manager.save(1)

    async def _run():
        class _FakeWS:
            def __init__(self, incoming):
                self._in = list(incoming)
                self.sent = []

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self._in:
                    await asyncio.sleep(0.05)
                    raise StopAsyncIteration
                item = self._in.pop(0)
                if isinstance(item, float):
                    await asyncio.sleep(item)
                    return await self.__anext__()
                return json.dumps(item)

            async def send(self, raw):
                self.sent.append(json.loads(raw))

        ws = _FakeWS([
            {"type": "game.load", "payload": {"slot_id": 1}},
            0.05,
            {"type": "game.sell", "payload": {"item": "glowing_mushroom", "count": 1}},
            0.05,
        ])
        await handle_connection(
            ws,
            scripts_dir=str(SCRIPTS_DIR),
            characters_dir=str(CHARACTERS_DIR),
            saves_dir=str(tmp_path),
        )
        sell_msgs = [m for m in ws.sent if m["type"] == "sell.result"]
        assert sell_msgs, "应收到 sell.result"
        assert sell_msgs[-1]["payload"]["ok"] is True
        assert sell_msgs[-1]["payload"]["item"] == "glowing_mushroom"
        assert sell_msgs[-1]["payload"]["name"] == "发光蘑菇"

    asyncio.run(_run())


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_ws_session_resume_restores_pending_choice_across_reconnect(tmp_path):
    """TASK-011：客户端携带 session_id 断线重连后可恢复未完成对话与挂起选项并继续执行。"""
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    from ws_gateway import _SESSIONS, handle_connection

    _SESSIONS.clear()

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

        sid = "test-resume-session-1"
        try:
            # 1. 首次连接：开新局，停在序章 ui.ask_choice 后直接断线
            async with connect(f"ws://127.0.0.1:{port}") as ws1:
                await ws1.send(json.dumps({"type": "session.hello", "payload": {"session_id": sid}}))
                r1 = await recv_until(ws1, "session.ready")
                assert r1["payload"]["resumed"] is False

                await ws1.send(json.dumps({"type": "game.start"}))
                ask1 = await recv_until(ws1, "ui.ask_choice")
                orig_req_id = ask1["requestId"]

            await asyncio.sleep(0.1)

            # 2. 携带相同 session_id 重连：必须恢复到 game 模式并带回同一个 pending_prompt
            async with connect(f"ws://127.0.0.1:{port}") as ws2:
                await ws2.send(json.dumps({"type": "session.hello", "payload": {"session_id": sid}}))
                r2 = await recv_until(ws2, "session.ready")
                assert r2["payload"]["resumed"] is True
                assert r2["payload"]["mode"] == "game"
                assert r2["payload"]["pending_prompt"]["requestId"] == orig_req_id
                assert len(r2["payload"]["dialogue"]) >= 1

                # 提交原 requestId 的选项 → 脚本必须继续跑完并发出 event.done
                await ws2.send(json.dumps({
                    "type": "choice.made",
                    "requestId": orig_req_id,
                    "payload": {"index": 1},
                }))
                done = await recv_until(ws2, "event.done")
                assert done["payload"]["event"] == "on_game_start"
        finally:
            _SESSIONS.clear()
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


def test_ws_session_takeover_before_old_socket_closes(tmp_path):
    """TASK-011：新连接在旧连接关闭前接管同一会话时，旧连接随后关闭不得摘除新连接输出通道或驱逐 _SESSIONS。"""
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    from ws_gateway import _SESSIONS, handle_connection

    _SESSIONS.clear()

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

        sid = "test-takeover-session-1"
        ws1 = None
        ws2 = None
        try:
            ws1 = await connect(f"ws://127.0.0.1:{port}")
            await ws1.send(json.dumps({"type": "session.hello", "payload": {"session_id": sid}}))
            r1 = await recv_until(ws1, "session.ready")
            assert r1["payload"]["resumed"] is False

            await ws1.send(json.dumps({"type": "game.start"}))
            ask1 = await recv_until(ws1, "ui.ask_choice")
            orig_req_id = ask1["requestId"]

            # 在 ws1 仍保持打开的情况下，ws2 携同一 session_id 抢先接管
            ws2 = await connect(f"ws://127.0.0.1:{port}")
            await ws2.send(json.dumps({"type": "session.hello", "payload": {"session_id": sid}}))
            r2 = await recv_until(ws2, "session.ready")
            assert r2["payload"]["resumed"] is True

            # 随后旧连接 ws1 才断开并触发连接收尾
            await ws1.close()
            ws1 = None
            await asyncio.sleep(0.2)

            assert len(_SESSIONS) == 1

            # ws2 上提交原 requestId 仍可恢复执行并收到 event.done
            await ws2.send(json.dumps({
                "type": "choice.made",
                "requestId": orig_req_id,
                "payload": {"index": 1},
            }))
            done = await recv_until(ws2, "event.done")
            assert done["payload"]["event"] == "on_game_start"
        finally:
            if ws1 is not None:
                await ws1.close()
            if ws2 is not None:
                await ws2.close()
            _SESSIONS.clear()
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())


def test_characters_payload_localizes_location_and_tags(tmp_path):
    """TASK-023：_characters_payload 返回中文地点名与中文标签，未知标签原样回退。"""
    from engine.bootstrap import init_engine
    from ws_gateway import WSOutput, _characters_payload

    bundle = init_engine(
        WSOutput(),
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
    )
    reimu = bundle.ctx.get_character("reimu")
    assert reimu is not None
    reimu.tags = ["main", "shrine_maiden", "playable", "custom_tag"]
    payload = _characters_payload(bundle)
    by_id = {c["char_id"]: c for c in payload["characters"]}
    r_info = by_id["reimu"]
    assert r_info["location_name"] == "博丽神社"
    assert r_info["tag_labels"] == ["主要角色", "巫女", "可交互", "custom_tag"]


def test_ws_game_settings_syncs_max_morning_events(tmp_path):
    """TASK-025：game.settings 将每日早安上限写入 ctx 并在新开局时保留。"""
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    from ws_gateway import _SESSIONS, handle_connection

    _SESSIONS.clear()
    captured = []

    async def _run():
        async def handler(ws):
            await handle_connection(
                ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
            )

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        sid = "test-settings-sync-1"
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "session.hello", "payload": {"session_id": sid}}))
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
                    if msg.get("type") == "session.ready":
                        break
                await ws.send(json.dumps({"type": "game.settings", "payload": {"max_morning_events": 3}}))
                await asyncio.sleep(0.05)
                sess = next(iter(_SESSIONS.values()))
                captured.append(sess.max_morning_events)
                captured.append(sess.bundle.ctx.get_global_flag("pref", "max_morning_events", None))
        finally:
            _SESSIONS.clear()
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())
    assert captured == [3, 3]


def test_keepsake_non_giftable_and_use_item_event(tmp_path):
    """TASK-027：博丽神社的御守/记忆碎片不可送出；背包使用记忆碎片触发 use_event 剧本并结算好感与标记。"""
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    from engine.bootstrap import init_engine
    from ws_gateway import WSOutput, handle_connection

    pre = init_engine(
        WSOutput(),
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
    )
    pre.ctx.add_item("博丽神社的御守", 1)
    pre.ctx.add_item("frag_cold_teacup", 1)
    pre.ctx.set_character_relation("reimu", 500)
    assert pre.save_manager.save(1)

    async def _run():
        async def handler(ws):
            await handle_connection(
                ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
            )

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                assert (await _recv_until(ws, "load.result"))["payload"]["ok"] is True

                await ws.send(json.dumps({"type": "game.inventory"}))
                inv = (await _recv_until(ws, "inventory.data"))["payload"]["items"]
                by_id = {it["id"]: it for it in inv}
                assert by_id["博丽神社的御守"]["giftable"] is False
                assert by_id["frag_cold_teacup"]["giftable"] is False
                assert by_id["frag_cold_teacup"]["use_event"] == "custom:reimu_glimmer_frag_1"

                # 禁止送出纪念物与记忆碎片
                await ws.send(json.dumps({"type": "game.gift", "payload": {"char": "reimu", "item": "博丽神社的御守"}}))
                g1 = await _recv_until(ws, "gift.result")
                assert g1["payload"]["ok"] is False
                assert "不能送出" in g1["payload"]["reason"]

                await ws.send(json.dumps({"type": "game.gift", "payload": {"char": "reimu", "item": "frag_cold_teacup"}}))
                g2 = await _recv_until(ws, "gift.result")
                assert g2["payload"]["ok"] is False

                # 使用记忆碎片触发剧本事件、消耗物品并结算好感
                await ws.send(json.dumps({"type": "game.use_item", "payload": {"item": "frag_cold_teacup"}}))
                u = await _recv_until(ws, "use.result")
                assert u["payload"]["ok"] is True
                assert u["payload"]["event"] == "custom:reimu_glimmer_frag_1"
                done = await _recv_until(ws, "event.done")
                assert done["payload"]["event"] == "custom:reimu_glimmer_frag_1"

                await ws.send(json.dumps({"type": "game.characters"}))
                chars = (await _recv_until(ws, "characters.list"))["payload"]["characters"]
                reimu = next(c for c in chars if c["char_id"] == "reimu")
                assert reimu["relation"] == 505

                await ws.send(json.dumps({"type": "game.save", "payload": {"slot_id": 2}}))
                assert (await _recv_until(ws, "save.result"))["payload"]["ok"] is True

                await ws.send(json.dumps({"type": "game.inventory"}))
                inv2 = (await _recv_until(ws, "inventory.data"))["payload"]["items"]
                assert all(it["id"] != "frag_cold_teacup" for it in inv2)
                assert any(it["id"] == "博丽神社的御守" for it in inv2)
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())
    verify = init_engine(
        WSOutput(),
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
    )
    assert verify.save_manager.load(2)
    assert verify.ctx.get_global_flag("reimu", "glimmer_used_frag_1") is True


@pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")
def test_task030_story_alerts_no_time_cost_and_rest(tmp_path):
    """TASK-030：剧情提示框与徽章、对话/剧情默认不耗时、主角【休息一会】按 13% 向上取整回血回体。"""
    import asyncio
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    from engine.bootstrap import init_engine
    from ws_gateway import WSOutput, handle_connection, _hub_payload

    pre = init_engine(
        WSOutput(),
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(CHARACTERS_DIR),
        saves_dir=str(tmp_path),
    )
    pre.ctx.set_location("home")
    pre.ctx.set_day(2)
    pre.ctx.set_time_of_day("morning")
    pre.ctx.set_character_relation("reimu", 400)
    pre.ctx.set_global_flag("reimu", "story_01_done", True)
    pre.ctx.set_global_flag("reimu", "story_02_done", True)
    pre.ctx.set_character_relation("reimu", 750)
    pre.ctx.set_player_stat("max_hp", 105)     # ceil(105 * 0.13) = ceil(13.65) = 14
    pre.ctx.set_player_stat("hp", 50)
    pre.ctx.set_player_stat("max_stamina", 100)  # ceil(100 * 0.13) = 13
    pre.ctx.set_player_stat("stamina", 40)

    # 在自宅时：顶部 story_alerts 应跨地点提示博丽神社的可触发中篇与日常剧情
    home_hub = _hub_payload(pre)
    assert home_hub["scene"]["can_rest"] is True
    glimmer_alerts = [a for a in home_hub["story_alerts"] if a["event"] == "story:reimu_glimmer_01"]
    assert len(glimmer_alerts) == 1
    assert glimmer_alerts[0]["category"] == "arc_story"
    assert glimmer_alerts[0]["arc_title"] == "神社的无名微光"
    assert glimmer_alerts[0]["here"] is False
    assert glimmer_alerts[0]["scene"] == "hakurei_shrine"
    assert glimmer_alerts[0]["scene_name"] == "博丽神社"

    # 前往博丽神社：角色卡带上最高优先级徽章，聊聊/主线/中篇均为 no_time_cost=True
    pre.ctx.set_location("hakurei_shrine")
    shrine_hub = _hub_payload(pre)
    reimu_card = next(c for c in shrine_hub["characters"] if c["char_id"] == "reimu")
    assert reimu_card["story_badge"] == "arc_story"
    dlg_btn = next(b for b in shrine_hub["buttons"] if b["event"] == "dialogue:reimu")
    glimmer_btn = next(b for b in shrine_hub["buttons"] if b["event"] == "story:reimu_glimmer_01")
    assert dlg_btn["category"] == "dialogue"
    assert dlg_btn["no_time_cost"] is True
    assert glimmer_btn["category"] == "arc_story"
    assert glimmer_btn["no_time_cost"] is True
    # 未触发过 story_03（需要 1050），测一下自动推断主线分类在足够好感下的表现
    pre.ctx.set_character_relation("reimu", 1100)
    shrine_hub2 = _hub_payload(pre)
    main_btn = next(b for b in shrine_hub2["buttons"] if b["event"] == "story:reimu_03")
    assert main_btn["category"] == "main_story"
    assert main_btn["no_time_cost"] is True
    reimu_card2 = next(c for c in shrine_hub2["characters"] if c["char_id"] == "reimu")
    assert reimu_card2["story_badge"] == "main_story"
    assert pre.save_manager.save(1)

    async def _run():
        async def handler(ws):
            await handle_connection(
                ws, str(SCRIPTS_DIR), str(CHARACTERS_DIR), saves_dir=str(tmp_path),
            )

        server = await serve(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())

        async def _recv_until(ws, target: str):
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                raw = await asyncio.wait_for(ws.recv(), timeout=8.0)
                msg = json.loads(raw)
                if msg.get("type") == target:
                    return msg
            raise TimeoutError(target)

        async def _drain_choice_bye(ws):
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                raw = await asyncio.wait_for(ws.recv(), timeout=8.0)
                msg = json.loads(raw)
                if msg.get("type") == "ui.ask_choice":
                    opts = msg["payload"]["options"]
                    await ws.send(json.dumps({
                        "type": "choice.made",
                        "requestId": msg["requestId"],
                        "payload": {"index": len(opts)},
                    }))
                elif msg.get("type") == "event.done":
                    return msg["payload"]["event"]

        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "game.load", "payload": {"slot_id": 1}}))
                assert (await _recv_until(ws, "load.result"))["payload"]["ok"] is True

                # 1. 触发「聊聊」不消耗时段（仍保持 morning）
                await ws.send(json.dumps({"type": "game.emit_event", "payload": {"event": "dialogue:reimu"}}))
                assert await _drain_choice_bye(ws) == "dialogue:reimu"

                # 2. 【休息一会】：morning -> afternoon，hp +14 (ceil(105*0.13))，stamina +13
                await ws.send(json.dumps({"type": "game.rest"}))
                r1 = await _recv_until(ws, "rest.result")
                assert r1["payload"]["ok"] is True
                assert r1["payload"]["time_of_day"] == "afternoon"
                assert r1["payload"]["hp_delta"] == 14
                assert r1["payload"]["stamina_delta"] == 13

                # 连续休息至 night，再休息被拒绝
                await ws.send(json.dumps({"type": "game.rest"}))
                assert (await _recv_until(ws, "rest.result"))["payload"]["time_of_day"] == "evening"
                await ws.send(json.dumps({"type": "game.rest"}))
                assert (await _recv_until(ws, "rest.result"))["payload"]["time_of_day"] == "night"
                await ws.send(json.dumps({"type": "game.rest"}))
                r_night = await _recv_until(ws, "rest.result")
                assert r_night["payload"]["ok"] is False
                assert "入夜" in r_night["payload"]["reason"]
        finally:
            server.close()
            await server.wait_closed()
            task.cancel()

    asyncio.run(_run())
