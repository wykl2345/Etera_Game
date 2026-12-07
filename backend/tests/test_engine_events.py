"""事件触发点 / WS 输出通道的回归（引擎一致性审计第 1 批）。

- `world.set_time` / `world.set_location` 现在会 emit `on_time_change` /
  `on_location_change`（文档早就声明了这两个事件名，但之前没有触发点）。
- `event.after_days` 仍未实现，但调用必须告警（此前静默吞掉，写手以为会触发）。
- `WSOutput.send` 在事件循环未运行/已关闭时必须直接丢弃，不能留下永不 await 的协程
  （会刷 `RuntimeWarning: coroutine 'Queue.put' was never awaited`）。
"""
import asyncio
import warnings

from engine.api_bridge import LuaAPI
from engine.event_bus import EventBus
from engine.game_context import GameContext
from engine.script_runner import UIOutput


class FakeOutput(UIOutput):
    def __init__(self) -> None:
        self.messages = []

    def send(self, msg):
        self.messages.append(msg)


class FakeScheduler:
    def __init__(self) -> None:
        self.output = FakeOutput()


def _make_api():
    ctx = GameContext()
    bus = EventBus()
    scheduler = FakeScheduler()
    return LuaAPI(scheduler, ctx, bus), ctx, bus, scheduler


class TestWorldEvents:
    def test_set_time_emits_on_time_change(self):
        api, ctx, bus, _ = _make_api()
        seen = []
        bus.subscribe("on_time_change", lambda c: seen.append(dict(c.data)))
        ctx.set_time_of_day("morning")

        api._world_set_time("evening")

        assert ctx.get_time_of_day().value == "evening"
        assert seen == [{"old": "morning", "new": "evening"}]

    def test_set_time_same_value_emits_nothing(self):
        api, ctx, bus, _ = _make_api()
        seen = []
        bus.subscribe("on_time_change", lambda c: seen.append(c.data))

        api._world_set_time("morning")

        assert seen == []

    def test_set_location_emits_on_location_change(self):
        api, ctx, bus, _ = _make_api()
        seen = []
        bus.subscribe("on_location_change", lambda c: seen.append(dict(c.data)))
        ctx.set_location("home")

        api._world_set_location("market")

        assert ctx.get_location() == "market"
        assert seen == [{"old": "home", "new": "market"}]

    def test_set_location_same_value_emits_nothing(self):
        api, ctx, bus, _ = _make_api()
        seen = []
        bus.subscribe("on_location_change", lambda c: seen.append(c.data))
        ctx.set_location("home")

        api._world_set_location("home")

        assert seen == []

    def test_set_time_pushes_status(self):
        api, _ctx, _bus, scheduler = _make_api()
        api._world_set_time("night")
        types = [m["type"] for m in scheduler.output.messages]
        assert "status.sync" in types


class TestAfterDaysAndEvents:
    def test_after_days_string_persists_across_save_and_fires_on_due_day(self, tmp_path):
        from engine.save_manager import SaveManager

        api, ctx, bus, _ = _make_api()
        seen = []
        bus.subscribe("custom:delayed_msg", lambda c: seen.append((ctx.get_day(), dict(c.data))))

        ctx.set_day(2)
        assert api._event_after_days(3, "custom:delayed_msg", {"tag": "reimu"}) is True

        # 存读档往返后队列不丢失
        sm = SaveManager(bus, ctx, base_dir=tmp_path)
        assert sm.save(1)
        ctx.reset()
        assert sm.load(1)

        # 第 4 天未到期，不触发
        ctx.set_day(4)
        assert api.flush_due_days() == 0
        assert seen == []

        # 第 5 天到期触发且不重复触发
        ctx.set_day(5)
        assert api.flush_due_days() == 1
        assert seen == [(5, {"tag": "reimu"})]
        assert api.flush_due_days() == 0

    def test_after_days_closure_fires_in_session(self):
        api, ctx, _bus, _ = _make_api()
        called = []
        ctx.set_day(1)
        assert api._event_after_days(2, lambda: called.append(ctx.get_day())) is True
        ctx.set_day(2)
        assert api.flush_due_days() == 0
        ctx.set_day(3)
        assert api.flush_due_days() == 1
        assert called == [3]

    def test_after_events_counts_down_and_persists(self, tmp_path):
        from engine.save_manager import SaveManager

        api, ctx, bus, _ = _make_api()
        seen = []
        bus.subscribe("custom:after_two", lambda c: seen.append(dict(c.data)))

        ep1 = api.begin_event_step()
        assert api._event_after_events(2, "custom:after_two", {"ok": True}) is True
        # 注册当次事件结束不立即扣减
        assert api.flush_after_events(ep1) == 0
        assert seen == []

        # 存档再读档后继续计数
        sm = SaveManager(bus, ctx, base_dir=tmp_path)
        assert sm.save(2)
        ctx.reset()
        assert sm.load(2)

        ep2 = api.begin_event_step()
        assert api.flush_after_events(ep2) == 0
        assert seen == []

        ep3 = api.begin_event_step()
        assert api.flush_after_events(ep3) == 1
        assert seen == [{"ok": True}]
        ep4 = api.begin_event_step()
        assert api.flush_after_events(ep4) == 0

    def test_after_events_closure_fires_in_session(self):
        api, _ctx, _bus, _ = _make_api()
        called = []
        ep1 = api.begin_event_step()
        assert api._event_after_events(1, lambda: called.append("done")) is True
        assert api.flush_after_events(ep1) == 0
        ep2 = api.begin_event_step()
        assert api.flush_after_events(ep2) == 1
        assert called == ["done"]

    def test_after_events_persists_across_fresh_engine_restart(self):
        api1, ctx1, _bus1, _ = _make_api()
        for _ in range(5):
            api1.begin_event_step()
        assert api1._event_after_events(1, "custom:x", {"v": 42}) is True
        saved = ctx1.serialize()

        # 模拟重启进程：构建全新引擎实例后载入存档
        api2, ctx2, bus2, _ = _make_api()
        seen = []
        bus2.subscribe("custom:x", lambda c: seen.append(dict(c.data)))
        ctx2.deserialize(saved)

        ep = api2.begin_event_step()
        assert api2.flush_after_events(ep) == 1
        assert seen == [{"v": 42}]

    def test_deserialize_clears_preload_after_events_closures(self):
        api, ctx, _bus, _ = _make_api()
        saved = ctx.serialize()
        called = []
        ep1 = api.begin_event_step()
        assert api._event_after_events(1, lambda: called.append("stale")) is True
        ctx.deserialize(saved)
        ep2 = api.begin_event_step()
        assert ep2 >= ep1
        assert api.flush_after_events(ep2) == 0
        assert called == []


class TestWSOutput:
    def test_send_without_loop_is_noop(self):
        from ws_gateway import WSOutput

        out = WSOutput()
        out.send({"type": "ui.text", "payload": {}})   # 不抛异常即可

    def test_send_on_closed_loop_does_not_warn(self):
        from ws_gateway import WSOutput

        loop = asyncio.new_event_loop()
        queue: asyncio.Queue = asyncio.Queue()
        out = WSOutput()
        out.attach(loop, queue)
        loop.close()

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out.send({"type": "ui.text", "payload": {}})
        # 关键：不能产生 "coroutine 'Queue.put' was never awaited"
        assert not [w for w in caught if "never awaited" in str(w.message)]

    def test_send_delivers_on_running_loop(self):
        from ws_gateway import WSOutput

        async def _run():
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue = asyncio.Queue()
            out = WSOutput()
            out.attach(loop, queue)
            out.send({"type": "ui.text", "payload": {"text": "hi"}})
            return await asyncio.wait_for(queue.get(), timeout=2)

        msg = asyncio.run(_run())
        assert msg["type"] == "ui.text"
        assert msg["payload"]["text"] == "hi"
