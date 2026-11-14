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


class TestAfterDays:
    def test_after_days_warns_and_registers_temp(self, caplog):
        api, ctx, _bus, _ = _make_api()
        ctx.set_day(4)

        with caplog.at_level("WARNING"):
            api._event_after_days(3, lambda: None)

        assert "after_days" in caplog.text
        assert "尚未实现" in caplog.text
        temp_keys = [k for k in ctx._temp if k.startswith("delayed_event_")]
        assert len(temp_keys) == 1
        assert ctx.get_temp(temp_keys[0])["trigger_day"] == 7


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
